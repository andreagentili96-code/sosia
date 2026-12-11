"""Proxy HTTP locale compatibile con le API di Anthropic (/v1/messages) e OpenAI (/v1/chat/completions,
/v1/responses). In andata pseudonimizza, al ritorno ripristina, anche in streaming.

Uso: sosia proxy --porta 8787, poi nel client ANTHROPIC_BASE_URL=http://127.0.0.1:8787 oppure
OPENAI_BASE_URL=http://127.0.0.1:8787/v1. Le chiavi API del client passano intatte verso il fornitore:
lo scudo non le legge, non le salva e non le registra.

Sicurezza locale: ascolta solo su 127.0.0.1; rifiuta le richieste dei browser da altri siti (intestazione
Origin) e gli Host diversi da localhost (difesa dal DNS rebinding). Gli endpoint /sosia/* (servizio per le
applicazioni integrate) richiedono il gettone locale SOSIA_TOKEN, perché ripristinare equivale a decifrare.

Nel dubbio si protegge o si blocca: nei blocchi e nei campi sconosciuti si trasformano tutte le stringhe tranne la
struttura (STRUTTURA); una richiesta con un corpo verso un percorso sconosciuto non parte (--altri-percorsi lascia).
"""
from __future__ import annotations

import asyncio
import contextlib
import copy
import hmac
import json
import logging
import os
import secrets
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response, StreamingResponse
from starlette.routing import Route

from .cassaforte import (BloccoOccupato, CassaforteIllegibile, ConfigurazioneIncompatibile, ConflittoSessione,
                         allinea_configurazione)
from .sessione import Configurazione, FugaRilevata, Sessione, SessioneScaduta

log = logging.getLogger("sosia.proxy")

ESCLUSE_RICHIESTA = {"host", "content-length", "accept-encoding", "connection", "transfer-encoding"}
ESCLUSE_RISPOSTA = {"content-length", "content-encoding", "transfer-encoding", "connection"}


LOCALI = {"127.0.0.1", "localhost", "::1"}
# Campi che non contengono testo dell'utente e che il fornitore vuole indietro identici (più «*_id» ed «encrypted_*»).
STRUTTURA = {"type", "id", "role", "name", "model", "status", "signature", "cache_control", "media_type", "server_name",
             "server_label", "object", "phase", "logprobs", "detail"}
# Contenuti che non si possono leggere senza OCR o trascrizione.
OPACHI = {"image", "image_url", "input_image", "input_audio", "audio", "file", "input_file", "computer_screenshot", "base64"}
# Prodotti (o firmati) dal fornitore e mai ripristinati all'andata: tornano come sono arrivati.
DEL_FORNITORE = {"thinking", "redacted_thinking", "web_search_tool_result", "web_fetch_tool_result", "tool_search_tool_result",
                 "reasoning", "compaction", "web_search_call", "file_search_call", "code_interpreter_call",
                 "image_generation_call", "mcp_list_tools", "item_reference"}


class ErroreScudo(Exception):
    def __init__(self, messaggio: str, stato: int = 400):
        super().__init__(messaggio)
        self.stato = stato


def _nome_valido(nome):
    if not isinstance(nome, str) or not nome.strip():
        raise ErroreScudo("Nome di sessione vuoto (intestazione X-Sosia-Sessione o campo «sessione»): indicarne uno, "
                          "oppure togliere l'intestazione per usare la sessione predefinita", 400)


class Scudo:
    """Sessioni del proxy, una per nome (intestazione X-Sosia-Sessione), salvate cifrate se c'è una cassaforte."""

    def __init__(self, cassaforte=None, config: Configurazione | None = None, ner=None, esplicite=None):
        self.cassaforte = cassaforte
        self.config = config or Configurazione()
        self.esplicite = esplicite  # opzioni chieste davvero (None = tutta la configurazione): vedi allinea_configurazione
        self.ner = ner
        self.stato_ner = "pronto" if ner is not None else "nessuno"
        self._sessioni: dict[str, Sessione] = {}
        self._lock = asyncio.Lock()

    def imposta_ner(self, ner, stato: str = "pronto"):
        """Il modello si carica in sottofondo: finché non è pronto le sessioni lavorano con le sole regole."""
        self.ner = ner
        self.stato_ner = stato
        for s in self._sessioni.values():
            s.ner = ner
            s.ner_atteso = False

    def blocco(self, nome: str):
        """Blocco del file della sessione (anche verso altri processi) per un carica-modifica-salva."""
        return self.cassaforte.blocco(nome) if self.cassaforte is not None else contextlib.nullcontext()

    def sessione(self, nome: str, per_scrivere: bool = True) -> Sessione:
        """La sessione di quel nome. `per_scrivere`: prima di pseudonimizzare, le opzioni del proxy si confrontano con
        quelle salvate (più protezione si applica, date diverse danno errore); per il solo ripristino no."""
        _nome_valido(nome)
        s = self._sessioni.get(nome)
        if s is not None and (s.scaduta() or (self.cassaforte is not None and self.cassaforte.cambiata(s, nome))):
            s = None  # scaduta, oppure il file è stato cambiato da un altro processo: si rilegge
            self._sessioni.pop(nome, None)
        if s is None:
            if self.cassaforte is not None and self.cassaforte.esiste(nome):
                try:
                    s = self.cassaforte.carica(nome, self.ner)
                except SessioneScaduta:
                    log.warning("sessione %s scaduta ed eliminata: ne creo una nuova", nome)
                except CassaforteIllegibile as e:  # mai una sessione nuova al suo posto: la sovrascriverebbe
                    raise ErroreScudo(str(e), 500) from e
            if s is None:
                s = Sessione(self.config, ner=self.ner)
                s.__dict__["_allineata"] = True  # nata con la configurazione del proxy
            s.ner_atteso = self.ner is None and self.stato_ner == "caricamento"
            s.config.ner_modo = self.config.ner_modo  # una sessione salvata con la 0.1.0 prende la modalità attuale
            self._sessioni[nome] = s
        if per_scrivere and not s.__dict__.get("_allineata"):
            try:
                avvisi = allinea_configurazione(s, self.config, self.esplicite, nome)
            except ConfigurazioneIncompatibile as e:
                raise ErroreScudo(str(e), 409) from e
            for a in avvisi:
                log.warning("%s", a)
            s.__dict__["_allineata"] = True
        return s

    def salva_ora(self, nome: str):
        if self.cassaforte is not None:
            self.cassaforte.salva(self._sessioni[nome], nome)

    async def salva(self, nome: str):
        if self.cassaforte is not None:
            async with self._lock:
                self.salva_ora(nome)

    def lavora(self, nome: str, lavoro):
        """carica (o rilegge) → lavoro(sessione) → salva, sotto il blocco del file. Se un altro scrittore ha dato alla
        stessa voce un finto diverso vale il suo: la mappa si è già unita e il lavoro si rifà una volta."""
        _nome_valido(nome)
        for tentativo in (1, 2):
            with self.blocco(nome):
                s = self.sessione(nome)
                esito = lavoro(s)
                try:
                    self.salva_ora(nome)
                    return s, esito
                except ConflittoSessione:
                    if tentativo == 2:
                        raise


# ------------------------------------------------------------------ visita delle richieste
def _ricorsivo(v, f, campi=frozenset()):
    """Trasforma tutte le stringhe, chiavi comprese («{"mario.rossi@…": 1}»); `campi` sono i nomi fissati dagli schemi."""
    if isinstance(v, str):
        return f(v)
    if isinstance(v, list):
        return [_ricorsivo(x, f, campi) for x in v]
    if isinstance(v, dict):
        nuovo = {(k if k in campi else f(k)): _ricorsivo(x, f, campi) for k, x in v.items()}
        if len(nuovo) != len(v):
            raise ErroreScudo("Due chiavi diverse diventerebbero uguali dopo la sostituzione", 422)
        return nuovo
    return v


def _profondo(v, f, opaco, campi=frozenset()):
    """Blocco di tipo qualsiasi: si trasforma ogni stringa tranne la struttura. `opaco` riceve immagini, audio e file."""
    if isinstance(v, str):
        return f(v)
    if isinstance(v, list):
        return [_profondo(x, f, opaco, campi) for x in v]
    if not isinstance(v, dict) or v.get("type") in DEL_FORNITORE:
        return v
    if v.get("type") in OPACHI:
        opaco()
        return v
    out = {}
    for k, x in v.items():
        if k in STRUTTURA or k.endswith("_id") or k.startswith("encrypted"):
            out[k] = x
        elif k == "arguments" and isinstance(x, str):
            out[k] = _json_stringa(x, f, campi) if x else x
        elif k == "input" and isinstance(x, dict):
            out[k] = _ricorsivo(x, f, campi)
        else:
            out[k] = _profondo(x, f, opaco, campi)
    return out


# Negli strumenti e negli schemi JSON: parole chiave e impostazioni che il fornitore deve ricevere identiche
# (nomi, tipi, formati, riferimenti, indirizzi e credenziali dei server MCP, domini ammessi, paese e fuso orario).
STRUTTURA_SCHEMI = STRUTTURA | {
    "format", "$ref", "$schema", "$id", "$anchor", "$dynamicRef", "$dynamicAnchor", "contentEncoding", "contentMediaType",
    "strict", "required", "server_url", "url", "authorization", "authorization_token", "headers", "allowed_tools",
    "allowed_domains", "blocked_domains", "file_ids", "vector_store_ids", "require_approval", "country", "timezone",
    "verbosity", "effort"}
# Chiavi i cui figli sono nomi di campi (dati dallo schema, non dall'utente) seguiti da uno schema.
CAMPI_SCHEMI = {"properties", "patternProperties", "$defs", "definitions", "dependentSchemas"}


def _schema(v, f):
    """Definizioni di strumenti e schemi JSON: nel dubbio si protegge. Si trasforma ogni stringa (descrizioni, «title»,
    «pattern», «$comment», «user_location» della ricerca web…) tranne la struttura e i nomi dei campi."""
    if isinstance(v, str):
        return f(v)
    if isinstance(v, list):
        return [_schema(x, f) for x in v]
    if not isinstance(v, dict):
        return v
    out = {}
    for k, x in v.items():
        if k in CAMPI_SCHEMI and isinstance(x, dict):
            out[k] = {n: _schema(y, f) for n, y in x.items()}
        elif k in ("enum", "const", "default", "example", "examples", "input_examples"):
            out[k] = _ricorsivo(x, f, _campi(v))
        elif k in STRUTTURA_SCHEMI or k.endswith("_id") or k.startswith("encrypted"):
            out[k] = _schema(x, f) if k == "format" and isinstance(x, dict) else x  # «format» di Responses: uno schema
        else:
            out[k] = _schema(x, f)
    return out


def _campi(v) -> set:
    """Nomi dei campi dichiarati negli schemi degli strumenti."""
    if isinstance(v, list):
        return set().union(*map(_campi, v))
    if not isinstance(v, dict):
        return set()
    p = v.get("properties")
    return (set(p) if isinstance(p, dict) else set()).union(*(_campi(x) for x in v.values()))


def _json_stringa(s: str, f, campi=frozenset()) -> str:
    try:
        return json.dumps(_ricorsivo(json.loads(s), f, campi), ensure_ascii=False)
    except (ValueError, TypeError):
        return f(s)


class Visitatore:
    def __init__(self, s: Sessione, immagini: str, ner_sistema: bool = False):
        self.s = s
        self.immagini = immagini
        self.ner_sistema = ner_sistema
        self.sistema = False  # vero mentre si visita il prompt di sistema: lì solo regole (il modello NER è lento)
        self.avvisi: list[str] = []
        self.campi: set = set()

    def _contorno(self, c: dict, f):
        """Campi fuori dai messaggi che possono contenere testo dell'utente. Come il prompt di sistema: solo regole."""
        self.campi = _campi(c.get("tools") or [])
        prima, self.sistema = self.sistema, not self.ner_sistema
        for k in ("tools", "functions", "response_format", "output_format", "output_config", "text"):
            if k in c:
                c[k] = _schema(c[k], f)
        for k in ("stop_sequences", "stop"):  # il finto deve fermare il modello come avrebbe fatto il vero
            if isinstance(c.get(k), str):
                c[k] = f(c[k])
            elif isinstance(c.get(k), list):
                c[k] = [f(x) if isinstance(x, str) else x for x in c[k]]
        for k in ("metadata", "user", "safety_identifier"):
            if isinstance(c.get(k), str):
                c[k] = f(c[k])
            elif isinstance(c.get(k), dict):
                c[k] = {n: _ricorsivo(x, f) for n, x in c[k].items()}
        self.sistema = prima
        if "prediction" in c:
            c["prediction"] = _profondo(c["prediction"], f, self._immagine)
        if isinstance(c.get("prompt"), dict) and isinstance(c["prompt"].get("variables"), dict):
            c["prompt"]["variables"] = {n: _profondo(x, f, self._immagine) for n, x in c["prompt"]["variables"].items()}

    def _immagine(self):
        if self.immagini == "blocca":
            raise ErroreScudo("La richiesta contiene immagini: lo scudo non può proteggerle (serve l'OCR). "
                              "Toglile o avvia il proxy con --immagini lascia.", 422)
        self.avvisi.append("immagine inoltrata senza protezione")

    # Anthropic -------------------------------------------------------
    def anthropic(self, corpo: dict, f) -> dict:
        c = copy.deepcopy(corpo)  # anche nella passata di sola lettura: i blocchi si riscrivono sul posto
        self._contorno(c, f)
        self.sistema = not self.ner_sistema
        if isinstance(c.get("system"), str):
            c["system"] = f(c["system"])
        elif isinstance(c.get("system"), list):
            c["system"] = [self._blocco_a(b, f) for b in c["system"]]
        self.sistema = False
        for m in c.get("messages", []):
            if isinstance(m.get("content"), str):
                m["content"] = f(m["content"])
            elif isinstance(m.get("content"), list):
                m["content"] = [self._blocco_a(b, f) for b in m["content"]]
        return c

    def _blocco_a(self, b, f):
        if not isinstance(b, dict):
            return b
        t = b.get("type")
        if t == "text":
            b["text"] = f(b.get("text", ""))
            if isinstance(b.get("citations"), list):  # cited_text, document_title, title…
                b["citations"] = _profondo(b["citations"], f, self._immagine)
        elif t == "tool_use":
            b["input"] = _ricorsivo(b.get("input", {}), f, self.campi)
        elif t == "tool_result":
            if isinstance(b.get("content"), str):
                b["content"] = f(b["content"])
            elif isinstance(b.get("content"), list):
                b["content"] = [self._blocco_a(x, f) for x in b["content"]]
        elif t == "document":
            src = b.get("source", {})
            if src.get("type") == "text":
                src["data"] = f(src.get("data", ""))
            elif src.get("type") == "base64" and src.get("media_type") == "application/pdf":
                import base64
                from .formati.pdf import estrai_testo
                testo = "\n\f\n".join(estrai_testo(base64.b64decode(src["data"])))
                if not testo.strip():
                    raise ErroreScudo("PDF senza testo estraibile (scansione): serve l'OCR", 422)
                b["source"] = {"type": "text", "media_type": "text/plain", "data": f(testo)}
                self.avvisi.append("PDF convertito in testo prima dell'invio")
            elif src.get("type") == "content":
                src["content"] = [self._blocco_a(x, f) for x in src.get("content", [])]
            else:
                raise ErroreScudo("Documento in un formato non protetto (URL o file remoto)", 422)
            for k in ("title", "context"):
                if isinstance(b.get(k), str):
                    b[k] = f(b[k])
        elif t == "image":
            self._immagine()
        elif t == "search_result":
            b["content"] = [self._blocco_a(x, f) for x in b.get("content", [])]
            for k in ("title", "source"):
                if isinstance(b.get(k), str):
                    b[k] = f(b[k])
        else:  # server_tool_use, mcp_tool_use, esecuzione di codice e tipi futuri
            return _profondo(b, f, self._immagine, self.campi)
        return b

    # OpenAI chat -----------------------------------------------------
    def openai_chat(self, corpo: dict, f) -> dict:
        c = copy.deepcopy(corpo)  # anche nella passata di sola lettura: i blocchi si riscrivono sul posto
        self._contorno(c, f)
        messaggi = []
        for m in c.get("messages", []):
            m = _profondo(m, f, self._immagine, self.campi)
            if isinstance(m.get("name"), str) and m.get("role") in ("user", "assistant", "system", "developer"):
                m["name"] = f(m["name"])
            messaggi.append(m)
        if "messages" in c:
            c["messages"] = messaggi
        return c

    # OpenAI responses ------------------------------------------------
    def openai_responses(self, corpo: dict, f) -> dict:
        c = copy.deepcopy(corpo)  # anche nella passata di sola lettura: i blocchi si riscrivono sul posto
        self._contorno(c, f)
        if isinstance(c.get("instructions"), str):
            c["instructions"] = f(c["instructions"])
        if isinstance(c.get("input"), str):
            c["input"] = f(c["input"])
        elif isinstance(c.get("input"), list):
            c["input"] = _profondo(c["input"], f, self._immagine, self.campi)
        return c


def pseudonimizza_corpo(s: Sessione, corpo: dict, api: str, immagini: str = "blocca", ner_sistema: bool = False,
                        ner_budget: int = 20000) -> tuple[dict, list]:
    """Due passate: la prima registra tutte le persone della conversazione (il corpo non cambia), la seconda
    sostituisce. Così un «Rossi» nel primo messaggio è coperto anche se «Mario Rossi» compare solo nell'ultimo.
    Ogni testo già visto torna dalla memoria della sessione: costa solo il testo nuovo del turno.
    Modello NER in modalità «auto»: solo sulle frasi con parole maiuscole sconosciute; mai sul prompt di sistema
    né sul contesto iniettato dalla CLI (<system-reminder>); al massimo ner_budget caratteri per testo."""
    v = Visitatore(s, immagini, ner_sistema)
    metodo = {"anthropic": v.anthropic, "chat": v.openai_chat, "responses": v.openai_responses}[api]

    def modo(t: str):
        return False if (v.sistema or "<system-reminder>" in t[:200]) else "auto"
    metodo(corpo, lambda t: (s.pseudonimizza(t, modo(t), ner_budget), t)[1] if t else t)
    avvisi: list[str] = []

    def f(t):
        if not t:
            return t
        e = s.pseudonimizza(t, modo(t), ner_budget)
        avvisi.extend(a for a in e.avvisi if a not in avvisi)
        return e.testo
    nuovo = metodo(corpo, f)
    return nuovo, avvisi + v.avvisi


def _aggiungi_nota_anthropic(corpo: dict, nota: str):
    if isinstance(corpo.get("system"), list):
        corpo["system"] = corpo["system"] + [{"type": "text", "text": nota}]  # in fondo: i programmi contano sul loro primo blocco
    elif corpo.get("system"):
        corpo["system"] = corpo["system"] + "\n\n" + nota
    else:
        corpo["system"] = nota


def _aggiungi_nota_openai(corpo: dict, nota: str, api: str):
    if api == "chat":
        corpo.setdefault("messages", []).insert(0, {"role": "system", "content": nota})
    else:
        corpo["instructions"] = nota + ("\n\n" + corpo["instructions"] if corpo.get("instructions") else "")


# ------------------------------------------------------------------ ripristino delle risposte
def _niente():
    """Al ritorno immagini e file passano come sono."""


def ripristina_anthropic(s: Sessione, r: dict) -> dict:
    f = lambda t: s.ripristina(t).testo  # noqa: E731
    for i, b in enumerate(r.get("content") or []):
        if b.get("type") == "text":
            b["text"] = f(b["text"])
            if isinstance(b.get("citations"), list):
                b["citations"] = _profondo(b["citations"], f, _niente)
        else:
            r["content"][i] = _profondo(b, f, _niente)
    if isinstance(r.get("error"), dict) and isinstance(r["error"].get("message"), str):
        r["error"]["message"] = f(r["error"]["message"])
    return r


def ripristina_chat(s: Sessione, r: dict) -> dict:
    f = lambda t: s.ripristina(t).testo  # noqa: E731
    for ch in r.get("choices", []) or []:
        if isinstance(ch.get("message"), dict):
            ch["message"] = _profondo(ch["message"], f, _niente)
    return r


def ripristina_responses(s: Sessione, r: dict) -> dict:
    f = lambda t: s.ripristina(t).testo  # noqa: E731
    if isinstance(r.get("output"), list):
        r["output"] = _profondo(r["output"], f, _niente)
    if isinstance(r.get("output_text"), str):
        r["output_text"] = f(r["output_text"])
    return r


def _sse(evento: str | None, dati: dict | str) -> bytes:
    corpo = dati if isinstance(dati, str) else json.dumps(dati, ensure_ascii=False)
    return ((f"event: {evento}\n" if evento else "") + f"data: {corpo}\n\n").encode("utf-8")


async def _eventi(righe):
    """Raggruppa le righe SSE in eventi (nome, dati)."""
    nome, dati = None, []
    try:
        async for riga in righe:
            if riga == "":
                if dati or nome:
                    yield nome, "\n".join(dati)
                nome, dati = None, []
            elif riga.startswith("event:"):
                nome = riga[6:].strip()
            elif riga.startswith("data:"):
                dati.append(riga[5:].lstrip())
    except httpx.TransportError as e:
        # Connessione con il fornitore caduta a metà: chi legge svuota il testo trattenuto e il client riceve un errore
        # (mai una risposta tagliata che sembra completa).
        log.warning("flusso interrotto dal fornitore (%s)", type(e).__name__)
        if dati or nome:
            yield nome, "\n".join(dati)
        yield "error", json.dumps({"type": "error", "error": {"type": "api_error", "message":
                                   f"Sosia: connessione con il fornitore interrotta ({type(e).__name__})"}})
        return
    if dati or nome:
        yield nome, "\n".join(dati)


async def flusso_anthropic(s: Sessione, righe):
    blocchi: dict[int, dict] = {}

    def svuota(indice, b) -> list[bytes]:
        """Il testo trattenuto (o gli argomenti raccolti) di un blocco, ripristinato, come ultimo delta."""
        if b["tipo"] == "text":
            resto = b["flusso"].chiudi()
            return [_sse("content_block_delta", {"type": "content_block_delta", "index": indice,
                                                 "delta": {"type": "text_delta", "text": resto}})] if resto else []
        if b["json"].strip():
            testo = _json_stringa(b["json"], lambda x: s.ripristina(x).testo)
            if testo:
                return [_sse("content_block_delta", {"type": "content_block_delta", "index": indice,
                                                     "delta": {"type": "input_json_delta", "partial_json": testo}})]
        return []

    def svuota_tutti() -> list[bytes]:
        """Flusso interrotto (evento «error» a metà o connessione chiusa): quanto è già arrivato non si perde."""
        out = []
        for i in sorted(blocchi):
            out += svuota(i, blocchi.pop(i))
        return out

    async for nome, dati in _eventi(righe):
        try:
            d = json.loads(dati)
        except ValueError:
            yield _sse(nome, dati)
            continue
        t = d.get("type")
        if t == "content_block_start":
            cb = d.get("content_block", {})
            blocchi[d["index"]] = {"tipo": cb.get("type"), "flusso": s.flusso(), "json": ""}
            if cb.get("type") != "text":  # i risultati degli strumenti del fornitore arrivano interi qui
                d["content_block"] = _profondo(cb, lambda x: s.ripristina(x).testo, _niente)
            elif isinstance(cb.get("citations"), list):
                cb["citations"] = _profondo(cb["citations"], lambda x: s.ripristina(x).testo, _niente)
            yield _sse(nome, d)
        elif t == "content_block_delta":
            b = blocchi.get(d["index"])
            delta = d.get("delta", {})
            if b and delta.get("type") == "text_delta":
                out = b["flusso"].scrivi(delta.get("text", ""))
                if out:
                    delta["text"] = out
                    yield _sse(nome, d)
            elif delta.get("type") == "citations_delta" and isinstance(delta.get("citation"), dict):
                delta["citation"] = _profondo(delta["citation"], lambda x: s.ripristina(x).testo, _niente)
                yield _sse(nome, d)
            elif b and delta.get("type") == "input_json_delta":
                b["json"] += delta.get("partial_json", "")
            else:
                yield _sse(nome, d)
        elif t == "content_block_stop":
            b = blocchi.pop(d["index"], None)
            for x in svuota(d["index"], b) if b else []:
                yield x
            yield _sse(nome, d)
        elif t == "error":
            for x in svuota_tutti():
                yield x
            if isinstance(d.get("error"), dict):
                d["error"]["message"] = s.ripristina(str(d["error"].get("message", ""))).testo
            yield _sse(nome, d)
        else:
            if t == "message_stop":  # un blocco mai chiuso dal fornitore
                for x in svuota_tutti():
                    yield x
            yield _sse(nome, d)
    for x in svuota_tutti():
        yield x


async def flusso_chat(s: Sessione, righe):
    testo: dict[int, object] = {}
    strumenti: dict[int, dict] = {}
    ultimo = None

    def resto_di(indice) -> dict:
        f = testo.pop(indice, None)
        resto = f.chiudi() if f else ""
        delta = {}
        if resto:
            delta["content"] = resto
        tc = strumenti.pop(indice, {})
        if tc:
            delta["tool_calls"] = []
            for i, x in sorted(tc.items()):
                x["function"]["arguments"] = _json_stringa(x["function"]["arguments"], lambda t: s.ripristina(t).testo) if x["function"]["arguments"] else ""
                delta["tool_calls"].append({"index": i, **x})
        return delta

    def coda(meta, indice):
        delta = resto_di(indice)
        return [_sse(None, {**meta, "choices": [{"index": indice, "delta": delta, "finish_reason": None}]})] if delta else []

    def code() -> list[bytes]:
        """I resti trattenuti di tutte le scelte ancora aperte (fine regolare, errore a metà o connessione chiusa)."""
        out = []
        for i in sorted(set(testo) | set(strumenti)):
            out += coda(ultimo or {"object": "chat.completion.chunk"}, i)
        return out

    async for _, dati in _eventi(righe):
        if dati.strip() == "[DONE]":
            for b in code():
                yield b
            yield _sse(None, "[DONE]")
            continue
        try:
            d = json.loads(dati)
        except ValueError:
            yield _sse(None, dati)
            continue
        if not isinstance(d, dict):
            yield _sse(None, dati)
            continue
        if "error" in d and not d.get("choices"):  # errore a metà flusso: prima il testo già arrivato
            for b in code():
                yield b
            yield _sse(None, d)
            continue
        meta = {k: v for k, v in d.items() if k != "choices"}
        ultimo = meta
        nuove = []
        for ch in d.get("choices", []) or []:
            i = ch.get("index", 0)
            delta = ch.get("delta", {}) or {}
            if isinstance(delta.get("content"), str):
                f = testo.setdefault(i, s.flusso())
                delta["content"] = f.scrivi(delta["content"])
                if not delta["content"]:
                    del delta["content"]
            for tc in delta.pop("tool_calls", None) or []:
                x = strumenti.setdefault(i, {}).setdefault(tc.get("index", 0), {"id": None, "type": "function", "function": {"name": "", "arguments": ""}})
                x["id"] = tc.get("id") or x["id"]
                fn = tc.get("function", {}) or {}
                x["function"]["name"] += fn.get("name") or ""
                x["function"]["arguments"] += fn.get("arguments") or ""
            if ch.get("finish_reason"):  # il resto trattenuto segue il testo di questo stesso pezzo
                resto = resto_di(i)
                if resto.get("content"):
                    delta["content"] = delta.get("content", "") + resto["content"]
                if resto.get("tool_calls"):
                    delta["tool_calls"] = resto["tool_calls"]
            if delta or ch.get("finish_reason") or ch.get("logprobs"):
                ch["delta"] = delta
                nuove.append(ch)
        if nuove or not d.get("choices"):
            d["choices"] = nuove
            yield _sse(None, d)
    for b in code():  # flusso finito senza [DONE] né finish_reason
        yield b


async def flusso_responses(s: Sessione, righe):
    testi: dict[tuple, object] = {}
    argomenti: dict[str, str] = {}
    dove: dict[tuple, dict] = {}  # chiave -> item_id, output_index, content_index (per l'ultimo delta)
    f = lambda t: s.ripristina(t).testo  # noqa: E731

    def svuota_tutti() -> list[bytes]:
        """Flusso interrotto o chiuso senza «done»: il testo trattenuto esce come ultimo delta."""
        out = []
        for k in list(testi):
            resto = testi.pop(k).chiudi()
            if resto:
                out.append(_sse("response.output_text.delta", {"type": "response.output_text.delta", **dove.get(k, {}),
                                                               "delta": resto}))
        return out

    async for nome, dati in _eventi(righe):
        try:
            d = json.loads(dati)
        except ValueError:
            yield _sse(nome, dati)
            continue
        if not isinstance(d, dict):
            yield _sse(nome, dati)
            continue
        t = d.get("type", nome)
        chiave = (d.get("item_id"), d.get("content_index"))
        if t in ("error", "response.failed", "response.incomplete", "response.completed", "response.done"):
            for b in svuota_tutti():
                yield b
        if t == "response.output_text.delta":
            dove.setdefault(chiave, {k: d[k] for k in ("item_id", "output_index", "content_index") if k in d})
            fl = testi.setdefault(chiave, s.flusso())
            out = fl.scrivi(d.get("delta", ""))
            if out:
                d["delta"] = out
                yield _sse(nome, d)
        elif t == "response.output_text.done":
            fl = testi.pop(chiave, None)
            resto = fl.chiudi() if fl else ""
            if resto:
                yield _sse("response.output_text.delta", {**{k: v for k, v in d.items() if k != "text"},
                                                          "type": "response.output_text.delta", "delta": resto})
            d["text"] = f(d.get("text", ""))
            yield _sse(nome, d)
        elif t == "response.function_call_arguments.delta":
            argomenti[d.get("item_id")] = argomenti.get(d.get("item_id"), "") + d.get("delta", "")
        elif t == "response.function_call_arguments.done":
            argomenti.pop(d.get("item_id"), None)
            d["arguments"] = _json_stringa(d.get("arguments", ""), f)
            yield _sse("response.function_call_arguments.delta", {**{k: v for k, v in d.items() if k != "arguments"},
                                                                  "type": "response.function_call_arguments.delta",
                                                                  "delta": d["arguments"]})
            yield _sse(nome, d)
        elif t == "response.custom_tool_call_input.delta":
            pass  # il testo intero arriva con «done»: lì si ripristina e si manda in un pezzo solo
        elif t == "response.custom_tool_call_input.done":
            d["input"] = f(d.get("input", ""))
            yield _sse("response.custom_tool_call_input.delta", {**{k: v for k, v in d.items() if k != "input"},
                                                                 "type": "response.custom_tool_call_input.delta", "delta": d["input"]})
            yield _sse(nome, d)
        elif t in ("response.completed", "response.done", "response.incomplete"):
            if isinstance(d.get("response"), dict):
                ripristina_responses(s, d["response"])
            yield _sse(nome, d)
        elif t == "response.output_item.done" and isinstance(d.get("item"), dict):
            d["item"] = _profondo(d["item"], f, _niente)
            yield _sse(nome, d)
        elif t == "response.content_part.done" and isinstance(d.get("part"), dict):
            if isinstance(d["part"].get("text"), str):
                d["part"]["text"] = f(d["part"]["text"])
            yield _sse(nome, d)
        else:
            yield _sse(nome, d)
    for b in svuota_tutti():
        yield b


# ------------------------------------------------------------------ applicazione
def _nome_host(indirizzo: str) -> str | None:
    try:
        return urlsplit(indirizzo).hostname
    except ValueError:
        return None


_STATO_CASSAFORTE = {CassaforteIllegibile: 500, ConflittoSessione: 409, BloccoOccupato: 503}


def _errore(messaggio: str, stato: int) -> JSONResponse:
    return JSONResponse({"type": "error", "error": {"type": "sosia_error", "message": messaggio}}, status_code=stato)


class _Conta:
    """La sessione vista dalla risposta: conta i punti incerti del ripristino, per l'intestazione e il registro."""

    def __init__(self, s):
        self._s, self._n, self._flussi = s, 0, []

    def ripristina(self, *a, **k):
        e = self._s.ripristina(*a, **k)
        self._n += len(e.incerti)
        return e

    def flusso(self, *a, **k):
        self._flussi.append(self._s.flusso(*a, **k))
        return self._flussi[-1]

    def __getattr__(self, nome):
        return getattr(self._s, nome)

    def incerti(self) -> int:
        n = self._n + sum(len(f.incerti) for f in self._flussi)
        if n:
            log.warning("risposta con %d punti incerti: date o dati da verificare", n)
        return n


def crea_app(scudo: Scudo | None = None, anthropic: str = "https://api.anthropic.com",
             openai: str = "https://api.openai.com", client: httpx.AsyncClient | None = None,
             immagini: str = "blocca", nota_oggi: bool = True, token: str | None = None,
             ner_sistema: bool = False, sessione_predefinita: str = "proxy", registro_uscite: str | None = None,
             ner_budget: int = 20000, altri_percorsi: str = "blocca") -> Starlette:
    scudo = scudo or Scudo()
    client = client or httpx.AsyncClient(timeout=httpx.Timeout(600.0, connect=20.0))
    token = token or os.environ.get("SOSIA_TOKEN")

    def controlli(req: Request):
        if _nome_host("//" + (req.headers.get("host") or "")) not in LOCALI:
            raise ErroreScudo("Host non ammesso", 403)
        origine = req.headers.get("origin")
        if origine and _nome_host(origine) not in LOCALI:  # nome intero: «localhost.sito.example» non è localhost
            raise ErroreScudo("Origine non ammessa", 403)

    async def inoltra(req: Request, api: str):
        controlli(req)
        nome = req.headers.get("x-sosia-sessione", sessione_predefinita)
        try:
            corpo = json.loads(await req.body() or b"{}")
        except ValueError:
            corpo = None
        if not isinstance(corpo, dict):
            raise ErroreScudo("Il corpo della richiesta non è un oggetto JSON valido", 400)

        def lavoro(s):
            nuovo, avvisi = pseudonimizza_corpo(s, corpo, api, immagini, ner_sistema, ner_budget)
            if nota_oggi and s.istruzioni_oggi() and not req.url.path.endswith("count_tokens"):
                if api == "anthropic":
                    _aggiungi_nota_anthropic(nuovo, s.istruzioni_oggi())
                else:
                    _aggiungi_nota_openai(nuovo, s.istruzioni_oggi(), api)
            return nuovo, avvisi
        # salvata PRIMA dell'invio: se la mappa non si può scrivere, il testo finto non parte
        s, (nuovo, avvisi) = scudo.lavora(nome, lavoro)
        base = anthropic if api == "anthropic" else openai
        url = base.rstrip("/") + req.url.path + (("?" + req.url.query) if req.url.query else "")
        intest = {k: v for k, v in req.headers.items() if k.lower() not in ESCLUSE_RICHIESTA and not k.lower().startswith("x-sosia")}
        intest["accept-encoding"] = "identity"
        dati = json.dumps(nuovo, ensure_ascii=False).encode("utf-8")
        if registro_uscite:
            _annota_uscita(registro_uscite, nome, api, nuovo)
        extra = {"x-sosia-avvisi": str(len(avvisi))}
        conta = _Conta(s)
        if nuovo.get("stream"):
            richiesta = client.build_request("POST", url, headers=intest, content=dati)
            risp = await client.send(richiesta, stream=True)
            if risp.status_code >= 400:
                corpo_err = await risp.aread()
                await risp.aclose()
                return Response(s.ripristina(corpo_err.decode("utf-8", "replace")).testo.encode("utf-8"),
                                status_code=risp.status_code, media_type=risp.headers.get("content-type"))
            gen = {"anthropic": flusso_anthropic, "chat": flusso_chat, "responses": flusso_responses}[api]

            async def corpo_flusso():
                try:
                    async for b in gen(conta, risp.aiter_lines()):
                        yield b
                finally:
                    conta.incerti()  # le intestazioni sono già partite: resta il registro
                    await risp.aclose()
            h = {k: v for k, v in risp.headers.items() if k.lower() not in ESCLUSE_RISPOSTA}
            h.update(extra)
            return StreamingResponse(corpo_flusso(), status_code=risp.status_code, headers=h,
                                     media_type="text/event-stream")
        risp = await client.post(url, headers=intest, content=dati)
        h = {k: v for k, v in risp.headers.items() if k.lower() not in ESCLUSE_RISPOSTA}
        h.update(extra)
        try:
            j = risp.json()
        except ValueError:
            return Response(s.ripristina(risp.text).testo, status_code=risp.status_code, headers=h)
        if req.url.path.endswith("count_tokens"):
            return JSONResponse(j, status_code=risp.status_code, headers=h)
        j = {"anthropic": ripristina_anthropic, "chat": ripristina_chat, "responses": ripristina_responses}[api](conta, j)
        h["x-sosia-incerti"] = str(conta.incerti())
        return JSONResponse(j, status_code=risp.status_code, headers=h)

    def gestisci(api):
        async def h(req: Request):
            try:
                return await inoltra(req, api)
            except (ErroreScudo, FugaRilevata, SessioneScaduta) as e:
                return _errore(str(e), getattr(e, "stato", 422))
            except (CassaforteIllegibile, ConflittoSessione, BloccoOccupato) as e:
                return _errore(str(e), _STATO_CASSAFORTE[type(e)])
            except httpx.RequestError as e:
                return _errore(f"Fornitore non raggiungibile ({type(e).__name__})", 502)
        return h

    async def servizio(req: Request):
        """Servizio per le applicazioni integrate: {"testo", "sessione"} → pseudonimizza o ripristina. Serve il gettone locale."""
        try:
            controlli(req)
        except ErroreScudo as e:
            return JSONResponse({"errore": str(e)}, status_code=e.stato)
        if not token or not hmac.compare_digest(req.headers.get("x-sosia-token", ""), token):
            return JSONResponse({"errore": "gettone mancante o errato"}, status_code=401)
        try:
            j = json.loads(await req.body())
        except ValueError:
            j = None
        if not isinstance(j, dict):
            return JSONResponse({"errore": "il corpo deve essere un oggetto JSON"}, status_code=400)
        nome = str(j.get("sessione") or "servizio")
        try:
            if req.url.path.endswith("distruggi"):
                scudo._sessioni.pop(nome, None)
                eliminata = scudo.cassaforte.elimina(nome) if scudo.cassaforte is not None else False
                return JSONResponse({"distrutta": True, "file_eliminato": eliminata})
            if req.url.path.endswith("pseudonimizza"):
                s, e = scudo.lavora(nome, lambda s: s.pseudonimizza(str(j.get("testo", ""))))
                return JSONResponse({"testo": e.testo, "conteggi": e.conteggi, "avvisi": e.avvisi,
                                     "nota_oggi": s.istruzioni_oggi()})
            e = scudo.sessione(nome, per_scrivere=False).ripristina(str(j.get("testo", "")))
        except (ErroreScudo, FugaRilevata, SessioneScaduta) as x:
            return JSONResponse({"errore": str(x)}, status_code=getattr(x, "stato", 422))
        except (CassaforteIllegibile, ConflittoSessione, BloccoOccupato) as x:
            return JSONResponse({"errore": str(x)}, status_code=_STATO_CASSAFORTE[type(x)])
        return JSONResponse({"testo": e.testo, "incerti": [{"motivo": x["motivo"], "inizio": x["inizio"], "fine": x["fine"]} for x in e.incerti]})

    async def inoltro_trasparente(req: Request):
        try:
            controlli(req)
        except ErroreScudo as e:
            return JSONResponse({"errore": str(e)}, status_code=e.stato)
        dati = await req.body()
        if dati and altri_percorsi != "lascia":
            return _errore(f"Percorso non protetto: {req.url.path}. Lo scudo non sa quali campi contengono dati personali e non "
                           "lo inoltra (per inoltrarlo in chiaro: --altri-percorsi lascia).", 422)
        # La chiave di un fornitore non deve mai arrivare all'altro.
        di_anthropic = ("x-api-key" in req.headers or any(k.lower().startswith("anthropic-") for k in req.headers)
                        or "sk-ant-" in req.headers.get("authorization", ""))  # accesso con abbonamento: «Bearer sk-ant-…»
        di_openai = req.url.path.startswith(("/v1/chat", "/v1/responses")) or "authorization" in req.headers
        base = openai if di_openai and not di_anthropic else anthropic
        url = base.rstrip("/") + req.url.path + (("?" + req.url.query) if req.url.query else "")
        intest = {k: v for k, v in req.headers.items() if k.lower() not in ESCLUSE_RICHIESTA and not k.lower().startswith("x-sosia")}
        intest["accept-encoding"] = "identity"
        try:
            risp = await client.request(req.method, url, headers=intest, content=dati)
        except httpx.RequestError as e:
            return _errore(f"Fornitore non raggiungibile ({type(e).__name__})", 502)
        h = {k: v for k, v in risp.headers.items() if k.lower() not in ESCLUSE_RISPOSTA}
        return Response(risp.content, status_code=risp.status_code, headers=h)

    async def salute(req: Request):
        return JSONResponse({"stato": "ok", "servizio": "sosia", "ner": scudo.stato_ner})

    rotte = [
        Route("/v1/messages", gestisci("anthropic"), methods=["POST"]),
        Route("/v1/messages/count_tokens", gestisci("anthropic"), methods=["POST"]),
        Route("/v1/chat/completions", gestisci("chat"), methods=["POST"]),
        Route("/v1/responses", gestisci("responses"), methods=["POST"]),
        Route("/v1/responses/compact", gestisci("responses"), methods=["POST"]),
        Route("/sosia/pseudonimizza", servizio, methods=["POST"]),
        Route("/sosia/ripristina", servizio, methods=["POST"]),
        Route("/sosia/distruggi", servizio, methods=["POST"]),
        Route("/salute", salute, methods=["GET"]),
        Route("/{resto:path}", inoltro_trasparente, methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"]),
    ]
    return Starlette(routes=rotte)


def _annota_uscita(file: str, sessione: str, api: str, corpo: dict):
    """Diagnostica facoltativa (--registro-uscite): che cosa è uscito davvero verso la cloud (testo GIÀ pseudonimizzato).
    Si registra l'ultimo messaggio (quello nuovo del turno), tagliato a 20.000 caratteri; il file resta locale."""
    try:
        p = Path(file)
        p.parent.mkdir(parents=True, exist_ok=True)
        if p.exists() and p.stat().st_size > 20 * 1024 * 1024:
            p.replace(p.with_suffix(p.suffix + ".1"))
        ultimo = (corpo.get("messages") or [{}])[-1] if api != "responses" else {"content": corpo.get("input")}
        voce = {"quando": __import__("datetime").datetime.now().isoformat(timespec="seconds"), "sessione": sessione, "api": api,
                "ultimo_messaggio": json.dumps(ultimo.get("content"), ensure_ascii=False)[:20000]}
        with p.open("a", encoding="utf-8") as f:
            f.write(json.dumps(voce, ensure_ascii=False) + chr(10))
    except Exception:
        pass


def gettone_locale(cartella: Path) -> str:
    """Gettone per gli endpoint /sosia/*: creato una volta, salvato in un file dell'utente (mai stampato)."""
    f = cartella / "gettone.txt"
    if f.exists():
        return f.read_text(encoding="utf-8").strip()
    cartella.mkdir(parents=True, exist_ok=True)
    t = secrets.token_urlsafe(32)
    f.write_text(t, encoding="utf-8")
    return t

"""Vault, CLI and proxy: options asked on an existing session, tool schemas, interrupted streams, odd session
names, huge expiry. Invented data only; the proxy talks to a fake local provider (httpx.MockTransport)."""
from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from sosia import Configurazione
from sosia.cassaforte import Cassaforte
from sosia.cli import principale
from sosia.proxy import Scudo, crea_app, flusso_anthropic, flusso_chat, flusso_responses
from sosia.sessione import Sessione

PAROLA = "parola-finta-di-prova-123"
PRIMO = "Il sig. Mario Rossi abita a Lecce."
INCERTO = "Ha telefonato Xiomara stamattina. Il teste Zanzottera ha confermato."


def _app(scudo, gestore=None):
    visto = {}

    def fornitore(req):
        visto["corpo"] = json.loads(req.content) if req.content else None
        return (gestore or (lambda c: httpx.Response(200, json={"content": [{"type": "text", "text": "ok"}]})))(visto["corpo"])
    app = crea_app(scudo, client=httpx.AsyncClient(transport=httpx.MockTransport(fornitore)), token="t", nota_oggi=False)
    return app, visto


def _post(app, percorso, corpo, headers=None):
    h = {"x-api-key": "k", "x-sosia-token": "t", **(headers or {})}

    async def go():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1") as c:
            r = await c.post(percorso, json=corpo, headers=h)
            try:
                return r.status_code, r.json()
            except ValueError:
                return r.status_code, r.text
    return asyncio.run(go())


def _messaggio(testo):
    return {"model": "m", "max_tokens": 5, "messages": [{"role": "user", "content": testo}]}


# ------------------------------------------------------------------ 1. options asked on an existing session
def _cli(tmp_path, *argomenti):
    principale(["--cassaforte", str(tmp_path / "cassa"), *argomenti])


def test_cli_fuga_applicata_alla_sessione_esistente(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SOSIA_PAROLA", PAROLA)
    (tmp_path / "d1.txt").write_text(PRIMO, encoding="utf-8")
    (tmp_path / "d2.txt").write_text(INCERTO, encoding="utf-8")
    _cli(tmp_path, "pseudonimizza", str(tmp_path / "d1.txt"), "-o", str(tmp_path / "o1.txt"), "--sessione", "pratica")
    _cli(tmp_path, "pseudonimizza", str(tmp_path / "d2.txt"), "-o", str(tmp_path / "o2.txt"), "--sessione", "pratica", "--fuga")
    finto = (tmp_path / "o2.txt").read_text(encoding="utf-8")
    assert "Xiomara" not in finto and "Zanzottera" not in finto
    assert "fuga" in capsys.readouterr().err  # the change is announced, not silent
    # the stronger mode stays with the session: later runs without --fuga keep it
    _cli(tmp_path, "pseudonimizza", str(tmp_path / "d2.txt"), "-o", str(tmp_path / "o3.txt"), "--sessione", "pratica")
    assert "Xiomara" not in (tmp_path / "o3.txt").read_text(encoding="utf-8")
    _cli(tmp_path, "ripristina", str(tmp_path / "o2.txt"), "-o", str(tmp_path / "r2.txt"), "--sessione", "pratica")
    assert (tmp_path / "r2.txt").read_text(encoding="utf-8") == INCERTO


def test_cli_date_diverse_su_sessione_esistente_danno_errore(tmp_path, monkeypatch):
    monkeypatch.setenv("SOSIA_PAROLA", PAROLA)
    (tmp_path / "d1.txt").write_text(PRIMO, encoding="utf-8")
    (tmp_path / "d2.txt").write_text("Udienza fissata al 15/01/2027.", encoding="utf-8")
    _cli(tmp_path, "pseudonimizza", str(tmp_path / "d1.txt"), "-o", str(tmp_path / "o1.txt"), "--sessione", "pratica")
    with pytest.raises(SystemExit) as e:
        _cli(tmp_path, "pseudonimizza", str(tmp_path / "d2.txt"), "-o", str(tmp_path / "o2.txt"), "--sessione", "pratica",
             "--date", "nascita")
    assert "date" in str(e.value) and not (tmp_path / "o2.txt").exists()
    # without --date the saved choice is used, as before
    _cli(tmp_path, "pseudonimizza", str(tmp_path / "d2.txt"), "-o", str(tmp_path / "o2.txt"), "--sessione", "pratica")
    assert "15/01/2027" not in (tmp_path / "o2.txt").read_text(encoding="utf-8")


def test_cli_aziende_applicate_alla_sessione_esistente(tmp_path, monkeypatch):
    monkeypatch.setenv("SOSIA_PAROLA", PAROLA)
    (tmp_path / "d1.txt").write_text(PRIMO, encoding="utf-8")
    (tmp_path / "d2.txt").write_text("Il contratto con Ferramenta Bianchetti S.r.l. è scaduto.", encoding="utf-8")
    _cli(tmp_path, "pseudonimizza", str(tmp_path / "d1.txt"), "-o", str(tmp_path / "o1.txt"), "--sessione", "pratica")
    _cli(tmp_path, "pseudonimizza", str(tmp_path / "d2.txt"), "-o", str(tmp_path / "o2.txt"), "--sessione", "pratica", "--aziende")
    assert "Bianchetti" not in (tmp_path / "o2.txt").read_text(encoding="utf-8")


def _salvata(tmp_path, config):
    c = Cassaforte(tmp_path, "parola", PAROLA)
    s = Sessione(config)
    s.pseudonimizza("Ciao, sono Mario Rossi.", usa_ner=False)
    c.salva(s, "proxy")
    return c


def test_proxy_fuga_applicata_alla_sessione_esistente(tmp_path):
    c = _salvata(tmp_path, Configurazione(seme=1))
    app, visto = _app(Scudo(c, Configurazione(seme=1, modalita="fuga")))
    stato, _ = _post(app, "/v1/messages", _messaggio(INCERTO))
    assert stato == 200
    inviato = json.dumps(visto["corpo"], ensure_ascii=False)
    assert "Xiomara" not in inviato and "Zanzottera" not in inviato
    assert c.carica("proxy").config.modalita == "fuga"


def test_proxy_date_diverse_su_sessione_esistente_danno_errore(tmp_path):
    c = _salvata(tmp_path, Configurazione(seme=1))
    vera = Sessione.da_dizionario(json.loads(json.dumps(c.carica("proxy").a_dizionario())))
    finto = vera.pseudonimizza("Udienza fissata al 15/01/2027.", usa_ner=False).testo
    app, visto = _app(Scudo(c, Configurazione(seme=1, date="nascita")))
    stato, r = _post(app, "/v1/messages", _messaggio("Udienza fissata al 15/01/2027."))
    assert stato == 409 and "date" in r["error"]["message"] and "corpo" not in visto
    # restoring with the saved map still works
    stato, r = _post(app, "/sosia/ripristina", {"testo": finto, "sessione": "proxy"})
    assert stato == 200 and r["testo"] == "Udienza fissata al 15/01/2027."


# ------------------------------------------------------------------ 2. tool schemas and user_location
def test_schemi_e_posizione_non_escono_in_chiaro():
    app, visto = _app(Scudo(None, Configurazione(seme=1)))
    corpo = {"model": "m", "max_tokens": 5,
             "messages": [{"role": "user", "content": "Scrivi la scheda di Mario Rossi, nato a Lecce, email mario.rossi@example.it."}],
             "tools": [{"name": "salva_scheda", "description": "Salva la scheda di Mario Rossi",
                        "input_schema": {"type": "object", "title": "Scheda di Mario Rossi (mario.rossi@example.it)",
                                         "$comment": "per Mario Rossi",
                                         "properties": {"nome": {"type": "string", "title": "Nome: Mario Rossi",
                                                                 "pattern": "^Mario Rossi$", "format": "email",
                                                                 "description": "nome di Mario Rossi"}},
                                         "required": ["nome"]}},
                       {"type": "web_search_20250305", "name": "web_search", "max_uses": 3,
                        "user_location": {"type": "approximate", "city": "Lecce", "region": "Puglia", "country": "IT",
                                          "timezone": "Europe/Rome"}}]}
    assert _post(app, "/v1/messages", corpo)[0] == 200
    inviato = visto["corpo"]
    testo = json.dumps(inviato, ensure_ascii=False)
    assert "Rossi" not in testo and "mario.rossi@example.it" not in testo and "Lecce" not in testo
    # structure stays: tool names, field names, types, formats, country and timezone
    strumento = inviato["tools"][0]
    assert strumento["name"] == "salva_scheda" and list(strumento["input_schema"]["properties"]) == ["nome"]
    assert strumento["input_schema"]["required"] == ["nome"]
    assert strumento["input_schema"]["properties"]["nome"]["format"] == "email"
    luogo = inviato["tools"][1]["user_location"]
    assert luogo["country"] == "IT" and luogo["timezone"] == "Europe/Rome" and luogo["type"] == "approximate"
    assert inviato["tools"][1]["name"] == "web_search" and inviato["tools"][1]["max_uses"] == 3


def test_schema_di_risposta_openai_protetto():
    app, visto = _app(Scudo(None, Configurazione(seme=1)), lambda c: httpx.Response(200, json={"choices": []}))
    corpo = {"model": "m", "messages": [{"role": "user", "content": "Scheda di Mario Rossi."}],
             "response_format": {"type": "json_schema", "json_schema": {"name": "scheda", "strict": True, "schema": {
                 "type": "object", "title": "Scheda di Mario Rossi", "properties": {"citta": {"type": "string"}}}}}}
    assert _post(app, "/v1/chat/completions", corpo)[0] == 200
    rf = visto["corpo"]["response_format"]
    assert "Rossi" not in json.dumps(rf, ensure_ascii=False)
    assert rf["json_schema"]["name"] == "scheda" and rf["json_schema"]["strict"] is True
    assert list(rf["json_schema"]["schema"]["properties"]) == ["citta"]


# ------------------------------------------------------------------ 3. interrupted streams keep the held text
VERO = "Scrivere a Mario Rossi, via Garibaldi 12, Lecce."


def _sessione_e_finto():
    s = Sessione(Configurazione(seme=1))
    return s, s.pseudonimizza(VERO, usa_ner=False).testo


async def _righe(eventi):
    for nome, dati in eventi:
        if nome:
            yield f"event: {nome}"
        yield "data: " + (dati if isinstance(dati, str) else json.dumps(dati, ensure_ascii=False))
        yield ""


def _raccogli(gen):
    async def go():
        return [b.decode("utf-8") async for b in gen]
    return asyncio.run(go())


def _eventi_sse(blocchi):
    out = []
    for b in blocchi:
        nome, dati = None, None
        for r in b.strip().split("\n"):
            if r.startswith("event:"):
                nome = r[6:].strip()
            elif r.startswith("data:"):
                dati = r[5:].strip()
        out.append((nome, dati))
    return out


def _testo_anthropic(blocchi):
    testo = ""
    for _, dati in _eventi_sse(blocchi):
        d = json.loads(dati)
        if d.get("type") == "content_block_delta" and d["delta"].get("type") == "text_delta":
            testo += d["delta"]["text"]
    return testo


@pytest.mark.parametrize("con_errore", [True, False])
def test_flusso_anthropic_interrotto_non_perde_il_testo(con_errore):
    s, finto = _sessione_e_finto()
    eventi = [("message_start", {"type": "message_start", "message": {"id": "m", "content": []}}),
              ("content_block_start", {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}}),
              ("content_block_delta", {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": finto}})]
    if con_errore:
        eventi.append(("error", {"type": "error", "error": {"type": "overloaded_error", "message": "Overloaded"}}))
    blocchi = _raccogli(flusso_anthropic(s, _righe(eventi)))
    assert _testo_anthropic(blocchi) == VERO
    if con_errore:  # the held text comes before the error event, which is still forwarded
        nomi = [n for n, _ in _eventi_sse(blocchi)]
        assert nomi[-1] == "error"


def test_flusso_anthropic_connessione_caduta_non_perde_il_testo_e_segnala_errore():
    s, finto = _sessione_e_finto()

    async def righe():
        async for r in _righe([
                ("content_block_start", {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}}),
                ("content_block_delta", {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": finto}})]):
            yield r
        raise httpx.ReadError("connessione caduta")
    blocchi = _raccogli(flusso_anthropic(s, righe()))
    assert _testo_anthropic(blocchi) == VERO
    assert _eventi_sse(blocchi)[-1][0] == "error"


def test_flusso_chat_senza_chiusura_non_perde_il_testo():
    s, finto = _sessione_e_finto()
    eventi = [(None, {"id": "x", "object": "chat.completion.chunk", "choices": [{"index": 0, "delta": {"content": finto}}]})]
    testo = ""
    for _, dati in _eventi_sse(_raccogli(flusso_chat(s, _righe(eventi)))):
        for ch in json.loads(dati).get("choices", []):
            testo += ch["delta"].get("content", "")
    assert testo == VERO


def test_flusso_chat_con_errore_a_meta_non_perde_il_testo():
    s, finto = _sessione_e_finto()
    eventi = [(None, {"id": "x", "object": "chat.completion.chunk", "choices": [{"index": 0, "delta": {"content": finto}}]}),
              (None, {"error": {"message": "server_error", "type": "server_error"}})]
    testo, ultimo = "", None
    for _, dati in _eventi_sse(_raccogli(flusso_chat(s, _righe(eventi)))):
        d = json.loads(dati)
        ultimo = d
        for ch in d.get("choices", []):
            testo += ch["delta"].get("content", "")
    assert testo == VERO and "error" in ultimo


def test_flusso_responses_senza_chiusura_non_perde_il_testo():
    s, finto = _sessione_e_finto()
    eventi = [("response.output_text.delta", {"type": "response.output_text.delta", "item_id": "i", "output_index": 0,
                                              "content_index": 0, "delta": finto}),
              ("error", {"type": "error", "message": "interrotto"})]
    testo, nomi = "", []
    for nome, dati in _eventi_sse(_raccogli(flusso_responses(s, _righe(eventi)))):
        d = json.loads(dati)
        nomi.append(d.get("type"))
        if d.get("type") == "response.output_text.delta":
            testo += d["delta"]
    assert testo == VERO and nomi[-1] == "error"


# ------------------------------------------------------------------ 4. odd session names
@pytest.mark.parametrize("nome", ["COM¹", "LPT²", "com³", "LPT³"])
def test_nomi_riservati_con_apici(tmp_path, nome):
    c = Cassaforte(tmp_path, "parola", PAROLA)
    s = Sessione(Configurazione(seme=1))
    e = s.pseudonimizza(PRIMO, usa_ner=False)
    c.salva(s, nome)
    assert c.carica(nome).ripristina(e.testo).testo == PRIMO
    assert "~" in c._file(nome).name


def test_proxy_nome_di_sessione_vuoto_o_riservato(tmp_path):
    c = Cassaforte(tmp_path, "parola", PAROLA)
    app, visto = _app(Scudo(c, Configurazione(seme=1)))
    stato, r = _post(app, "/v1/messages", _messaggio(PRIMO), {"x-sosia-sessione": ""})
    assert stato == 400 and "sessione" in r["error"]["message"].lower() and "corpo" not in visto
    stato, _ = _post(app, "/v1/messages", _messaggio(PRIMO), {"x-sosia-sessione": "COM¹".encode("latin-1")})
    assert stato == 200 and "Rossi" not in json.dumps(visto["corpo"], ensure_ascii=False)
    stato, r = _post(app, "/sosia/pseudonimizza", {"testo": PRIMO, "sessione": "LPT²"})
    assert stato == 200 and "Rossi" not in r["testo"]
    stato, r2 = _post(app, "/sosia/ripristina", {"testo": r["testo"], "sessione": "LPT²"})
    assert stato == 200 and r2["testo"] == PRIMO


def test_cli_nome_riservato(tmp_path, monkeypatch):
    monkeypatch.setenv("SOSIA_PAROLA", PAROLA)
    (tmp_path / "d1.txt").write_text(PRIMO, encoding="utf-8")
    _cli(tmp_path, "pseudonimizza", str(tmp_path / "d1.txt"), "-o", str(tmp_path / "o1.txt"), "--sessione", "COM¹")
    _cli(tmp_path, "ripristina", str(tmp_path / "o1.txt"), "-o", str(tmp_path / "r1.txt"), "--sessione", "COM¹")
    assert (tmp_path / "r1.txt").read_text(encoding="utf-8") == PRIMO


# ------------------------------------------------------------------ 5. huge expiry
def test_cli_scadenza_enorme_rifiutata_con_un_messaggio(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SOSIA_PAROLA", PAROLA)
    (tmp_path / "d1.txt").write_text(PRIMO, encoding="utf-8")
    with pytest.raises(SystemExit) as e:
        _cli(tmp_path, "pseudonimizza", str(tmp_path / "d1.txt"), "--sessione", "x", "--scadenza-ore", "99999999999")
    assert e.value.code == 2 and "scadenza" in capsys.readouterr().err
    assert not (tmp_path / "d1.finto.txt").exists()

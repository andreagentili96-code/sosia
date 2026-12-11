"""Vault and proxy robustness: unreadable files are never overwritten, concurrent writers do not lose entries,
session names map to distinct files, streaming order, fields that used to leave in clear. Invented data only."""
from __future__ import annotations

import asyncio
import datetime as dt
import json
import os
import threading
import time

import httpx
import pytest

from sosia import Configurazione
from sosia.cassaforte import Cassaforte
from sosia.proxy import Scudo, crea_app
from sosia.sessione import Sessione

P1, P2 = "parola-finta-uno-123", "parola-finta-due-456"
FRASE_A = "Il sig. Giulio Bianchetti abita a Torino."
FRASE_B = "La sig.ra Marta Ferrandi abita a Bari."


def _ok(corpo):
    return httpx.Response(200, json={"content": [{"type": "text", "text": "ok"}]})


def _eco(corpo):
    return httpx.Response(200, json={"content": [{"type": "text", "text": corpo["messages"][-1]["content"]}]})


def _app(gestore, scudo, **kw):
    visto = {}

    def fornitore(req):
        visto["corpo"] = json.loads(req.content) if req.content else None
        return gestore(visto["corpo"])
    app = crea_app(scudo, client=httpx.AsyncClient(transport=httpx.MockTransport(fornitore)), token="t", nota_oggi=False, **kw)
    return app, visto


def _post(app, percorso, corpo=None, headers=None, contenuto=None, stream=False):
    h = {"x-api-key": "k", "x-sosia-token": "t"}
    h.update(headers or {})

    async def go():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1") as c:
            if stream:
                async with c.stream("POST", percorso, json=corpo, headers=h) as r:
                    return r.status_code, [x async for x in r.aiter_lines()]
            if contenuto is not None:
                r = await c.post(percorso, content=contenuto, headers={**h, "content-type": "application/json"})
            else:
                r = await c.post(percorso, json=corpo, headers=h)
            try:
                return r.status_code, r.json()
            except ValueError:
                return r.status_code, r.text
    return asyncio.run(go())


def _messaggio(testo):
    return {"model": "m", "max_tokens": 5, "messages": [{"role": "user", "content": testo}]}


# ------------------------------------------------------------------ 1. a file that fails to load is never overwritten
def _vault_salvato(tmp_path, nome="pratica"):
    c = Cassaforte(tmp_path, "parola", P1)
    s = Sessione(Configurazione(seme=3))
    e = s.pseudonimizza(FRASE_A)
    c.salva(s, nome)
    return c, e, c._file(nome)


def test_proxy_parola_sbagliata_non_sovrascrive(tmp_path):
    c, e, f = _vault_salvato(tmp_path)
    prima = f.read_bytes()
    app, visto = _app(_ok, Scudo(Cassaforte(tmp_path, "parola", P2), Configurazione(seme=3)))
    stato, r = _post(app, "/v1/messages", _messaggio("Saluti a Marta Ferrandi."), {"x-sosia-sessione": "pratica"})
    assert stato >= 400 and isinstance(r, dict) and r["error"]["message"]
    assert "corpo" not in visto  # nothing sent to the provider
    assert f.read_bytes() == prima
    assert c.carica("pratica").ripristina(e.testo).testo == FRASE_A


def test_proxy_file_troncato_non_sovrascritto(tmp_path):
    c, e, f = _vault_salvato(tmp_path, "tronca")
    f.write_bytes(f.read_bytes()[:200])
    prima = f.read_bytes()
    app, visto = _app(_ok, Scudo(c, Configurazione(seme=3)))
    stato, r = _post(app, "/v1/messages", _messaggio("Saluti a Marta Ferrandi."), {"x-sosia-sessione": "tronca"})
    assert stato >= 400 and r["error"]["message"]
    assert f.read_bytes() == prima


def test_servizio_file_illeggibile_non_sovrascritto(tmp_path):
    c, e, f = _vault_salvato(tmp_path)
    prima = f.read_bytes()
    app, _ = _app(_ok, Scudo(Cassaforte(tmp_path, "parola", P2), Configurazione(seme=3)))
    stato, r = _post(app, "/sosia/pseudonimizza", {"testo": "Saluti a Marta Ferrandi.", "sessione": "pratica"})
    assert stato >= 400 and isinstance(r, dict)
    assert f.read_bytes() == prima


def test_cli_file_illeggibile_non_sovrascritto(tmp_path, monkeypatch):
    from sosia.cli import principale
    c, e, f = _vault_salvato(tmp_path / "cassa")
    prima = f.read_bytes()
    doc = tmp_path / "atto.txt"
    doc.write_text("Saluti a Marta Ferrandi.", encoding="utf-8")
    monkeypatch.setenv("SOSIA_PAROLA", P2)
    with pytest.raises(SystemExit) as err:
        principale(["--cassaforte", str(tmp_path / "cassa"), "pseudonimizza", str(doc), "--sessione", "pratica"])
    assert err.value.code not in (0, None) and "pratica" in str(err.value.code)
    assert f.read_bytes() == prima


def test_scaduta_ma_illeggibile_non_si_elimina(tmp_path):
    from sosia.cassaforte import CassaforteIllegibile
    c = Cassaforte(tmp_path, "parola", P1)
    s = Sessione(Configurazione(seme=3))
    s.pseudonimizza(FRASE_A)
    s.scadenza = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=1)).isoformat()
    f = c.salva(s, "vecchia")
    with pytest.raises(CassaforteIllegibile):
        Cassaforte(tmp_path, "parola", P2).carica("vecchia")
    assert f.exists()


# ------------------------------------------------------------------ 2. concurrent writers
def test_due_scrittori_non_perdono_voci(tmp_path):
    c = Cassaforte(tmp_path, "parola", P1)
    c.salva(Sessione(Configurazione()), "caso")
    a, b = Cassaforte(tmp_path, "parola", P1).carica("caso"), Cassaforte(tmp_path, "parola", P1).carica("caso")
    ea = a.pseudonimizza(FRASE_A)
    Cassaforte(tmp_path, "parola", P1).salva(a, "caso")
    eb = b.pseudonimizza(FRASE_B)
    Cassaforte(tmp_path, "parola", P1).salva(b, "caso")
    finale = c.carica("caso")
    assert finale.ripristina(ea.testo).testo == FRASE_A
    assert finale.ripristina(eb.testo).testo == FRASE_B
    # the in-memory session that saved last now knows the other writer's entries too
    assert b.ripristina(ea.testo).testo == FRASE_A


def test_conflitto_tra_scrittori_segnalato(tmp_path):
    from sosia.cassaforte import ConflittoSessione
    c = Cassaforte(tmp_path, "parola", P1)
    c.salva(Sessione(Configurazione(seme=3)), "caso")
    a, b = c.carica("caso"), c.carica("caso")
    ea = a.pseudonimizza(FRASE_A)
    eb = b.pseudonimizza("Il sig. Ottavio Pellegrinetti abita a Torino.")
    assert ea.testo == eb.testo  # same seed: same fake for two different people
    c.salva(a, "caso")
    with pytest.raises(ConflittoSessione) as err:
        c.salva(b, "caso")
    assert err.value.conflitti and "Pellegrinetti" not in str(err.value)
    assert c.carica("caso").ripristina(ea.testo).testo == FRASE_A  # the disk entry wins


def test_sessioni_diverse_con_lo_stesso_nome_non_si_sovrascrivono(tmp_path):
    from sosia.cassaforte import ConflittoSessione
    c = Cassaforte(tmp_path, "parola", P1)
    a = Sessione(Configurazione())
    ea = a.pseudonimizza(FRASE_A)
    c.salva(a, "caso")
    with pytest.raises(ConflittoSessione):
        c.salva(Sessione(Configurazione()), "caso")
    assert c.carica("caso").ripristina(ea.testo).testo == FRASE_A


def test_proxy_ricarica_il_file_cambiato(tmp_path):
    c = Cassaforte(tmp_path, "parola", P1)
    c.salva(Sessione(Configurazione()), "caso")
    app, visto = _app(_eco, Scudo(Cassaforte(tmp_path, "parola", P1), Configurazione()))
    assert _post(app, "/v1/messages", _messaggio("Saluti a Carlo Verdelli."), {"x-sosia-sessione": "caso"})[0] == 200
    cli = c.carica("caso")
    ec = cli.pseudonimizza("Il dott. Ottavio Pellegrinetti abita a Lecce.")
    c.salva(cli, "caso")
    app_visto = _post(app, "/v1/messages", _messaggio("Il dott. Ottavio Pellegrinetti abita a Lecce."), {"x-sosia-sessione": "caso"})
    assert app_visto[0] == 200 and app_visto[1]["content"][0]["text"] == "Il dott. Ottavio Pellegrinetti abita a Lecce."
    assert visto["corpo"]["messages"][-1]["content"] == ec.testo  # the proxy reused the mapping written by the other process
    assert c.carica("caso").ripristina(ec.testo).testo == "Il dott. Ottavio Pellegrinetti abita a Lecce."


def test_sessione_bloccata_e_blocco_tra_processi(tmp_path):
    from sosia.cassaforte import BloccoOccupato
    c = Cassaforte(tmp_path, "parola", P1)
    with c.sessione_bloccata("lotto", config=Configurazione()) as s:
        e = s.pseudonimizza(FRASE_A)
        altro = Cassaforte(tmp_path, "parola", P1)
        altro.attesa_blocco = 0.3
        esito = []
        t = threading.Thread(target=lambda: esito.append(_prova(lambda: altro.salva(Sessione(Configurazione()), "lotto"))))
        t.start()
        t.join()
        assert esito and isinstance(esito[0], BloccoOccupato)
    assert c.carica("lotto").ripristina(e.testo).testo == FRASE_A
    assert not list(tmp_path.glob("*.lock"))
    # a lock left by a crashed process is broken after the stale timeout
    lock = c._file("lotto").with_name(c._file("lotto").name + ".lock")
    lock.write_text("morto", encoding="utf-8")
    vecchio = time.time() - 3600
    os.utime(lock, (vecchio, vecchio))
    with c.sessione_bloccata("lotto") as s:
        assert s.ripristina(e.testo).testo == FRASE_A


def _prova(f):
    try:
        f()
    except Exception as e:
        return e
    return None


def test_salvataggi_concorrenti_nei_thread(tmp_path):
    c = Cassaforte(tmp_path, "parola", P1)
    s = Sessione(Configurazione())
    s.pseudonimizza(FRASE_A)
    c.salva(s, "caso")
    errori = []

    def scrivi():
        try:
            for _ in range(5):
                Cassaforte(tmp_path, "parola", P1).salva(c.carica("caso"), "caso")
        except Exception as e:
            errori.append(repr(e))
    ts = [threading.Thread(target=scrivi) for _ in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert errori == []
    assert not list(tmp_path.glob("*.tmp"))


# ------------------------------------------------------------------ 3. distinct names, distinct files
def test_nomi_simili_file_diversi(tmp_path):
    c = Cassaforte(tmp_path, "parola", P1)
    nomi = ["pratica-20241", "pratica-2024/1", "pratica-2024\\1", "pratica 20241", "x" * 64, "x" * 64 + "y", "...", "CON"]
    file = [c._file(n) for n in nomi]
    assert len({str(f).lower() for f in file}) == len(nomi)
    assert c._file("pratica-20241").name == "pratica-20241.sosia"  # names that were already safe keep their file
    for n in nomi:
        s = Sessione(Configurazione())
        e = s.pseudonimizza(FRASE_A)
        c.salva(s, n)
        assert c.carica(n).ripristina(e.testo).testo == FRASE_A
    nomi_in_elenco = {v["nome"] for v in c.elenco()}
    assert len(nomi_in_elenco) == len(nomi)
    assert c.elimina("pratica-2024/1") and c.esiste("pratica-20241")


# ------------------------------------------------------------------ 8. OpenAI streaming order
def test_flusso_chat_ordine_con_finish_reason_nello_stesso_pezzo():
    testo_vero = "Scrivi una lettera alla sig.ra Anna Rossi"

    def fornitore(corpo):
        t = corpo["messages"][-1]["content"]
        meta = {"id": "c", "object": "chat.completion.chunk"}
        righe = [{**meta, "choices": [{"index": 0, "delta": {"content": t[:-3]}, "finish_reason": None}]},
                 {**meta, "choices": [{"index": 0, "delta": {"content": t[-3:]}, "finish_reason": "stop"}]}]
        sse = "".join(f"data: {json.dumps(r)}\n\n" for r in righe) + "data: [DONE]\n\n"
        return httpx.Response(200, text=sse, headers={"content-type": "text/event-stream"})
    app, _ = _app(fornitore, Scudo(None, Configurazione(seme=3)))
    stato, righe = _post(app, "/v1/chat/completions", {"model": "m", "stream": True,
                                                       "messages": [{"role": "user", "content": testo_vero}]}, stream=True)
    testo, fine = "", []
    for riga in righe:
        if riga.startswith("data:") and "[DONE]" not in riga:
            for ch in json.loads(riga[5:])["choices"]:
                testo += ch["delta"].get("content", "")
                fine.append(ch.get("finish_reason"))
    assert testo == testo_vero
    assert fine[-1] == "stop"


# ------------------------------------------------------------------ 9. fields that used to leave in clear
def test_campi_che_uscivano_in_chiaro():
    app, visto = _app(_ok, Scudo(None, Configurazione(seme=3)))
    corpo = {"model": "m", "max_tokens": 5, "stop_sequences": ["Anna Rossi"], "messages": [
        {"role": "user", "content": "Riassumi la lettera della sig.ra Anna Rossi."},
        {"role": "assistant", "content": [{"type": "text", "text": "Ecco.", "citations": [
            {"type": "char_location", "cited_text": "La sig.ra Anna Rossi abita a Torino.", "document_index": 0,
             "document_title": "Lettera di Anna Rossi", "start_char_index": 0, "end_char_index": 10}]}]},
        {"role": "user", "content": "Grazie."}]}
    assert _post(app, "/v1/messages", corpo)[0] == 200
    assert "Rossi" not in json.dumps(visto["corpo"], ensure_ascii=False)
    corpo = {"model": "m", "stop": ["Anna Rossi", "Giulio Bianchetti"], "messages": [
        {"role": "user", "content": "Ciao, sono la sig.ra Anna Rossi."},
        {"role": "assistant", "name": "Giulio Bianchetti", "content": "Buongiorno sig.ra Anna Rossi."}]}
    _post(app, "/v1/chat/completions", corpo)
    inviato = json.dumps(visto["corpo"], ensure_ascii=False)
    assert "Rossi" not in inviato and "Bianchetti" not in inviato


def test_citazioni_della_risposta_ripristinate():
    vero = "La sig.ra Anna Rossi abita a Torino."

    def fornitore(corpo):
        finto = corpo["messages"][-1]["content"]
        cit = {"type": "char_location", "cited_text": finto, "document_index": 0, "document_title": "Lettera: " + finto,
               "start_char_index": 0, "end_char_index": 5}
        if corpo.get("stream"):
            eventi = [("content_block_start", {"type": "content_block_start", "index": 0,
                                               "content_block": {"type": "text", "text": "", "citations": [cit]}}),
                      ("content_block_delta", {"type": "content_block_delta", "index": 0,
                                               "delta": {"type": "citations_delta", "citation": cit}}),
                      ("content_block_stop", {"type": "content_block_stop", "index": 0})]
            sse = "".join(f"event: {n}\ndata: {json.dumps(d)}\n\n" for n, d in eventi)
            return httpx.Response(200, text=sse, headers={"content-type": "text/event-stream"})
        return httpx.Response(200, json={"content": [{"type": "text", "text": "Vedi.", "citations": [cit]}]})
    app, _ = _app(fornitore, Scudo(None, Configurazione(seme=3)))
    stato, r = _post(app, "/v1/messages", _messaggio(vero))
    c = r["content"][0]["citations"][0]
    assert c["cited_text"] == vero and c["document_title"] == "Lettera: " + vero
    stato, righe = _post(app, "/v1/messages", {**_messaggio(vero), "stream": True}, stream=True)
    assert stato == 200
    assert "Rossi" in "\n".join(righe) and sum(vero in json.dumps(json.loads(x[5:]), ensure_ascii=False)
                                              for x in righe if x.startswith("data:")) == 2


# ------------------------------------------------------------------ 10. robustness
def test_servizio_json_non_valido_400():
    app, _ = _app(_ok, Scudo(None, Configurazione(seme=3)))
    assert _post(app, "/sosia/pseudonimizza", contenuto=b"{non json")[0] == 400
    assert _post(app, "/sosia/ripristina", [1, 2])[0] == 400
    assert _post(app, "/sosia/distruggi", "testo")[0] == 400


def _scaduta(tmp_path, nome):
    c = Cassaforte(tmp_path, "parola", P1)
    s = Sessione(Configurazione())
    s.pseudonimizza(FRASE_A)
    s.scadenza = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=1)).isoformat()
    c.salva(s, nome)


def test_cli_sessione_scaduta(tmp_path, monkeypatch, capsys):
    from sosia.cli import principale
    monkeypatch.setenv("SOSIA_PAROLA", P1)
    cassa = str(tmp_path / "cassa")
    doc = tmp_path / "atto.txt"
    doc.write_text(FRASE_A, encoding="utf-8")
    _scaduta(tmp_path / "cassa", "vecchia")
    with pytest.raises(SystemExit) as err:
        principale(["--cassaforte", cassa, "ripristina", str(doc), "--sessione", "vecchia"])
    assert "scadut" in str(err.value.code)
    _scaduta(tmp_path / "cassa", "vecchia")
    principale(["--cassaforte", cassa, "pseudonimizza", str(doc), "--sessione", "vecchia"])
    assert "Bianchetti" not in (tmp_path / "atto.finto.txt").read_text(encoding="utf-8")


def test_cli_scadenza_zero_e_nome_di_soli_punti(tmp_path, monkeypatch):
    from sosia.cli import principale
    monkeypatch.setenv("SOSIA_PAROLA", P1)
    cassa = str(tmp_path / "cassa")
    doc = tmp_path / "atto.txt"
    doc.write_text(FRASE_A, encoding="utf-8")
    with pytest.raises(SystemExit) as err:
        principale(["--cassaforte", cassa, "pseudonimizza", str(doc), "--sessione", "a", "--scadenza-ore", "0"])
    assert err.value.code == 2  # argparse error, not a traceback
    principale(["--cassaforte", cassa, "pseudonimizza", str(doc), "--sessione", "..."])
    principale(["--cassaforte", cassa, "ripristina", str(tmp_path / "atto.finto.txt"), "--sessione", "...",
                "-o", str(tmp_path / "tornato.txt")])
    assert (tmp_path / "tornato.txt").read_text(encoding="utf-8") == FRASE_A

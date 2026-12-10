"""Il proxy non lascia uscire dati veri: né da campi e blocchi poco comuni, né da percorsi che non conosce.
Fornitore finto in memoria, dati inventati."""
from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from sosia import Configurazione
from sosia.proxy import Scudo, crea_app

T = "Il sig. Mario Rossi, C.F. RSSMRA80A01H501U, nato il 01/01/1980, email mario.rossi@example.com, tel. 333 1234567"
VERI = ("Rossi", "RSSMRA80A01H501U", "01/01/1980", "mario.rossi@example.com", "333 1234567")
ARG = json.dumps({"q": T}, ensure_ascii=False)


def _manda(percorso, corpo=None, risposta=None, metodo="POST", testate=None, contenuto=None, **opzioni):
    """Restituisce (risposta al client, richiesta vista dal fornitore o None)."""
    viste = []

    def fornitore(req):
        viste.append(req)
        r = risposta(json.loads(req.content)) if callable(risposta) else risposta
        return r if isinstance(r, httpx.Response) else httpx.Response(200, json=r or {"ok": True})

    app = crea_app(Scudo(None, Configurazione(seme=3)), token="t",
                   client=httpx.AsyncClient(transport=httpx.MockTransport(fornitore)), **opzioni)

    async def vai():
        tr = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=tr, base_url="http://127.0.0.1") as c:
            if contenuto is not None:
                return await c.request(metodo, percorso, content=contenuto, headers=testate)
            return await c.request(metodo, percorso, json=corpo, headers=testate)
    return asyncio.run(vai()), (viste[0] if viste else None)


def _anth(blocco):
    return {"model": "x", "max_tokens": 5, "messages": [{"role": "user", "content": "ciao"}, {"role": "assistant", "content": [blocco]},
                                                        {"role": "user", "content": "continua"}]}


def _chat(**m):
    return {"model": "x", "messages": [m]}


def _resp(voce):
    return {"model": "x", "input": [voce]}


CORPI = {
    "server_tool_use": ("/v1/messages", _anth({"type": "server_tool_use", "id": "s", "name": "web_search", "input": {"query": T}})),
    "mcp_tool_use": ("/v1/messages", _anth({"type": "mcp_tool_use", "id": "s", "name": "x", "server_name": "y", "input": {"q": T}})),
    "mcp_tool_result": ("/v1/messages", _anth({"type": "mcp_tool_result", "tool_use_id": "s", "content": [{"type": "text", "text": T}]})),
    "esecuzione codice": ("/v1/messages", _anth({"type": "bash_code_execution_tool_result", "tool_use_id": "s",
                                                 "content": {"type": "bash_code_execution_result", "stdout": T}})),
    "blocco futuro": ("/v1/messages", _anth({"type": "tipo_mai_visto", "qualcosa": {"dentro": [T]}})),
    "chiavi di tool_use": ("/v1/messages", _anth({"type": "tool_use", "id": "s", "name": "x", "input": {"mario.rossi@example.com": 1}})),
    "descrizione strumento": ("/v1/messages", {**_anth({"type": "text", "text": "ok"}), "tools": [
        {"name": "a", "description": T, "input_schema": {"type": "object", "properties": {"chi": {"type": "string", "enum": [T]}}}}]}),
    "metadata": ("/v1/messages", {**_anth({"type": "text", "text": "ok"}), "metadata": {"user_id": "mario.rossi@example.com"}}),
    "chat function_call": ("/v1/chat/completions", _chat(role="assistant", content=None, function_call={"name": "f", "arguments": ARG})),
    "chat custom": ("/v1/chat/completions", _chat(role="assistant", content=None,
                                                  tool_calls=[{"id": "1", "type": "custom", "custom": {"name": "f", "input": T}}])),
    "chat prediction": ("/v1/chat/completions", {**_chat(role="user", content="ciao"), "prediction": {"type": "content", "content": T}}),
    "chat user": ("/v1/chat/completions", {**_chat(role="user", content="ciao"), "user": "mario.rossi@example.com"}),
    "output a lista": ("/v1/responses", _resp({"type": "function_call_output", "call_id": "1", "output": [{"type": "input_text", "text": T}]})),
    "custom_tool_call": ("/v1/responses", _resp({"type": "custom_tool_call", "call_id": "1", "name": "apply_patch", "input": T})),
    "custom_tool_call_output": ("/v1/responses", _resp({"type": "custom_tool_call_output", "call_id": "1", "output": T})),
    "mcp_call": ("/v1/responses", _resp({"type": "mcp_call", "id": "1", "name": "n", "server_label": "s", "arguments": ARG, "output": T})),
    "variabili del prompt": ("/v1/responses", {"model": "x", "prompt": {"id": "p", "variables": {"testo": T}}}),
}


@pytest.mark.parametrize("caso", CORPI)
def test_nessun_dato_vero_nel_corpo(caso):
    percorso, corpo = CORPI[caso]
    r, vista = _manda(percorso, corpo)
    assert r.status_code == 200
    inviato = json.dumps(json.loads(vista.content), ensure_ascii=False)
    assert not [v for v in VERI if v in inviato]


def test_struttura_e_contenuti_firmati_restano_intatti():
    firmati = [{"type": "thinking", "thinking": "Mario Rossi", "signature": "RSSMRA80A01H501U"},
               {"type": "web_search_tool_result", "tool_use_id": "srv_1", "content": [
                   {"type": "web_search_result", "url": "https://example.com/a", "title": "Roma", "encrypted_content": "Eq01"}]}]
    strumento = {"name": "cerca_cliente", "description": "Cerca.", "cache_control": {"type": "ephemeral"}, "input_schema": {
        "type": "object", "properties": {"nome": {"type": "string"}, "citta": {"type": "string"}}, "required": ["nome", "citta"]}}
    corpo = _anth(firmati[0])
    corpo["messages"][1]["content"] = firmati + [{"type": "tool_use", "id": "toolu_1", "name": "cerca_cliente", "input": {"nome": "x", "citta": "y", "n": 3}}]
    corpo["tools"] = [strumento]
    _, vista = _manda("/v1/messages", corpo)
    inviato = json.loads(vista.content)
    assert inviato["messages"] == corpo["messages"] and inviato["tools"] == [strumento] and inviato["model"] == "x"


@pytest.mark.parametrize("percorso", ("/v1/messages/batches", "/v1/embeddings", "/v1/completions", "/v1/conversations",
                                      "/v1/files", "/messages", "/v1/percorso-futuro"))
def test_percorso_sconosciuto_con_un_corpo_bloccato(percorso):
    r, vista = _manda(percorso, {"input": T})
    assert r.status_code == 422 and vista is None and "Rossi" not in r.text


def test_percorso_sconosciuto_ammesso_solo_su_richiesta():
    r, vista = _manda("/v1/embeddings", {"input": "x"}, altri_percorsi="lascia")
    assert r.status_code == 200 and vista is not None


@pytest.mark.parametrize("testate,host", (({"authorization": "Bearer k"}, "api.openai.com"),
                                          ({"x-api-key": "k", "anthropic-version": "2023-06-01"}, "api.anthropic.com"),
                                          ({"authorization": "Bearer k", "anthropic-version": "2023-06-01"}, "api.anthropic.com")))
def test_la_chiave_va_solo_al_suo_fornitore(testate, host):
    r, vista = _manda("/v1/models", metodo="GET", testate=testate, contenuto=b"")
    assert r.status_code == 200 and vista.url.host == host


def test_schermata_di_computer_use_bloccata():
    r, vista = _manda("/v1/responses", _resp({"type": "computer_call_output", "call_id": "1", "output": {
        "type": "computer_screenshot", "image_url": "data:image/png;base64,AAAA"}}))
    assert r.status_code == 422 and vista is None


@pytest.mark.parametrize("origine,stato", (("http://localhost.sito.example", 403), ("http://127.0.0.1.sito.example", 403),
                                           ("null", 403), ("http://localhost:3000", 200), ("http://[::1]:3000", 200)))
def test_origine_confrontata_per_intero(origine, stato):
    r, _ = _manda("/v1/messages", _anth({"type": "text", "text": "ok"}), testate={"origin": origine})
    assert r.status_code == stato


def test_host_ipv6_locale_ammesso():
    r, _ = _manda("/v1/messages", _anth({"type": "text", "text": "ok"}), testate={"host": "[::1]:8787"})
    assert r.status_code == 200


def test_json_rotto_e_fornitore_irraggiungibile_danno_errori_chiari():
    r, vista = _manda("/v1/messages", contenuto=b"{rotto")
    assert r.status_code == 400 and r.json()["error"]["type"] == "sosia_error" and vista is None

    def giu(_):
        raise httpx.ConnectError("giù")
    r, _ = _manda("/v1/messages", _anth({"type": "text", "text": "ok"}), risposta=giu)
    assert r.status_code == 502 and r.json()["error"]["type"] == "sosia_error"


def test_custom_tool_call_torna_con_i_dati_veri():
    def eco(c):
        return {"output": [{"type": "custom_tool_call", "name": "apply_patch", "call_id": "1", "input": c["input"]}]}
    r, _ = _manda("/v1/responses", {"model": "x", "input": T}, risposta=eco)
    assert r.json()["output"][0]["input"] == T


def test_custom_tool_call_in_streaming_torna_con_i_dati_veri():
    def eco(c):
        t = c["input"]
        ev = [{"type": "response.custom_tool_call_input.delta", "item_id": "i", "delta": t[i:i + 7]} for i in range(0, len(t), 7)]
        ev.append({"type": "response.custom_tool_call_input.done", "item_id": "i", "input": t})
        return httpx.Response(200, text="".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in ev),
                              headers={"content-type": "text/event-stream"})
    r, _ = _manda("/v1/responses", {"model": "x", "input": T, "stream": True}, risposta=eco)
    ev = [json.loads(x[5:]) for x in r.text.splitlines() if x.startswith("data:")]
    assert "".join(e["delta"] for e in ev if e["type"].endswith(".delta")) == T and ev[-1]["input"] == T


def test_chiavi_di_tool_use_tornano_vere():
    def eco(c):
        return {"content": [{"type": "tool_use", "id": "1", "name": "x", "input": c["messages"][1]["content"][0]["input"]}]}
    corpo = _anth({"type": "tool_use", "id": "s", "name": "x", "input": {"mario.rossi@example.com": 1}})
    r, _ = _manda("/v1/messages", corpo, risposta=eco)
    assert r.json()["content"][0]["input"] == {"mario.rossi@example.com": 1}


def test_compattazione_protetta_e_ripristinata():
    def eco(c):
        return {"output": [{"type": "message", "role": "user", "content": [{"type": "input_text", "text": c["input"]}]},
                           {"type": "compaction", "encrypted_content": "Eq01"}]}
    r, vista = _manda("/v1/responses/compact", {"model": "x", "input": T}, risposta=eco)
    assert not [v for v in VERI if v in vista.content.decode("utf-8")]
    assert r.json()["output"][0]["content"][0]["text"] == T and r.json()["output"][1]["encrypted_content"] == "Eq01"


def test_strumento_mcp_in_streaming_conserva_gli_argomenti():
    def eco(c):
        arg = json.dumps({"q": c["messages"][0]["content"]})
        ev = [{"type": "content_block_start", "index": 0, "content_block": {"type": "mcp_tool_use", "id": "1", "name": "x", "input": {}}},
              {"type": "content_block_delta", "index": 0, "delta": {"type": "input_json_delta", "partial_json": arg}},
              {"type": "content_block_stop", "index": 0}]
        return httpx.Response(200, text="".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in ev))
    r, _ = _manda("/v1/messages", {"model": "x", "stream": True, "messages": [{"role": "user", "content": T}]}, risposta=eco)
    ev = [json.loads(x[5:]) for x in r.text.splitlines() if x.startswith("data:")]
    assert json.loads(ev[1]["delta"]["partial_json"]) == {"q": T}


def _blocchi_sse(testo):
    ev = [{"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
          {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": testo}},
          {"type": "content_block_stop", "index": 0}, {"type": "message_stop"}]
    return httpx.Response(200, headers={"content-type": "text/event-stream"},
                          content="".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in ev).encode())


@pytest.mark.parametrize("frase,attesi", (("Si paga nel mese di luglio 2024.", 1), ("Va bene.", 0)))
def test_punti_incerti_della_risposta_segnalati(frase, attesi, caplog):
    corpo = {"model": "x", "max_tokens": 5, "messages": [{"role": "user", "content": "Sentenza del 10/03/2025."}]}
    r, _ = _manda("/v1/messages", corpo, {"type": "message", "role": "assistant", "content": [{"type": "text", "text": frase}]})
    assert r.headers["x-sosia-incerti"] == str(attesi)
    caplog.clear()
    _manda("/v1/messages", {**corpo, "stream": True}, _blocchi_sse(frase))
    righe = [x.getMessage() for x in caplog.records if x.name.startswith("sosia")]
    assert len(righe) == attesi and "luglio" not in " ".join(righe)  # nel registro solo il numero, mai il contenuto


@pytest.mark.parametrize("testate,atteso", (({"authorization": "Bearer sk-ant-oat01-finto"}, "api.anthropic.com"),
                                            ({"authorization": "Bearer sk-proj-finto"}, "api.openai.com")))
def test_gettone_di_accesso_va_solo_al_suo_fornitore(testate, atteso):
    _, vista = _manda("/v1/models", metodo="GET", testate=testate, contenuto=b"")
    assert vista.url.host == atteso


@pytest.mark.parametrize("sistema", ([{"type": "text", "text": "You are an agent."}], "You are an agent."))
def test_la_nota_sulle_date_segue_le_istruzioni_del_programma(sistema):
    """Davanti a tutto resta ciò che ha scritto il programma: Claude Code non funziona se il suo primo blocco si sposta."""
    _, vista = _manda("/v1/messages", {"model": "x", "max_tokens": 5, "system": sistema, "messages": [{"role": "user", "content": "ciao"}]})
    s = json.loads(vista.content)["system"]
    testi = [b["text"] for b in s] if isinstance(s, list) else [s]
    assert testi[0].startswith("You are an agent.") and "⟦OGGI⟧" in testi[-1]

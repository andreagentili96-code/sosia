"""JSON: si trasformano i valori stringa e le chiavi che sono dati (codici fiscali, email, IBAN usati come indice). Le stringhe brevi senza contesto ricevono
il contesto della chiave («nome», «cognome», «citta»), così «"cognome": "Rossi"» viene riconosciuto."""
from __future__ import annotations

import json

from ..dati import norm

CHIAVI_PERSONA = {"nome": "nome", "first_name": "nome", "firstname": "nome", "given_name": "nome",
                  "cognome": "cognome", "last_name": "cognome", "lastname": "cognome", "surname": "cognome",
                  "family_name": "cognome"}
CHIAVI_CITTA = {"citta", "città", "comune", "city", "luogo_nascita", "luogo_di_nascita", "residenza"}


def _registra(o, s):
    if isinstance(o, dict):
        nome = next((v for k, v in o.items() if CHIAVI_PERSONA.get(norm(k)) == "nome" and isinstance(v, str)), None)
        cognome = next((v for k, v in o.items() if CHIAVI_PERSONA.get(norm(k)) == "cognome" and isinstance(v, str)), None)
        if nome or cognome:
            s.registra_persona(nome, cognome)
        for k, v in o.items():
            if norm(k) in CHIAVI_CITTA and isinstance(v, str) and v.strip():
                s._citta(v.strip())
            _registra(v, s)
    elif isinstance(o, list):
        for x in o:
            _registra(x, s)


def trasforma(o, verso, chiavi: dict | None = None):
    if chiavi is None:
        chiavi = {}
    if isinstance(o, str):
        return verso.stringa(o)
    if isinstance(o, list):
        return [trasforma(x, verso, chiavi) for x in o]
    if isinstance(o, dict):
        out = {}
        for k, v in o.items():
            nk = _chiave(k, verso, chiavi)
            if nk in out:  # due chiavi sullo stesso finto: un segnaposto, che torna esatto
                from .xlsx import _segnaposto
                nk = _segnaposto(verso.s, k) if verso.avanti else k
            out[nk] = trasforma(v, verso, chiavi)
        return out
    return o


def _chiave(k: str, verso, chiavi: dict) -> str:
    """Le chiavi di schema («nome», «cognome»…) restano; quelle che sono dati (un codice fiscale, un'email, un IBAN
    usati come indice) passano dalla mappa come i valori. Una volta per chiave: gli elenchi ripetono le stesse."""
    if k not in chiavi:
        if not k.strip() or norm(k) in CHIAVI_PERSONA or norm(k) in CHIAVI_CITTA:
            chiavi[k] = k
        else:
            n = verso.stringa(k)
            if n != k and verso.avanti and verso.s.ripristina(n).testo != k:
                from .xlsx import _segnaposto
                n = _segnaposto(verso.s, k)
            chiavi[k] = n
    return chiavi[k]


def elabora(dati: bytes, verso, est: str):
    o = json.loads(dati.decode("utf-8-sig"))
    if verso.avanti:
        _registra(o, verso.s)
    return json.dumps(trasforma(o, verso), ensure_ascii=False, indent=2).encode("utf-8"), est

"""Archivio legale con date vere (Configurazione(date="nascita")) e coerenza dei valori finti. Solo dati inventati."""
import re

import pytest

from sosia import Configurazione, Sessione

OGGI = "Oggi è l'11/12/2026."
FORME = ("14 marzo 2026", "14/03/2026", "14.03.2026", "marzo 2026", "nel 2026")
ATTI = ("accreditata dal 2008 con delibera n. 412 del 3 dicembre 2008",
        "prestazioni dal gennaio 2009 al dicembre 2012",
        "pubblicata il 14 marzo 2026",
        "legge 8 agosto 2002, n. 192",
        "decreto legislativo 9 ottobre 2002, n. 231")
MODI = {"bilanciata": {}, "fuga": {"modalita": "fuga", "blocca_fughe": False}, "sensibili": {"fuga_sensibili": True}}


def _sessione(modo="bilanciata", **kw):
    return Sessione(Configurazione(date="nascita", **MODI[modo], **kw))


def _giro(s, testo):
    e = s.pseudonimizza(testo)
    assert s.ripristina(e.testo).testo == testo
    return e.testo


@pytest.mark.parametrize("modo", list(MODI))
def test_date_degli_atti_e_oggi_restano_vere(modo):
    s = _sessione(modo)
    t = ("Il sig. Ottavio Brafumardu chiede: la Casa di Cura è " + ATTI[0] + ", con " + ATTI[1] + ". La sentenza, "
         + ATTI[2] + ", richiama la " + ATTI[3] + " e il " + ATTI[4] + ". Date: " + ", ".join(FORME) + ". " + OGGI + "\n")
    u = _giro(s, t)
    for pezzo in ATTI + FORME + (OGGI,):
        assert pezzo in u, pezzo
    assert "Brafumardu" not in u


@pytest.mark.parametrize("modo", list(MODI))
@pytest.mark.parametrize("numero,altra", [("1184/2026", "1184/26"), ("812/2023", "812 del 2023")])
def test_anno_nel_numero_della_nostra_causa_resta_vero(modo, numero, altra):
    s = _sessione(modo)
    u = _giro(s, f"Il sig. Ottavio Brafumardu impugna la sentenza n. {numero}, pubblicata il 14 marzo 2026. "
                 f"La sentenza n. {altra} è stata notificata il 20/03/2026.\n")
    n, anno = numero.split("/")
    assert f"n. {numero}" not in u  # il numero della nostra causa si sostituisce
    finti = re.findall(r"n\. (\d+)(?:/| del )(\d+)", u)
    assert len(finti) == 2 and finti[0][0] == finti[1][0], finti  # lo stesso numero finto nelle due forme
    assert finti[0][1] == anno and finti[1][1] in (anno, anno[2:])  # l'anno resta vero
    assert "14 marzo 2026" in u and "20/03/2026" in u


@pytest.mark.parametrize("modo", list(MODI))
@pytest.mark.parametrize("frase", ["nato il 12/05/1961", "nata a Latina il 14 marzo 1961", "data di nascita: 14.03.1961",
                                   "nato a Latina (LT) il 12 maggio 1961"])
def test_la_data_di_nascita_si_sposta(modo, frase):
    s = _sessione(modo)
    t = f"Il sig. Ottavio Brafumardu, {frase}, è stato ricoverato il 3 marzo 2021.\n"
    u = _giro(s, t)
    vera = re.search(r"\d{1,2}[ ./][\w.]+[ ./]1961", frase).group(0)
    assert vera not in u
    assert "3 marzo 2021" in u


@pytest.mark.parametrize("modo", list(MODI))
def test_domande_e_risposte_della_stessa_sessione_coerenti(modo):
    s = _sessione(modo)
    _giro(s, "Atto: il sig. Ottavio Brafumardu impugna la sentenza n. 1184/2026, pubblicata il 14 marzo 2026.\n")
    a = _giro(s, "Come è finita la causa del sig. Brafumardu (sentenza n. 1184/2026)?")
    b = _giro(s, "Come è finita la causa del sig. Brafumardu (sentenza n. 1184/2026)?")
    assert a == b and a.startswith("Come è finita")


@pytest.mark.parametrize("modo", list(MODI))
def test_parole_comuni_a_inizio_domanda_non_sono_nomi(modo):
    for date in ("nascita", True):
        s = Sessione(Configurazione(date=date, **MODI[modo]))
        for t in ("Come è finita?", "Quando scade il termine?", "Dove si deposita l'appello?", "Perché è stata respinta?",
                  "COME È FINITA LA CAUSA?", "IN DATA DI OGGI DEL TRIBUNALE NON SI SA."):
            assert _giro(s, t) == t

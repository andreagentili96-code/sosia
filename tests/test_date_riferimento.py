"""«18 u.s.», «15 corr.», «30 p.v.» si leggono dalla data del documento, mai da una data di nascita. Leggi e sentenze
citate restano ferme. Dati inventati."""
from __future__ import annotations

import datetime as dt

import pytest

from sosia import Configurazione, Sessione
from sosia.date import trova_date

D = dt.date


def _relative(testo):
    return [d.data for d in trova_date(testo, 2026) if d.speciale.get("tipo") == "relativa"]


@pytest.mark.parametrize("testo,attese", (
    ("MODULO DI RECLAMO\nData di nascita .... 23/01/1957\nIl 18 u.s. ho segnalato il guasto, risposta entro il 15 corr.\n\nPerugia, 20 ottobre 2026\n",
     [D(2026, 9, 18), D(2026, 10, 15)]),
    ("CONTRATTO\nDecorrenza dal 15 dicembre 2025. Verbale del 3 u.s. allegato.\n\nLetto, approvato e sottoscritto in Livorno, 1 ottobre 2025.\n",
     [D(2025, 9, 3)]),
    ("VERBALE\nL'anno duemilaventicinque, il giorno ventitré del mese di gennaio, è comparso Vincenzo Esposito.\nSarà trasmesso entro il 23 p.v. al Comune.\n",
     [D(2025, 2, 23)]),
    ("Brescia, 5 maggio 2025\nTagliando entro il 31 p.v. in officina.\n", [D(2025, 5, 31)]),
))
def test_date_relative_dalla_data_del_documento(testo, attese):
    assert _relative(testo) == attese


@pytest.mark.parametrize("testo,fermo", (
    ("Informativa ai sensi del Regolamento UE 2016/679 (27 aprile 2016).", "27 aprile 2016"),
    ("Parere sulla legge regionale 11 marzo 2015, n. 3.", "11 marzo 2015"),
    ("Ai sensi della delibera AGCOM 29 luglio 2008, n. 179, la risposta è dovuta.", "29 luglio 2008"),
    ("Directions which comply with the Family Procedure Rules 2010 were given.", "Rules 2010"),
    ("Reviewed under the Mental Capacity Act (Northern Ireland) 2016 by the nurse.", "2016"),
))
def test_riferimenti_di_legge_restano_fermi(testo, fermo):
    s = Sessione(Configurazione(seme=1))
    assert fermo in s.pseudonimizza(testo).testo


@pytest.mark.parametrize("citazione", ("Cass. civ., sez. III, 12 marzo 2024, n. 6587", "Cass., SS.UU., 12/03/2024, n. 6587",
                                       "Cassazione civile, ordinanza n. 6587 del 12 marzo 2024", "Corte cost. 12 marzo 2024, n. 41",
                                       "Corte di giustizia UE, 12 marzo 2024, C-123/22"))
def test_sentenza_aggiunta_dal_modello_non_si_sposta(citazione):
    s = Sessione(Configurazione(seme=1))
    s.pseudonimizza("Contratto del 15/03/2024, risolto il 20/06/2025.")
    r = s.ripristina(f"Si veda {citazione}.")
    assert r.testo == f"Si veda {citazione}." and r.incerti


def test_sentenza_del_documento_torna_vera_anche_riscritta():
    s = Sessione(Configurazione(seme=1))
    s.pseudonimizza("Ricorso deciso da Cass. civ. 12/03/2024 tra le parti.")
    finta = D(2024, 3, 12) + dt.timedelta(days=s.delta)
    assert "12/03/2024" in s.ripristina(f"La decisione Cass. civ. {finta:%d/%m/%Y} è definitiva.").testo
    from sosia.date import MESI
    r = s.ripristina(f"La decisione Cass. civ. {finta.day} {MESI[finta.month - 1]} {finta.year} è definitiva.")
    assert "12 marzo 2024" in r.testo


def test_scadenza_del_ricorso_per_cassazione_torna_vera():
    s = Sessione(Configurazione(seme=1))
    s.pseudonimizza("Sentenza d'appello notificata il 10/03/2025.")
    finta = D(2025, 5, 9) + dt.timedelta(days=s.delta)
    r = s.ripristina(f"Il ricorso per Cassazione va notificato entro il {finta:%d/%m/%Y}.")
    assert "09/05/2025" in r.testo and not r.incerti


@pytest.mark.parametrize("delta", (-182, -602, -1057))
def test_anno_e_giorno_del_verbale_si_spostano_insieme(delta):
    s = Sessione(Configurazione(seme=1))
    s.delta = delta
    for t in ("L'anno duemilaventicinque, il giorno ventitré del mese di gennaio, è comparso.",
              "L'anno 2025, addì 23 del mese di gennaio, è comparso."):
        finto = s.pseudonimizza(t).testo
        date = [d.data for d in trova_date(finto)]
        assert date == [D(2025, 1, 23) + dt.timedelta(days=delta)] and s.ripristina(finto).testo == t

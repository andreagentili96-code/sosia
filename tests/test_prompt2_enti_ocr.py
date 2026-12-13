"""Enti pubblici e denominazioni intoccabili storpiati dall'OCR delle scansioni («Tribunaie di Roma», «ASL R0MA 2»,
«Vi1la dei Fiori», «Villa dei Fio ri»): si riconoscono lo stesso e il testo resta com'è, senza che la città diventi
un'altra o che i pezzi della denominazione diventino cognomi finti. La tolleranza vale solo dentro il nome di un ente o
di una denominazione intoccabile: le persone vere accanto restano sostituite. Tutti i dati sono inventati."""
from __future__ import annotations

import pytest

from tests.test_caccia_contabile import giro, parola, sessione

TRIBUNALI = [
    "Sentenza del Tribunale di Rorna, sezione lavoro.",
    "Sentenza del Trib. di R o m a, sezione lavoro.",
    "TRIBUNALE DI ROMA- sezione lavoro.",
    "Sentenza del Tribunaie di Roma, sezione lavoro.",
    "Sentenza del Tribuna1e di Roma, sezione lavoro.",
    "Sentenza del Tribunaie di Rorna, sezione lavoro.",
    "Sentenza del Trlbunale di Roma, sezione lavoro.",
    "Sentenza del Tribunale dl Roma, sezione lavoro.",
    "Sentenza del TRIBUNAIE DI R0MA, sezione lavoro.",
    "Sentenza del Tribu nale di Roma, sezione lavoro.",
    "Sentenza del Tribunalc di Roma, sezione lavoro.",
    "Sentenza della Corte d'Appel1o di Roma, sezione lavoro.",
    "Sentenza della Corte d'Appeilo di Roma, sezione lavoro.",
    "Sentenza della C0rte di Appello di Roma, sezione lavoro.",
]
SANITARI = [
    "Ricovero presso A.S.L. Roma 2, reparto di cardiologia.",
    "Ricovero presso ASL R0MA 2, reparto di cardiologia.",
    "Ricovero presso Azienda Sanitaria Locale Roma2, reparto di cardiologia.",
    "Ricovero presso ASL Rorna 2, reparto di cardiologia.",
    "Ricovero presso Azienda Sanitarla Locale Roma 2, reparto di cardiologia.",
    "Ricovero presso Azienda Sanitaria Loca1e Roma 2, reparto di cardiologia.",
    "Ricovero presso Azlenda Sanitaria Locale Roma 2, reparto di cardiologia.",
]
LOCALI = [
    "La Regione Lazlo ha deciso.",
    "La Reglone Lazio ha deciso.",
    "La REGI0NE LAZIO ha deciso.",
    "Il Cornune di Roma ha deciso.",
    "Il C0MUNE DI ROMA ha deciso.",
    "Il Comune dl Roma ha deciso.",
    "Il Comune di Bo1ogna ha deciso.",
    "La Provincla di Roma ha deciso.",
]


@pytest.mark.parametrize("testo", TRIBUNALI + SANITARI + LOCALI)
def test_ente_storpiato_resta_com_e(testo):
    s = sessione()
    assert giro(s, testo) == testo


def test_ente_storpiato_resta_com_e_anche_tra_persone_vere():
    s = sessione()
    testo = "Mario Rossi, Tribunaie di Roma, e Luca Bianchi davanti alla Corte d'Appel1o di Roma."
    finto = giro(s, testo)
    assert "Tribunaie di Roma" in finto and "Corte d'Appel1o di Roma" in finto
    assert not parola("Rossi", finto) and not parola("Bianchi", finto)


def test_stesso_tribunale_in_tutte_le_forme_resta_la_stessa_citta():
    s = sessione()
    testo = "Tribunale di Roma\nTribunaie di Roma\nTribuna1e di Roma\nTRIBUNAIE DI ROMA\nCorte d'Appel1o di Roma"
    assert giro(s, testo) == testo


def test_citta_di_una_persona_resta_sostituita_accanto_a_un_ente_storpiato():
    s = sessione()
    testo = "Mario Rossi, nato a Roma il 12/03/1961, ha fatto ricorso al Tribunaie di Roma."
    finto = giro(s, testo)
    assert finto.endswith("Tribunaie di Roma.")
    assert "nato a Roma" not in finto


INTOCCABILI = [
    "Il paziente fu ricoverato a Vi1la dei Fiori il giorno dopo.",
    "Il paziente fu ricoverato a VILLA DEI FI0RI il giorno dopo.",
    "Il paziente fu ricoverato a Villa dei Fio ri il giorno dopo.",
    "Il paziente fu ricoverato a Viila dei Fiori il giorno dopo.",
    "Il paziente fu ricoverato a Villa dei Fiorl il giorno dopo.",
    "Il paziente fu ricoverato a Vil la dei Fiori il giorno dopo.",
    "Il paziente fu ricoverato a VI1LA DEI FIORI- il giorno dopo.",
]


@pytest.mark.parametrize("testo", INTOCCABILI)
def test_denominazione_intoccabile_storpiata_resta_anche_con_cognomi_uguali_gia_noti(testo):
    """«Villa» e «Fiori» sono anche cognomi di persone già viste: le forme storpiate della denominazione non diventano
    per questo «Zucche1li dei Fiori» o «Villa dei Cat tani»."""
    s = sessione()
    giro(s, "Il sig. Marco Fiori e la sig.ra Anna Villa sono arrivati.")
    assert giro(s, testo) == testo


def test_persone_con_i_cognomi_della_denominazione_restano_sostituite():
    s = sessione()
    testo = "Il sig. Marco Fiori e la sig.ra Anna Villa. Poi ricovero a Vi1la dei Fiori e a Villa dei Fio ri."
    finto = giro(s, testo)
    assert finto.endswith("ricovero a Vi1la dei Fiori e a Villa dei Fio ri.")
    assert "Marco Fiori" not in finto and "Anna Villa" not in finto


def test_tolleranza_solo_dentro_la_denominazione_non_sui_cognomi():
    """Una lettera di differenza da una parola dell'ente o della denominazione non protegge un cognome qualsiasi."""
    s = sessione(intoccabili=("Villa dei Fiori", "Casa di Cura Montebianco"))
    testo = "Il sig. Marco Montebianchi e la sig.ra Anna Villani sono arrivati in Casa di Cura Montebianc0."
    finto = giro(s, testo)
    assert "Casa di Cura Montebianc0" in finto
    assert not parola("Montebianchi", finto) and not parola("Villani", finto)

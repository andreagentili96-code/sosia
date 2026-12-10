"""Atti e sentenze: le parole della lingua e del diritto non sono cognomi, gli uffici tengono il nome e la loro città
ha un solo finto, le denominazioni restano intere, gli indirizzi email rovinati dalla scansione si sostituiscono.

Ogni regola è provata nei due sensi: le persone vere (anche con un cognome che è una parola: Costa, Fiore, Villa,
Salerno) restano sostituite. Tutti i nomi sono inventati.
"""
import json
import re

import pytest

from sosia import Configurazione, Sessione


def _s(**k):
    return Sessione(Configurazione(seme=5, fuga_sensibili=True, **k))


def _giro(s, testo):
    e = s.pseudonimizza(testo)
    assert s.ripristina(e.testo).testo == testo
    return e.testo


ATTO = "Sentenza del Tribunale sul ricorso in appello. "


@pytest.mark.parametrize("frase", [
    "Com'è finita la causa? È stata decisa.",
    "Rigetta l'appello. La sentenza è definitiva.",
    "LA CTU è stata depositata. La CTU conferma le conclusioni del CTP.",
    "La Cassazione ha deciso. CORTE DI CASSAZIONE. Cose da sapere sulla sentenza.",
    "Visto il D.lgs. 81/2008 e il d.l. 18/2020, letto con OCR, sentita l'ASL e l'INPS, R.G. in atti.",
    "Grazie,\nCom'è andata l'udienza? Gentile collega, Rigetta tutto.",
    "RESISTENTE\n\nSVOLGIMENTO DEL PROCESSO\n\nIN NOME DEL POPOLO ITALIANO",
    "La Corte RIGETTA il ricorso. Corte dei Conti, Corte Costituzionale, Corte di Cassazione.",
    "LA CTU HA CONCLUSO PER IL RIGETTO. Il rigetto è motivato.",
])
def test_parole_comuni_e_giuridiche_non_sono_nomi(frase):
    s = _s()
    assert _giro(s, ATTO + frase) == ATTO + frase
    assert not s.unita and not s.valori


def test_le_persone_restano_sostituite_anche_con_cognomi_che_sono_parole():
    s = _s()
    t = (ATTO + "Il sig. Rossi e la dott.ssa Bianchi sono comparsi. L'avv. Fiore assiste Marco Costa. "
         "Il dott. Villa, nato a Salerno, e Anna Salerno. Il ricorrente Cassazione Mario e l'avv. Rigetto. Firma il dott. Cassazione. "
         "Contro\nTruvamozme Drusilla. CTU: dott. Glauco Brafumardu. Parla Costa: il ricorso va accolto.")
    u = _giro(s, t)
    for vero in ("Rossi", "Bianchi", "Fiore", "Costa", "Villa", "Anna", "Marco", "Mario", "Truvamozme", "Drusilla",
                 "Glauco", "Brafumardu", "Salerno", "l'avv. Rigetto", "Cassazione Mario", "dott. Cassazione"):
        assert vero not in u, vero
    assert {"rossi", "bianchi", "fiore", "costa", "villa", "salerno", "truvamozme", "brafumardu"} <= set(s.unita)
    assert "CTU: dott." in u and "il ricorso va accolto" in u


def test_stesso_ufficio_in_ogni_forma_una_sola_citta_finta():
    s = _s()
    t = (ATTO + "Corte d'Appello di Salerno, Corte di Appello di Salerno, CORTE D'APPELLO DI SALERNO, C.d.A. Salerno. "
         "Tribunale di Salerno, TRIBUNALE DI SALERNO, Trib. Salerno, Tribunale Salerno. "
         "Tribunale di Nocera Inferiore, TRIBUNALE DI NOCERA INFERIORE, Trib. Nocera Inferiore. "
         "T.A.R. Campania - Salerno; TAR Campania, sez. Salerno; T.A.R. Lazio; Giudice di Pace di Salerno; "
         "Procura della Repubblica presso il Tribunale di Salerno; ASL Salerno; INPS di Salerno.")
    u = _giro(s, t)
    assert "salerno" not in u.lower() and "nocera" not in u.lower()
    assert set(s.unita) == set()                      # nessuna città è diventata un cognome
    assert set(s.valori) == {"CITTA|salerno", "CITTA|nocera inferiore"}
    f, g = s.valori["CITTA|salerno"]["f"], s.valori["CITTA|nocera inferiore"]["f"]
    assert u.lower().count(f.lower()) == 14 and u.lower().count(g.lower()) == 3
    for forma in (f"Corte d'Appello di {f}", f"Corte di Appello di {f}", f"CORTE D'APPELLO DI {f.upper()}", f"C.d.A. {f}",
                  f"TRIBUNALE DI {f.upper()}", f"Trib. {f}", f"Tribunale di {g}", f"TRIBUNALE DI {g.upper()}",
                  f"T.A.R. Campania - {f}", f"TAR Campania, sez. {f}", "T.A.R. Lazio", f"Giudice di Pace di {f}"):
        assert forma in u, forma


def test_citta_dell_ufficio_anche_se_e_il_cognome_di_una_persona_nota():
    s = _s()
    s.pseudonimizza(ATTO + "L'avv. Drusilla Salerno è comparsa.")
    cognome = s.unita["salerno"]["f"]
    u = _giro(s, ATTO + "Tribunale di Salerno, TRIBUNALE DI SALERNO. L'avv. Salerno conferma.")
    citta = s.valori["CITTA|salerno"]["f"]
    assert f"Tribunale di {citta}, TRIBUNALE DI {citta.upper()}. L'avv. {cognome} conferma." in u


def test_ufficio_con_luogo_che_non_sta_negli_elenchi():
    s = _s()
    u = _giro(s, ATTO + "Tribunale di Brafumardu Sezione Lavoro; nato a Truvamozme Alto il 3 marzo 1961.")
    assert "Brafumardu" not in u and "Truvamozme" not in u
    assert "Sezione Lavoro" in u and "CITTA|brafumardu" in s.valori


def test_corte_resta_una_via_quando_e_una_via():
    s = _s()
    u = _giro(s, ATTO + "Residente in Corte dei Mille 4, Salerno.")
    assert "Corte dei Mille" not in u


def test_denominazione_coerente_e_persona_omonima():
    s = _s()
    t = (ATTO + "Il dott. Villa contro Villa dei Fiori S.r.l. e VILLA DEI FIORI S.R.L.; la Casa di Cura Villa dei Fiori; "
         "A: Direzione Villa dei Fiori. contro\nVILLA DEI FIORI S.R.L.")
    u = _giro(s, t)
    assert u.count("Villa dei Fiori") == 3 and u.count("VILLA DEI FIORI S.R.L.") == 2
    assert "Il dott. Villa" not in u and "Casa di Cura Villa dei Fiori" in u


def test_intoccabili_mai_sostituiti_ne_spezzati_e_salvati():
    nomi = ("Villa Rossi", "Fondazione Bianchi Costa")
    t = (ATTO + "Il sig. Rossi e l'avv. Costa per Villa Rossi, VILLA ROSSI S.R.L., villa rossi e la "
         "Fondazione  Bianchi\nCosta. Sig. Bianchi presente.")
    senza = _s().pseudonimizza(t).testo
    assert "Villa Rossi" not in senza
    s = _s(intoccabili=nomi)
    u = _giro(s, t)
    for intero in ("per Villa Rossi,", "VILLA ROSSI S.R.L.", "villa rossi", "Fondazione  Bianchi\nCosta"):
        assert intero in u, intero
    assert "sig. Rossi" not in u and "avv. Costa" not in u and "Sig. Bianchi" not in u
    s2 = Sessione.da_dizionario(json.loads(json.dumps(s.a_dizionario())))
    assert tuple(s2.config.intoccabili) == nomi
    assert s2.pseudonimizza(t).testo == u
    assert s2.sostituisci_noti("Rossi di Villa Rossi") == s.sostituisci_noti("Rossi di Villa Rossi")
    assert s2.sostituisci_noti("Rossi di Villa Rossi").endswith("di Villa Rossi")
    assert not s2.sostituisci_noti("Rossi di Villa Rossi").startswith("Rossi")


@pytest.mark.parametrize("indirizzo", [
    "glauco.brafumardu@ordineavvocatisalerno.it", "avv.glauco.brafumardu@pec.giuffre.it.", "glauco.brafumardu @pec.it",
    "glauco.brafumardu@ pec.it", "glauco.brafumardu @ pec.it", "glauco.brafu-\nmardu@pec.it", "glauco.brafumardu@\npec.it",
    "glauco.brafumardu\n@pec.it", "GLAUCO.BRAFUMARDU@PEC.IT", "<glauco.brafumardu@pec.it>;", "(glauco.brafumardu@pec.it),",
    "mailto:glauco.brafumardu@pec.it", "glauco.brafumardu(at)pec.it", "glauco.brafumardu@pec .it", "glauco.brafumardu@pec. it",
    "glauco,brafumardu@pec.it", "glauco.brafumardu@studio-brafumardu.it;segreteria@studio-brafumardu.it",
])
def test_indirizzi_email_in_ogni_forma(indirizzo):
    s = _s()
    u = _giro(s, ATTO + "PEC del difensore: " + indirizzo + " per le notifiche.")
    assert not re.search(r"glauco|brafu|mardu", u, re.I), u


def test_non_ogni_chiocciola_e_un_indirizzo():
    s = _s()
    t = ATTO + "Prezzo: 5 pezzi @ 3 euro. Nota (at) margine."
    assert _giro(s, t) == t

"""Atti giudiziari e legali inventati, come li passa un archivio di documenti: una sola sessione, solo le date di
nascita spostate, enti pubblici e numeri degli atti veri (atti_pubblici), scansioni con gli a capo dell'OCR a metà
frase. Tutti i nomi, i codici e gli indirizzi sono inventati.
"""
import json
import re

import pytest

from sosia import Configurazione, Sessione

RIFERIMENTO_DI_LEGGE = (r"(?i)\b(?:d\.?\s?lgs\.?|d\.?\s?l\.?|d\.?\s?p\.?\s?r\.?|d\.?\s?p\.?\s?c\.?\s?m\.?|d\.?\s?m\.?|l\.?\s?r\.?|l\.|"
                        r"legge(?:\s+regionale)?|decreto(?:\s+legislativo|[- ]legge|\s+ministeriale)?|regolamento\s+\(?UE\)?)"
                        r"\s*(?:n\.?\s*)?\d{1,4}\s*(?:/|\s+del\s+(?:\d{1,2}[./]\d{1,2}[./])?)\s*\d{2,4}\b")


def _s(seme=5):
    return Sessione(Configurazione(seme=seme, date="nascita", fuga_sensibili=True, aziende=False, scadenza_ore=24 * 365,
                                   intoccabili=("Villa dei Fiori",), atti_pubblici=True,
                                   schemi_intoccabili=(r"\[fonte:[^\]\n]*\]", r"\[\[pagina \d+\]\]", RIFERIMENTO_DI_LEGGE)))


def _giro(s, testo):
    e = s.pseudonimizza(testo, usa_ner=False)
    assert s.ripristina(e.testo).testo == testo
    return e.testo


# ------------------------------------------------------------------ date di nascita dopo un a capo dell'OCR
def test_data_di_nascita_dopo_un_a_capo_si_sposta():
    s = _s()
    for testo, data in [
        ("scrivo in nome e per conto della sig.ra Xenia Tarsitano, nata a Sala Consilina (SA) il\n24.07.1976, C.F. "
         "TRSXNE76L64H683Q, la quale mi ha conferito mandato.", "24.07.1976"),
        ("Viene introdotto il teste PELLIZZARI Paola, nata a Ariano Irpino\n(AV) il 18/01/1970, residente in Ariano Irpino.",
         "18/01/1970"),
        ("Il sig. Arturo Vellucci, nato a Eboli il\n3 marzo 1961, residente in Battipaglia.", "3 marzo 1961"),
    ]:
        finto = _giro(s, testo)
        assert data not in finto, finto


ENTI_CON_A_CAPO = [
    "l'ASL\nSalerno", "il Giudice di Pace di\nSalerno", "la Corte\nd'Appello di Salerno",
    "la Procura della Repubblica presso il Tribunale\ndi Salerno", "il Comune\ndi Salerno",
    "la Camera di Commercio\ndi Salerno", "l'Ordine degli Avvocati\ndi Salerno",
]
ENTI_ARCHIVI = [
    "l'Ufficio Provinciale di Salerno - Territorio", "la Conservatoria dei Registri Immobiliari di Salerno",
    "l'Agenzia delle Entrate - Ufficio Provinciale di Salerno - Territorio", "il Distretto Notarile di Salerno",
    "l'Archivio Notarile di Salerno", "il Registro delle Imprese di Salerno",
    "la Conservatoria dei Registri\nImmobiliari di Salerno",
]


def test_enti_pubblici_spezzati_dall_ocr_o_degli_archivi_restano_veri():
    s = _s()
    # la città è anche il luogo di nascita di una persona: lì si sostituisce, nel nome dell'ente no
    persona = "Il sig. Arturo Vellucci, nato a Salerno il 3 marzo 1961, residente in Salerno."
    for ente in ENTI_CON_A_CAPO + ENTI_ARCHIVI:
        testo = f"{persona}\nCon nota del 15 luglio 2017, prot. n. 71739/2017, {ente} comunicava il rigetto dell'istanza."
        finto = _giro(s, testo)
        assert ente in finto, (ente, finto)
        assert "nato a Salerno" not in finto


# ------------------------------------------------------------------ cognomi che sono mesi, parole degli atti o vie
@pytest.mark.parametrize("testo, cognome", [
    ("COMPARSA DI COSTITUZIONE E RISPOSTA\nper Maggio Vanessa, nata a Eboli (SA) il 01/01/1974, rappresentata", "Maggio"),
    ("N.R.G. 9500/2022 - G.I. dott. APRILE Diego\nCOMPARSA DI COSTITUZIONE", "APRILE"),
    ("Distinti saluti.\nAVV. MARZO Rachele", "MARZO"),
    ("in persona del Giudice Dott.ssa FIORELLA MARZO, ha pronunciato la seguente sentenza", "MARZO"),
    ("per parte attrice l'Avv.to MAGGIO FEDERICA, in sostituzione dell'Avv. Bruno Tedeschi", "MAGGIO"),
    ("Il sig. GIUDICE MATTIA, nato a Eboli il 5 agosto 1940, residente in Battipaglia", "GIUDICE"),
    ("Viene sentito il teste sig. Avvocato Emanuele, residente in Pavia", "Avvocato"),
    ("l'Avv. Casale Mattia del Foro di Salerno", "Casale"),
    ("L'immobile di proprietà di Casale Ester è censito al N.C.E.U.", "Casale"),
    ("3) CASALE ROBERTO, nato a Savona il 07/08/1992", "CASALE"),
    ("rappresentata e difesa dall'Avv.to Della Corte Ugo, con studio in Salerno", "Della Corte"),
])
def test_cognome_che_e_una_parola_accanto_al_nome_si_sostituisce(testo, cognome):
    s = _s()
    finto = _giro(s, testo)
    assert not re.search(rf"(?<![\w]){cognome}(?![\w])", finto), finto


def test_mese_cognome_non_tocca_le_date_e_le_parole():
    s = _s()
    _giro(s, "Il sig. GIUDICE MATTIA e la sig.ra Maggio Vanessa, nata a Eboli il 01/01/1974; Avv. MARZO Rachele.")
    testo = ("Con ricorso del 3 maggio 2019 e udienza del 14 Marzo 2020 il Giudice ha deciso. IL GIUDICE\n"
             "rinvia a MAGGIO 2021. L'avvocato insiste; la Corte di Cassazione, il casale è antico.")
    finto = _giro(s, testo)
    assert finto == testo


def test_nome_e_cognome_divisi_da_un_a_capo():
    s = _s()
    testo = ("la società convenuta, in persona del legale rappresentante pro tempore Sig. Edoardo\n"
             "Pellegrini, rappresentata e difesa dall'Avv. Bruno Tedeschi.")
    finto = _giro(s, testo)
    assert "Pellegrini" not in finto and "Edoardo" not in finto, finto


def test_apostrofo_dritto_e_curvo_in_documenti_diversi_senza_segnaposti():
    s = _s()
    a = _giro(s, "Il sig. Mario Bellotti, nato a L’Aquila (AQ) il 12/03/1971, assistito dall’Avv. Anna D’Ambrosio.")
    b = _giro(s, "Il sig. Mario Bellotti, nato a L'Aquila (AQ) il 12/03/1971, assistito dall'Avv. Anna D'Ambrosio.")
    c = _giro(s, "Si costituisce l’Avv. Anna D’Ambrosio per il sig. Bellotti, di L’Aquila.")
    for finto in (a, b, c):
        assert "⟦S" not in finto and "Aquila" not in finto and "Ambrosio" not in finto, finto
    # stesso finto per la stessa persona con l'uno e con l'altro apostrofo
    assert a.split("Avv. ")[1].split(".")[0] == b.split("Avv. ")[1].split(".")[0]
    s2 = Sessione.da_dizionario(json.loads(json.dumps(s.a_dizionario())))
    assert "⟦S" not in _giro(s2, "L'Avv. Anna D'Ambrosio, nata a L'Aquila il 3 marzo 1961.")


def test_ragione_sociale_con_la_forma_a_capo():
    s = _s()
    t = ("la Officine Meccaniche Sarnesi\nS.p.A. (p.iva 04512870654), con sede in Nocera Inferiore; "
         "notifica alla Officine Meccaniche\nSarnesi S.p.A. e alla OFFICINE MECCANICHE SARNESI S.P.A.")
    f = _giro(s, t)  # aziende=False: la ragione sociale resta com'è anche con la forma a capo
    assert f.count("Officine Meccaniche Sarnesi\nS.p.A.") == 1 and "Meccaniche\nSarnesi S.p.A." in f, f
    assert "OFFICINE MECCANICHE SARNESI S.P.A." in f and "04512870654" not in f, f
    t = ("- in data 21 gennaio 2026 Basile concludeva con la Officine Meccaniche Sarnesi\n"
         "S.p.A. (p.iva 14837550640), con sede in Milano;\n"
         "- la società convenuta, nella persona del legale rappresentante, non provvedeva al pagamento;\n"
         "a comparire innanzi al Tribunale di Bari, all’udienza del 1 settembre 2013, ore 9.")
    f = _giro(_s(), t)
    assert "Officine Meccaniche Sarnesi\nS.p.A." in f and "Basile" not in f, f


@pytest.mark.parametrize("testo, vero", [
    ("per parte attrice l’Avv. Nello Tripodi, in sostituzione.", "Nello"),
    ("Viene introdotto il teste MELIS NELLO, nato a Ancona (AN) il 09/05/1952.", "NELLO"),
    ("in persona del legale rappresentante Sig. Verdolini Nello, rappresentata e difesa.", "Nello"),
])
def test_nello_nome_accanto_al_cognome(testo, vero):
    f = _giro(_s(), testo)
    assert not re.search(rf"\b{vero}\b", f), f


def test_nello_parola_resta():
    t = "Nello stesso giorno le parti, nello studio del notaio, firmano."
    assert _giro(_s(), t) == t


def test_iniziale_e_cognome_che_e_un_mese():
    t = "alla presenza del C.T.P. Geom. P. Maggio e del C.T.P. dott. N. Marzo; Avv. G. Aprile. Udienza del 3 maggio 2024, rinvio a marzo."
    f = _giro(_s(), t)
    for vero in ("Maggio", "Marzo", "Aprile"):
        assert vero not in f, f
    assert "3 maggio 2024" in f and "a marzo" in f, f


def test_sezione_staccata_a_capo_resta_vera():
    t = ("Il sig. Mario Bellotti, nato a Salerno il 3 marzo 1961. Il TAR Campania, sezione\nstaccata di Salerno non ha "
         "risposto. Il TAR Campania, sezione staccata di\nSalerno comunicava il rigetto.")
    f = _giro(_s(), t)
    assert "sezione\nstaccata di Salerno non ha" in f and "staccata di\nSalerno comunicava" in f, f
    assert "nato a Salerno" not in f, f


def test_iniziale_e_cognome_con_apostrofo_resta_intero():
    s = _s()
    f = _giro(s, 'Da: "avv. J. Dell\'Aquila" <jose.dellaquila@legalmail.it>')
    assert "Aquila" not in f, f
    assert "dell" not in s.unita
    t = "RICORSO PER LA DIVISIONE GIUDIZIALE DELL'EREDITÀ\nrelitta da Mario Bellotti"
    assert "DELL'EREDITÀ" in _giro(s, t)


def test_intestazione_spezzata_dall_ocr_non_e_una_persona():
    s = _s()
    t = ("TRIBUNALE DI TORRE ANNUNZIATA\nCausa R.G. n. 154/2016\nVERB ALE DI UDIENZA\n"
         "Oggi 1 maggio 2018, innanzi al G.I. dott.ssa CUOMO FRANCESCA, sono comparsi")
    f = _giro(s, t)
    assert "VERB ALE DI UDIENZA" in f and "CUOMO" not in f, f
    assert "VERBALE DI UDIENZA" in _giro(s, "VERBALE DI UDIENZA\nIl giudice rinvia.")
    f = _giro(_s(), "GIACINTA DE ROSA, nata a Eboli il 3 marzo 1961\nMARIO DI MAIO")
    assert "ROSA" not in f and "MAIO" not in f, f


def test_data_di_nascita_sporcata_dall_ocr_si_sposta():
    s = _s()
    t = ("MARIO BELLOTTI, nato a Eboli (SA) il 11 gennaio I943; ANNA FERRARO nata a Eboli il 2l.02.1965; "
         "Luca Bassi nato il 17.lO.1997. Udienza del 2l.02.2O20, rinvio al 3 marzo 2021.")
    f = _giro(s, t)
    for vero in ("I943", "2l.02.1965", "17.lO.1997"):
        assert vero not in f, f
    assert "⟦S" not in f and "Udienza del 2l.02.2O20, rinvio al 3 marzo 2021." in f, f
    # la stessa data scritta pulita in un altro documento: nessun segnaposto, né prima né dopo
    for testo in ("ANNA FERRARO nata a Eboli il 21.02.1965", "Luca Bassi nato il 17.10.1997", "Bassi, nato il 17.lO.1997"):
        f = _giro(s, testo)
        assert "⟦S" not in f and "1965" not in f and "17.10.1997" not in f and "17.lO.1997" not in f, f


def test_colonna_data_di_nascita_di_un_foglio():
    t = ("[[foglio Parti]]\n"
         "Cognome\tNome\tCodice fiscale\tData di nascita\tLuogo\tImporto\tAnno\n"
         "Bellotti\tMario\tBLLMRA71C12H501X\t1971-03-12 00:00:00\tTerni\t46455.8\t1975\n"
         "Ferraro\tAnna\t\t1968-07-25 00:00:00\tModena\t1200\t1990\n"
         "\n[[foglio Scadenze]]\n"
         "Data\tDescrizione\tImporto\n"
         "2024-03-01 00:00:00\tUdienza\t100\n")
    f = _giro(_s(), t)
    assert "1971-03-12" not in f and "1968-07-25" not in f, f
    assert "2024-03-01 00:00:00\tUdienza\t100" in f and "46455.8\t1975" in f, f


# ------------------------------------------------------------------ numeri degli atti scritti in altri modi
@pytest.mark.parametrize("numero", [
    "Procedimento RG 7637/2017", "iscritta al RG 951/2021, avente ad oggetto", "Causa RG n. 3215/2016",
    "pubbl. il 18/08/2020 n. 536/2025 R.G.", "cfr. Cass. Sez. Un., 11 novembre\n2008, n. 26972",
    "e Cass. SS.UU. n.\n26972/2008", "iscritta presso la Conservatoria in data 05/06/2017 al n. 69368 di registro particolare",
    "trascritta il 12/03/2015 ai nn. 4512 di registro generale e al n. 3301 di registro particolare",
])
def test_numeri_degli_atti_restano_veri(numero):
    s = _s()
    _giro(s, "Il sig. Arturo Vellucci, nato a Eboli il 3 marzo 1961, C.F. VLLRTR61C03D390K, tel. 333 1234567.")
    testo = f"{numero}, come da atti. Il sig. Arturo Vellucci insiste."
    finto = _giro(s, testo)
    assert numero in finto, finto


def test_data_dell_atto_dopo_un_a_capo_resta():
    s = _s()
    testo = ("Il sig. Arturo Vellucci, nato a Eboli il 3 marzo 1961.\nCon ricorso depositato il\n14/05/2019 chiedeva "
             "decreto ingiuntivo.\n\nnato a Eboli\n\nSalerno, 12/04/2021")
    finto = _giro(s, testo)
    assert "14/05/2019" in finto and "12/04/2021" in finto and "3 marzo 1961" not in finto

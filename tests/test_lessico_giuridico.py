"""Linguaggio giuridico italiano: abbreviazioni, preposizioni in maiuscolo, riferimenti di legge e citazioni di
giurisprudenza non si toccano mai, di serie; persone, città e numeri delle nostre cause restano sostituiti, con un solo
finto per ogni valore vero in tutto l'archivio.

Tutti i nomi, i numeri e le cause sono inventati. Le prove girano con tre configurazioni (bilanciata, «fuga», testi
sensibili automatici) e su una sessione che ha già letto altri atti, come succede con un archivio.
"""
from __future__ import annotations

import re

import pytest

from sosia import Configurazione, Sessione

MODI = {
    "bilanciata": dict(),
    "fuga": dict(modalita="fuga", blocca_fughe=False),
    "sensibili": dict(fuga_sensibili=True),
}

# Atti già letti dalla stessa sessione: persone con particelle (Di, Del, De), maiuscole, nomi che sono parole.
ARCHIVIO = (
    "TRIBUNALE CIVILE\n\nATTO DI CITAZIONE\n\nIl sig. ANTONIO DI MARZIO, nato a Benevento, e la sig.ra Lucia Del Prete, "
    "rappresentati dall'avv. Carla Di Stefano, convengono la sig.ra GIACINTA DE ROSA e il sig. Ottavio Brafumardu.\n",
    "VERBALE DI UDIENZA\n\nÈ presente l'avv. Ermete Truvamozme per DI MARZIO ANTONIO. Il Giudice dott.ssa Drusilla "
    "Pro rinvia. Firmato: Lucia DEL PRETE.\n",
)


def _sessione(modo: str, archivio: bool = True) -> Sessione:
    s = Sessione(Configurazione(seme=11, **MODI[modo]))
    if archivio:
        for atto in ARCHIVIO:
            s.pseudonimizza(atto)
    return s


def _giro(s: Sessione, testo: str) -> str:
    e = s.pseudonimizza(testo)
    assert s.ripristina(e.testo).testo == testo
    return e.testo


def _mancanti(uscita: str, frammenti) -> list:
    return [f for f in frammenti if f not in uscita]


PARAMETRI = [(m, a) for m in MODI for a in (False, True)]
IDS = [f"{m}-{'archivio' if a else 'nuova'}" for m, a in PARAMETRI]


# ---------------------------------------------------------------- A. abbreviazioni giuridiche
ABBREVIAZIONI = [
    "Cass. civ. n. 12589/2001",
    "Cass. civ., Sez. Un.",
    "Cass. Sez. Un. civ.",
    "C. cost.",
    "Corte cost.",
    "Trib.",
    "App.",
    "Presidente Est.",
    "Pres. Rel.",
    "Cron. n.",
    "Rep. n.",
    "R.G. n.",
    "P.Q.M.",
    "Ill.mo",
    "Ecc.ma",
    "Ill.ma",
    "c.p.c.",
    "c.c.",
    "d.lgs.",
    "d.l.",
    "d.P.R.",
    "cfr.",
    "ex art.",
    "co. 2",
    "l. n.",
]

TESTO_A = (
    "TRIBUNALE ORDINARIO\nSEZIONE TERZA CIVILE\n\nIll.mo Tribunale, Ecc.ma Corte, Ill.ma Signoria.\n"
    "Composto da: dott. Glauco Ferramonti Presidente Est.; dott.ssa Anna Brafumardu Pres. Rel.\n"
    "Cron. n. 4410 Rep. n. 2210 R.G. n. 3150/2021.\n"
    "Come insegna Cass. civ. n. 12589/2001 e conferma Cass. civ., Sez. Un., nonché Cass. Sez. Un. civ., "
    "C. cost. e Corte cost., e come deciso da Trib. e App., ex art. 2043 c.c., artt. 112 e 115 c.p.c., "
    "d.lgs. e d.l. e d.P.R. citati, co. 2, l. n. 89, cfr. in senso conforme.\nP.Q.M.\nIl Tribunale accoglie.\n"
)


@pytest.mark.parametrize("modo,archivio", PARAMETRI, ids=IDS)
def test_A_abbreviazioni_giuridiche_intatte(modo, archivio):
    s = _sessione(modo, archivio)
    u = _giro(s, TESTO_A)
    assert _mancanti(u, ABBREVIAZIONI) == []
    for vero in ("Glauco", "Ferramonti", "Brafumardu"):
        assert vero not in u, vero


# ---------------------------------------------------------------- B. parole comuni in maiuscolo e preposizioni
TESTO_B = (
    "REPUBBLICA ITALIANA\nIN NOME DEL POPOLO ITALIANO\nTRIBUNALE DI NAPOLI\nSEZIONE DELLE IMPRESE\n"
    "SENTENZA\nnella causa civile iscritta al n. 3150/2021 R.G. promossa DA\nGIACINTA DE ROSA\nCONTRO\n"
    "ANTONIO DI MARZIO\nOGGETTO: CESSIONE DI CREDITO PRO-SOLVENDO E PRO SOLUTO CON GARANZIA PER I DEBITI DEI SOCI\n"
    "Di talché la domanda va accolta. Del resto, Dalla documentazione emerge il credito. Per tali motivi.\n"
)
PAROLE_B = [
    "IN NOME DEL POPOLO ITALIANO",
    "TRIBUNALE DI ",
    "SEZIONE DELLE IMPRESE",
    "promossa DA\n",
    "CESSIONE DI CREDITO PRO-SOLVENDO E PRO SOLUTO CON GARANZIA PER I DEBITI DEI SOCI",
    "Di talché",
    "Del resto",
    "Dalla documentazione",
    "Per tali motivi",
]


@pytest.mark.parametrize("modo,archivio", PARAMETRI, ids=IDS)
def test_B_preposizioni_e_parole_comuni_in_maiuscolo(modo, archivio):
    s = _sessione(modo, archivio)
    u = _giro(s, TESTO_B)
    assert _mancanti(u, PAROLE_B) == []
    for vero in ("NAPOLI", "Napoli", "GIACINTA", "ROSA", "ANTONIO", "MARZIO"):
        assert vero not in u, vero


# Errori tipici dell'OCR: «Dl» per «DI», «DEl», «lN», spazi in più.
TESTO_B_OCR = (
    "lN NOME DEL POPOLO ITALIANO\nTRIBUNALE Dl NAPOLI\nIN NOME DEl POPOLO ITALIANO\n"
    "CESSIONE Dl CREDITO PRO -SOLVENDO\nDl talché la domanda va accolta.\n"
)
PAROLE_B_OCR = ["lN NOME DEL POPOLO ITALIANO", "TRIBUNALE Dl ", "IN NOME DEl POPOLO ITALIANO",
                "CESSIONE Dl CREDITO PRO -SOLVENDO", "Dl talché"]


@pytest.mark.parametrize("modo,archivio", PARAMETRI, ids=IDS)
def test_B_errori_ocr_delle_preposizioni(modo, archivio):
    s = _sessione(modo, archivio)
    u = _giro(s, TESTO_B_OCR)
    assert _mancanti(u, PAROLE_B_OCR) == []
    assert "NAPOLI" not in u


# ---------------------------------------------------------------- C. riferimenti di legge in ogni forma
LEGGI = [
    "decreto legislativo numero 231 del 2002",
    "decreto legislativo 9 ottobre 2002, n. 231",
    "D.Lgs. n. 231/2002",
    "D.Lgs. 231/02",
    "legge 23 dicembre 1994, n. 724",
    "legge n. 724 del 1994",
    "L. 724/1994",
    "art. 8 quater, comma 2",
    "art. 2697 cod. civ.",
    "decreto del Presidente della Repubblica 29 settembre 1973, n. 600",
    "D.P.R. n. 600/1973",
    "d.l. 18 ottobre 2012 n. 179",
    "legge regionale n. 12 del 2005",
]
TESTO_C = (
    "Il credito è soggetto agli interessi del decreto legislativo numero 231 del 2002, cioè del decreto legislativo "
    "9 ottobre 2002, n. 231 (D.Lgs. n. 231/2002, anche D.Lgs. 231/02). Si applica la legge 23 dicembre 1994, n. 724, "
    "ovvero la legge n. 724 del 1994 (L. 724/1994), e l'art. 8 quater, comma 2, nonché l'art. 2697 cod. civ. "
    "Rileva il decreto del Presidente della Repubblica 29 settembre 1973, n. 600 (D.P.R. n. 600/1973), il "
    "d.l. 18 ottobre 2012 n. 179 e la legge regionale n. 12 del 2005. "
    "Il sig. Ottavio Brafumardu ha notificato l'atto il 14/02/2022.\n"
)


@pytest.mark.parametrize("modo,archivio", PARAMETRI, ids=IDS)
def test_C_riferimenti_di_legge_intatti(modo, archivio):
    s = _sessione(modo, archivio)
    u = _giro(s, TESTO_C)
    assert _mancanti(u, LEGGI) == []
    assert "Brafumardu" not in u and "14/02/2022" not in u     # la persona e la data della causa cambiano


# ---------------------------------------------------------------- D. citazioni di giurisprudenza
CITAZIONI = [
    "Cass. n. 9270 del 18/03/2008",
    "Cass. civ., Sez. 3, n. 9270 del 18/03/2008",
    "Cass., Sez. Un., 11 novembre 2008, n. 26972",
    "Cass. civ. sez. III, 12/05/2015 n. 9600",
    "Cass. civ., sez. VI-1, ord. n. 4355 del 2013",
    "Corte cost. n. 152/2020",
    "Corte di Cassazione, sezione terza, sentenza n. 2870 del 7 febbraio 2013",
    "Cassazione civile sez. lav., 3 marzo 2017, n. 5431",
    "Cons. Stato, sez. IV, 10 gennaio 2019, n. 214",
    "Trib. Milano, 5 aprile 2016, n. 4321",
    "App. Roma, sent. n. 1123/2018",
]
TESTO_D = (
    "Secondo Cass. n. 9270 del 18/03/2008 (Cass. civ., Sez. 3, n. 9270 del 18/03/2008), confermata da "
    "Cass., Sez. Un., 11 novembre 2008, n. 26972 e da Cass. civ. sez. III, 12/05/2015 n. 9600; si veda anche "
    "Cass. civ., sez. VI-1, ord. n. 4355 del 2013 e Corte cost. n. 152/2020. Nello stesso senso "
    "Corte di Cassazione, sezione terza, sentenza n. 2870 del 7 febbraio 2013, Cassazione civile sez. lav., "
    "3 marzo 2017, n. 5431, Cons. Stato, sez. IV, 10 gennaio 2019, n. 214, Trib. Milano, 5 aprile 2016, n. 4321 e "
    "App. Roma, sent. n. 1123/2018.\n"
)


@pytest.mark.parametrize("modo,archivio", PARAMETRI, ids=IDS)
def test_D_citazioni_di_giurisprudenza_intatte(modo, archivio):
    s = _sessione(modo, archivio)
    u = _giro(s, TESTO_D)
    assert _mancanti(u, CITAZIONI) == []


# ---------------------------------------------------------------- E. coerenza in tutto l'archivio
@pytest.mark.parametrize("modo", list(MODI))
def test_E_stessa_citazione_due_volte_stesso_testo(modo):
    s = _sessione(modo)
    a = _giro(s, "In motivazione si richiama Cass. n. 2870/2013, già citata.\n")
    b = _giro(s, "Come ricordato, la sentenza n. 2870/2013 della Cassazione (Cass. n. 2870/2013) è decisiva.\n")
    assert "Cass. n. 2870/2013" in a and "Cass. n. 2870/2013" in b and "n. 2870/2013 della" in b


@pytest.mark.parametrize("modo", list(MODI))
def test_E_stessa_citta_un_solo_finto_in_ogni_forma(modo):
    s = _sessione(modo)
    u = _giro(s, "Il sig. Ottavio Brafumardu abita a Caserta. Tribunale di Caserta, TRIBUNALE DI CASERTA, "
                 "Trib. Caserta, ASL Caserta, Corte d'Appello di Caserta, A.S.L. di Caserta.\n")
    u2 = _giro(s, "Nuovo atto: la sig.ra Anna Brafumardu, residente in CASERTA, si rivolge al Giudice di Pace di Caserta.\n")
    finto = s.valori["CITTA|caserta"]["f"]
    assert "caserta" not in (u + u2).lower()
    assert (u + u2).lower().count(finto.lower()) == 9


@pytest.mark.parametrize("modo", list(MODI))
def test_E_numero_della_nostra_causa_resta_vero_e_coerente(modo):
    s = _sessione(modo)
    u = _giro(s, "Causa iscritta al n. 3150/2021 R.G., Sentenza n. 812/2023 pubbl. il 10/03/2023.\n")
    u2 = _giro(s, "Nel procedimento R.G. n. 3150/2021 (RG 3150/2021) la sentenza n. 812/2023 è appellata.\n")
    # i numeri degli atti restano veri, sempre: lo stesso numero ha la stessa sorte in ogni punto
    assert u.count("3150/2021") == 1 and u.count("812/2023") == 1
    assert u2.count("3150/2021") == 2 and u2.count("812/2023") == 1


# ---------------------------------------------------------------- niente passi indietro sulla protezione
PERSONE = (
    "Il sig. Antonio Di Marzio, l'avv. Carla Di Stefano, la sig.ra Lucia Del Prete, GIACINTA DE ROSA, "
    "DI MARZIO ANTONIO, il dott. Mario Costa, l'avv. Pietro Villa, il Giudice dott. Ottavio Brafumardu e il "
    "Presidente dott.ssa Elvira Pro hanno sottoscritto.\n"
)


@pytest.mark.parametrize("modo,archivio", PARAMETRI, ids=IDS)
def test_persone_con_particelle_restano_sostituite(modo, archivio):
    s = _sessione(modo, archivio)
    u = _giro(s, PERSONE)
    for vero in ("Di Marzio", "DI MARZIO", "Di Stefano", "Del Prete", "DE ROSA", "Costa", "Villa", "Brafumardu",
                 "Elvira Pro", "Antonio", "Carla", "Lucia", "GIACINTA", "Mario", "Pietro", "Ottavio"):
        assert vero not in u, vero


@pytest.mark.parametrize("modo", list(MODI))
def test_E_numero_della_nostra_causa_in_forme_diverse_resta_vero(modo):
    s = _sessione(modo)
    forme = ("Sentenza n. 812/2023", "sentenza n. 812/23", "sentenza n. 812 del 2023", "sentenza n. 812 del 10/03/2023")
    uscite = [_giro(s, f"Il Tribunale, con {f}, ha deciso la causa del sig. Ottavio Brafumardu.\n") for f in forme]
    numeri = [re.search(r"n\. (\d+)", u).group(1) for u in uscite]
    assert numeri == ["812"] * 4, numeri
    assert not any("Brafumardu" in u for u in uscite)


# ---------------------------------------------------------------- con il modello GLiNER (se installato)
def _gliner():
    pytest.importorskip("gliner")
    from pathlib import Path
    import os
    from sosia import ner
    m = Path(os.environ.get("SOSIA_GLINER") or ner.GLINER_PREDEFINITO)
    b = Path(os.environ.get("SOSIA_MDEBERTA") or ner.MDEBERTA_PREDEFINITO)
    if not (m / "pytorch_model.bin").exists() or not (b / "spm.model").exists():
        pytest.skip("modello GLiNER assente")
    return ner.carica("gliner")


@pytest.fixture(scope="module")
def gliner():
    return _gliner()


@pytest.mark.gliner
@pytest.mark.parametrize("testo,frammenti", [(TESTO_A, ABBREVIAZIONI), (TESTO_B, PAROLE_B), (TESTO_B_OCR, PAROLE_B_OCR),
                                             (TESTO_C, LEGGI), (TESTO_D, CITAZIONI)], ids=["A", "B", "B-OCR", "C", "D"])
def test_con_gliner_lessico_giuridico_intatto(gliner, testo, frammenti):
    s = Sessione(Configurazione(seme=11, fuga_sensibili=True), ner=gliner)
    for atto in ARCHIVIO:
        s.pseudonimizza(atto)
    u = _giro(s, testo)
    assert _mancanti(u, frammenti) == []


# ---------------------------------------------------------------- casi trovati con atti inventati scritti a parte
@pytest.mark.parametrize("modo", list(MODI))
def test_sentenza_impugnata_numero_vero_luogo_sostituito(modo):
    s = _sessione(modo)
    t = ("Appello proposto avverso la sentenza del Tribunale di Latina n. 845/2022, depositata il 18/03/2022, e "
         "ricorso avverso la sentenza della Corte d'appello di Napoli n. 3011/2021. Il sig. Ottavio Brafumardu resiste.\n")
    u = _giro(s, t)
    assert "845/2022" in u and "3011/2021" in u and "Latina" not in u and "Brafumardu" not in u


@pytest.mark.parametrize("modo", list(MODI))
def test_citazione_spezzata_dall_ocr_e_formule_di_cortesia(modo):
    s = _sessione(modo)
    t = ("Composta dagli Ill.mi Sigg.ri Magistrati: dott. Glauco Ferramonti. Si veda Cass. civ., sez. III,\n"
         "30/10/2018, n. 27648. Pagato con assegno circolare n. 0306 1127 4418.\n")
    u = _giro(s, t)
    assert "Ill.mi Sigg.ri Magistrati" in u and "Cass. civ., sez. III,\n30/10/2018, n. 27648" in u
    assert "0306 1127 4418" not in u and "Ferramonti" not in u


@pytest.mark.parametrize("modo", list(MODI))
def test_precedente_con_citta_uguale_a_un_finto_torna_intero(modo):
    s = Sessione(Configurazione(seme=3, **MODI[modo]))
    citazioni = ("Trib. Roma, sez. XVI, 10/01/2020, n. 521", "Trib. Palermo, sez. II, 12 gennaio 2019, n. 87",
                 "Corte cost. sent. n. 152 del 2020", "Trib. Milano, 5 aprile 2016, n. 4321")
    for i, citta in enumerate(("Palermo", "Roma", "Milano", "Napoli", "Torino", "Bologna", "Firenze", "Bari")):
        _giro(s, f"Il sig. Ottavio Brafumardu{i}, residente a {citta}, conviene la Fratelli Rossi S.n.c. il 0{i + 1}/03/2020.\n")
    u = _giro(s, "Si richiamano " + "; ".join(citazioni) + ".\n")
    assert _mancanti(u, citazioni) == []


def test_luoghi_e_cognomi_che_sono_parole_restano_sostituiti():
    s = Sessione(Configurazione(seme=3))
    u = _giro(s, "Mamma: a Erba, come sempre. Polizza con agenzia di Malé. Nato a Lodi.\n"
                 "3. DE' MEDICI Maria Grazia - coniuge, nata a Reggio Emilia il 01/12/1962\n")
    for vero in ("Erba", "Malé", "Lodi", "MEDICI", "DE'"):
        assert vero not in u, vero


@pytest.mark.parametrize("modo", list(MODI))
def test_sentenza_raccontata_come_titolo_numero_vero(modo):
    s = _sessione(modo)
    u = _giro(s, "Per il sig. Ottavio Brafumardu, nato a Verona: con sentenza n. 1190/2025 del Tribunale di Verona, "
                 "pubblicata il 16 dicembre 2025, la debitrice è stata condannata.\n")
    assert "Verona" not in u and "1190/2025" in u and "Brafumardu" not in u

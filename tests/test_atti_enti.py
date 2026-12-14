"""Archivi di atti letti con la configurazione di un archivio legale (date="nascita", testi sensibili automatici,
una sola sessione salvata e ricaricata fra un documento e l'altro): enti pubblici e uffici giudiziari, parole degli
uffici e delle relazioni di c.t.u., numeri degli atti. Testi e nomi inventati; OCR sporco compreso."""
import json
import re

import pytest

from sosia import Configurazione, Sessione

INTOCCABILI = dict(intoccabili=("Villa dei Fiori",), schemi_intoccabili=(r"\[fonte:[^\]\n]*\]", r"\[\[pagina \d+\]\]"))


def _s(**k):
    return Sessione(Configurazione(seme=7, date="nascita", fuga_sensibili=True, aziende=False, sanitari="segnala",
                                   **INTOCCABILI, **k))


def _archivio(s, testi):
    """Più documenti nella stessa sessione, con salvataggio e ricarica fra l'uno e l'altro."""
    uscite = []
    for t in testi:
        e = s.pseudonimizza(t)
        assert s.ripristina(e.testo).testo == t
        assert "⟦S" not in e.testo, e.testo
        uscite.append(e.testo)
        s = Sessione.da_dizionario(json.loads(json.dumps(s.a_dizionario())))
    return s, uscite


# ---------------------------------------------------------------- 5. enti pubblici e uffici giudiziari (atti_pubblici)
ENTI = ("Tribunale di Salerno", "TRIBUNALE DI SALERNO", "ASL Salerno", "ASL SALERNO", "ASL SA/1", "Asl Sa/2",
        "ASL Napoli 1 Centro", "Azienda Sanitaria Locale Salerno", "INPS di Salerno", "INAIL sede di Avellino",
        "Agenzia delle Entrate - Direzione Provinciale di Salerno", "Comune di Salerno", "Provincia di Salerno",
        "Regione Campania", "Corte d'Appello di Napoli", "Tribunale di Nocera Inferiore", "ASP di Cosenza",
        "Giudice di Pace di Eboli", "T.A.R. Campania - Salerno", "INPS di SaIerno", "TRlBUNALE Dl SALERNO")
ATTI_ENTI = [
    "Nel ricorso al Tribunale di Salerno, all'udienza, la sentenza e il decreto. TRIBUNALE DI SALERNO, Sezione Lavoro.\n"
    "Il sig. Giuseppe Brafumardu, nato a Salerno il 12/03/1961 e residente in Salerno, via Roma 12, contro la ASL Salerno "
    "(ASL SALERNO, ASL SA/1, Asl Sa/2, ASL Napoli 1 Centro, Azienda Sanitaria Locale Salerno).\n"
    "Sentiti l'INPS di Salerno, l'INAIL sede di Avellino, l'Agenzia delle Entrate - Direzione Provinciale di Salerno, "
    "il Comune di Salerno, la Provincia di Salerno, la Regione Campania e l'ASP di Cosenza.\n",
    "[[pagina 2]]\nAppello alla Corte d'Appello di Napoli; Procura della Repubblica presso il Tribunale di Nocera Inferiore; "
    "Giudice di Pace di Eboli; T.A.R. Campania - Salerno. Il sig. Brafumardu, residente in Salerno, chiede la sentenza.\n",
    "Ricorso, udienza, sentenza. OCR: TRlBUNALE Dl SALERNO e INPS di SaIerno. Salerno, 15/06/2020.\n",
]


def test_enti_pubblici_restano_veri_e_identici_in_tutti_i_documenti():
    s, uscite = _archivio(_s(atti_pubblici=True), ATTI_ENTI)
    u = "\n".join(uscite)
    for ente in ENTI:
        assert ente in u, ente
    # la città di nascita e di residenza di una persona resta un dato: sostituita, con un solo finto
    finta = s.valori["CITTA|salerno"]["f"]
    assert f"nato a {finta} il" in u and f"residente in {finta}, via" in u and f"residente in {finta}, chiede" in u
    assert "nato a Salerno" not in u and "residente in Salerno" not in u and "Brafumardu" not in u


def test_ente_vero_al_ritorno_anche_se_un_altro_luogo_ha_quel_finto():
    s = _s(atti_pubblici=True)
    s.pseudonimizza("Il sig. Ottavio Brafumardu, nato ad Avellino il 3 marzo 1961, ricorre.")
    finta = s.valori["CITTA|avellino"]["f"]
    t = f"Ricorso, udienza e sentenza del Tribunale di {finta}; la ASL {finta} resiste.\n"
    e = s.pseudonimizza(t)
    assert e.testo == t  # l'ente con il suo luogo resta com'è
    assert s.ripristina(e.testo).testo == t


def test_senza_atti_pubblici_la_citta_dell_ufficio_ha_un_solo_finto():
    """Di serie (comportamento di sempre) la città dell'ufficio si sostituisce, ma è la stessa città ovunque: «Salerno»
    da sola, in una relazione letta «a prova di fuga», non diventa più un cognome in un punto e una città in un altro."""
    t = ("RELAZIONE nel ricorso, udienza, sentenza. TRIBUNALE CIVILE DI SALERNO\nnella causa contro AZIENDA SANITARIA "
         "LOCALE SALERNO\nIl C.T.U. Ing. Paolo Brafumardu, iscritto all'Albo del Tribunale di Salerno, con studio in "
         "Salerno (SA).\nSalerno, lì 15/06/2020\n")
    s, (u,) = _archivio(_s(), [t])
    assert "salerno" not in u.lower() and "salerno" not in s.unita
    f = s.valori["CITTA|salerno"]["f"]
    assert u.count(f) + u.count(f.upper()) == 5, u


# ---------------------------------------------------------------- 6. parole degli uffici e delle relazioni di c.t.u.
CTU = ("RELAZIONE DI CONSULENZA TECNICA D'UFFICIO nel ricorso, all'udienza, sentenza del Tribunale.\n"
       "Ill.mo Sig. Giudice Istruttore, On.le Tribunale, Ecc.mo Collegio, G.I. Dott.ssa Drusilla Truvamozme.\n"
       "Il sottoscritto ha sentito la Fimmg, la Snami, la Confcommercio, la Confesercenti, la Coldiretti, la Federfarma, "
       "l'Aiop, la Cgil, la Cisl, il Codacons, la Confartigianato, la Legacoop, l'Ufficio Tecnico Erariale, l'Ufficio del "
       "Genio Civile, la Conservatoria dei Registri Immobiliari, l'Avvocatura Distrettuale, la Ragioneria Territoriale, "
       "l'Ispettorato del Lavoro, la Motorizzazione, la Soprintendenza, l'Arpac, Equitalia e l'Ufficio Scolastico.\n"
       "[[pagina 2]]\nCON OSSERVANZA. CONFCOMMERCIO - CONFESERCENTI - COLDIRETTI - FEDERFARMA - ASSOUTENTI\n"
       "Il Ctu ha esaminato i Libri Contabili. Con Ossequio, Con Perfetta Osservanza, Ossequi, Tanto Dovevasi, Salvis "
       "Iuribus. Si Rimette, Rimettendosi al prudente Apprezzamento. lll.mo G.l., On. le Tribunale, Ill. mo Giudice.\n"
       "Il C.T.U. Ing. Glauco Brafumardu\n")
PAROLE_CTU = ("Fimmg", "Snami", "Confcommercio", "Confesercenti", "Coldiretti", "Federfarma", "Aiop", "Cgil", "Cisl",
              "Codacons", "Confartigianato", "Legacoop", "Erariale", "Genio Civile", "Conservatoria", "Registri Immobiliari",
              "Avvocatura Distrettuale", "Ragioneria Territoriale", "Ispettorato", "Motorizzazione", "Soprintendenza",
              "Arpac", "Equitalia", "Scolastico", "CONFCOMMERCIO - CONFESERCENTI - COLDIRETTI - FEDERFARMA - ASSOUTENTI",
              "Libri Contabili", "Con Ossequio", "Con Perfetta Osservanza", "Ossequi", "Tanto Dovevasi", "Salvis Iuribus",
              "Si Rimette, Rimettendosi", "Apprezzamento", "Ill.mo Sig. Giudice", "On.le Tribunale", "Ecc.mo Collegio",
              "G.I. Dott.ssa", "lll.mo G.l., On. le Tribunale, Ill. mo Giudice")


@pytest.mark.parametrize("atti", [False, True])
def test_uffici_associazioni_appellativi_e_formule_non_sono_cognomi(atti):
    s, (u,) = _archivio(_s(atti_pubblici=atti), [CTU])
    for parola in PAROLE_CTU:
        assert parola in u, parola
    for vero in ("Drusilla", "Truvamozme", "Glauco", "Brafumardu"):
        assert vero not in u, vero


# ---------------------------------------------------------------- 10. numeri degli atti (atti_pubblici)
NUMERI = ("R.G. 5678/2019", "N.R.G. 1234/2020", "RGNR 4567/19 mod. 21", "R.G.N.R. n. 8899/2018", "sentenza n. 2345/2021",
          "Sentenza n. 812/2023", "Rep. n. 3344/2023", "Cron. n. 5566", "DGRC n. 123 del 15/03/2015", "D.G.R.C. n. 456/2016",
          "DGR n. 789 del 2012", "deliberazione n. 1011 del 3 aprile 2003", "Direttore Generale n. 77/2003",
          "Decreto commissariale n. 45 del 2013", "Prot. n. 12345 del 05/06/2019", "Cass. Sez. U, n. 26972 del 2008",
          "R.G. n. 5678/2019-A", "Decreto ingiuntivo n. 3456/2020", "nell'anno 2003", "iscritta al n. 5678/2019",
          "Repertorio n. 1122/2021", "R.G. 5678/2O19", "r.g. 5678 / 2019", "Sentenza n. 2345/2O21", "sentenza n.2345 / 2021",
          "DGRC n. I23 del I5/O3/2015", "N.R.G. 1234 / 2020", "notificato il I2 MAGGlO 2O20", "12 MAGGIO 2020")
ATTI_NUMERI = [
    "TRIBUNALE DI SALERNO - R.G. 5678/2019 - N.R.G. 1234/2020 - RGNR 4567/19 mod. 21 - R.G.N.R. n. 8899/2018\n"
    "Il sig. Giuseppe Brafumardu, nato a Salerno il 12/03/1961, ricorre. Con sentenza n. 2345/2021 il Tribunale ha "
    "accolto. Sentenza n. 812/2023 pubbl. il 10/03/2023, Rep. n. 3344/2023, Cron. n. 5566.\n"
    "Delibera DGRC n. 123 del 15/03/2015; D.G.R.C. n. 456/2016; DGR n. 789 del 2012; deliberazione n. 1011 del 3 aprile "
    "2003. Deliberazione del Direttore Generale n. 77/2003. Decreto commissariale n. 45 del 2013. Prot. n. 12345 del "
    "05/06/2019. Notificato il 12 MAGGIO 2020. Cass. Sez. U, n. 26972 del 2008. R.G. n. 5678/2019-A. Decreto ingiuntivo "
    "n. 3456/2020; nell'anno 2003 la struttura era accreditata.\n",
    "VERBALE DI UDIENZA del 15/10/2020 nella causa iscritta al n. 5678/2019 del Ruolo Generale. È presente l'avv. "
    "Ermete Truvamozme. Repertorio n. 1122/2021.\n",
    "OCR: TRIBUNALE DI SALERNO R.G. 5678/2O19 - r.g. 5678 / 2019. Sentenza n. 2345/2O21; sentenza n.2345 / 2021. Il "
    "sig. Brafumardu, nato il I2/O3/I961. DGRC n. I23 del I5/O3/2015. N.R.G. 1234 / 2020. notificato il I2 MAGGlO 2O20.\n",
]


def test_numeri_degli_atti_restano_identici_anche_con_l_ocr():
    s, uscite = _archivio(_s(atti_pubblici=True), ATTI_NUMERI)
    u = "\n".join(uscite)
    for numero in NUMERI:
        assert numero in u, numero
    assert "12/03/1961" not in u and "I2/O3/I961" not in u  # la data di nascita resta sostituita
    assert "Brafumardu" not in u and "Truvamozme" not in u


# ---------------------------------------------------------------- 10. di serie (senza atti_pubblici): niente danni
def test_numero_della_sentenza_con_gli_spazi_niente_segnaposto():
    s, (u,) = _archivio(_s(), ["Ricorso, udienza. Sentenza n. 1234 / 2021. Sentenza n.1234/2021. r.g. 5678 / 2019 e "
                               "R.G. n.5678/2019.\n"])
    n = re.search(r"Sentenza n\. (\d+) / 2021\. Sentenza n\.(\d+)/2021", u)
    assert n and n.group(1) == n.group(2) == "1234", u  # i numeri degli atti restano veri, sempre
    r = re.search(r"r\.g\. (\d+) / 2019 e R\.G\. n\.(\d+)/2019", u)
    assert r and r.group(1) == r.group(2) == "5678", u


def test_date_e_anni_ocr_restano_veri_e_l_anno_del_ruolo_non_si_sposta():
    t = ("Ricorso, udienza, sentenza. Notificato il I2 MAGGlO 2O20; delibera del I5/O3/2015. R.G. n. 5678/2019-A, "
         "R.G. 5678/2O19 e R.G. 5678/2019. Il sig. Ottavio Brafumardu, nato il 12/03/1961.\n")
    s, (u,) = _archivio(_s(), [t])
    assert "I2 MAGGlO 2O20" in u and "I5/O3/2015" in u
    a, b, c = re.search(r"R\.G\. n\. (\d+)/2019-A, R\.G\. (\d+)/2O19 e R\.G\. (\d+)/2019\.", u).groups()
    assert a == b == c == "5678", u  # i numeri degli atti restano veri, sempre
    assert not re.search(r"[A-Z]\d[A-Z]\d|\d[A-Z]\d\d", u.replace("2O20", "").replace("2O19", "").replace("I5/O3", "")), u


NOTARILE = ("Repertorio N. 12345 Raccolta N. 6789\nATTO DI COMPRAVENDITA\nL'anno duemilaventi, in Cava de' Tirreni, avanti "
            "a me dott. Ottavio Brafumardu, notaio in Cava de' Tirreni, iscritto nel Ruolo del Distretto Notarile di Salerno, "
            "nel ricorso e nella sentenza, è presente il sig. Giuseppe Truvamozme, nato a Cava de' Tirreni (SA) il 12/03/1961, "
            "residente in Cava de' Tirreni, via Roma 12.\nREPERTORIO N. 12345 RACCOLTA N. 6789. Rep. n. 12345, Racc. n. 6789.\n")


@pytest.mark.parametrize("atti", [False, True])
def test_atto_notarile_raccolta_e_comune_composto(atti):
    s, (u,) = _archivio(_s(atti_pubblici=atti), [NOTARILE])
    assert "Repertorio N." in u and "Raccolta N." in u and "REPERTORIO N." in u and "RACCOLTA N." in u
    assert "Tirreni" not in u and "Cava" not in u  # il comune composto si sostituisce intero
    finta = s.valori["CITTA|cava de' tirreni"]["f"]
    assert u.count(finta) == 4, u
    if atti:
        assert "Repertorio N. 12345 Raccolta N. 6789" in u and "Rep. n. 12345, Racc. n. 6789" in u
    else:  # di serie i numeri si sostituiscono, ma con un solo finto per numero
        rep = re.search(r"Repertorio N\. (\d+) Raccolta N\. (\d+)", u).groups()
        assert f"REPERTORIO N. {rep[0]} RACCOLTA N. {rep[1]}. Rep. n. {rep[0]}, Racc. n. {rep[1]}." in u


@pytest.mark.parametrize("atti", [False, True])
def test_repertorio_e_raccolta_identici_in_ogni_grafia(atti):
    t = ("Atto ricevuto, nel ricorso e nella sentenza: Rep. n. 4521, repertorio 4521, Repertorio N. 4521, REP. 4521, "
         "Racc. 789, raccolta n. 789, Raccolta N. 789. Il sig. Ottavio Brafumardu.\n")
    s, (u,) = _archivio(_s(atti_pubblici=atti), [t])
    assert u == t.replace("Ottavio Brafumardu", re.search(r"sig\. (\w+ \w+)\.", u).group(1))
    assert "Brafumardu" not in u


@pytest.mark.parametrize("prima,dopo", [("AB 123 / 2020", "AB123/2020"), ("AB123/2020", "AB 123 / 2020")])
def test_pratica_con_gli_spazi_sostituita_come_quella_senza(prima, dopo):
    t = f"Ricorso, udienza, sentenza. Pratica n. {prima} e pratica n. {dopo} del sig. Ottavio Brafumardu.\n"
    s, (u,) = _archivio(_s(), [t])
    a, b = re.search(r"Pratica n\. (.+?) e pratica n\. (.+?) del", u).groups()
    assert "123" not in a + b and a.replace(" ", "") == b.replace(" ", "") and len(a) == len(prima), u


def test_sezioni_unite_scritte_sez_u_restano_vere():
    t = "Ricorso, udienza. Si veda Cass. Sez. U, n. 26972 del 2008 e Cass., Sez. U., 11 novembre 2008, n. 26972.\n"
    s, (u,) = _archivio(_s(), [t])
    assert u == t

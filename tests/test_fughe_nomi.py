"""Fughe di nomi e altri errori del riconoscimento e della sessione trovati nella caccia agli errori.

Ogni prova controlla che il dato vero non compaia nel testo finto e che il ripristino ridia l'originale.
Tutti i nomi, le date e le targhe sono inventati.
"""
import datetime as dt
import json
import re

import pytest

from sosia import Configurazione, Sessione


def _s(**k):
    return Sessione(Configurazione(seme=1, **k))


def _giro(testo, s=None, **k):
    s = s or _s(**k)
    e = s.pseudonimizza(testo, usa_ner=False)
    assert s.ripristina(e.testo).testo == testo
    return e.testo


def _J(s):
    return json.loads(json.dumps(s.a_dizionario()))


# ------------------------------------------------------------------ lettere dell'Europa orientale
@pytest.mark.parametrize("modo", ["bilanciata", "fuga"])
@pytest.mark.parametrize("testo, veri", [
    ("Il sig. Ştefan Popescu e la sig.ra Ioana Rădulescu.", ["Ştefan", "Popescu", "Ioana", "Rădulescu"]),
    ("Il sig. Tomasz Wiśniewski e il sig. Ivan Petrović.", ["Tomasz", "Wiśniewski", "Petrović"]),
    ("Il sig. Dragoş Munteanu ha firmato.", ["Dragoş", "Munteanu"]),
    ("Il sig. Mehmet Yılmaz ha firmato.", ["Yılmaz"]),
    ("La sig.ra Małgorzata Łęcka ha firmato.", ["Małgorzata", "Łęcka"]),
])
def test_nomi_con_lettere_dell_europa_orientale(modo, testo, veri):
    finto = _giro(testo, modalita=modo)
    for v in veri:
        assert v not in finto, (v, finto)


# ------------------------------------------------------------------ prefiltro e nomi in minuscolo
@pytest.mark.parametrize("testo, vero", [
    ("ciao marco, ci vediamo domani", "marco"),
    ("grazie giulia per tutto", "giulia"),
    ("ho sentito zia carmela ieri sera", "carmela"),
])
def test_nome_in_minuscolo_dopo_un_saluto_non_passa_dal_prefiltro(testo, vero):
    finto = _giro(testo)
    assert vero not in finto


def test_testo_normale_in_minuscolo_resta_pulito():
    s = _s()
    for t in ["ciao, ci vediamo domani", "grazie mille per tutto", "ho sentito la zia ieri sera"]:
        assert s.pseudonimizza(t, usa_ner=False).testo == t


def test_nome_noto_in_minuscolo_in_un_documento_successivo():
    s = _s()
    s.pseudonimizza("Il sig. Mario Rossi ha firmato.", usa_ner=False)
    for t in ["Ho scritto a mario rossi ieri.", "ho scritto a mario rossi ieri"]:
        finto = _giro(t, s)
        assert "mario" not in finto and "rossi" not in finto, finto


def test_parola_nota_in_minuscolo_da_sola_resta_com_e():
    """«rossi» da solo in minuscolo è un colore: il prefiltro lo guarda, ma la sessione non lo sostituisce."""
    s = _s()
    s.pseudonimizza("Il sig. Mario Rossi ha firmato.", usa_ner=False)
    assert s.pseudonimizza("i fiori rossi sono belli", usa_ner=False).testo == "i fiori rossi sono belli"


# ------------------------------------------------------------------ testi lunghi
RIEMPIMENTO = ("questo è un testo di prova che non contiene nessun dato personale e serve solo a fare volume, "
               "ci sono parole comuni come casa lavoro tempo settimana e altre ancora.\n") * 60


@pytest.mark.parametrize("titolo", ["sig.", "dott.", "avv."])
def test_testo_lungo_titolo_non_separato_dal_cognome(titolo):
    t = RIEMPIMENTO + f"Ieri il {titolo} Brafumi ha detto che va bene."
    assert len(t) > 6000
    finto = _giro(t)
    assert "Brafumi" not in finto


# ------------------------------------------------------------------ cognomi che sono parole comuni
@pytest.mark.parametrize("modo", ["bilanciata", "fuga"])
@pytest.mark.parametrize("testo, vero", [
    ("Il sig. Mario Gamba ha firmato.", "Gamba"),
    ("La sig.ra Anna Inglese, residente in Torino.", "Inglese"),
    ("Il dott. Luca Sole ha visitato il paziente.", "Sole"),
    ("Il sig. Paolo Sabato ha firmato.", "Sabato"),
])
def test_cognome_parola_dopo_titolo_e_nome(modo, testo, vero):
    finto = _giro(testo, modalita=modo)
    assert vero not in finto, finto


@pytest.mark.parametrize("testo, veri", [
    ("Ilaria Esposito ha firmato il contratto.", ["Ilaria", "Esposito"]),
    ("Pierpaolo Romano ha firmato il contratto.", ["Pierpaolo", "Romano"]),
    ("L'avv. Rossi difende Ilaria Esposito; Esposito replica.", ["Ilaria", "Esposito"]),
])
def test_nome_e_cognome_parola_a_inizio_frase(testo, veri):
    finto = _giro(testo)
    for v in veri:
        assert v not in finto, (v, finto)


@pytest.mark.parametrize("testo", [
    "Il diritto romano è la base del nostro ordinamento.",
    "Il sole splende. Il Sole sorge a est.",
    "Gli occhi verdi della gatta.",
])
def test_parole_comuni_restano_parole(testo):
    assert _giro(testo) == testo


@pytest.mark.parametrize("modo", ["bilanciata", "fuga"])
def test_parola_lasciata_di_proposito_non_e_una_fuga(modo):
    """La parola comune lasciata com'è («il Sole 24 Ore», «In Fede») non ferma il documento in modalità «fuga»."""
    finto = _giro("Il dott. Mario Sole ha firmato. Il sole splende sul Sole 24 Ore.", modalita=modo)
    assert "Mario" not in finto and "sul Sole 24 Ore." in finto
    finto = _giro("La sig.ra Fede Gallo. In Fede, il dichiarante.", modalita=modo)
    assert "In Fede, il dichiarante." in finto and "Gallo" not in finto


def test_cognome_noto_parola_accanto_a_un_iniziale():
    s = _s()
    t = "Il sig. Luca Verdi ha firmato. Firmato: L. Verdi."
    finto = _giro(t, s)
    assert "Verdi" not in finto, finto
    for t in ["Firmato Verdi L.", "Firmato M.T. Verdi."]:
        finto = _giro(t, s)
        assert "Verdi" not in finto, finto
    s = _s()
    s.pseudonimizza("Il sig. Luca Ferro ha firmato.", usa_ner=False)
    finto = _giro("Firmato: L. Ferro.", s)
    assert "Ferro" not in finto, finto


def test_cognome_parola_noto_non_si_propaga_alle_parole():
    s = _s()
    s.pseudonimizza("Il sig. Luca Ferro ha firmato.", usa_ner=False)
    assert _giro("Il ferro e il legno. Il Ferro battuto.", s) == "Il ferro e il legno. Il Ferro battuto."


# ------------------------------------------------------------------ O'Connor
@pytest.mark.parametrize("modo", ["bilanciata", "fuga"])
@pytest.mark.parametrize("testo, vero", [
    ("La sig.ra Siobhan O'Connor ha firmato.", "Connor"),
    ("Il sig. Kevin O'Brien ha firmato.", "Brien"),
])
def test_cognomi_irlandesi_con_o_apostrofo(modo, testo, vero):
    finto = _giro(testo, modalita=modo)
    assert vero not in finto and "O'" not in finto, finto


# ------------------------------------------------------------------ nomi di battesimo che sono parole
@pytest.mark.parametrize("testo, intatto", [
    ("La sig.ra Fede Gallo. In Fede, il dichiarante.", "In Fede, il dichiarante."),
    ("Il sig. Natale Rossi è venuto. Buon Natale a tutti.", "Buon Natale a tutti."),
    ("Il sig. Natale Rossi è venuto. Buona Pasqua e Buon Natale.", "Buon Natale."),
    ("La sig.ra Fede Gallo dichiara. In fede, Fede Gallo. IN FEDE.", "IN FEDE."),
])
def test_nome_parola_non_si_estende_alle_frasi_comuni(testo, intatto):
    finto = _giro(testo)
    assert intatto in finto, finto
    assert "Gallo" not in finto and "Rossi" not in finto and "Bianchi" not in finto


def test_nome_parola_con_cognome_o_titolo_resta_sostituito():
    s = _s()
    s.pseudonimizza("La sig.ra Fede Gallo ha firmato.", usa_ner=False)
    for t in ["Ho parlato con Fede Gallo.", "La sig.ra Fede è arrivata.", "Cara Fede, ti scrivo."]:
        finto = _giro(t, s)
        assert "Fede" not in finto, finto


# ------------------------------------------------------------------ anni in lettere con elisione
def test_anni_in_lettere_con_elisione():
    from sosia.date import numero_in_lettere
    assert numero_in_lettere(1980) == "millenovecentottanta"
    assert numero_in_lettere(1901) == "millenovecentouno" or numero_in_lettere(1901) == "millenovecentuno"
    assert numero_in_lettere(1988) == "millenovecentottantotto"
    for t, anno in [("nato il dodici marzo millenovecentottanta a Roma", "millenovecentottanta"),
                    ("nato il dodici marzo millenovecentottantacinque a Roma", "millenovecentottantacinque"),
                    ("nato il dodici marzo millenovecentoventotto a Roma", "millenovecentoventotto")]:
        finto = _giro(t)
        assert anno not in finto, finto


def test_anni_in_lettere_forma_piena_ancora_letta():
    finto = _giro("nato il dodici marzo millenovecentoottanta a Roma")
    assert "millenovecentoottanta" not in finto


# ------------------------------------------------------------------ targhe
@pytest.mark.parametrize("testo, vero", [
    ("motociclo targa AB 12345", "12345"),
    ("veicolo targato ab123cd", "ab123cd"),
    ("ciclomotore targa X2B4CD", "X2B4CD"),
    ("vecchia targa MI 5A1234", "5A1234"),
    ("auto targata AB-123-CD in sosta", "123"),
])
def test_targhe_di_moto_ciclomotori_e_in_minuscolo(testo, vero):
    finto = _giro(testo)
    assert vero not in finto, finto


def test_parole_dopo_targa_senza_cifre_restano():
    for t in ["la targa ricordo è sul muro", "la targa commemorativa sul portone", "Targa: provvisoria"]:
        assert _giro(t) == t


# ------------------------------------------------------------------ maiuscole miste
@pytest.mark.parametrize("testo", ["Firma: mario ROSSI", "Firma: MARIO rossi", "Firma: Mario rossi", "Firma: mario Rossi"])
def test_nome_e_cognome_con_maiuscole_diverse(testo):
    s = _s()
    s.pseudonimizza("Il sig. Mario Rossi ha firmato.", usa_ner=False)
    finto = _giro(testo, s)
    assert "mario" not in finto.lower() and "rossi" not in finto.lower(), finto


# ------------------------------------------------------------------ «Rossi, M.»
def test_iniziale_dopo_il_cognome_con_la_virgola():
    s = _s()
    s.pseudonimizza("Il sig. Mario Rossi ha venduto.", usa_ner=False)
    f = s.unita["rossi"]["f"]
    e = s.pseudonimizza("Firmato: Rossi, M.", usa_ner=False)
    assert not e.testo.endswith(", M."), e.testo
    assert s.ripristina(e.testo).testo == "Firmato: Rossi, M."
    ini = re.search(r", ([A-Z])\.$", e.testo).group(1)
    assert s.ripristina(f"{f}, {ini}. ha firmato").testo == "Rossi, M. ha firmato"


# ------------------------------------------------------------------ legge regionale con il nome della regione
@pytest.mark.parametrize("testo", [
    "Ai sensi della legge regionale Veneto n. 12/2005.",
    "Ai sensi della L.R. Lombardia n. 12/2005.",
    "Ai sensi della legge regionale Toscana 3 gennaio 2005, n. 1.",
    "Ai sensi della legge regionale del Veneto n. 12/2005.",
    "Ai sensi della legge della Regione Campania n. 12/2005.",
    "Ai sensi della l.r. Emilia-Romagna 3 gennaio 2005, n. 1.",
])
def test_legge_regionale_con_il_nome_della_regione(testo):
    assert _s().pseudonimizza(testo, usa_ner=False).testo == testo


# ------------------------------------------------------------------ date="nascita"
def test_nascita_finta_riscritta_in_altro_formato_torna_vera():
    M = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre",
         "novembre", "dicembre"]
    s = Sessione(Configurazione(seme=4, date="nascita"))
    e = s.pseudonimizza("Mario Rossi, nato il 12/03/1975, ha firmato il 03/05/2021.", usa_ner=False)
    g, m, a = re.search(r"nato il (\d\d)/(\d\d)/(\d{4})", e.testo).groups()
    for r in [f"nato il {g}/{m}/{a}.", f"nato il {int(g)} {M[int(m) - 1]} {a}.", f"nato il {g}.{m}.{a}.",
              f"nato il {a}-{m}-{g}."]:
        tornato = s.ripristina(r).testo
        assert "1975" in tornato and a not in tornato, (r, tornato)
    # le date che non sono nascite finte restano come sono
    assert s.ripristina("firmato il 03/05/2021.").testo == "firmato il 03/05/2021."


# ------------------------------------------------------------------ unisci()
def test_unisci_conserva_nascite_e_date_vere():
    s = Sessione(Configurazione(seme=7, date="nascita"))
    s.pseudonimizza("Mario Rossi ha firmato.", usa_ner=False)
    a = Sessione.da_dizionario(_J(s))
    b = Sessione.da_dizionario(_J(s))
    coincide = dt.date(1990, 7, 7) + dt.timedelta(days=a.delta)
    tb = f"Anna Neri, nata il 07/07/1990, sposata il {coincide:%d/%m/%Y}."
    eb = b.pseudonimizza(tb, usa_ner=False)
    a.pseudonimizza("Il ricorrente, nato il 12/03/1980, chiede.", usa_ner=False)
    assert a.unisci(_J(b)) == []
    assert "1990-07-07" in a.nascite and "1980-03-12" in a.nascite
    assert "1990-07-07" in a.date_vere and "1980-03-12" in a.date_vere
    ea = a.pseudonimizza("Anna Neri, nata il 07/07/1990.", usa_ner=False)
    assert f"{coincide:%d/%m/%Y}" not in ea.testo
    c = Sessione.da_dizionario(_J(a))
    assert c.ripristina(eb.testo).testo == tb


def test_unisci_segnala_nascite_in_conflitto():
    s = Sessione(Configurazione(seme=7, date="nascita"))
    a = Sessione.da_dizionario(_J(s))
    b = Sessione.da_dizionario(_J(s))
    a.nascite["1990-07-07"] = "1989-01-01"
    b.nascite["1990-07-07"] = "1989-02-02"
    conflitti = a.unisci(_J(b))
    assert {"campo": "nascite", "chiave": "1990-07-07"} in conflitti
    assert a.nascite["1990-07-07"] == "1989-02-02"

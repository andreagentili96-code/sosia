"""Errori sulle date: marcatori con date vere, date protette senza spostamento, ritorno identico delle date relative,
contesto della data di nascita, forme scritte in più modi. Solo dati inventati."""
import datetime as dt
import json
import re

import pytest

from sosia import Configurazione, Sessione
from sosia.date import MESI

NOME = "Il sig. Ottavio Brafumardu"


def _giro(s, testo):
    e = s.pseudonimizza(testo)
    assert s.ripristina(e.testo).testo == testo
    return e.testo


def _anni(nascita, oggi):
    return oggi.year - nascita.year - ((oggi.month, oggi.day) < (nascita.month, nascita.day))


# 1. Marcatori sulle date vere: nessuno spostamento da annullare -------------------------------------------------
@pytest.mark.parametrize("modo", ["nascita", False])
def test_marcatori_su_date_vere(modo):
    s = Sessione(Configurazione(date=modo))
    t = f"{NOME}, nato il 12/05/1961, ha ricevuto la notifica il 03/04/2026.\n"
    u = _giro(s, t)
    assert "03/04/2026" in u
    nascita = re.search(r"nato il (\d\d/\d\d/\d{4})", u).group(1)
    oggi = dt.date.today()
    r = s.ripristina(f"Scade il ⟦TERMINE:03/04/2026; +30 giorni⟧. Età: ⟦ETA:{nascita}⟧. Giorni: ⟦GIORNI:03/04/2026⟧.").testo
    assert "Scade il 03/05/2026." in r
    assert f"Età: {_anni(dt.date(1961, 5, 12), oggi)} anni." in r
    g = (dt.date(2026, 4, 3) - oggi).days
    attesi = "oggi" if g == 0 else f"tra {g} giorn" if g > 0 else f"{-g} giorn"
    assert f"Giorni: {attesi}" in r


# 2. date=False: le date si riconoscono (non sono telefoni) ma non si spostano --------------------------------------
@pytest.mark.parametrize("t", ["La notifica è avvenuta il 03/04/2026.", "Udienza del 14/03/2026 ore 10.",
                               f"{NOME} ha ricevuto la notifica il 03/04/2026.\n"])
def test_date_false_le_date_restano_vere(t):
    s = Sessione(Configurazione(date=False))
    u = _giro(s, t)
    assert re.search(r"03/04/2026|14/03/2026", u)
    assert "Brafumardu" not in u


# 3. Ritorno identico delle date relative senza dati personali ----------------------------------------------------
RELATIVE = ["Il 2 u.s.", "Entro il 15 p.v.", "Entro il 30 c.m.", "Il 10 corr. ho scritto.", "Il 3 del mese scorso.",
            "Ci vediamo lunedì 14.", "See you on the 3rd of next month."]


@pytest.mark.parametrize("modo", [True, "nascita", False])
@pytest.mark.parametrize("t", RELATIVE)
def test_date_relative_tornano_identiche(modo, t):
    s = Sessione(Configurazione(date=modo))
    _giro(s, t)
    s2 = Sessione(Configurazione(date=modo))
    _giro(s2, f"{NOME} ha firmato il 14/03/2026 a Latina.\n")
    _giro(s2, t)


# 4. Ripristino delle date relative scritte dal modello: il riferimento è l'oggi fittizio ---------------------------
@pytest.mark.parametrize("frase,giorno,mesi", [("Ci vediamo il 15 p.v.", 15, 1), ("La lettera del 3 u.s.", 3, -1)])
def test_relative_del_modello_rispetto_a_oggi_fittizio(frase, giorno, mesi):
    s = Sessione(Configurazione(seme=3))
    _giro(s, f"{NOME} ha firmato a Latina.\n")
    f = s.oggi_fittizio()
    y, m = divmod(f.year * 12 + f.month - 1 + mesi, 12)
    vera = dt.date(y, m + 1, giorno) - dt.timedelta(days=s.delta)
    r = s.ripristina(frase).testo
    assert re.search(r"\d+", r).group(0) == str(vera.day), (r, vera)


# 5. La parola «nato» vale solo per la prima data che la segue ------------------------------------------------------
NASCITA_E_ALTRO = [("Data di nascita: 14/03/1961. Data visita: 03/04/2026.", "14/03/1961", "03/04/2026"),
                   (f"{NOME}, nato il 14/03/1961, coniugato il 14/03/1990.", "14/03/1961", "14/03/1990"),
                   ("Patient Ottavio Brafumardu, DOB 03/14/1961, seen 04/03/2026.", "03/14/1961", "04/03/2026"),
                   (f"{NOME}, classe 1961, ha firmato il 03/04/2026.", None, "03/04/2026")]


@pytest.mark.parametrize("t,nascita,altra", NASCITA_E_ALTRO)
def test_nascita_governa_solo_la_prima_data(t, nascita, altra):
    s = Sessione(Configurazione(date="nascita"))
    u = _giro(s, t + "\n")
    assert altra in u
    if nascita:
        assert nascita not in u
    s = Sessione(Configurazione())  # di serie: l'età solo accanto alla data di nascita
    u = _giro(s, t + "\n")
    assert len(re.findall(r"\[(?:età|age) ", u)) == (1 if nascita else 0), u


# 6. Forme comuni della data di nascita --------------------------------------------------------------------------
@pytest.mark.parametrize("frase,vera", [
    ("Ottavio Brafumardu (n. il 14/03/1961) ha firmato.", "14/03/1961"),
    ("Ottavio Brafumardu, D.N. 14/03/1961, ricoverato.", "14/03/1961"),
    ("Brafumardu Ottavio, n. a Roma il 14/03/1961.", "14/03/1961"),
    ("Ottavio Brafumardu, nato a San Giovanni in Persiceto (BO) il 14/03/1961, residente a Bologna.", "14/03/1961"),
    ("Ottavio Brafumardu, nato a Reggio nell'Emilia il giorno 14/03/1961, residente a Bologna.", "14/03/1961"),
    ("Ottavio Brafumardu, nato il 14 marzo del 1961 a Roma.", "14 marzo del 1961"),
    ("Ottavio Brafumardu, nato il 14 marzo dell'anno 1961 a Roma.", "14 marzo dell'anno 1961"),
])
def test_forme_della_data_di_nascita(frase, vera):
    s = Sessione(Configurazione(date="nascita"))
    u = _giro(s, frase + "\n")
    assert vera not in u and "1961" not in u, u


# 7. «D mese del YYYY» è una data sola ---------------------------------------------------------------------------
@pytest.mark.parametrize("vera,forma", [(dt.date(2025, 12, 30), "30 dicembre del 2025"),
                                       (dt.date(2024, 2, 29), "29 febbraio del 2024"),
                                       (dt.date(2026, 3, 14), "14 marzo dell'anno 2026")])
def test_giorno_mese_del_anno(vera, forma):
    s = Sessione(Configurazione(seme=3))
    u = _giro(s, f"{NOME} ha depositato il ricorso il {forma} presso la cancelleria.\n")
    f = vera + dt.timedelta(days=s.delta)
    legame = " dell'anno " if "dell'anno" in forma else " del "
    assert f"il {f.day} {MESI[f.month - 1]}{legame}{f.year} presso" in u, u


# 8. La data della nostra sentenza segue lo spostamento come il suo numero ------------------------------------------
def test_data_della_nostra_sentenza_si_sposta():
    s = Sessione(Configurazione(seme=3))
    t = f"{NOME} impugna. Sentenza n. 1234/2026 del Tribunale di Roma del 14 marzo 2026.\n"
    u = _giro(s, t)
    f = dt.date(2026, 3, 14) + dt.timedelta(days=s.delta)
    assert "1234/2026" in u and "14 marzo 2026" not in u  # il numero dell'atto resta vero, la data si sposta
    assert f"{f.day} {MESI[f.month - 1]} {f.year}" in u, u


def test_precedente_resta_vero():
    s = Sessione(Configurazione(seme=3))
    t = f"{NOME} cita Cass. civ., sez. III, 14 marzo 2016, n. 1234, e ha firmato il 20/03/2026.\n"
    u = _giro(s, t)
    assert "14 marzo 2016, n. 1234" in u and "20/03/2026" not in u


# 9. Due grafie della stessa data: due forme finte diverse, nessun segnaposto ----------------------------------------
@pytest.mark.parametrize("t", ["Il ricorso del 14/3/2026 e quello del 14/03/2026.",
                               "Il ricorso del 14/03/2026 e quello del 14/3/2026.",
                               "Il 5/3/2026 e il 05/03/2026.",
                               f"{NOME} verrà il 28 febbraio e il 29 febbraio."])
def test_grafie_diverse_della_stessa_data(t):
    s = Sessione(Configurazione(seme=3))
    u = _giro(s, t + "\n")
    assert "⟦S" not in u, u


# 10. Forme parziali o insolite ---------------------------------------------------------------------------------
@pytest.mark.parametrize("forma,attesa", [
    ("il giorno 14 del mese di marzo 2026", lambda f: f"il giorno {f.day} del mese di {MESI[f.month - 1]} {f.year}"),
    ("il 14 III 2026", lambda f: f"il {f.day} {_romano(f.month)} {f.year}"),
    ("il 14.III.2026", lambda f: f"il {f.day}.{_romano(f.month)}.{f.year}"),
])
def test_forme_parziali(forma, attesa):
    s = Sessione(Configurazione(seme=3))
    u = _giro(s, f"{NOME} ha firmato {forma}.\n")
    f = dt.date(2026, 3, 14) + dt.timedelta(days=s.delta)
    assert attesa(f) in u, u


def _romano(m):
    return ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII"][m - 1]


def test_intervallo_numerico():
    s = Sessione(Configurazione(seme=3))
    u = _giro(s, f"{NOME}: ferie 3-5/03/2026.\n")
    a, b = (dt.date(2026, 3, g) + dt.timedelta(days=s.delta) for g in (3, 5))
    assert a.month == b.month  # con questo seme il mese finto è lo stesso
    assert f"ferie {a.day}-{b.day:02d}/{b.month:02d}/{b.year}." in u, u


# 11. date="nascita": una data finta di nascita non coincide con una data vera vista in un altro testo ---------------
def test_nascita_finta_non_coincide_con_data_vera():
    s = Sessione(Configurazione(seme=5, date="nascita"))
    vera = dt.date(2016, 9, 14)
    nascita = vera - dt.timedelta(days=s.delta)  # spostata, darebbe proprio la data vera dell'altro testo
    t1 = f"{NOME} è stato dimesso il {vera:%d/%m/%Y}.\n"
    t2 = f"Il sig. Corrado Zarcolini, nato il {nascita:%d/%m/%Y}, è stato ricoverato il 03/04/2026.\n"
    t3 = f"Il sig. Arnaldo Pelavecchi, dimesso il {vera:%d/%m/%Y}, è nato il {nascita:%d/%m/%Y}.\n"
    coppie = [(t, s.pseudonimizza(t).testo) for t in (t1, t2, t3)]
    s2 = Sessione.da_dizionario(json.loads(json.dumps(s.a_dizionario())))
    for t, u in coppie:
        assert s.ripristina(u).testo == t
        assert s2.ripristina(u).testo == t
        assert "⟦S" not in u, u
    assert f"{nascita:%d/%m/%Y}" not in coppie[1][1]
    t4 = f"Il sig. Ubaldo Quattrinelli, nato il {nascita:%d/%m/%Y}.\n"  # stessa data di nascita: stessa forma finta
    assert s2.pseudonimizza(t4).testo.split("nato il ")[1] == coppie[1][1].split("nato il ")[1].split(",")[0] + ".\n"

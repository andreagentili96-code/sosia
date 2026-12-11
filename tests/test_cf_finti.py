"""Codici fiscali particolari: Sosia deve sempre produrre un finto valido e coerente, mai fermarsi e mai lasciare il
vero. Solo dati inventati (le persone e i codici qui sotto non esistono)."""
import json

import pytest

from sosia import Configurazione, Sessione
from sosia import validatori as V

MODI = {"bilanciata": {}, "fuga": {"modalita": "fuga", "blocca_fughe": False}, "sensibili": {"fuga_sensibili": True},
        "nascita": {"date": "nascita"}}


def _cf(cognome, nome, anno, mese, giorno, sesso, comune):
    import datetime as dt
    return V.genera_cf(cognome, nome, dt.date(anno, mese, giorno), sesso, comune)


def _omocodico(cf: str, quante: int) -> str:
    """Sostituisce le ultime `quante` cifre con le lettere dell'omocodia e ricalcola il controllo."""
    s = list(cf[:15])
    posti = [i for i in (14, 13, 12, 10, 9, 7, 6) if s[i].isdigit()][:quante]
    for i in posti:
        s[i] = V.OMOCODIA[int(s[i])]
    primi = "".join(s)
    return primi + V.controllo_cf(primi)


def _controllo_errato(cf: str) -> str:
    return cf[:15] + ("A" if cf[15] != "A" else "B")


BASE = _cf("Zampetti", "Elvio", 1961, 3, 14, "M", "H501")


def _varianti():
    return {
        "vero": BASE,
        "omocodico_1": _omocodico(BASE, 1),
        "omocodico_3": _omocodico(BASE, 3),
        "omocodico_7": _omocodico(BASE, 7),
        "controllo_errato": _controllo_errato(BASE),
        "comune_inesistente": (lambda p: p + V.controllo_cf(p))(BASE[:11] + "Z999"),
        "comune_inesistente_controllo_errato": _controllo_errato((lambda p: p + V.controllo_cf(p))(BASE[:11] + "Z999")),
        "data_impossibile": (lambda p: p + V.controllo_cf(p))(BASE[:9] + "75" + BASE[11:15]),  # giorno 75
    }


def _giro(s, t):
    e = s.pseudonimizza(t, usa_ner=False)
    assert s.ripristina(e.testo).testo == t
    return e


@pytest.mark.parametrize("modo", list(MODI))
def test_tutte_le_varianti_della_stessa_persona_nella_stessa_sessione(modo):
    s = Sessione(Configurazione(seme=3, **MODI[modo]))
    _giro(s, "Il sig. Elvio Zampetti, nato a Roma il 14/03/1961.")
    finti = {}
    for nome, cf in _varianti().items():
        t = f"Documento {nome}: Elvio Zampetti, C.F. {cf}, residente a Roma."
        e = _giro(s, t)
        assert cf not in e.testo, nome
        trovati = [x for x in e.sostituzioni if x[3] == "CF"]
        assert trovati, (nome, e.testo)
        finti[nome] = trovati[0][2]
    assert len(set(finti.values())) == len(finti)        # valori veri diversi, finti diversi
    for nome, f in finti.items():
        assert V.RE_CF.fullmatch(f), (nome, f)
        assert V.cf_valido(f), (nome, f)                 # sempre un codice valido, anche dal vero sbagliato


@pytest.mark.parametrize("modo", list(MODI))
def test_stesso_vero_stesso_finto_in_molti_testi_e_dopo_la_riapertura(modo):
    s = Sessione(Configurazione(seme=5, **MODI[modo]))
    v = _varianti()
    visti = {}
    for giro in range(15):
        for nome, cf in v.items():
            e = _giro(s, f"Pratica {giro}-{nome}: la sig.ra Anna Zampetti consegna il C.F. {cf}.")
            f = [x[2] for x in e.sostituzioni if x[3] == "CF"]
            assert f and cf not in e.testo
            assert visti.setdefault(nome, f[0]) == f[0]
    s2 = Sessione.da_dizionario(json.loads(json.dumps(s.a_dizionario())))
    for nome, cf in v.items():
        e = s2.pseudonimizza(f"Riepilogo: C.F. {cf}.", usa_ner=False)
        assert visti[nome] in e.testo and cf not in e.testo


@pytest.mark.parametrize("cf", [
    "12345678901",       # codice fiscale provvisorio numerico (11 cifre)
    "80012345678",
])
def test_codice_provvisorio_numerico(cf):
    s = Sessione(Configurazione(seme=3))
    e = _giro(s, f"Codice fiscale {cf} del richiedente Elvio Zampetti.")
    assert cf not in e.testo


def test_molte_persone_con_lo_stesso_nome_e_data():
    """Cento codici veri della stessa persona e data (comuni diversi, omocodie): nessun errore, finti tutti diversi."""
    s = Sessione(Configurazione(seme=7))
    comuni = ["H501", "F205", "L219", "A944", "G273", "D612", "C351", "L736", "B354", "E506"]
    finti = set()
    for c in comuni:
        base = _cf("Zampetti", "Elvio", 1961, 3, 14, "M", c)
        for q in range(0, 8):
            cf = _omocodico(base, q) if q else base
            e = _giro(s, f"Elvio Zampetti, C.F. {cf}.")
            f = [x[2] for x in e.sostituzioni if x[3] == "CF"]
            assert f and cf not in e.testo
            finti.add(f[0])
    assert len(finti) == len(comuni) * 8

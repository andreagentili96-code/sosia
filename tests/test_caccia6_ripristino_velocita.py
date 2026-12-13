"""Ripristino di pezzi di dati finti riscritti dal modello (il CAP da solo, la parte locale di un'e-mail con un altro
dominio) e tempi su testi lunghi in una riga sola (testo estratto da PDF senza a capo). Tutti i dati sono inventati."""
from __future__ import annotations

import random
import re
import time

from sosia import Configurazione, Sessione
from sosia import date as D
from sosia import riconoscitori as R

RIFERIMENTO_DI_LEGGE = (
    r"(?i)\b(?:d\.?\s?lgs\.?|d\.?\s?l\.?|d\.?\s?p\.?\s?r\.?|d\.?\s?p\.?\s?c\.?\s?m\.?|d\.?\s?m\.?|l\.?\s?r\.?|l\.|"
    r"legge(?:\s+regionale)?|decreto(?:\s+legislativo|[- ]legge|\s+ministeriale)?|regolamento\s+\(?UE\)?)"
    r"\s*(?:n\.?\s*)?\d{1,4}\s*(?:/|\s+del\s+(?:\d{1,2}[./]\d{1,2}[./])?)\s*\d{2,4}\b")


def sessione(**kw) -> Sessione:
    cfg = dict(seme=7, date="nascita", fuga_sensibili=True, aziende=False, sanitari="segnala", atti_pubblici=True,
               intoccabili=("Villa dei Fiori",),
               schemi_intoccabili=(r"\[fonte:[^\]\n]*\]", r"\[\[pagina \d+\]\]", RIFERIMENTO_DI_LEGGE))
    cfg.update(kw)
    return Sessione(Configurazione(**cfg))


_TESTO = "Il sig. Mario Rossi abita in via Toledo 45, 80134 Napoli. Email: mario.rossi@gmail.com"


def _finti(s: Sessione) -> tuple[str, str, str]:
    f = s.pseudonimizza(_TESTO).testo
    m = re.search(r"(\d{5}) (\w+)\. Email: (\S+)@", f)
    return m.group(1), m.group(2), m.group(3)


def test_cap_finto_da_solo_dopo_la_parola_cap_torna_vero():
    s = sessione()
    cap, citta, _ = _finti(s)
    assert cap != "80134"
    assert s.ripristina(f"CAP {cap}").testo == "CAP 80134"
    assert s.ripristina(f"{citta} (CAP {cap})").testo == "Napoli (CAP 80134)"
    assert s.ripristina(f"il CAP è {cap}.").testo == "il CAP è 80134."


def test_cap_finto_da_solo_senza_la_parola_cap_si_segnala():
    s = sessione()
    cap, _, _ = _finti(s)
    e = s.ripristina(f"Il numero {cap} compare nella risposta.")
    assert cap in e.testo
    assert any(x["testo"] == cap for x in e.incerti)


def test_parte_locale_dell_email_finta_con_un_altro_dominio_torna_intera():
    s = sessione()
    _, _, locale = _finti(s)
    assert s.ripristina(f"{locale}@libero.it").testo == "mario.rossi@libero.it"
    assert s.ripristina(f"{locale} at gmail.com").testo == "mario.rossi at gmail.com"
    assert s.ripristina(f"l'indirizzo {locale} su gmail").testo == "l'indirizzo mario.rossi su gmail"
    assert s.ripristina(f"<{locale}@gmail.com>").testo == "<mario.rossi@gmail.com>"


def test_numeri_e_parole_che_non_sono_cap_o_email_finte_restano():
    s = sessione()
    _finti(s)
    t = "Importo 12345 euro, CAP 00100, scrivere a info.ufficio@esempio.it"
    assert s.ripristina(t).testo == t


def _tempo(f, testo: str) -> float:
    migliore = float("inf")
    for _ in range(2):
        a = time.perf_counter()
        f(testo)
        migliore = min(migliore, time.perf_counter() - a)
    return migliore


def _verbale(sep: str, n: int = 1500) -> str:
    rng = random.Random(4)
    nomi = ["ANNA", "MARCO", "GIULIA", "PAOLO", "ELENA", "LUCA"]
    cognomi = ["BRAMBILLA", "FERRANTE", "COLOMBARI", "DE SANTIS", "MARINELLI", "ZANETTI"]
    citta = ["Bergamo", "Pescara", "Modena", "Lecce"]
    return sep.join(f"Presente {rng.choice(nomi)} {rng.choice(cognomi)} per l'unità {rng.randint(1, 90)}, "
                    f"{rng.choice(citta)}, {rng.randint(1, 28)} marzo 20{rng.randint(10, 25)} quota millesimale "
                    f"{rng.randint(10, 99)},{rng.randint(10, 99)}." for _ in range(n))


def test_date_in_un_verbale_su_una_riga_sola_non_quadratiche():
    """Verbale con molte date «Città, 3 marzo 2020» su una riga sola (testo estratto da PDF senza a capo): ogni data
    rileggeva tutta la riga che la precede per capire se fosse la data della lettera."""
    a_capo, riga = _tempo(D.trova_date, _verbale("\n")), _tempo(D.trova_date, _verbale(" "))
    assert riga < 3 * a_capo + 0.5, f"a capo {a_capo:.2f} s, su una riga {riga:.2f} s"


def test_nomi_in_maiuscolo_su_una_riga_sola_non_quadratici():
    """Nomi in maiuscolo su una riga sola: ogni nome riesaminava tutta la riga per capire se fosse un titolo."""
    a_capo = _tempo(R.candidati_persone, _verbale("\n"))
    riga = _tempo(R.candidati_persone, _verbale(" "))
    assert riga < 3 * a_capo + 0.5, f"a capo {a_capo:.2f} s, su una riga {riga:.2f} s"


def test_data_della_lettera_su_una_riga_lunga_uguale_all_espressione():
    """La ricerca della data della lettera guarda solo la fine della riga: stesso risultato di RE_DATA_LETTERA su righe
    lunghe con la parola chiave vicina o lontana dalla fine."""
    rng = random.Random(8)
    pezzi = ["Roma", ",", " ", "  ", "\t", "data", "Data:", "lì", " il", "parola", "Bergamo,", "firmato", "|", "x" * 60,
             "Letto, approvato e sottoscritto a Lecce", "  Modena, ", "12", "marzo"]
    for _ in range(3000):
        riga = "".join(rng.choice(pezzi) for _ in range(rng.randint(0, 80)))
        assert D._data_lettera(riga) == bool(D.RE_DATA_LETTERA.search(riga)), repr(riga)

"""Accelerazioni che non cambiano nessuna uscita: ogni scorciatoia si confronta con il calcolo di prima.

Le prove sul tempo hanno margini larghi: devono fallire solo se torna un andamento quadratico, non su una macchina lenta.
Tutti i dati sono inventati.
"""
import random
import time

from sosia import date as D


def _intervalli(rng: random.Random, n: int, sep: str) -> str:
    return sep.join(f"Udienze {rng.randint(1, 9)}-{rng.randint(10, 28)}/{rng.randint(1, 12):02d}/20{rng.randint(10, 29)}"
                    f"{rng.choice(['.', '/', '-1', '', '.5'])}" for _ in range(n))


def test_intervalli_di_date_su_una_riga_non_quadratico():
    """3000 intervalli «3-15/03/2020» su una riga sola (testo estratto da PDF) contro gli stessi a capo: prima la riga
    unica costava decine di volte di più (ogni data rileggeva tutta la riga che la precede), ora quasi uguale."""
    def tempo(sep: str) -> float:
        testo = _intervalli(random.Random(3), 3000, sep)
        migliore = float("inf")
        for _ in range(2):
            a = time.perf_counter()
            D.trova_date(testo)
            migliore = min(migliore, time.perf_counter() - a)
        return migliore

    a_capo, riga = tempo("\n"), tempo(" ")
    assert riga < 4 * a_capo + 1.0, f"a capo {a_capo:.2f} s, su una riga {riga:.2f} s"


_PEZZI = ["Roma", "Milano", ",", ", ", ",\t", " lì", " li", " lì'", " lì’", " LÌ", " addì", " il", " on", " IL", ":", ": ",
          "  ", "\t", " ", "\r", "\xa0", "\x1c", "ſ", "İ", "data", "Data", "DATE", "dated", "stampa", "emessa", "rilasciato",
          "issued", "printed", "presentata", "sottoscritto", "sottoscritto in Roma", "pubblicato", "firmato", "redatta",
          "signed", "filed", "submitted", "sent", "Letto, approvato e sottoscritto a Napoli", "|", "-", "–", "x" * 25,
          "parola", "Via Verdi 3", "n.", "12", "del", "Fatto"]


def test_intestazione_data_uguale_all_espressione():
    """_data_lettera(riga) salta la ricerca quando la fine della riga non può corrispondere: il risultato deve essere
    sempre quello di RE_DATA_LETTERA.search, anche con spazi strani, maiuscole Unicode e parole chiave lontane."""
    rng = random.Random(11)
    for _ in range(40000):
        riga = "".join(rng.choice(_PEZZI) for _ in range(rng.randint(0, 9)))
        assert D._data_lettera(riga) == bool(D.RE_DATA_LETTERA.search(riga)), repr(riga)


def test_seconda_data_di_un_intervallo_uguale_al_resto_del_testo():
    """La seconda data di «3-5/03/2026» si legge in una finestra corta: stesso risultato che leggendo tutto il resto."""
    rng = random.Random(5)
    testo = _intervalli(rng, 2000, " ") + " " + " ".join(
        f"{rng.randint(0, 39)}{rng.choice('-–')}{rng.choice(['', ' '])}{rng.randint(0, 39)}{rng.choice('/.')}"
        f"{rng.randint(0, 19)}{rng.choice('/.')}{rng.choice(['20', '19', ''])}{rng.randint(0, 99):02d}"
        f"{rng.choice(['', '.5', '/', 'x', '-1', '.', ' ', '/7'])}" for _ in range(3000))
    n = 0
    for m in D.RE_INTERVALLO_NUMERICO.finditer(testo):
        lungo, corto = D.RE_NUMERICA.match(testo[m.end():]), D._seconda_data(testo, m.end())
        assert (lungo and (lungo.span(), lungo.groupdict())) == (corto and (corto.span(), corto.groupdict()))
        n += 1
    assert n > 1000

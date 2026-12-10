"""Termini calcolati in locale sul calendario vero: ⟦TERMINE:15/07/2025; +30 giorni; feriale⟧.

Lo spostamento Δ conserva gli intervalli in giorni e i giorni della settimana, ma non la lunghezza dei mesi, gli anni
bisestili, i festivi né agosto: un termine «a sei mesi» calcolato sulle date finte torna sbagliato. Qui il conto si fa
dopo il ripristino della data di partenza. Regole italiane:
- mesi e anni si contano secondo il calendario comune; se manca il giorno vale l'ultimo del mese (art. 2963 c.c.);
- «processuale»: se la scadenza cade di sabato, domenica o in un festivo nazionale slitta al primo giorno utile
  (art. 155 c.p.c.); nei termini a ritroso si anticipa;
- «feriale»: come «processuale», più la sospensione feriale (legge 742/1969): 1-31 agosto, fino al 2014
  1 agosto - 15 settembre.
Non gestiti: santo patrono, sospensioni straordinarie, materie escluse dalla sospensione (le valuta chi legge)."""
from __future__ import annotations

import calendar
import datetime as dt
import re

GIORNO = dt.timedelta(days=1)
FISSI = {(1, 1), (1, 6), (4, 25), (5, 1), (6, 2), (8, 15), (11, 1), (12, 8), (12, 25), (12, 26)}
RE_TERMINE = re.compile(r"\s*(?P<segno>[+\-−])\s*(?P<n>\d{1,4})\s*(?P<u>giorn[oi]|mes[ei]|ann[oi])\s*(?:;\s*(?P<regola>processuale|feriale)\s*)?", re.I)


def _pasqua(a: int) -> dt.date:
    b, c, d = a % 19, a // 100, a % 100
    h = (19 * b + c - c // 4 - (c - (c + 8) // 25 + 1) // 3 + 15) % 30
    i = (32 + 2 * (c % 4) + 2 * (d // 4) - h - d % 4) % 7
    x = h + i - 7 * ((b + 11 * h + 22 * i) // 451) + 114
    return dt.date(a, x // 31, x % 31 + 1)


def non_utile(d: dt.date) -> bool:
    return (d.weekday() >= 5 or (d.month, d.day) in FISSI or d == _pasqua(d.year) + GIORNO
            or (d.year >= 2026 and (d.month, d.day) == (10, 4)))  # san Francesco, festa nazionale dal 2026


def _fine_sospensione(anno: int) -> dt.date:
    return dt.date(anno, 8, 31) if anno >= 2015 else dt.date(anno, 9, 15)


def _sospeso(d: dt.date) -> bool:
    return dt.date(d.year, 8, 1) <= d <= _fine_sospensione(d.year)


def _piu_mesi(d: dt.date, n: int) -> dt.date:
    y, m = divmod(d.year * 12 + d.month - 1 + n, 12)
    return dt.date(y, m + 1, min(d.day, calendar.monthrange(y, m + 1)[1]))


def calcola(partenza: dt.date, termine: str) -> dt.date | None:
    """Scadenza del termine, oppure None se è illeggibile o se il conteggio è discusso (va fatto a mano)."""
    m = RE_TERMINE.fullmatch(termine)
    if not m:
        return None
    n, verso = int(m["n"]), 1 if m["segno"] == "+" else -1
    unita, regola = m["u"].lower()[:3], (m["regola"] or "").lower()
    try:
        if unita == "gio":
            d = partenza
            if regola != "feriale":
                d += verso * n * GIORNO
            else:
                while n:
                    d += verso * GIORNO
                    n -= not _sospeso(d)
        else:
            d = _piu_mesi(partenza, verso * n * (12 if unita == "ann" else 1))
            if regola == "feriale":
                if verso < 0 or _sospeso(partenza):
                    return None
                anno = partenza.year
                while anno <= d.year:  # ogni sospensione attraversata allunga il termine della sua durata
                    inizio = dt.date(anno, 8, 1)
                    if partenza < inizio <= d:
                        d += _fine_sospensione(anno) - inizio + GIORNO
                    anno += 1
        while regola and non_utile(d):
            d += verso * GIORNO
        return d
    except (ValueError, OverflowError):
        return None

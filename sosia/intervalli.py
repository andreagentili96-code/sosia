"""Insieme di intervalli [a, b) senza sovrapposizioni, con verifica in tempo logaritmico (0.5.0: PDF lunghi)."""
from __future__ import annotations

from bisect import bisect_right


class Intervalli:
    __slots__ = ("inizi", "fini")

    def __init__(self):
        self.inizi: list[int] = []
        self.fini: list[int] = []

    def libero(self, a: int, b: int) -> bool:
        i = bisect_right(self.inizi, a)
        if i > 0 and self.fini[i - 1] > a and self.inizi[i - 1] < b:
            return False
        # intervalli che cominciano dopo a: il primo decide (sono ordinati e disgiunti)
        return not (i < len(self.inizi) and self.inizi[i] < b)

    def aggiungi(self, a: int, b: int) -> None:
        i = bisect_right(self.inizi, a)
        self.inizi.insert(i, a)
        self.fini.insert(i, b)

    def __iter__(self):
        return iter(zip(self.inizi, self.fini))


class Zone:
    """Unione di intervalli [a, b) qualsiasi (anche sovrapposti), per chiedere in tempo logaritmico se un pezzo ne tocca
    almeno uno: stesso risultato di any(a < fine and inizio < b for a, b in intervalli), che sui fogli lunghi (migliaia
    di celle ferme) costava milioni di confronti per ogni pezzo di 30.000 caratteri."""
    __slots__ = ("inizi", "fini")

    def __init__(self, intervalli):
        self.inizi: list[int] = []
        self.fini: list[int] = []
        for a, b in sorted(intervalli):
            if self.fini and a < self.fini[-1]:
                if b > self.fini[-1]:
                    self.fini[-1] = b
            else:
                self.inizi.append(a)
                self.fini.append(b)

    def tocca(self, inizio: int, fine: int) -> bool:
        i = bisect_right(self.fini, inizio)
        return i < len(self.inizi) and self.inizi[i] < fine

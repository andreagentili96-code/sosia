"""Una sola sessione per un archivio intero: gli alias di persona non finiscono più.

Gli elenchi ALIAS_* bastano per qualche centinaio di nomi e meno di duemila cognomi; oltre, prima si sollevava
«alias esauriti». Ora si attinge a una riserva (dizionari estesi, poi forme a sillabe) e fino a quel punto nulla cambia.
Tutti i nomi sono inventati.
"""
import itertools
import json
import random

from sosia import Configurazione, Sessione, dati
from sosia.dati import norm

_A = ["Bra", "Cle", "Dro", "Fri", "Glu", "Kra", "Ple", "Sco", "Tru", "Vla", "Zme", "Sni", "Gro", "Pru", "Sta", "Tre", "Cru", "Sve"]
_B = ["bov", "dak", "fum", "gop", "kev", "luz", "mep", "nuk", "pif", "rog", "sub", "tez", "vam", "zol", "hib", "jad", "wex", "yor"]
_C = ["ardu", "enko", "ixte", "omba", "uski", "akte", "erfo", "ildu", "ozme", "umpa", "aksu", "evdo", "ingu", "olfe", "urba", "apti"]


def _cognomi(n: int) -> list:
    return ["".join(p) for p in itertools.islice(itertools.product(_A, _B, _C), n)]


def _nomi(n: int) -> list:
    """Nomi inventati: metà in «-o» (uomini) e metà in «-a» (donne)."""
    basi = ["".join(p) for p in itertools.islice(itertools.product(_B, [a.lower() for a in _A], _C), n)]
    return [b.capitalize() + ("o" if i % 2 == 0 else "a") for i, b in enumerate(basi)]


def _controlla_mappa(s: Sessione):
    finti = [norm(u["f"]) for u in s.unita.values()]
    assert len(set(finti)) == len(finti), "due persone con lo stesso alias"
    assert not set(finti) & set(s.unita), "un alias uguale a un nome vero già in mappa"
    assert len(s.unita_finte) == len(s.unita)
    assert all(s.unita_finte[norm(u["f"])] == n for n, u in s.unita.items())


def _giro(s: Sessione, persone: list):
    testo = "\n".join(f"Il sig. {n} {c} ha firmato; poi {c.upper()} {n.upper()} ha scritto a {c}." for n, c in persone)
    e = s.pseudonimizza(testo, usa_ner=False)
    basso = e.testo.lower()
    for n, c in persone:
        assert n.lower() not in basso and c.lower() not in basso, f"{n} {c} è rimasto in chiaro"
    assert s.ripristina(e.testo).testo == testo
    return e.testo


def test_cinquemila_persone_nella_stessa_sessione():
    n = 5000
    cognomi, nomi = _cognomi(n), _nomi(n)
    assert len(set(cognomi)) == n and len(set(nomi)) == n
    assert not {norm(c) for c in cognomi} & (dati.COGNOMI_EXTRA | dati.COGNOMI_UFF), "i cognomi di prova devono essere inventati"
    s = Sessione(Configurazione(seme=11))
    alias = {}
    for i in range(n // 2):
        alias[i] = s.registra_persona(nomi[i], cognomi[i], "M" if i % 2 == 0 else "F")
    _controlla_mappa(s)
    campione = random.Random(3).sample(range(n // 2), 40)
    finto_prima = _giro(s, [(nomi[i], cognomi[i]) for i in campione])

    # a metà: salvataggio e ricarica; chi c'era tiene il suo alias, chi arriva ne ha uno nuovo
    s = Sessione.da_dizionario(json.loads(json.dumps(s.a_dizionario())))
    assert s._ind is None
    for i in campione:
        assert s.registra_persona(nomi[i], cognomi[i]) == alias[i]
    assert _giro(s, [(nomi[i], cognomi[i]) for i in campione]) == finto_prima
    for i in range(n // 2, n):
        alias[i] = s.registra_persona(nomi[i], cognomi[i], "M" if i % 2 == 0 else "F")
    _controlla_mappa(s)
    assert len(s.unita) == 2 * n and len(s.persone) == n
    assert len({a["cognome"] for a in alias.values()}) == n and len({a["nome"] for a in alias.values()}) == n
    assert s._basi_alias() == {norm(u["f"].split()[-1]) for u in s.unita.values()}  # l'insieme in memoria segue la mappa

    campione = random.Random(4).sample(range(n), 60) + [n - 1, n - 2]
    _giro(s, [(nomi[i], cognomi[i]) for i in campione])
    s2 = Sessione.da_dizionario(json.loads(json.dumps(s.a_dizionario())))
    testo = f"Ricorso di {nomi[n - 1]} {cognomi[n - 1]} contro {cognomi[7]}."
    e = s.pseudonimizza(testo, usa_ner=False)
    assert s2.ripristina(e.testo).testo == testo  # la sessione ricaricata riconosce gli alias della riserva


def test_stesso_seme_stessi_alias_anche_oltre_il_vecchio_limite():
    cognomi, nomi = _cognomi(2600), _nomi(2600)

    def mappa():
        s = Sessione(Configurazione(seme=21))
        for n, c in zip(nomi, cognomi):
            s.registra_persona(n, c)
        return [(u["r"], u["f"]) for u in s.unita.values()], s._rng.getstate()

    assert mappa() == mappa()


def test_riserva_di_alias_pulita():
    """La riserva non contiene parole comuni, luoghi, alias del primo elenco né forme di più parole."""
    for ruolo, genere, en in (("cognome", None, False), ("cognome", None, True), ("nome", "M", False), ("nome", "F", False),
                              ("nome", "M", True), ("nome", "F", True)):
        riserva = dati.riserva_alias(ruolo, genere, en)
        assert len(riserva) > 2000 and list(riserva) == sorted(riserva, key=norm)
        forme = {norm(x) for x in riserva}
        assert len(forme) == len(riserva) and all(x.isalpha() and x == x.capitalize() for x in riserva)
        assert not forme & (dati._GREZZE_IT | dati.LUOGHI_IT | dati.COMUNI_UFF | dati.CELEBRI)
        assert not forme & {norm(x) for x in dati.ALIAS_COGNOMI + dati.ALIAS_NOMI_M + dati.ALIAS_NOMI_F}


def test_inglese_e_particelle_oltre_il_limite():
    s = Sessione(Configurazione(seme=2))
    s._pool_en = True
    cognomi = _cognomi(2200)
    for i, c in enumerate(cognomi):
        s.registra_persona(None, c if i % 50 else f"De {c}")
    _controlla_mappa(s)
    assert all(u["f"].startswith("De ") and len(u["f"].split()) == 2 for u in s.unita.values() if u["r"].startswith("De "))
    s._pool_en = False
    testo = f"Mr. {cognomi[2100]} met {cognomi[2150]} and De {cognomi[2150]}."
    assert s.ripristina(s.sostituisci_noti(testo)).testo == testo

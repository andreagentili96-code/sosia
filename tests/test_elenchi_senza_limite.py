"""Una sola sessione per un archivio intero: città, vie, aziende, pratiche e gli altri elenchi non finiscono più.

Gli elenchi dei finti erano corti (78 città, 50 vie, 20 aziende, 60 patologie, 78 codici di comune, circa 7.750 CAP) e un
numero di pratica fatto solo di «anni» («ZX2016/2041») ha un solo finto possibile. Finiti quelli, prima si ripeteva un
alias già dato (avviso «alias ripetuto», ripristino ambiguo) o si sollevava «nessun valore finto libero». Ora si pesca
da una riserva, e fino a quel punto nulla cambia. Tutti i nomi e i numeri sono inventati.
"""
import datetime as dt
import itertools
import json
import logging
import random
import time

from sosia import Configurazione, Sessione, dati
from sosia import validatori as V
from sosia.sessione import canon

_A = ["Bra", "Cle", "Dro", "Fri", "Glu", "Kra", "Ple", "Sco", "Tru", "Vla", "Zme", "Sni", "Gro", "Pru"]
_B = ["bov", "dak", "fum", "gop", "kev", "luz", "mep", "nuk", "pif", "rog", "sub", "tez", "vam", "zol"]
_C = ["ardu", "enko", "ixte", "omba", "uski", "akte", "erfo", "ildu", "ozme", "umpa", "aksu", "evdo"]


def _parole(n: int) -> list:
    return ["".join(p) for p in itertools.islice(itertools.product(_A, _B, _C), n)]


def _riga(i: int, w: str) -> str:
    return (f"La {w}tek S.r.l., con sede in Via {w}ova {i % 90 + 1}, {20000 + i} {w}burgo (MI), "
            f"prot. ZX2016/{1500 + i}.")


def _finti(s: Sessione, tipo: str) -> list:
    return [canon(tipo, v["f"]) for k, v in s.valori.items() if k.startswith(tipo + "|")]


def _controlla_mappa(s: Sessione, tipi: tuple, inventati: bool = True):
    """`inventati`: i valori veri della prova non stanno in nessun elenco, quindi nessun finto può coincidere con uno
    di loro (i finti degli elenchi di sempre possono invece essere città o patologie vere: lì nulla è cambiato)."""
    for tipo in tipi:
        finti = _finti(s, tipo)
        veri = {k.split("|", 1)[1] for k in s.valori if k.startswith(tipo + "|")}
        assert len(set(finti)) == len(finti), f"{tipo}: due valori veri con lo stesso finto"
        assert not inventati or not set(finti) & veri, f"{tipo}: un finto uguale a un valore vero già in mappa"
    assert len(s.valori_finti) == len(s.valori)
    assert all(s.valori_finti[f"{k.split('|', 1)[0]}|{canon(k.split('|', 1)[0], v['f'])}"] == k for k, v in s.valori.items())
    # gli indici in memoria seguono la mappa
    ind = s._indici()
    assert ind.n_valori == len(s.valori) and ind.n_unita == len(s.unita)
    assert ind.citta_finte == {v["f"] for k, v in s.valori.items() if k.startswith("CITTA|")}
    assert s._usati_finti() == set(s.unita_finte) | {k.split("|", 1)[1] for k in s.valori_finti}


def test_duemila_citta_vie_aziende_e_pratiche_nella_stessa_sessione(caplog):
    n, per_testo = 2040, 20
    parole = _parole(n)
    assert len(set(parole)) == n
    righe = [_riga(i, w) for i, w in enumerate(parole)]
    testi = ["\n".join(righe[a:a + per_testo]) for a in range(0, n, per_testo)]
    tipi = ("CITTA", "VIA", "AZIENDA", "PRATICA")
    t0 = time.perf_counter()
    s = Sessione(Configurazione(seme=11, aziende=True))
    finti = {}
    with caplog.at_level(logging.WARNING, logger="sosia"):
        for k, t in enumerate(testi):
            if k == len(testi) // 2:  # a metà: salvataggio e ricarica
                _controlla_mappa(s, tipi)
                s = Sessione.da_dizionario(json.loads(json.dumps(s.a_dizionario())))
                assert s._ind is None
                for j in (0, 3, k - 1):  # chi c'era tiene il suo finto, riserva compresa
                    assert s.pseudonimizza(testi[j], usa_ner=False).testo == finti[j]
            e = s.pseudonimizza(t, usa_ner=False)
            finti[k] = e.testo
            assert not e.avvisi, e.avvisi
            assert "SEGNAPOSTO" not in e.conteggi
            assert e.conteggi["CAP_CITTA"] == e.conteggi["INDIRIZZO"] == e.conteggi["AZIENDA"] == per_testo
            assert e.conteggi["PRATICA"] == per_testo
    assert not [r for r in caplog.records if "alias ripetuto" in r.getMessage()]
    _controlla_mappa(s, tipi)
    assert len(_finti(s, "CITTA")) == len(_finti(s, "VIA")) == len(_finti(s, "AZIENDA")) == len(_finti(s, "PRATICA")) == n

    # giro completo su un campione, anche con la sessione ricaricata e in una frase che il documento non aveva
    s2 = Sessione.da_dizionario(json.loads(json.dumps(s.a_dizionario())))
    basso = "\n".join(finti.values()).lower()
    for i in random.Random(3).sample(range(n), 60) + [0, 77, 78, n - 1]:
        w = parole[i]
        assert f"{w.lower()}burgo" not in basso and f"{w.lower()}tek" not in basso and f"via {w.lower()}ova" not in basso
        assert s2.ripristina(s.pseudonimizza(righe[i], usa_ner=False).testo).testo == righe[i]
        citta = s.valori[f"CITTA|{canon('CITTA', w + 'burgo')}"]["f"]
        azienda = s.valori[f"AZIENDA|{canon('AZIENDA', w + 'tek')}"]["f"]
        via = s.valori[f"VIA|{canon('VIA', w + 'ova')}"]["f"]
        pratica = s.valori[f"PRATICA|ZX2016/{1500 + i}"]["f"]
        risposta = f"La {azienda} ha sede a {citta}, in via {via}; il protocollo è {pratica}."
        assert s2.ripristina(risposta).testo == f"La {w}tek ha sede a {w}burgo, in via {w}ova; il protocollo è ZX2016/{1500 + i}."
    assert time.perf_counter() - t0 < 30


def test_fino_alla_fine_dell_elenco_nulla_cambia():
    """I primi finti vengono dagli elenchi di sempre; la riserva entra solo dopo."""
    s = Sessione(Configurazione(seme=4, aziende=True))
    parole = _parole(120)
    for a in range(0, 120, 20):
        s.pseudonimizza("\n".join(_riga(i, parole[i]) for i in range(a, a + 20)), usa_ner=False)
    citta, vie, aziende = (_finti_veri(s, t) for t in ("CITTA", "VIA", "AZIENDA"))
    comuni = {c[0] for c in dati.COMUNI}
    assert set(citta[:68]) <= comuni and len(set(citta[:68])) == 68          # 78 meno i dieci esclusi dagli alias
    assert set(vie[:50]) == set(dati.ALIAS_VIE) and not set(vie[50:]) & set(dati.ALIAS_VIE)
    assert set(aziende[:20]) == set(dati.ALIAS_AZIENDE) and not set(aziende[20:]) & set(dati.ALIAS_AZIENDE)
    riserva = {c[0] for c in dati.riserva_comuni()}
    assert set(citta[78:]) <= riserva and not riserva & comuni


def _finti_veri(s: Sessione, tipo: str) -> list:
    return [v["f"] for k, v in s.valori.items() if k.startswith(tipo + "|")]


def test_riserva_dei_comuni_senza_parole_comuni():
    riserva = dati.riserva_comuni()
    assert len(riserva) > 6000
    nomi = {dati.norm(c[0]) for c in riserva}
    assert not nomi & {"re", "paese", "martina", "rosa", "roma", "lodi"}
    assert all(len(c[1]) == 2 and len(c[3]) == 4 for c in riserva)


def test_pratica_con_un_solo_finto_possibile():
    """«ZX2016/2041»: 2016 e 2041 sembrano anni, si spostano tutti e due e il finto possibile è uno solo. Se è già
    preso dal finto (casuale) di un'altra pratica, prima il documento falliva."""
    s = Sessione(Configurazione(seme=2))
    numeri = list(range(1700, 2400))
    random.Random(2).shuffle(numeri)
    for n in numeri:
        t = f"Si allega il documento prot. ZX2016/{n} del registro."
        e = s.pseudonimizza(t, usa_ner=False)
        assert f"ZX2016/{n}" not in e.testo
        assert s.ripristina(e.testo).testo == t
    _controlla_mappa(s, ("PRATICA",))


def test_patologie_tutte_e_sessanta(caplog):
    s = Sessione(Configurazione(seme=6, sanitari="sostituisci"))
    with caplog.at_level(logging.WARNING, logger="sosia"):
        for p in dati.PATOLOGIE:
            t = f"Il sig. Brafumardu, prot. 12345/A, diagnosi: {p}."
            e = s.pseudonimizza(t, usa_ner=False)
            assert s.ripristina(e.testo).testo == t
    assert not caplog.records
    _controlla_mappa(s, ("SANITARIO",), inventati=False)
    assert len(_finti(s, "SANITARIO")) == 60


def test_codici_fiscali_di_trecento_comuni(caplog):
    """Il comune di nascita finto non si ripete più dopo i 78 dell'elenco breve; il codice fiscale finto resta valido."""
    s = Sessione(Configurazione(seme=8))
    comuni = [c for c in dati.ISTAT_COMUNI if c[2] not in {x[3] for x in dati.COMUNI}][:300]
    with caplog.at_level(logging.WARNING, logger="sosia"):
        for i, c in enumerate(comuni):
            cf = V.genera_cf("Brafumardu", "Clegopo", dt.date(1950 + i % 50, 1 + i % 12, 1 + i % 28), "MF"[i % 2], c[2])
            t = f"Codice fiscale: {cf}."
            e = s.pseudonimizza(t, usa_ner=False)
            finto = e.testo.split(": ")[1].rstrip(".")
            assert finto != cf and V.cf_valido(finto)
            assert s.ripristina(e.testo).testo == t
    assert not caplog.records
    _controlla_mappa(s, ("CODCOMUNE", "CF"), inventati=False)
    assert len(_finti(s, "CODCOMUNE")) >= 290


def test_ottomila_cap(caplog):
    s = Sessione(Configurazione(seme=9))
    cap = [f"{n:05d}" for n in random.Random(9).sample(range(10000, 99000), 8400)]
    with caplog.at_level(logging.WARNING, logger="sosia"):
        for a in range(0, len(cap), 300):
            t = "\n".join(f"CAP: {c}" for c in cap[a:a + 300])
            e = s.pseudonimizza(t, usa_ner=False)
            assert e.conteggi.get("CAP") == 300
            if a % 1500 == 0:
                assert s.ripristina(e.testo).testo == t
    assert not caplog.records
    _controlla_mappa(s, ("CAP",), inventati=False)
    assert len(_finti(s, "CAP")) == 8400 and all(len(f) == 5 for f in _finti(s, "CAP"))


def test_molti_civici_sulla_stessa_via_e_molti_cap_nella_stessa_citta():
    s = Sessione(Configurazione(seme=10))
    civici = [s._civico("dei tigli", str(1 + i % 3) + ("" if i < 3 else f"/{i}")) for i in range(40)]
    assert len(set(civici)) == 40 and len(s.civici) == 40
    citta = s._citta("Brafumardu")
    cap = [s._cap_finto(citta, f"{20000 + i:05d}") for i in range(160)]
    assert len(set(cap)) == 160 and len(s.cap) == 160


def test_riserve_di_ogni_elenco_senza_avvisi(caplog):
    """Tutti gli elenchi insieme, ben oltre la loro fine: patologie, codici di comune, città inglesi comprese."""
    s = Sessione(Configurazione(seme=12, aziende=True, sanitari="sostituisci"))
    rng = s._rng
    with caplog.at_level(logging.WARNING, logger="sosia"):
        for i, w in enumerate(_parole(400)):
            s._valore("SANITARIO", f"malattia {w}", lambda: rng.choice(dati.PATOLOGIE), "")
            s._comune_cf(f"Q{i:03d}")
            s._citta(f"{w}ville", contesto="stato")
            s._valore("VIA", f"{w} Road", lambda: rng.choice(["Juniper", "Linden"]), "en")
            s._valore("DOMINIO", f"{w}.it", lambda: rng.choice(["studioalfa"]) + str(rng.randint(1, 9)) + ".it")
    assert not caplog.records
    _controlla_mappa(s, ("SANITARIO", "CODCOMUNE", "CITTA", "VIA", "DOMINIO"))
    assert all(len(_finti(s, t)) == 400 for t in ("SANITARIO", "CODCOMUNE", "CITTA", "VIA", "DOMINIO"))
    s2 = Sessione.da_dizionario(json.loads(json.dumps(s.a_dizionario())))
    assert s2.valori_finti == s.valori_finti

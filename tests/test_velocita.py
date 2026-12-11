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


def test_schemi_del_ripristino_uguali_a_tutti_gli_schemi_filtrati():
    """Il ripristino chiede a trova_schemi solo i riconoscitori dei tipi che usa: stesso elenco, ordine compreso, che
    filtrando il risultato completo (CATASTO compreso: dimenticarlo rompeva test_invarianza)."""
    from sosia import riconoscitori as R
    from sosia import sessione as S
    from test_mappa_grande import documento
    testi = [documento(i) for i in range(25)] + [
        "Immobile in Catasto Fg. 211 Part. 1042 Sub. 18, particelle 48, 49 e 50, sezione B foglio 3.",
        "Carta 5412 75** **** 3390, passaporto YA1234567, targa AB123CD, tel. +39 333 1234567, n. verde 800 123456.",
        "IBAN it60x0542811101000000123456, P.IVA 12345678903, C.F. RSS MRA 80A01 H501U, pratica n. 12/2024-B.",
        "Dear John, SSN 123-45-6789, NINO AB123456C, sort code 12-34-56, account 12345678, VIN 1HGCM82633A004352.",
        "Sede: Piacenza, via Emilia 97, 29121 Piacenza (PC), https://esempio.it, mario.rossi@esempio.it, 10.0.0.1.",
    ]
    for t in testi:
        tutti = [(s.inizio, s.fine, s.tipo, s.testo, s.confidenza, s.meta) for s in R.trova_schemi(t, "bilanciata", sanitari=False)
                 if s.tipo in S._TIPI_RITORNO]
        solo = [(s.inizio, s.fine, s.tipo, s.testo, s.confidenza, s.meta)
                for s in R.trova_schemi(t, "bilanciata", sanitari=False, solo_ritorno=True)]
        assert [x for x in solo if x[2] in S._TIPI_RITORNO] == tutti


def _variante(rng: random.Random, x: str, alfabeto: str) -> str:
    for _ in range(rng.randint(0, 4)):
        i = rng.randint(0, len(x))
        op = rng.randrange(3)
        if op == 0:
            x = x[:i] + rng.choice(alfabeto) + x[i:]
        elif op == 1 and x:
            x = x[:i] + x[i + 1:]
        elif x:
            x = x[:i] + rng.choice(alfabeto) + x[i + 1:]
    return x


def test_entro_uguale_a_lev():
    """_entro(a, b, 2) calcola solo la fascia vicina alla diagonale: deve dire sempre _lev(a, b, 2) <= 2."""
    from sosia.sessione import _entro, _lev
    rng = random.Random(21)
    alfabeto = "ABCDEFGHLMNPRSTXYZ0123456789"
    veri = 0
    for _ in range(30000):
        a = "".join(rng.choice(alfabeto) for _ in range(rng.randint(0, 20)))
        b = _variante(rng, a, alfabeto) if rng.random() < 0.8 else "".join(rng.choice(alfabeto) for _ in range(rng.randint(0, 20)))
        atteso = _lev(a, b, 2) <= 2
        assert _entro(a, b, 2) == atteso, (a, b)
        veri += atteso
    assert veri > 5000


def test_simile_finto_uguale_alla_scansione_di_tutti_i_finti():
    """L'indice delle forme con due lettere tolte risponde come il confronto con tutti i finti dello stesso tipo, anche
    mentre la mappa cresce e dopo una ricarica."""
    import json
    from sosia import Configurazione, Sessione
    from sosia.sessione import _lev
    rng = random.Random(4)
    alfabeto = "0123456789"
    s = Sessione(Configurazione(seme=1))
    for giro in range(4):
        for _ in range(150):
            s._valore("TELEFONO", f"33{rng.randint(10**7, 10**8 - 1)}", lambda: f"34{rng.randint(10**7, 10**8 - 1)}")
        if giro == 2:
            s = Sessione.da_dizionario(json.loads(json.dumps(s.a_dizionario())))
        ind = s._indici()
        finti = ind.finti_per_tipo["TELEFONO"]
        prove = [_variante(rng, rng.choice(finti), alfabeto) for _ in range(80)] + \
                [f"3{rng.randint(10**8, 10**9 - 1)}" for _ in range(30)]
        for c in prove:
            assert ind.simile_finto("TELEFONO", c) == any(_lev(f, c, 2) <= 2 for f in finti), c
        assert not ind.simile_finto("CF", "RSSMRA80A01H501U")

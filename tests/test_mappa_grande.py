"""Una sola sessione riusata per molti documenti: il risultato non cambia e il tempo non cresce con la mappa.

Gli schemi di ricerca si compilano con le sole voci della mappa che possono comparire nel testo (indice in memoria).
Qui si controlla che la scelta dia, byte per byte, lo stesso risultato dello schema con tutte le voci, anche dopo
salvataggio e ricarica, e che il lavoro per documento non dipenda da quanti documenti sono già passati.
Tutti i dati sono inventati.
"""
import datetime as dt
import importlib
import json
import os
import random
import sys
import time

import pytest

import sosia.sessione as modulo
from sosia import Configurazione, Sessione, dati
from sosia import generatori as G
from sosia import validatori as V

_VIE = ["Garibaldi", "Mazzini", "Cavour", "Dante Alighieri", "Verdi", "Marconi", "Matteotti", "XX Settembre", "Roma"]
_FRASI = [
    "Il ricorrente espone che il contratto è stato sottoscritto dalle parti in data {data} e mai disdetto.",
    "Con atto di citazione notificato il {data} la società attrice ha convenuto in giudizio il debitore.",
    "La convenuta eccepisce la prescrizione del credito e chiede il rigetto integrale della domanda.",
    "Il giudice, letti gli atti e sciolta la riserva assunta all'udienza del {data}, osserva quanto segue.",
    "Le spese di lite seguono la soccombenza e si liquidano come da dispositivo.",
    "Si allega copia della visura camerale e dell'estratto conto relativo al periodo indicato.",
]


def _data(rng):
    return f"{rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/{rng.randint(2015, 2024)}"


def _persona(rng):
    donna = rng.random() < 0.4
    return rng.choice(dati.NOMI_F if donna else dati.NOMI_M), rng.choice(dati.COGNOMI), "F" if donna else "M"


def documento(seme: int, persone: int = 4, paragrafi: int = 6) -> str:
    """Un atto inventato con persone, codici fiscali, IBAN, telefoni, email, indirizzi, pratiche, targhe e date."""
    rng = random.Random(seme)
    righe = [f"TRIBUNALE DI {rng.choice(dati.COMUNI)[0].upper()} - R.G. n. {rng.randint(100, 9999)}/{rng.randint(2018, 2024)}", ""]
    gente = [_persona(rng) for _ in range(persone)]
    for nome, cognome, sesso in gente:
        comune = rng.choice(dati.COMUNI)
        nascita = dt.date(rng.randint(1950, 2000), rng.randint(1, 12), rng.randint(1, 28))
        cf = V.genera_cf(cognome, nome, nascita, sesso, comune[3])
        righe.append(f"{'La sig.ra' if sesso == 'F' else 'Il sig.'} {nome} {cognome}, nat{'a' if sesso == 'F' else 'o'} a "
                     f"{comune[0]} ({comune[1]}) il {nascita:%d/%m/%Y}, C.F. {cf}, residente in Via {rng.choice(_VIE)} "
                     f"{rng.randint(1, 180)}, {comune[2]} {comune[0]} ({comune[1]}), tel. 3{rng.randint(20, 99)} "
                     f"{rng.randint(1000000, 9999999)}, email {nome.lower()}.{cognome.lower().replace(' ', '')}@esempio-studio.it")
    righe.append("")
    for _ in range(paragrafi):
        nome, cognome, _s = rng.choice(gente)
        righe.append(rng.choice(_FRASI).format(data=_data(rng)))
        scelta = rng.randrange(6)
        if scelta == 0:
            righe.append(f"Il pagamento va eseguito sul conto IBAN {G.finto_iban(rng, 'IT60X0542811101000000123456')} "
                         f"intestato a {nome} {cognome} entro il {_data(rng)}.")
        elif scelta == 1:
            righe.append(f"Il veicolo targato {G.finta_targa(rng)} risulta intestato a {cognome} {nome.upper()}.")
        elif scelta == 2:
            righe.append(f"La società, P.IVA {G.finto_piva(rng)}, è rappresentata da {nome[0]}. {cognome}.")
        elif scelta == 3:
            righe.append(f"{cognome.upper()} {nome.upper()} ha depositato la memoria nel procedimento n. "
                         f"{rng.randint(100, 9999)}/{rng.randint(2018, 2024)}.")
        elif scelta == 4:
            righe.append(f"Il signor {cognome} dichiara di abitare a {rng.choice(dati.COMUNI)[0]} dal {_data(rng)}.")
        else:
            righe.append(f"Per comunicazioni: {nome} {cognome}, tel. 0{rng.randint(2, 99)} {rng.randint(100000, 9999999)}.")
        righe.append("")
    return "\n".join(righe)


def _esito(e):
    return (e.testo, e.sostituzioni, e.conteggi, e.avvisi, e.incerti, e.dettagli)


def _mappa(s):
    d = s.a_dizionario()
    for k in ("id", "creata", "scadenza"):
        d.pop(k)
    return json.dumps(d, sort_keys=True, ensure_ascii=False)


def _sequenza(mod, n: int, ricarica: tuple = ()) -> list:
    """Tutto ciò che esce da una sessione che elabora n documenti di fila (con salvataggio e ricarica dove chiesto)."""
    s = mod.Sessione(mod.Configurazione(seme=5))
    uscite = []
    for i in range(n):
        testo = documento(1000 + i)
        e = s.pseudonimizza(testo, usa_ner=False)
        r = s.ripristina(e.testo)
        assert r.testo == testo
        risposta = "\n".join(reversed(e.testo.splitlines())).upper()  # una «risposta del modello» rimescolata
        uscite.append((_esito(e), _esito(r), _esito(s.ripristina(risposta)), s.sostituisci_noti(testo[:600]),
                       s.controlla_fughe(testo, testo), _mappa(s), s._rng.getstate()))
        if i in ricarica:
            s = mod.Sessione.da_dizionario(json.loads(json.dumps(s.a_dizionario())))
    return uscite


def _confronta(a: list, b: list):
    assert len(a) == len(b)
    for i, (x, y) in enumerate(zip(a, b)):
        for nome, p, q in zip(("pseudonimizza", "ripristina", "ripristina risposta", "sostituisci_noti", "fughe", "mappa",
                               "caso"), x, y):
            assert p == q, f"documento {i}: {nome} diverso"


def test_la_scelta_delle_voci_non_cambia_il_risultato(monkeypatch):
    """Scelta veloce contro schema con tutte le voci (com'era prima): stessa uscita su 24 documenti di fila."""
    if not modulo.SCELTA_VELOCE:
        pytest.skip("interprete senza le tabelle di re: resta solo la strada con tutte le voci")
    veloce = _sequenza(modulo, 24, ricarica=(9,))
    monkeypatch.setattr(modulo, "SCELTA_VELOCE", False)
    intera = _sequenza(modulo, 24, ricarica=(9,))
    _confronta(veloce, intera)


@pytest.mark.skipif(not os.environ.get("SOSIA_ORIGINALE"), reason="serve SOSIA_ORIGINALE=<cartella che contiene una copia "
                    "del pacchetto prima della modifica, rinominata sosia_orig>")
def test_identico_alla_versione_precedente():
    """Versione precedente contro questa: 160 documenti nella stessa sessione, con due salvataggi e ricariche."""
    sys.path.insert(0, os.environ["SOSIA_ORIGINALE"])
    try:
        vecchio = importlib.import_module("sosia_orig")
    finally:
        sys.path.pop(0)
    _confronta(_sequenza(vecchio, 160, ricarica=(50, 120)), _sequenza(modulo, 160, ricarica=(50, 120)))


def test_indici_non_salvati_e_rifatti_al_caricamento():
    s = Sessione(Configurazione(seme=8))
    testi = [documento(i) for i in range(6)]
    finti = [s.pseudonimizza(t, usa_ner=False).testo for t in testi]
    salvata = s.a_dizionario()
    json.dumps(salvata)  # solo dati semplici: nessun indice, nessuno schema compilato
    assert not any(k.startswith("_") for k in salvata)
    s2 = Sessione.da_dizionario(json.loads(json.dumps(salvata)))
    assert s2._ind is None
    for t, f in zip(testi, finti):
        r, r2 = s.ripristina(f), s2.ripristina(f)
        assert r2.testo == t and (r2.sostituzioni, r2.incerti) == (r.sostituzioni, r.incerti)
    assert s2._ind is not None and len(s2._ind.finti.voci) >= len(s2.unita_finte)
    nuovo = documento(77)  # la sessione ricaricata continua a lavorare, con gli indici rifatti
    assert s2.ripristina(s2.pseudonimizza(nuovo, usa_ner=False).testo).testo == nuovo


def _mappa_grande(s: Sessione, persone: int):
    """Riempie la mappa come farebbero centinaia di documenti: persone, pratiche e codici inventati."""
    rng = random.Random(99)
    for i in range(persone):
        s.registra_persona(rng.choice(dati.NOMI_M + dati.NOMI_F), f"{rng.choice(dati.COGNOMI)}{rng.choice('aeiou')}{i}x")
    for i in range(persone * 2):
        s._valore("PRATICA", f"{10000 + i}/2019", lambda: f"{50000 + i}/2021")
        s._valore("CODICE", f"ZX{100000 + i}", lambda: f"QK{700000 + i}")


def test_lo_schema_dipende_dal_testo_non_dalla_mappa():
    """Con migliaia di voci in mappa lo schema compilato contiene solo quelle che compaiono nel testo."""
    if not modulo.SCELTA_VELOCE:
        pytest.skip("interprete senza le tabelle di re")
    s = Sessione(Configurazione(seme=3))
    _mappa_grande(s, 1000)
    testo = documento(4242)
    e = s.pseudonimizza(testo, usa_ner=False)
    assert s.ripristina(e.testo).testo == testo
    ind = s._indici()
    assert len(ind.finti.voci) > 4000 and len(ind.noti.voci) > 4000
    rx, indice = s._schema_finti(e.testo, ind)
    assert 0 < len(indice) < 80, "nello schema del ripristino devono entrare solo le voci presenti nel testo"
    rx, indice, _ = s._schema_noti(testo)
    assert 0 < len(indice) < 80


def test_il_tempo_non_cresce_con_la_mappa():
    """Stesso documento con mappa piccola e con mappa di migliaia di voci: prima costava più di dieci volte tanto,
    ora quasi uguale. Il limite è largo (quattro volte più un margine fisso) per non dipendere dalla macchina."""
    if not modulo.SCELTA_VELOCE:
        pytest.skip("interprete senza le tabelle di re")
    testo = "\n\n".join(documento(7000 + i, paragrafi=10) for i in range(4))

    def tempo(persone: int) -> float:
        migliore = float("inf")
        for _ in range(2):
            s = Sessione(Configurazione(seme=3))
            _mappa_grande(s, persone)
            s.pseudonimizza(documento(1), usa_ner=False)
            a = time.perf_counter()
            e = s.pseudonimizza(testo, usa_ner=False)
            assert s.ripristina(e.testo).testo == testo
            migliore = min(migliore, time.perf_counter() - a)
        return migliore

    piccola, grande = tempo(5), tempo(1000)
    assert grande < 4 * piccola + 0.5, f"mappa piccola {piccola:.2f} s, mappa grande {grande:.2f} s"

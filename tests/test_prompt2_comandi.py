"""Comandi per una sessione nata con le versioni vecchie: «sosia mappa pulisci» (toglie dalla mappa le parole comuni,
i pezzi, le sigle e i numeri imparati per sbaglio), «sosia rifai» (riscrive i testi già prodotti con la mappa pulita,
senza rifare l'OCR e senza mai scrivere su disco il testo vero) e i tre conteggi nuovi di «sosia verifica».
Tutti i nomi, le parole e i testi sono inventati."""
import os
import re

import pytest

from sosia.cassaforte import Cassaforte
from sosia.cli import principale
from tests.test_caccia_contabile import sessione

PAROLA = "una-parola-lunga-di-prova"
# voci imparate per sbaglio dalle versioni vecchie: parole comuni e del lessico degli atti (anche al plurale), un pezzo
# di due lettere, un numero puro
SPORCHE = ["Ricezione", "Modificazioni", "Oggetto", "Fra", "Pronuncia", "Notificazioni", "Co", "123"]
TESTO = ("Gentile Mario Rossi, la data di ricezione dell'oggetto è il 3 marzo 2024, con le successive modificazioni.\n"
         "L'avv. Conte ha depositato la pronuncia. Allegato 123.\n")


def _vecchia(**kw):
    """Una sessione come quella del cervellone: con dentro le voci sbagliate delle versioni vecchie."""
    s = sessione(scadenza_ore=24 * 365, **kw)
    for w in SPORCHE + ["Ferro"]:
        s.registra_persona(None, w)
    return s


def _cassa(tmp_path, monkeypatch):
    monkeypatch.setenv("SOSIA_PAROLA", PAROLA)
    return Cassaforte(tmp_path / "cassa")


def _cli(tmp_path, *argomenti):
    principale(["--cassaforte", str(tmp_path / "cassa"), *argomenti])


def _prepara(tmp_path, monkeypatch, testi=(TESTO,)):
    """Sessione vecchia salvata e cartella con i testi finti prodotti da lei."""
    cassa = _cassa(tmp_path, monkeypatch)
    s = _vecchia()
    cartella = tmp_path / "testi"
    (cartella / "sotto").mkdir(parents=True)
    finti = []
    for i, t in enumerate(testi):
        finto = s.pseudonimizza(t, usa_ner=False).testo
        assert s.ripristina(finto).testo == t
        f = cartella / ("sotto" if i % 2 else ".") / f"doc{i}.txt"
        f.write_bytes(finto.encode("utf-8"))
        finti.append(f)
    cassa.salva(s, "cervellone")
    return cassa, s, cartella, finti


# ------------------------------------------------------------------ 1. sosia mappa pulisci
def test_pulisci_prova_conta_per_categoria_e_non_tocca_nulla(tmp_path, monkeypatch, capsys):
    cassa, s, _, _ = _prepara(tmp_path, monkeypatch)
    f = cassa._file("cervellone")
    prima = f.read_bytes()
    _cli(tmp_path, "mappa", "pulisci", "--sessione", "cervellone", "--prova")
    out = capsys.readouterr().out
    assert re.search(r"parole del dizionario: 7\b", out), out
    assert re.search(r"pezzi corti: 1\b", out) and re.search(r"numeri: 1\b", out), out
    assert re.search(r"Voci da togliere: 9\b", out), out  # anche «Ferro», mai visto accanto a un nome o a un titolo
    assert f.read_bytes() == prima
    assert sorted(p.name for p in f.parent.iterdir()) == [f.name]  # nessuna copia con --prova
    for w in SPORCHE + ["Rossi", "Mario", "Conte", "Ferro"]:
        assert not re.search(rf"(?i)(?<![\w]){w}(?![\w])", out), w


def test_pulisci_toglie_le_voci_sbagliate_e_tiene_le_persone(tmp_path, monkeypatch, capsys):
    cassa, _, _, _ = _prepara(tmp_path, monkeypatch)
    _cli(tmp_path, "mappa", "pulisci", "--sessione", "cervellone")
    out = capsys.readouterr().out
    assert re.search(r"Voci tolte: 9\b", out), out
    s = cassa.carica("cervellone")
    for w in SPORCHE + ["Ferro"]:
        assert w.lower() not in s.unita, w
    # cognomi uguali a parole comuni: restano se visti accanto a un nome di battesimo («Mario Rossi») o a un titolo
    # («avv. Conte»)
    for w in ("mario", "rossi", "conte"):
        assert w in s.unita, w
    assert all(p["cognome"] not in {w.lower() for w in SPORCHE} for p in s.persone)
    # le parole tornano parole; le persone restano finte con lo stesso finto di prima
    finto = s.pseudonimizza(TESTO, usa_ner=False).testo
    assert "data di ricezione dell'oggetto" in finto and "successive modificazioni" in finto
    assert "la pronuncia" in finto and "Allegato 123" in finto
    assert "Rossi" not in finto and "Conte" not in finto
    assert s.ripristina(finto).testo == TESTO


def test_pulisci_salva_la_copia_cifrata_della_mappa_precedente(tmp_path, monkeypatch, capsys):
    cassa, vecchia, _, _ = _prepara(tmp_path, monkeypatch)
    _cli(tmp_path, "mappa", "pulisci", "--sessione", "cervellone")
    copia = cassa._file_precedente("cervellone")
    grezzo = copia.read_bytes()
    for w in ("ricezione", "Ricezione", "Rossi", "Mario"):
        assert w.encode() not in grezzo  # cifrata come la cassaforte
    p = cassa.leggi_precedente("cervellone")
    assert p.unita == vecchia.unita and p.id == vecchia.id
    # la copia non è una sessione dell'elenco, e se ne va con la sessione
    assert [x["nome"] for x in cassa.elenco()] == ["cervellone"]
    cassa.elimina("cervellone")
    assert not copia.exists()


def test_pulisci_ripetuta_non_perde_la_copia(tmp_path, monkeypatch, capsys):
    cassa, vecchia, _, _ = _prepara(tmp_path, monkeypatch)
    _cli(tmp_path, "mappa", "pulisci", "--sessione", "cervellone")
    _cli(tmp_path, "mappa", "pulisci", "--sessione", "cervellone")
    assert re.search(r"Voci tolte: 0\b", capsys.readouterr().out)
    assert cassa.leggi_precedente("cervellone").unita == vecchia.unita


def test_pulisci_parola_protetta_e_plurali_maiuscoli(tmp_path, monkeypatch, capsys):
    cassa = _cassa(tmp_path, monkeypatch)
    s = sessione(scadenza_ore=24 * 365, intoccabili=("Villa dei Fiori", "Casa Serenella"))
    s.registra_persona(None, "Villa dei Fiori")   # la denominazione intera, entrata come cognome
    s.registra_persona(None, "SERENELLA")          # una parola della denominazione protetta
    s.registra_persona(None, "NOTIFICAZIONI")      # plurale, tutto maiuscolo
    s.registra_persona("Anna", "Serenella")        # una persona vera con lo stesso cognome: resta
    cassa.salva(s, "cervellone")
    _cli(tmp_path, "mappa", "pulisci", "--sessione", "cervellone", "--prova")
    out = capsys.readouterr().out
    assert re.search(r"parole protette: 1\b", out) and re.search(r"parole del dizionario: 1\b", out), out
    _cli(tmp_path, "mappa", "pulisci", "--sessione", "cervellone")
    s = cassa.carica("cervellone")
    assert "villa dei fiori" not in s.unita and "notificazioni" not in s.unita
    assert "serenella" in s.unita and "anna" in s.unita


def test_pulisci_sessione_inesistente(tmp_path, monkeypatch):
    _cassa(tmp_path, monkeypatch)
    with pytest.raises(SystemExit) as e:
        _cli(tmp_path, "mappa", "pulisci", "--sessione", "nessuna")
    assert "inesistente" in str(e.value.code)


# ------------------------------------------------------------------ 2. sosia rifai
def test_rifai_riscrive_con_la_mappa_pulita(tmp_path, monkeypatch, capsys):
    cassa, vecchia, cartella, (f,) = _prepara(tmp_path, monkeypatch)
    vecchio = f.read_text(encoding="utf-8")
    assert "ricezione" not in vecchio and "Allegato 123" not in vecchio
    _cli(tmp_path, "mappa", "pulisci", "--sessione", "cervellone")
    capsys.readouterr()
    _cli(tmp_path, "rifai", "--sessione", "cervellone", str(cartella))
    out = capsys.readouterr().out
    nuovo = f.read_text(encoding="utf-8")
    assert "data di ricezione dell'oggetto" in nuovo and "successive modificazioni" in nuovo and "Allegato 123" in nuovo
    assert "Rossi" not in nuovo and "Mario" not in nuovo and "Conte" not in nuovo
    s = cassa.carica("cervellone")
    assert s.ripristina(nuovo).testo == TESTO  # ripristino esatto con la mappa pulita
    assert re.search(r"File rifatti: 1\b", out), out
    assert re.search(r"Sostituzioni tolte: [1-9]", out) and re.search(r"Sostituzioni nuove: 0\b", out), out
    for w in ("Rossi", "Mario", "Conte", "ricezione", "Ferro"):
        assert w not in out
    # le persone hanno lo stesso finto di prima
    for k in ("mario", "rossi", "conte"):
        assert vecchia.unita[k]["f"] in vecchio and vecchia.unita[k]["f"] in nuovo


def test_rifai_rilanciato_non_rovina_i_file_gia_rifatti(tmp_path, monkeypatch, capsys):
    cassa, _, cartella, finti = _prepara(tmp_path, monkeypatch, testi=(TESTO, TESTO.replace("Mario", "Giulia")))
    _cli(tmp_path, "mappa", "pulisci", "--sessione", "cervellone")
    _cli(tmp_path, "rifai", "--sessione", "cervellone", str(cartella))
    dopo = [f.read_bytes() for f in finti]
    capsys.readouterr()
    _cli(tmp_path, "rifai", "--sessione", "cervellone", str(cartella))
    out = capsys.readouterr().out
    assert [f.read_bytes() for f in finti] == dopo
    assert re.search(r"File rifatti: 0\b", out) and re.search(r"già rifatti: 2\b", out), out
    s = cassa.carica("cervellone")
    assert s.ripristina(finti[1].read_text(encoding="utf-8")).testo == TESTO.replace("Mario", "Giulia")


def test_rifai_interrotto_lascia_i_file_interi_e_riprende(tmp_path, monkeypatch, capsys):
    cassa, _, cartella, finti = _prepara(tmp_path, monkeypatch, testi=(TESTO, TESTO.replace("Mario", "Giulia")))
    vecchi = [f.read_bytes() for f in finti]
    _cli(tmp_path, "mappa", "pulisci", "--sessione", "cervellone")
    vero_replace, scritti = os.replace, []

    def interrotto(a, b):
        if str(b).endswith(".txt"):
            scritti.append(open(a, "rb").read())  # il file temporaneo contiene solo il testo finto
            raise KeyboardInterrupt
        return vero_replace(a, b)
    monkeypatch.setattr(os, "replace", interrotto)
    with pytest.raises(KeyboardInterrupt):
        _cli(tmp_path, "rifai", "--sessione", "cervellone", str(cartella))
    monkeypatch.setattr(os, "replace", vero_replace)
    assert [f.read_bytes() for f in finti] == vecchi  # nessun file rotto
    assert sorted(p.name for p in cartella.rglob("*") if p.is_file()) == ["doc0.txt", "doc1.txt"]  # nessun avanzo
    assert scritti and all(b"Rossi" not in x and b"Mario" not in x for x in scritti)
    _cli(tmp_path, "rifai", "--sessione", "cervellone", str(cartella))
    assert re.search(r"File rifatti: 2\b", capsys.readouterr().out)
    s = cassa.carica("cervellone")
    assert s.ripristina(finti[0].read_text(encoding="utf-8")).testo == TESTO


def test_rifai_non_scrive_mai_il_testo_vero(tmp_path, monkeypatch, capsys):
    """Ogni byte scritto su disco durante «rifai» (fuori dalla cassaforte cifrata) è testo finto."""
    import pathlib
    cassa, _, cartella, _ = _prepara(tmp_path, monkeypatch)
    _cli(tmp_path, "mappa", "pulisci", "--sessione", "cervellone")
    scritti = []
    for cls, metodo in ((pathlib.Path, "write_bytes"), (pathlib.Path, "write_text")):
        vero = getattr(cls, metodo)

        def spia(self, dati, *a, _vero=vero, **k):
            if "cassa" not in self.parts:
                scritti.append(dati if isinstance(dati, bytes) else dati.encode())
            return _vero(self, dati, *a, **k)
        monkeypatch.setattr(cls, metodo, spia)
    import builtins
    vero_open = builtins.open

    def apri(f, modo="r", *a, **k):
        h = vero_open(f, modo, *a, **k)
        if any(c in modo for c in "wax") and "cassa" not in pathlib.Path(f).parts:
            vecchio_write = h.write

            def write(d):
                scritti.append(d if isinstance(d, bytes) else d.encode())
                return vecchio_write(d)
            h.write = write
        return h
    monkeypatch.setattr(builtins, "open", apri)
    _cli(tmp_path, "rifai", "--sessione", "cervellone", str(cartella))
    assert scritti
    for x in scritti:
        assert b"Rossi" not in x and b"Mario" not in x and b"Conte" not in x


def test_rifai_senza_copia_usa_la_mappa_attuale(tmp_path, monkeypatch, capsys):
    cassa, _, cartella, (f,) = _prepara(tmp_path, monkeypatch)
    prima = f.read_bytes()
    _cli(tmp_path, "rifai", "--sessione", "cervellone", str(cartella))
    assert "nessuna copia" in capsys.readouterr().err.lower()
    assert f.read_bytes() == prima  # stessa mappa, stesse regole: stesso testo
    assert cassa.carica("cervellone").ripristina(f.read_text(encoding="utf-8")).testo == TESTO


# ------------------------------------------------------------------ 7. sosia verifica: i tre conteggi nuovi
def _numero(out, etichetta):
    m = re.search(rf"{etichetta}: (\d+)", out)
    assert m, out
    return int(m.group(1))


def test_verifica_conta_le_parole_del_dizionario_sostituite(tmp_path, monkeypatch, capsys):
    _, _, cartella, _ = _prepara(tmp_path, monkeypatch)
    _cli(tmp_path, "verifica", "--sessione", "cervellone", str(cartella))
    out = capsys.readouterr().out
    assert _numero(out, "Parole del dizionario sostituite") >= 1  # «ricezione» (in minuscolo)
    # dopo la pulizia e il rifacimento: nessuna
    _cli(tmp_path, "mappa", "pulisci", "--sessione", "cervellone")
    _cli(tmp_path, "rifai", "--sessione", "cervellone", str(cartella))
    capsys.readouterr()
    _cli(tmp_path, "verifica", "--sessione", "cervellone", str(cartella))
    out = capsys.readouterr().out
    assert _numero(out, "Parole del dizionario sostituite") == 0
    assert "ricezione" not in out and "Rossi" not in out


def test_verifica_conta_dopo_la_pulizia_anche_sui_testi_non_ancora_rifatti(tmp_path, monkeypatch, capsys):
    _, _, cartella, _ = _prepara(tmp_path, monkeypatch)
    _cli(tmp_path, "mappa", "pulisci", "--sessione", "cervellone")
    capsys.readouterr()
    _cli(tmp_path, "verifica", "--sessione", "cervellone", str(cartella))
    assert _numero(capsys.readouterr().out, "Parole del dizionario sostituite") >= 1


def test_verifica_conta_enti_protetti_con_piu_nomi_finti(tmp_path, monkeypatch, capsys):
    cassa = _cassa(tmp_path, monkeypatch)
    s = sessione(scadenza_ore=24 * 365)
    a = s.registra_persona(None, "Vi1la")["cognome"]     # «Vi1la dei Fiori» letto male dall'OCR
    b = s.registra_persona(None, "FI0RI")["cognome"]     # «VILLA DEI FI0RI»
    c1, c2 = s._citta("Rorna")["f"], s._citta("R0ma")["f"]  # «Tribunale di Rorna», «Tribunale di R0ma»
    cassa.salva(s, "cervellone")
    cartella = tmp_path / "testi"
    cartella.mkdir()
    (cartella / "a.txt").write_text(f"Ricoverato presso {a} dei Fiori.\nAtto del Tribunale di {c1}.\n", encoding="utf-8")
    (cartella / "b.txt").write_text(f"Dimesso da VILLA DEI {b.upper()}.\nTRIBUNALE DI {c2.upper()}, sez. II.\n",
                                    encoding="utf-8")
    _cli(tmp_path, "verifica", "--sessione", "cervellone", str(cartella))
    out = capsys.readouterr().out
    assert _numero(out, "Enti protetti con più di un nome finto") == 2, out
    assert "Rorna" not in out and "Fiori" not in out


def test_verifica_un_solo_nome_finto_per_ente_non_si_conta(tmp_path, monkeypatch, capsys):
    cassa = _cassa(tmp_path, monkeypatch)
    s = sessione(scadenza_ore=24 * 365)
    c1 = s._citta("Rorna")["f"]
    a = s.registra_persona(None, "Vi1la")["cognome"]
    cassa.salva(s, "cervellone")
    cartella = tmp_path / "testi"
    cartella.mkdir()
    (cartella / "a.txt").write_text(f"Tribunale di {c1}. Tribunale di {c1}. Tribunale di Roma. Presso {a} dei Fiori.\n",
                                    encoding="utf-8")
    _cli(tmp_path, "verifica", "--sessione", "cervellone", str(cartella))
    assert _numero(capsys.readouterr().out, "Enti protetti con più di un nome finto") == 0


def test_verifica_conta_persone_con_piu_nomi_finti(tmp_path, monkeypatch, capsys):
    cassa = _cassa(tmp_path, monkeypatch)
    s = sessione(scadenza_ore=24 * 365)
    f1 = s.registra_persona("Mario", "Rossi")
    f2 = s.registra_persona(None, "Ross i")["cognome"]   # la stessa scritta spezzata dall'OCR: un altro finto
    g = s.registra_persona("Anna", "Bianchi")["cognome"]  # un'altra persona, con un solo finto
    cassa.salva(s, "cervellone")
    cartella = tmp_path / "testi"
    cartella.mkdir()
    (cartella / "a.txt").write_text(f"{f1['nome']} {f1['cognome']} e la sig.ra {g}.\n", encoding="utf-8")
    (cartella / "b.txt").write_text(f"Il sig. {f2} ha firmato.\n", encoding="utf-8")
    _cli(tmp_path, "verifica", "--sessione", "cervellone", str(cartella))
    out = capsys.readouterr().out
    assert _numero(out, "Persone con più di un nome finto") == 1, out
    assert "Rossi" not in out and "Bianchi" not in out


def test_verifica_conteggi_nuovi_a_zero_su_testi_buoni(tmp_path, monkeypatch, capsys):
    cassa = _cassa(tmp_path, monkeypatch)
    s = sessione(scadenza_ore=24 * 365)
    testo = ("Il sig. Mario Rossi, ricoverato presso Villa dei Fiori, ha ricevuto la sentenza del Tribunale di Roma "
             "in data di ricezione 3 marzo 2024. Rossi M. ha firmato.\n")
    finto = s.pseudonimizza(testo, usa_ner=False).testo
    cassa.salva(s, "cervellone")
    cartella = tmp_path / "testi"
    cartella.mkdir()
    (cartella / "a.txt").write_text(finto, encoding="utf-8")
    _cli(tmp_path, "verifica", "--sessione", "cervellone", str(cartella))
    out = capsys.readouterr().out
    for etichetta in ("Parole del dizionario sostituite", "Enti protetti con più di un nome finto",
                      "Persone con più di un nome finto"):
        assert _numero(out, etichetta) == 0, (etichetta, out)


def test_comandi_in_inglese(tmp_path, monkeypatch, capsys):
    cassa, _, cartella, (f,) = _prepara(tmp_path, monkeypatch)
    _cli(tmp_path, "map", "clean", "--session", "cervellone", "--dry-run")
    assert re.search(r"Voci da togliere: 9\b", capsys.readouterr().out)
    _cli(tmp_path, "map", "clean", "--session", "cervellone")
    _cli(tmp_path, "redo", "--session", "cervellone", str(cartella))
    assert re.search(r"File rifatti: 1\b", capsys.readouterr().out)
    assert cassa.carica("cervellone").ripristina(f.read_text(encoding="utf-8")).testo == TESTO

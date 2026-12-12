"""Controllo delle fughe sui testi già pseudonimizzati (Sessione.verifica_uscita e «sosia verifica»), e le fughe vere
che il controllo ha trovato su testi brevi inventati come quelli di un archivio di atti (email con firma, PEC,
lettere di banca, intestazioni di avvocati, ricevute di bonifico). Tutti i nomi, i codici e i numeri sono inventati.
"""
import datetime as dt
import random
import re

import pytest

from sosia import Configurazione, Sessione
from sosia import generatori as G
from sosia import validatori as V
from sosia.cassaforte import Cassaforte
from sosia.cli import principale
from sosia.sessione import canon

CF = V.genera_cf("Pagliarulo", "Rachele", dt.date(1984, 4, 5), "M", "D612")   # PGLRHL84D05D612V: «L.8» dentro
CF2 = V.genera_cf("Ferrigno", "Gennaro", dt.date(1989, 11, 23), "F", "G535")  # FRRGNR89S63G535N: «N.R.8» dentro


def _iban(rng=random.Random(5)):
    return G.finto_iban(rng, "IT60X0542811101000000123456", "casuale")


def _cervellone():
    return Sessione(Configurazione(seme=7, date="nascita", fuga_sensibili=True, aziende=False, sanitari="segnala",
                                   intoccabili=("Villa dei Fiori",), atti_pubblici=True, scadenza_ore=24 * 365,
                                   schemi_intoccabili=(r"\[fonte:[^\]\n]*\]", r"\[\[pagina \d+\]\]")))


IBAN_VERO = _iban()
LETTERA = (f"Gentile Sig. Ernesto Scognamiglio,\nle comunichiamo le coordinate del conto: IBAN {IBAN_VERO}.\n"
           f"Codice fiscale: {V.genera_cf('Scognamiglio', 'Ernesto', dt.date(1961, 3, 14), 'M', 'A717')}\n"
           "Partita IVA: 04812350658\nemail: ernesto.scognamiglio@libero.it - tel. 089 2754310 - cell. 347 1928374\n"
           "Via dei Mulini 14, 84091 Battipaglia (SA)\n")


def _conta(s, testo):
    return s.verifica_uscita(testo)


def test_tutto_finto_dopo_sosia():
    s = _cervellone()
    finto = s.pseudonimizza(LETTERA, usa_ner=False).testo
    esito = _conta(s, finto)
    for tipo in ("IBAN", "CF", "PIVA", "EMAIL", "TELEFONO", "INDIRIZZO"):
        assert esito[tipo]["vero_rimasto"] == 0, (tipo, esito)
        assert esito[tipo]["finto"] >= 1, (tipo, esito)
    assert esito["TELEFONO"]["finto"] == 2 and esito["INDIRIZZO"]["finto"] == 2
    # di serie solo numeri, mai i valori
    assert all(isinstance(n, int) for d in esito.values() for n in d.values())


def test_vero_rimesso_a_mano_si_conta_come_fuga():
    s = _cervellone()
    finto = s.pseudonimizza(LETTERA, usa_ner=False).testo
    iban_finto = re.search(r"IBAN (\S+)\.", finto).group(1)
    assert iban_finto != IBAN_VERO
    # un IBAN vero rimesso di proposito accanto a quello finto, e un'email vera
    sporco = finto + f"\nAltro conto: {IBAN_VERO}\nRispondere a ernesto.scognamiglio@libero.it\n"
    esito = s.verifica_uscita(sporco, valori=True)
    assert esito["IBAN"]["vero_rimasto"] == [IBAN_VERO]
    assert esito["IBAN"]["finto"] == [iban_finto]
    assert esito["EMAIL"]["vero_rimasto"] == ["ernesto.scognamiglio@libero.it"]
    assert _conta(s, sporco)["IBAN"] == {"finto": 1, "vero_rimasto": 1, "sconosciuto": 0}


@pytest.mark.parametrize("scritto", [
    lambda x: " ".join(x[i:i + 4] for i in range(0, len(x), 4)),           # a gruppi di quattro
    lambda x: x[:15] + "\n" + x[15:],                                       # spezzato su due righe
    lambda x: " ".join(x[i:i + 4] for i in range(0, 8, 4)) + "\n[[pagina 2]]\n" + x[8:],
    lambda x: x[:4] + "-" + x[4:],
])
def test_vero_rimasto_anche_spezzato(scritto):
    s = _cervellone()
    finto = s.pseudonimizza(LETTERA, usa_ner=False).testo
    esito = _conta(s, finto + "\nIBAN " + scritto(IBAN_VERO) + "\n")
    assert esito["IBAN"]["vero_rimasto"] == 1


def test_telefono_e_partita_iva_veri_rimasti():
    s = _cervellone()
    finto = s.pseudonimizza(LETTERA, usa_ner=False).testo
    esito = _conta(s, finto + "\nfax 089/275.43.10 - P.IVA 048 123 506 58\n")
    assert esito["TELEFONO"]["vero_rimasto"] == 1
    assert esito["PIVA"]["vero_rimasto"] == 1
    # cifre in fila che non sono il telefono vero non contano: «2089 2754310» non è «089 2754310»
    assert _conta(s, finto + "\nprotocollo 2089 2754310\n")["TELEFONO"]["vero_rimasto"] == 0


def test_sconosciuto_e_niente_cambia_nella_sessione():
    s = _cervellone()
    finto = s.pseudonimizza(LETTERA, usa_ner=False).testo
    prima = s.a_dizionario()
    altro = _iban(random.Random(99))
    esito = s.verifica_uscita(finto + f"\nIBAN dell'ente: {altro}\nnumero verde 800 123 456\n", valori=True)
    assert esito["IBAN"]["sconosciuto"] == [altro]
    assert esito["IBAN"]["vero_rimasto"] == []
    assert s.a_dizionario() == prima


def test_citta_finta_che_e_anche_vera_non_e_una_fuga():
    """Il finto di una città resta un finto anche se un altro documento ha la stessa città come vera."""
    s = _cervellone()
    uscito = s.pseudonimizza("Il sig. Carmine Capuozzo abita in Via Roma 3, 80021 Afragola (NA).", usa_ner=False).testo
    finta = s.valori["CITTA|afragola"]["f"]
    s.pseudonimizza(f"La sig.ra Tiziana Ferrigno abita in Via Napoli 7, 84100 {finta}.", usa_ner=False)
    assert f"CITTA|{canon('CITTA', finta)}" in s.valori  # ora è anche una città vera
    # un comune già visto come vero non diventa più il finto di un altro
    s.pseudonimizza("Il sig. Ottavio Vitolo abita in Via Milano 1, 84025 Eboli (SA).", usa_ner=False)
    assert s.valori["CITTA|eboli"]["f"] not in {v["r"] for k, v in s.valori.items() if k.startswith("CITTA|")}
    esito = _conta(s, uscito)
    assert esito["INDIRIZZO"] == {"finto": 2, "vero_rimasto": 0, "sconosciuto": 0}


# ------------------------------------------------------------------ fughe vere trovate con il controllo
@pytest.mark.parametrize("testo", [
    f"Avv. Rachele Pagliarulo\nC.F. {'.'.join(CF)} - P.IVA 40772340705\n",           # «L.8»: legge n. 8
    f"STUDIO LEGALE\nAvv. GENNARO FERRIGNO\nCod. fisc. {'.'.join(CF2)}\nP. IVA 20539580561\n",  # «N.R.8»: un ruolo
    f"C.F. {'.'.join(CF)}\n",                                                         # niente altro nel testo
    f"cod. fisc. {'.'.join(CF2)}",
])
def test_codice_fiscale_puntato_mai_in_chiaro(testo):
    s = _cervellone()
    e = s.pseudonimizza(testo, usa_ner=False)
    assert s.ripristina(e.testo).testo == testo
    for cf in (CF, CF2):
        assert cf not in re.sub(r"[.\s]", "", e.testo).upper()
    esito = _conta(s, e.testo)
    assert esito["CF"]["vero_rimasto"] == 0 and esito["CF"]["sconosciuto"] == 0 and esito["CF"]["finto"] == 1


@pytest.mark.parametrize("scritto", ["128 153 304 64", "128.153.304.64", "IT 128 153 304 64", "12815 330464"])
@pytest.mark.parametrize("etichetta", ["P.IVA ", "Partita IVA: ", "Partita I.V.A. n. ", "P. IVA "])
def test_partita_iva_a_gruppi_sostituita(scritto, etichetta):
    piva = "12815330464"
    assert V.piva_valida(piva)
    s = _cervellone()
    testo = f"MALAFRONTE ERNESTO - Ditta individuale\n{etichetta}{scritto}\nVia dei Mulini 3 - 80021 Afragola (NA)\n"
    e = s.pseudonimizza(testo, usa_ner=False)
    assert piva not in re.sub(r"\D", "", e.testo)
    assert s.ripristina(e.testo).testo == testo
    assert _conta(s, e.testo)["PIVA"]["vero_rimasto"] == 0
    # stessa partita IVA, stesso finto, anche scritta di fila
    f1 = re.sub(r"\D", "", e.testo.split(etichetta.strip()[-3:], 1)[1].split("\n")[0])
    e2 = s.pseudonimizza(f"Partita IVA {piva}", usa_ner=False)
    assert re.sub(r"\D", "", e2.testo) == f1


# ------------------------------------------------------------------ riga di comando
def _prepara(tmp_path, monkeypatch):
    monkeypatch.setenv("SOSIA_PAROLA", "una-parola-lunga-di-prova")
    cassa = Cassaforte(tmp_path / "cassa")
    s = _cervellone()
    finto = s.pseudonimizza(LETTERA, usa_ner=False).testo
    cassa.salva(s, "archivio")
    cartella = tmp_path / "usciti"
    (cartella / "sotto").mkdir(parents=True)
    (cartella / "a.txt").write_text(finto, encoding="utf-8")
    (cartella / "sotto" / "b.md").write_text(finto + f"\nIBAN {IBAN_VERO}\n", encoding="utf-8")
    (cartella / "c.bin").write_bytes(b"\x00\x01")
    return cassa, cartella


def test_cli_verifica_solo_conteggi_e_cassaforte_intatta(tmp_path, monkeypatch, capsys):
    cassa, cartella = _prepara(tmp_path, monkeypatch)
    file_sessione = cassa._file("archivio")
    prima = (file_sessione.read_bytes(), file_sessione.stat().st_mtime_ns)
    with pytest.raises(SystemExit) as uscita:
        principale(["--cassaforte", str(tmp_path / "cassa"), "verifica", "--sessione", "archivio", str(cartella)])
    assert uscita.value.code == 1  # almeno un file con un dato vero
    out = capsys.readouterr().out
    assert "File letti: 2" in out and "File con almeno un VERO RIMASTO: 1" in out
    assert re.search(r"IBAN: finti 2, VERI RIMASTI 1, sconosciuti 0", out), out
    assert IBAN_VERO not in out and "Scognamiglio" not in out.replace(" ", "") and "@" not in out
    assert (file_sessione.read_bytes(), file_sessione.stat().st_mtime_ns) == prima
    assert sorted(p.name for p in file_sessione.parent.iterdir()) == [file_sessione.name]


def test_cli_verifica_valori_solo_a_richiesta(tmp_path, monkeypatch, capsys):
    cassa, cartella = _prepara(tmp_path, monkeypatch)
    principale(["--cassaforte", str(tmp_path / "cassa"), "verifica", "--sessione", "archivio", str(cartella / "a.txt")])
    out = capsys.readouterr().out
    assert "File con almeno un VERO RIMASTO: 0" in out
    with pytest.raises(SystemExit):
        principale(["--cassaforte", str(tmp_path / "cassa"), "verify", "--session", "archivio", "--valori",
                    str(cartella / "sotto" / "b.md")])
    assert IBAN_VERO in capsys.readouterr().out


# ------------------------------------------------------------------ indirizzi con parole degli atti
@pytest.mark.parametrize("via", ["Viale della Repubblica, n.7/B", "Via della Repubblica n. 12", "Via del Tribunale, n. 7",
                                 "Piazza della Sentenza, n. 3", "Corso Cortese, n. 5"])
def test_indirizzo_con_parola_degli_atti_sostituito(via):
    """Con atti_pubblici il civico dopo «Repubblica», «Tribunale», «Sentenza» era preso per il numero di un atto e
    restava fermo, e con lui restava vero l'intero indirizzo."""
    s = _cervellone()
    testo = f"Federico Cattani\n{via}\n91158 Trapani\n"
    e = s.pseudonimizza(testo, usa_ner=False)
    assert via not in e.testo
    assert s.ripristina(e.testo).testo == testo
    assert _conta(s, e.testo)["INDIRIZZO"]["sconosciuto"] == 0


def test_numeri_degli_atti_restano_fermi_accanto_a_un_indirizzo():
    s = _cervellone()
    testo = ("Il Tribunale di Salerno, Via Roma 3, con sentenza n. 812/2023 ha deciso in via definitiva con "
             "sentenza n. 45/2020 la causa R.G. n. 3150/2021 del sig. Federico Cattani.")
    e = s.pseudonimizza(testo, usa_ner=False)
    for n in ("812/2023", "45/2020", "3150/2021"):
        assert n in e.testo


def test_date_e_pezzi_di_numeri_non_sono_fughe():
    """Il controllo sui testi già finti non conta come fughe le date («02/03/2021» ha le cifre di un telefono della
    mappa) né le 11 cifre di una partita IVA che stanno dentro un numero più lungo («123.123456789031»). Una partita
    IVA vera rimasta, anche a gruppi o dopo un importo, si conta ancora."""
    s = Sessione(Configurazione(seme=1, date="nascita"))
    s.pseudonimizza("Tel. 02 0320 21 - P.IVA 12345678903, chiamare.", usa_ner=False)
    for testo in ("Udienza del 02/03/2021, rinvio.", "Data\t2021-03-02 00:00:00\tok",
                  "Importo\t123.123456789031\tok", "Importo 9912345678903 totale"):
        r = s.verifica_uscita(testo)
        assert all(d["vero_rimasto"] == 0 for d in r.values()), (testo, r)
    for testo in ("P.IVA 12345678903", "Importo 123.45 12345678903", "P.IVA 123 456 789 03.", "tel. 02 0320 21"):
        r = s.verifica_uscita(testo)
        assert sum(d["vero_rimasto"] for d in r.values()) >= 1, (testo, r)

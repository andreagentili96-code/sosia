"""Fogli di calcolo e mastrini passati come testo tabellare (celle separate da TAB, come li produce chi legge un
Excel con openpyxl, o colonne separate da spazi, come in una stampa PDF di un gestionale), con la configurazione di
chi passa migliaia di documenti nella stessa sessione. Le celle numeriche (importi, numeri di fattura e di documento,
giorni, tassi, codici di conto), le date, le voci di bilancio e i riferimenti di cella non cambiano; i nomi delle
persone sì; il ripristino ridà il testo esatto. Tutti i dati sono inventati (vedi tabelle_inventate.py)."""
from __future__ import annotations

import datetime as dt
import re

from sosia import Configurazione, Sessione
from sosia import validatori as V

import tabelle_inventate as T

RIFERIMENTO_DI_LEGGE = (
    r"(?i)\b(?:d\.?\s?lgs\.?|d\.?\s?l\.?|d\.?\s?p\.?\s?r\.?|d\.?\s?p\.?\s?c\.?\s?m\.?|d\.?\s?m\.?|l\.?\s?r\.?|l\.|"
    r"legge(?:\s+regionale)?|decreto(?:\s+legislativo|[- ]legge|\s+ministeriale)?|regolamento\s+\(?UE\)?)"
    r"\s*(?:n\.?\s*)?\d{1,4}\s*(?:/|\s+del\s+(?:\d{1,2}[./]\d{1,2}[./])?)\s*\d{2,4}\b")


def sessione(**kw) -> Sessione:
    cfg = dict(seme=5, date="nascita", fuga_sensibili=True, aziende=False, sanitari="segnala",
               intoccabili=("Villa dei Fiori",),
               schemi_intoccabili=(r"\[fonte:[^\]\n]*\]", r"\[\[pagina \d+\]\]", RIFERIMENTO_DI_LEGGE))
    cfg.update(kw)
    return Sessione(Configurazione(**cfg))


def a_pezzi(testo: str, n: int) -> list[str]:
    """Tagliato a fine riga, come i testi lunghi passati a pezzi nella stessa sessione."""
    out, cur = [], 0
    while cur < len(testo):
        fine = len(testo) if cur + n >= len(testo) else testo.rfind("\n", cur, cur + n) + 1 or cur + n
        out.append(testo[cur:fine])
        cur = fine
    return out


def passa(s: Sessione, testo: str, pezzo: int | None = None) -> str:
    finto = "".join(s.pseudonimizza(p).testo for p in (a_pezzi(testo, pezzo) if pezzo else [testo]))
    tornato = "".join(s.ripristina(p).testo for p in (a_pezzi(finto, pezzo) if pezzo else [finto]))
    assert tornato == testo
    return finto


def test_scadenzario_celle_identiche_intero_e_a_pezzi():
    s = sessione()
    testo, persone = T.scadenzario(160, seme=3)
    assert len(testo) > 14000 and persone
    finto = passa(s, testo)
    assert T.difetti_celle(testo, finto, persone) == []
    # un altro scadenzario nella stessa sessione, a pezzi: la mappa cresciuta non tocca i numeri
    testo2, persone2 = T.scadenzario(160, seme=4)
    finto2 = passa(s, testo2, pezzo=5000)
    assert T.difetti_celle(testo2, finto2, persone2) == []
    assert "⟦S" not in finto + finto2


def test_mastrino_voci_di_bilancio_e_pag_anche_in_modalita_fuga():
    for modo in ("bilanciata", "fuga"):
        s = sessione(modalita=modo, blocca_fughe=False)
        testo, persone = T.mastrino(10, seme=6)
        finto = passa(s, testo, pezzo=6000)
        assert T.difetti_celle(testo, finto, persone) == [], modo
        assert finto.count("PAG. ") == testo.count("PAG. ") and finto.count("Pag. ") == testo.count("Pag. ")
        for voce in ("RATEI PASSIVI", "Canoni di locazione", "ERARIO C/IVA", "Fornitori Italia", "GIROCONTO"):
            assert finto.count(voce) == testo.count(voce), (modo, voce)


def test_mastrino_stampato_a_colonne_di_spazi_con_ocr():
    testo, persone = T.mastrino(6, seme=9)
    testo = re.sub(r"(?m)^(PAG\.|Pag\.) (\d+)\t(.*)$", r"\3    Data stampa 15/O1/2O22    \1 \2", testo)
    testo = testo.replace("Esercizio 2021", "Esercizio 2O21").replace("\t", "   ")
    s = sessione(modalita="fuga", blocca_fughe=False)
    finto = passa(s, testo)
    numeri = re.compile(r"[\dOl][\dOl.,/:-]*\d|\d")
    assert numeri.findall(finto) == numeri.findall(testo)
    assert finto.count("Pag.") == testo.count("Pag.") and "Erario" in finto
    assert not any(re.search(rf"\b{w}\b", finto) for w in persone)


def test_salvataggio_ricarica_e_numeri_gia_in_mappa():
    """Una lettera con «fattura n. 1004» (sostituito, come sempre fuori dalle tabelle) mette il numero in mappa:
    nel foglio che segue, anche dopo salvataggio e ricarica, la cella «1004» e la descrizione restano vere."""
    s = sessione()
    lettera = "Il sig. Mario Rossi sollecita il pagamento della fattura n. 1004 e della nota di credito n. 1010.\n"
    e = s.pseudonimizza(lettera)
    assert "1004" not in e.testo  # fuori dalle tabelle le regole non cambiano
    s2 = Sessione.da_dizionario(s.a_dizionario())
    testo, persone = T.scadenzario(40, seme=3)
    assert "\n1004\t" in testo and "fattura n. 1010" in testo
    finto = passa(s2, testo)
    assert T.difetti_celle(testo, finto, persone) == []
    assert s2.ripristina(s2.pseudonimizza(lettera).testo).testo == lettera


def test_date_delle_celle_restano_date_valide():
    testo, persone = T.scadenzario(60, seme=2)
    # date="nascita": nessuna data di questo foglio è una data di nascita, restano tutte identiche
    s = sessione()
    finto = passa(s, testo)
    assert T.DATA_EXCEL.findall(finto) == T.DATA_EXCEL.findall(testo)
    # tutte le date spostate: restano date valide, nello stesso formato, e tornano esatte
    s = sessione(date=True)
    finto = passa(s, testo)
    date = T.DATA_EXCEL.findall(finto)
    assert len(date) == len(T.DATA_EXCEL.findall(testo))
    for a, m, g in date:
        dt.date(int(a), int(m), int(g))
    assert T.difetti_celle(re.sub(T.DATA_EXCEL, "D", testo), re.sub(T.DATA_EXCEL, "D", finto), persone) == []


def test_riferimenti_di_cella_anche_nel_testo():
    s = sessione(modalita="fuga", blocca_fughe=False)
    testo = ("Il consulente ha ricalcolato gli interessi nelle celle C3:C40 del foglio Calcolo, con il totale in "
             "Foglio2!D7 e in 'Estratto conto'!B12; vedi anche Foglio2!B16.\n")
    finto = passa(s, testo)
    for r in ("C3:C40", "Foglio2!D7", "'Estratto conto'!B12", "Foglio2!B16"):
        assert r in finto
    # si protegge la cella, non il nome del foglio: un foglio che si chiama come una persona si sostituisce
    testo = "Totale nel foglio del sig. Mario Rossi, cella 'Mario Rossi'!C5:C9.\n"
    finto = passa(s, testo)
    assert "Rossi" not in finto and "'!C5:C9." in finto


def test_codice_del_conto_dopo_un_orario_non_e_un_telefono():
    """«10:00:00\\t20.05.001»: la fine dell'orario e il codice del conto nella cella dopo non sono un telefono."""
    for modo in ("bilanciata", "fuga"):
        s = sessione(modalita=modo, blocca_fughe=False)
        testo = ("Data\tOra\tConto\tDescrizione\tImporto\n"
                 "2021-03-15 00:00:00\t10:00:00\t20.05.001\tFornitori Italia\t1234.56\n"
                 "2021-03-16 00:00:00\t11:30:00\t20.05.001 Fornitori Italia\tGiroconto\t20.05\n"
                 "2021-03-17 00:00:00\t00\t20.05.001\t00\t20.05.002 Crediti verso clienti\n")
        finto = passa(s, testo)
        assert finto == testo, modo


def test_dati_personali_nelle_tabelle_restano_sostituiti():
    """Le celle protette sono solo numeri «da foglio di calcolo»: telefoni, codici fiscali e nomi si sostituiscono."""
    s = sessione()
    cf = V.genera_cf("Esposito", "Gennaro", dt.date(1971, 5, 9), "M", "F839")
    testo = ("Nominativo\tCodice fiscale\tTelefono\tCellulare\tImporto\n"
             f"Esposito Gennaro\t{cf}\t081 5551234\t3331234567\t1234.5\n")
    finto = passa(s, testo)
    for vero in ("Esposito", "Gennaro", cf, "081 5551234", "3331234567"):
        assert vero not in finto
    assert finto.endswith("\t1234.5\n")


def test_telefoni_e_documenti_nelle_tabelle_restano_sostituiti():
    """La protezione delle celle numeriche non copre i dati personali: un telefono nordamericano («617.555.0134») non
    è un codice di conto e un numero di 7 cifre può essere un documento d'identità."""
    s = sessione()
    for testo, veri in (("Name\tPhone\nJohn Smith\t617.555.0134\nAnna Lee\t630.555.0172\n",
                         ("617.555.0134", "630.555.0172")),
                        ("Nome  Cognome  Documento\nMario  Bianco   7741023\nLuca   Greco    7741024\n",
                         ("7741023", "7741024"))):
        finto = s.pseudonimizza(testo, usa_ner=False).testo
        for vero in veri:
            assert vero not in finto, vero
        assert s.ripristina(finto).testo == testo

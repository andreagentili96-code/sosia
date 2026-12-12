"""Generatori di fogli contabili inventati, come li passa a Sosia chi trasforma Excel in testo (openpyxl,
data_only=True): una riga «[[foglio Nome]]», poi una riga per riga del foglio con le celle unite da TAB e str(valore)
(date «2021-03-15 00:00:00», numeri «1234.56», interi «12»). Tutti i dati sono inventati.

Servono alla prova tests/test_tabelle_contabili.py e, con dimensioni grandi, alla riproduzione dei casi da 500.000
caratteri. Ogni generatore restituisce il testo e l'elenco dei nomi di persona inventati che contiene."""
from __future__ import annotations

import datetime as dt
import random
import re

# fornitori e clienti persone fisiche (inventati): devono essere sostituiti
PERSONE = [("Mario", "Rossi"), ("Gennaro", "Esposito"), ("Anna", "Russo"), ("Luca", "Ferrari"),
           ("Carmela", "De Luca"), ("Salvatore", "Coppola"), ("Giuseppina", "Romano"), ("Vincenzo", "Marino")]
# società inventate (con aziende=False restano come sono)
SOCIETA = ["Alfa Forniture S.r.l.", "Beta Servizi S.p.A.", "Gamma Elettrica S.n.c.", "Delta Pulizie S.r.l.",
           "Omega Trasporti S.r.l.", "Sigma Informatica S.r.l."]
EVENTI = ["pagamento", "nota di credito", "sollecito", "pagamento parziale", "storno", "messa in mora"]

# voci di bilancio (piano dei conti): nessuna parola deve cambiare
VOCI = [("60.10.005", "Spese telefoniche"), ("60.20.010", "Canoni di locazione"), ("25.10.001", "Ratei passivi"),
        ("40.01.000", "Fornitori Italia"), ("60.30.015", "Energia elettrica"), ("60.40.020", "Manutenzioni e riparazioni"),
        ("60.50.001", "Spese postali e valori bollati"), ("61.10.003", "Consulenze legali e notarili"),
        ("62.20.008", "Assicurazioni diverse"), ("63.10.002", "Interessi passivi bancari"),
        ("25.20.004", "Risconti attivi"), ("20.10.001", "Crediti verso clienti"), ("10.20.001", "Banca c/c ordinario"),
        ("30.10.002", "Erario c/IVA"), ("64.10.007", "Cancelleria e stampati"), ("60.60.012", "Pulizia locali"),
        ("65.10.001", "Oneri diversi di gestione"), ("66.20.003", "Sopravvenienze passive"),
        ("40.02.000", "Fornitori Estero"), ("50.10.001", "Debiti tributari")]
CONTROPARTITE = [("10.20.001", "Banca c/c ordinario"), ("40.01.000", "Fornitori Italia"), ("30.10.002", "Erario c/IVA"),
                 ("20.10.001", "Crediti verso clienti"), ("25.10.001", "Ratei passivi"), ("10.10.001", "Cassa contanti")]
DESCRIZIONI = ["Fattura n. {n} del {d}", "Pagamento fattura {n}", "Giroconto di chiusura", "Bonifico fattura {n}",
               "Nota di credito n. {n}", "Rateo di competenza", "Storno registrazione {n}", "Canone mese di {m}",
               "Bolletta periodo {m}", "Riscontro competenza {m}"]
MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre",
        "novembre", "dicembre"]


def _excel_data(d: dt.date) -> str:
    return str(dt.datetime(d.year, d.month, d.day))


def _excel_num(x: float) -> str:
    return str(round(x, 2))


def _col(i: int) -> str:
    return "ABCDEFGHIJKLMNOP"[i]


def scadenzario(righe: int = 200, seme: int = 1) -> tuple[str, list[str]]:
    """Scadenzario fatture con calcolo degli interessi di mora (due fogli: scadenzario ed estratto conto)."""
    r = random.Random(seme)
    persone = []
    out = ["[[foglio Scadenzario]]",
           "Scadenzario fatture e calcolo interessi di mora",
           "Creditore\tAlfa Forniture S.r.l.\t\tTasso BCE + 8 punti",
           "N. fattura\tData\tScadenza\tImporto\tGiorni\tTasso\tInteresse\tBollo\tEvento\tRif.\tDebitore\tNote"]
    base = dt.date(2019, 1, 10)
    tot_imp = tot_int = 0.0
    for i in range(righe):
        num = 1000 + i
        data = base + dt.timedelta(days=3 * i)
        scad = data + dt.timedelta(days=r.choice([30, 60, 90]))
        imp = round(r.uniform(150, 25000), 2)
        giorni = r.randint(10, 900)
        tasso = r.choice([8.0, 8.15, 9.5, 11.5, 12.15])
        interesse = round(imp * tasso / 100 * giorni / 365, 2)
        bollo = r.choice([2, 2.0, 0, 16])
        evento = r.choice(EVENTI)
        riga = 5 + i
        rif = r.choice([f"B{riga}", f"C3:C{riga}", f"D{riga}", f"G5:G{riga}", f"Foglio2!B{riga}", f"$C${riga}"])
        if r.random() < 0.12:
            nome, cognome = r.choice(PERSONE)
            persone += [nome, cognome]
            debitore = r.choice([f"{nome} {cognome}", f"{cognome} {nome}", f"{cognome.upper()} {nome.upper()}"])
        else:
            debitore = r.choice(SOCIETA)
        nota = r.choice(["", "", f"vedi {rif}", f"interessi su {_col(r.randint(1, 7))}{riga}",
                         f"saldo al {_excel_data(scad)}", "contestata", "None"])
        tot_imp += imp
        tot_int += interesse
        out.append("\t".join([str(num), _excel_data(data), _excel_data(scad), _excel_num(imp), str(giorni),
                              _excel_num(tasso), _excel_num(interesse), str(bollo), evento, rif, debitore, nota]))
        if i % 40 == 39:
            out.append("\t".join(["Subtotale", "", "", _excel_num(tot_imp), "", "", _excel_num(tot_int), "", "",
                                  f"D5:D{riga}", "", ""]))
    out.append("\t".join(["Totale", "", "", _excel_num(tot_imp), "", "", _excel_num(tot_int), "", "", f"D5:D{4 + righe}",
                          "", ""]))
    out += ["", "[[foglio Estratto conto]]", "Data\tDescrizione\tDare\tAvere\tSaldo\tRif."]
    saldo = 0.0
    for i in range(righe // 2):
        d = base + dt.timedelta(days=5 * i)
        ev = r.choice(EVENTI)
        dare = round(r.uniform(100, 9000), 2) if i % 3 else 0
        avere = round(r.uniform(50, 4000), 2) if not i % 3 else 0
        saldo = round(saldo + dare - avere, 2)
        out.append("\t".join([_excel_data(d), f"{ev.capitalize()} fattura n. {1000 + 2 * i}", _excel_num(dare),
                              _excel_num(avere), _excel_num(saldo), f"E{6 + i}"]))
    return "\n".join(out) + "\n", sorted(set(persone))


def _it(x: float) -> str:
    s = f"{x:,.2f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def mastrino(pagine: int = 20, seme: int = 2, righe_pagina: int = 25) -> tuple[str, list[str]]:
    """Mastrino contabile stampato da un gestionale: intestazione «Pag. N», conto, movimenti con contropartita."""
    r = random.Random(seme)
    persone = []
    out = []
    data = dt.date(2021, 1, 4)
    doc = 1
    conto_i = 0
    saldo = 0.0
    for p in range(1, pagine + 1):
        maiuscolo = p % 2 == 0  # molti gestionali stampano voci e descrizioni in maiuscolo
        out += [f"[[pagina {p}]]", f"{'PAG.' if maiuscolo else 'Pag.'} {p}\tMASTRINO CONTABILE\tEsercizio 2021",
                "Alfa Forniture S.r.l.\tSede di Salerno"]
        if p == 1 or r.random() < 0.3:
            conto_i = (conto_i + 1) % len(VOCI)
            saldo = 0.0
        codice, voce = VOCI[conto_i]
        voce = voce.upper() if maiuscolo else voce
        out += [f"Conto\t{codice}\t{voce}",
                "Data reg.\tN. doc.\tData doc.\tDescrizione\tContropartita\tDare\tAvere\tSaldo",
                f"\t\t\tSaldo iniziale\t\t\t\t{_it(saldo)}"]
        for _ in range(righe_pagina):
            data += dt.timedelta(days=r.choice([0, 1, 2]))
            doc += r.randint(1, 3)
            if r.random() < 0.15:
                nome, cognome = r.choice(PERSONE)
                persone += [nome, cognome]
                cp = f"40.01.{r.randint(100, 999)} {r.choice([f'{cognome} {nome}', f'{cognome.upper()} {nome.upper()}'])}"
            else:
                c, v = r.choice(CONTROPARTITE)
                cp = f"{c} {v.upper() if maiuscolo else v}"
            importo = round(r.uniform(5, 8000), 2)
            dare, avere = (importo, 0.0) if r.random() < 0.6 else (0.0, importo)
            saldo = round(saldo + dare - avere, 2)
            descr = r.choice(DESCRIZIONI).format(n=doc, d=data.strftime("%d/%m/%Y"), m=r.choice(MESI))
            descr = descr.upper() if maiuscolo else descr
            out.append("\t".join([data.strftime("%d/%m/%Y"), str(doc), (data - dt.timedelta(days=2)).strftime("%d/%m/%Y"),
                                  descr, cp, _it(dare) if dare else "", _it(avere) if avere else "", _it(saldo)]))
        out += [f"\t\t\tTotale conto {codice}\t\t\t\t{_it(saldo)}", ""]
    return "\n".join(out) + "\n", sorted(set(persone))


# ------------------------------------------------------------------ controlli
NUMERI = re.compile(r"\d[\d.,:/!$-]*\d|\d")
RIFERIMENTO = re.compile(r"\$?\b[A-Z]{1,2}\$?\d{1,5}(?::\$?[A-Z]{1,2}\$?\d{1,5})?\b")
DATA_EXCEL = re.compile(r"\b(\d{4})-(\d{2})-(\d{2}) 00:00:00\b")
DATA_IT = re.compile(r"\b(\d{2})/(\d{2})/(\d{4})\b")


def parole_protette() -> set[str]:
    """Le parole che non devono mai cambiare: voci di bilancio, intestazioni, eventi."""
    w = set()
    for testo in [v for _, v in VOCI] + [v for _, v in CONTROPARTITE] + EVENTI + MESI + [
            "Pag.", "MASTRINO", "CONTABILE", "Esercizio", "Conto", "Data reg.", "N. doc.", "Data doc.", "Descrizione",
            "Contropartita", "Dare", "Avere", "Saldo", "Saldo iniziale", "Totale", "Subtotale", "Scadenzario",
            "N. fattura", "Data", "Scadenza", "Importo", "Giorni", "Tasso", "Interesse", "Bollo", "Evento", "Rif.",
            "Debitore", "Note", "Creditore", "Estratto", "Fattura", "Pagamento", "Bonifico", "Giroconto", "Canone",
            "Bolletta", "Rateo", "Storno", "Riscontro", "Nota", "fattura", "contestata", "interessi", "vedi", "saldo"]:
        w.update(re.findall(r"[A-Za-zÀ-ÿ.]+", testo))
    w |= {x.upper() for x in w}
    return {x for x in w if len(x) > 1}


def difetti_celle(originale: str, finto: str, persone: list[str]) -> list[str]:
    """Confronta cella per cella: numeri, codici, riferimenti di cella e date identici; parole protette identiche;
    nomi di persona inventati spariti. Restituisce l'elenco dei difetti (vuoto se tutto va bene)."""
    errori = []
    ro, rf = originale.split("\n"), finto.split("\n")
    if len(ro) != len(rf):
        return [f"righe {len(ro)} -> {len(rf)}"]
    protette = parole_protette()
    for n, (a, b) in enumerate(zip(ro, rf), 1):
        ca, cb = a.split("\t"), b.split("\t")
        if len(ca) != len(cb):
            errori.append(f"riga {n}: celle {len(ca)} -> {len(cb)}: {a!r} -> {b!r}")
            continue
        for x, y in zip(ca, cb):
            if NUMERI.findall(x) != NUMERI.findall(y):
                errori.append(f"riga {n}: numeri cambiati {x!r} -> {y!r}")
            elif RIFERIMENTO.findall(x) != RIFERIMENTO.findall(y):
                errori.append(f"riga {n}: riferimento cambiato {x!r} -> {y!r}")
            else:
                pa = [w for w in re.findall(r"[A-Za-zÀ-ÿ.]+", x) if w in protette]
                pb = [w for w in re.findall(r"[A-Za-zÀ-ÿ.]+", y) if w in protette]
                if pa != pb:
                    errori.append(f"riga {n}: parole cambiate {x!r} -> {y!r}")
            for m in DATA_EXCEL.finditer(y):
                try:
                    dt.date(int(m[1]), int(m[2]), int(m[3]))
                except ValueError:
                    errori.append(f"riga {n}: data impossibile {m[0]!r}")
            for m in DATA_IT.finditer(y):
                try:
                    dt.date(int(m[3]), int(m[2]), int(m[1]))
                except ValueError:
                    errori.append(f"riga {n}: data impossibile {m[0]!r}")
    for w in persone:
        if re.search(rf"\b{re.escape(w)}\b", finto, re.I):
            errori.append(f"nome di persona rimasto: {w}")
    return errori

"""Riga di comando.

  sosia pseudonimizza FILE [-o USCITA] [--sessione NOME] [--fuga] [--aziende]
  sosia ripristina FILE [-o USCITA] --sessione NOME
  sosia sessioni [--pulisci] [--elimina NOME]
  sosia oggi --sessione NOME            (la data di oggi da dichiarare al modello)
  sosia proxy [--porta 8787] [--immagini blocca|lascia]
  sosia verifica --sessione NOME CARTELLA_O_FILE...   (controllo delle fughe su testi già pseudonimizzati: solo conteggi)
  sosia mappa pulisci --sessione NOME [--prova]       (toglie dalla mappa le parole comuni imparate per sbaglio)
  sosia rifai --sessione NOME CARTELLA...             (riscrive i testi finti con la mappa pulita, senza rifare l'OCR)

In English: pseudonymize, restore, sessions, today, proxy, verify, map clean, redo (--session, --output, --dates
all|birth|none, --leak-proof, --dry-run…).

La mappa vive solo nella cassaforte locale cifrata (DPAPI su Windows, oppure SOSIA_PAROLA)."""
from __future__ import annotations

import argparse
import bisect
import contextlib
import copy
import hashlib
import json
import logging
import os
import secrets
import sys
import time
from pathlib import Path

from .cassaforte import (BloccoOccupato, Cassaforte, CassaforteIllegibile, ConfigurazioneIncompatibile, ConflittoSessione,
                         allinea_configurazione)
from .sessione import Configurazione, FugaRilevata, Sessione, SessioneScaduta


INGLESE = {"pseudonymize": "pseudonimizza", "pseudonymise": "pseudonimizza", "restore": "ripristina", "sessions": "sessioni", "today": "oggi",
           "verify": "verifica", "map": "mappa", "redo": "rifai", "clean": "pulisci"}
ESTENSIONI_TESTO = {".txt", ".md", ".csv", ".tsv", ".json", ".jsonl", ".eml", ".html", ".htm", ".xml", ".log"}
NOMI_CLASSI = {"finto": "finti", "vero_rimasto": "VERI RIMASTI", "sconosciuto": "sconosciuti"}
VALORI = {"all": "tutte", "birth": "nascita", "none": "nessuna", "block": "blocca", "allow": "lascia",
          "flag": "segnala", "replace": "sostituisci", "keep": "lascia"}


def _valore(x: str) -> str:
    return VALORI.get(x, x)


def _config(a) -> Configurazione:
    return Configurazione(modalita="fuga" if getattr(a, "fuga", False) else "bilanciata",
                          aziende=getattr(a, "aziende", False),
                          sanitari=getattr(a, "sanitari", None) or "segnala",
                          iban_banca=getattr(a, "iban_banca", None) or "casuale",
                          scadenza_ore=getattr(a, "scadenza_ore", None) or 168,
                          dichiara_oggi=getattr(a, "dichiara_oggi", False),
                          date={"tutte": True, "nascita": "nascita", "nessuna": False}[getattr(a, "date", None) or "tutte"])


def _esplicite(a) -> set:
    """Le opzioni scritte davvero sulla riga di comando (le altre hanno il valore predefinito None o False)."""
    campi = {"fuga": "modalita", "aziende": "aziende", "sanitari": "sanitari", "iban_banca": "iban_banca",
             "date": "date", "scadenza_ore": "scadenza_ore", "dichiara_oggi": "dichiara_oggi"}
    return {campo for opzione, campo in campi.items() if getattr(a, opzione, None) not in (None, False)}


ORE_MASSIME = 24 * 366 * 10  # dieci anni: oltre, la data di scadenza non si può più rappresentare


def _ore(x: str) -> int:
    try:
        n = int(x)
    except ValueError:
        raise argparse.ArgumentTypeError(f"numero di ore non valido: {x!r}") from None
    if n < 1:
        raise argparse.ArgumentTypeError("almeno 1 ora")
    if n > ORE_MASSIME:
        raise argparse.ArgumentTypeError(f"al massimo {ORE_MASSIME} ore (dieci anni)")
    return n


def _sessione(a, cassa: Cassaforte, crea: bool) -> tuple[Sessione, str]:
    from .ner import carica
    ner = carica(getattr(a, "ner", None))
    nome = a.sessione
    if nome and cassa.esiste(nome):
        try:
            s = cassa.carica(nome, ner)
            if crea:  # opzioni chieste su una sessione esistente: mai ignorate in silenzio
                for avviso in allinea_configurazione(s, _config(a), _esplicite(a), nome):
                    print(f"Avviso: {avviso}", file=sys.stderr)
            return s, nome
        except SessioneScaduta:
            if not crea:
                sys.exit(f"Sessione «{nome}» scaduta: la mappa è stata eliminata, i dati finti non si possono più ripristinare.")
            print(f"La sessione «{nome}» era scaduta ed è stata eliminata: ne inizio una nuova con lo stesso nome.", file=sys.stderr)
    if not crea:
        sys.exit(f"Sessione «{nome}» inesistente o scaduta.")
    s = Sessione(_config(a), ner=ner)
    return s, nome or s.id


def _uscite_sicure():
    """Console o pipe con una codifica che non ha «⟦» (cp1252 su Windows): sostituisce invece di andare in errore."""
    for flusso in (sys.stdout, sys.stderr):
        try:
            "⟦Δ".encode(flusso.encoding or "ascii")
        except (UnicodeEncodeError, LookupError):
            if hasattr(flusso, "reconfigure"):
                flusso.reconfigure(errors="replace")


def principale(argv=None):
    _uscite_sicure()
    p = argparse.ArgumentParser(prog="sosia", description="Scudo locale per i dati personali verso i modelli in cloud.")
    p.add_argument("--cassaforte", "--vault", help="cartella delle mappe cifrate (predefinita in %%LOCALAPPDATA%%\\sosia)")
    p.add_argument("-v", "--verboso", "--verbose", action="store_true")
    sp = p.add_subparsers(dest="comando", required=True)

    a = sp.add_parser("pseudonimizza", aliases=["pseudonymize", "pseudonymise"], help="sostituisce i dati personali con dati finti coerenti")
    a.add_argument("file")
    a.add_argument("-o", "--uscita", "--output")
    a.add_argument("--sessione", "--session", help="nome della sessione (riusata se esiste)")
    a.add_argument("--fuga", "--leak-proof", action="store_true", help="modalità a prova di fuga: nel dubbio sostituisce")
    a.add_argument("--aziende", "--companies", action="store_true", help="sostituisce anche le ragioni sociali")
    a.add_argument("--sanitari", "--health", type=_valore, choices=["segnala", "sostituisci", "lascia"], default=None,
                   help="dati sanitari: «segnala» (predefinito), «sostituisci» o «lascia»")
    a.add_argument("--iban-banca", choices=["casuale", "mantieni"], default=None, help="«casuale» (predefinito) o «mantieni»")
    a.add_argument("--date", "--dates", type=_valore, choices=["tutte", "nascita", "nessuna"], default=None,
                   help="«nascita»: le date degli atti restano vere (termini legali da calcolare), si spostano solo quelle di nascita")
    a.add_argument("--scadenza-ore", "--expiry-hours", type=_ore, default=None, help="ore di vita della mappa (predefinite 168, al massimo dieci anni)")
    a.add_argument("--ner", help="riconoscitore a modello facoltativo: gliner[:cartella] o spacy[:modello]")
    a.add_argument("--dichiara-oggi", "--declare-today", action="store_true", help="dichiara al modello la data di oggi spostata (Δ ricavabile dal fornitore)")

    b = sp.add_parser("ripristina", aliases=["restore"], help="rimette i dati veri al posto di quelli finti")
    b.add_argument("file")
    b.add_argument("-o", "--uscita", "--output")
    b.add_argument("--sessione", "--session", required=True)

    c = sp.add_parser("sessioni", aliases=["sessions"], help="elenca, pulisce o elimina le sessioni")
    c.add_argument("--pulisci", "--purge", action="store_true", help="elimina le sessioni scadute")
    c.add_argument("--elimina", "--delete")

    d = sp.add_parser("oggi", aliases=["today"], help="istruzioni sulla data di oggi da dare al modello")
    d.add_argument("--sessione", "--session", required=True)

    v = sp.add_parser("verifica", aliases=["verify"],
                      help="conta IBAN, codici fiscali, partite IVA, email, telefoni e indirizzi finti, veri rimasti e "
                           "sconosciuti in testi già pseudonimizzati (la sessione si apre in sola lettura)")
    v.add_argument("percorsi", nargs="+", help="file di testo o cartelle (lette per intero, sottocartelle comprese)")
    v.add_argument("--sessione", "--session", required=True)
    v.add_argument("--valori", "--values", action="store_true",
                   help="stampa anche i valori trovati, file per file: SOLO per testi inventati di prova")

    m = sp.add_parser("mappa", aliases=["map"], help="manutenzione della mappa di una sessione")
    mp = m.add_subparsers(dest="azione", required=True)
    mpu = mp.add_parser("pulisci", aliases=["clean"],
                        help="toglie le voci che non sono dati personali (parole del dizionario, parole protette, pezzi "
                             "di meno di 3 lettere, numeri) e salva una copia cifrata della mappa precedente")
    mpu.add_argument("--sessione", "--session", required=True)
    mpu.add_argument("--prova", "--dry-run", action="store_true", help="stampa solo quante voci toglierebbe, per categoria")

    r = sp.add_parser("rifai", aliases=["redo"],
                      help="riscrive i testi finti già prodotti con la mappa pulita e le regole nuove (il testo vero "
                           "resta solo in memoria)")
    r.add_argument("percorsi", nargs="+", help="file o cartelle (sottocartelle comprese) dei testi finti")
    r.add_argument("--sessione", "--session", required=True)

    e = sp.add_parser("proxy", help="proxy locale per le API di Anthropic e OpenAI")
    e.add_argument("--porta", "--port", type=int, default=8787)
    e.add_argument("--immagini", "--images", type=_valore, choices=["blocca", "lascia"], default="blocca")
    e.add_argument("--altri-percorsi", "--other-endpoints", type=_valore, choices=["blocca", "lascia"], default="blocca",
                   help="richieste con un corpo verso percorsi che lo scudo non conosce (embeddings, batch…): «lascia» le inoltra IN CHIARO")
    e.add_argument("--fuga", "--leak-proof", action="store_true")
    e.add_argument("--aziende", "--companies", action="store_true")
    e.add_argument("--senza-nota-oggi", action="store_true", help="non aggiunge alcuna istruzione sulla data di oggi")
    e.add_argument("--dichiara-oggi", "--declare-today", action="store_true", help="dichiara la data di oggi spostata invece dei marcatori")
    e.add_argument("--ner")
    e.add_argument("--date", "--dates", type=_valore, choices=["tutte", "nascita", "nessuna"], default=None,
                   help="«nascita» per agenti che lavorano con date vere (calendari, promemoria): si spostano solo le date di nascita")
    e.add_argument("--ner-sistema", action="store_true", help="usa il modello NER anche sul prompt di sistema (più lento)")
    e.add_argument("--ner-budget", type=int, default=20000, help="caratteri nuovi per richiesta analizzati dal modello NER (circa 1 s ogni 1000)")
    e.add_argument("--sessione", "--session", default="proxy", help="nome della sessione predefinita")
    e.add_argument("--anthropic", default="https://api.anthropic.com", help="indirizzo del fornitore Anthropic (prove)")
    e.add_argument("--registro-uscite", help="file in cui annotare il testo (già pseudonimizzato) inviato alla cloud: solo per le prove")
    e.add_argument("--openai", default="https://api.openai.com", help="indirizzo del fornitore OpenAI (prove)")

    a_ = p.parse_args(argv)
    a_.comando = INGLESE.get(a_.comando, a_.comando)
    if getattr(a_, "azione", None):
        a_.azione = INGLESE.get(a_.azione, a_.azione)
    logging.basicConfig(level=logging.INFO if a_.verboso else logging.WARNING, format="%(levelname)s %(name)s %(message)s")
    cassa = Cassaforte(a_.cassaforte)
    try:
        _esegui(a_, cassa)
    except (CassaforteIllegibile, BloccoOccupato, ConflittoSessione, ConfigurazioneIncompatibile) as err:
        sys.exit(f"ERRORE: {err}")


def _esegui(a_, cassa: Cassaforte):
    if a_.comando == "pseudonimizza":
        from .formati import elabora_file
        # carica-modifica-salva sotto il blocco del file: un altro processo sulla stessa sessione aspetta
        with (cassa.blocco(a_.sessione) if a_.sessione else contextlib.nullcontext()):
            s, nome = _sessione(a_, cassa, crea=True)
            try:
                uscita, rapporto = elabora_file(a_.file, a_.uscita, s, "pseudonimizza")
            except FugaRilevata as err:
                sys.exit(f"BLOCCATO: {err}. Nessun file scritto.")
            try:
                cassa.salva(s, nome)
            except ConflittoSessione as err:
                Path(uscita).unlink(missing_ok=True)
                sys.exit(f"ERRORE: {err} File finto eliminato: rifare la pseudonimizzazione.")
        print(f"File finto: {uscita}")
        print(f"Sessione: {nome} (scade {s.scadenza[:16].replace('T', ' ')} UTC)")
        print("Sostituzioni: " + ", ".join(f"{k} {v}" for k, v in sorted(rapporto.conteggi.items())))
        for x in rapporto.avvisi:
            print(f"Avviso: {x}")
        print(s.istruzioni_oggi())
    elif a_.comando == "ripristina":
        from .formati import elabora_file
        s, nome = _sessione(a_, cassa, crea=False)
        uscita, rapporto = elabora_file(a_.file, a_.uscita, s, "ripristina")
        print(f"File ripristinato: {uscita}")
        print("Ripristini: " + ", ".join(f"{k} {v}" for k, v in sorted(rapporto.conteggi.items())))
        if rapporto.incerti:
            print(f"ATTENZIONE: {rapporto.incerti} punti incerti (lasciati com'erano o ripristinati con la lettura più probabile): controllare a mano.")
    elif a_.comando == "sessioni":
        if a_.elimina:
            print("eliminata" if cassa.elimina(a_.elimina) else "non trovata")
        elif a_.pulisci:
            print(f"Sessioni scadute eliminate: {cassa.pulisci()}")
        else:
            print(json.dumps(cassa.elenco(), ensure_ascii=False, indent=2))
    elif a_.comando == "verifica":
        _verifica(a_, cassa)
    elif a_.comando == "mappa":
        _pulisci(a_, cassa)
    elif a_.comando == "rifai":
        _rifai(a_, cassa)
    elif a_.comando == "oggi":
        s, _ = _sessione(a_, cassa, crea=False)
        print(s.istruzioni_oggi())
    elif a_.comando == "proxy":
        import uvicorn
        from .ner import carica
        from .proxy import Scudo, crea_app, gettone_locale
        import threading
        # Il servizio risponde SUBITO con le sole regole; il modello si carica e si scalda in sottofondo
        # (prima richiesta mai in attesa del modello, mai in errore).
        cfg = _config(a_)
        cfg.ner_modo = "auto"
        scudo = Scudo(cassa, cfg, None, esplicite=_esplicite(a_))  # sulle sessioni esistenti valgono solo le opzioni scritte
        if a_.ner:
            scudo.stato_ner = "caricamento"

            def carica_in_sottofondo():
                try:
                    ner = carica(a_.ner)
                    ner.riconosci("Il sig. Mario Rossi abita a Squinzano con la figlia Xiomara.")  # riscaldamento
                    scudo.imposta_ner(ner, "pronto")
                except Exception as e:  # restano le regole
                    scudo.stato_ner = "errore: " + type(e).__name__
            threading.Thread(target=carica_in_sottofondo, daemon=True).start()
        token = gettone_locale(cassa.cartella.parent)
        app = crea_app(scudo, anthropic=a_.anthropic, openai=a_.openai, immagini=a_.immagini, nota_oggi=not a_.senza_nota_oggi, token=token,
                       ner_sistema=a_.ner_sistema, sessione_predefinita=a_.sessione, registro_uscite=a_.registro_uscite,
                       ner_budget=a_.ner_budget, altri_percorsi=a_.altri_percorsi)
        print(f"Sosia in ascolto su http://127.0.0.1:{a_.porta} (gettone locale in {cassa.cartella.parent / 'gettone.txt'})")
        uvicorn.run(app, host="127.0.0.1", port=a_.porta, log_level="warning")


def _file_di_testo(percorsi) -> list[Path]:
    out = []
    for p in map(Path, percorsi):
        if p.is_dir():
            out += sorted(x for x in p.rglob("*") if x.is_file() and x.suffix.lower() in ESTENSIONI_TESTO)
        elif p.is_file():
            out.append(p)
        else:
            print(f"Avviso: {p} non esiste", file=sys.stderr)
    return out


def _verifica(a_, cassa: Cassaforte):
    """Controllo delle fughe su testi già pseudonimizzati. La sessione si legge in sola lettura e non si salva MAI.
    Di serie si stampano solo i conteggi (mai i valori); --valori è per i soli testi inventati delle prove.
    Esce con codice 1 se almeno un file contiene un valore vero della mappa."""
    if not cassa.esiste(a_.sessione):
        sys.exit(f"Sessione «{a_.sessione}» inesistente.")
    s = cassa.leggi_sola(a_.sessione)
    if s.scaduta():
        print(f"Avviso: la sessione «{a_.sessione}» è scaduta (letta lo stesso, in sola lettura)", file=sys.stderr)
    totali: dict = {}
    file_letti = file_con_fughe = 0
    from .pulizia import Difetti
    # i difetti si contano anche con le voci tolte dalla pulizia (i testi non ancora rifatti le usano ancora)
    difetti = Difetti(_con_precedente(cassa, s, a_.sessione))
    for f in _file_di_testo(a_.percorsi):
        try:
            testo = f.read_text(encoding="utf-8", errors="replace")
        except OSError as err:
            print(f"Avviso: {f} non si legge ({type(err).__name__})", file=sys.stderr)
            continue
        file_letti += 1
        difetti.conta(testo)
        esito = s.verifica_uscita(testo, valori=a_.valori)
        if any(d["vero_rimasto"] for d in esito.values()):
            file_con_fughe += 1
        for tipo, d in esito.items():
            for classe, n in d.items():
                t = totali.setdefault(tipo, {})
                t[classe] = t.get(classe, 0) + (len(n) if a_.valori else n)
        if a_.valori and any(v for d in esito.values() for v in d.values()):
            print(f"== {f}")
            for tipo, d in esito.items():
                for classe, valori in d.items():
                    for x in valori:
                        print(f"   {tipo} {NOMI_CLASSI[classe]}: {x!r}")
    print(f"File letti: {file_letti}")
    print(f"File con almeno un VERO RIMASTO: {file_con_fughe}")
    for tipo, d in totali.items():
        print(f"{tipo}: " + ", ".join(f"{NOMI_CLASSI[c]} {n}" for c, n in d.items()))
    r = difetti.risultato()
    print(f"Parole del dizionario sostituite: {r['parole']}")
    print(f"Enti protetti con più di un nome finto: {r['enti']}")
    print(f"Persone con più di un nome finto: {r['persone']}")
    print(f"Numeri di atti cambiati: {r['atti']}")
    if file_con_fughe:
        sys.exit(1)


def _con_precedente(cassa: Cassaforte, s: Sessione, nome: str) -> Sessione:
    """La mappa della sessione unita alla copia di prima della pulizia (sulle voci in disaccordo vale quella attuale),
    solo in memoria; senza copia, la sessione stessa."""
    prima = cassa.leggi_precedente(nome)
    if prima is None or prima.id != s.id:
        return s
    prima.unisci(s.a_dizionario())
    return prima


def _pulisci(a_, cassa: Cassaforte):
    """sosia mappa pulisci: stampa solo numeri e categorie, mai le voci."""
    from .pulizia import CATEGORIE, pulisci_mappa
    with cassa.blocco(a_.sessione):
        s, nome = _sessione(a_, cassa, crea=False)
        prima = None if a_.prova else Sessione.da_dizionario(copy.deepcopy(s.a_dizionario()))
        conteggi = pulisci_mappa(s, prova=a_.prova)
        totale = sum(conteggi.values())
        if totale and not a_.prova:
            cassa.salva_precedente(prima, nome)  # prima la copia, poi la mappa pulita
            cassa.salva(s, nome)
    print(f"Sessione: {nome}")
    print(("Voci da togliere: " if a_.prova else "Voci tolte: ") + str(totale))
    for c in CATEGORIE:
        print(f"  {c}: {conteggi[c]}")
    if totale and not a_.prova:
        print("Copia cifrata della mappa precedente salvata: rifare i testi già prodotti con «sosia rifai».")


RIFACIBILI = {".txt", ".md", ".markdown", ".csv", ".log", ".json", ".eml", ".docx", ".xlsx", ".xlsm"}


def _da_rifare(percorsi) -> list[Path]:
    out = []
    for p in map(Path, percorsi):
        if p.is_dir():
            out += sorted(x for x in p.rglob("*") if x.is_file() and x.suffix.lower() in RIFACIBILI)
        elif p.is_file() and p.suffix.lower() in RIFACIBILI:
            out.append(p)
        else:
            print(f"Avviso: {p} non esiste o non è un formato che si può rifare", file=sys.stderr)
    return out


def _scrivi_atomico(f: Path, dati: bytes):
    """File temporaneo accanto (con il solo testo finto) e sostituzione: un'interruzione lascia il file di prima."""
    tmp = f.with_name(f".{f.name}.{secrets.token_hex(6)}.tmp")
    try:
        with open(tmp, "wb") as h:
            h.write(dati)
            h.flush()
            os.fsync(h.fileno())
        os.replace(tmp, f)
    finally:
        if tmp.exists():
            tmp.unlink()


def _spostamenti(esiti) -> dict:
    """Ripristino: testo vero di ogni pezzo -> intervalli (nel testo vero) che erano sostituiti."""
    out: dict = {}
    for _, e in esiti:
        spazi, scarto = [], 0
        for a, b, nuovo, _ in sorted(e.sostituzioni):
            spazi.append((a + scarto, a + scarto + len(nuovo)))
            scarto += len(nuovo) - (b - a)
        out.setdefault(e.testo, []).append(spazi)
    return out


def _fuori(spazi: list, altri: list) -> int:
    """Quanti intervalli di `spazi` non toccano nessuno di `altri` (ordinati)."""
    inizi = [a for a, _ in altri]
    n = 0
    for a, b in spazi:
        i = bisect.bisect_left(inizi, b)
        if not any(x < b and a < y for x, y in altri[max(0, i - 8):i]):
            n += 1
    return n


def _rifai(a_, cassa: Cassaforte):
    """sosia rifai: per ogni file, testo finto -> testo vero (solo in memoria, con la mappa di prima della pulizia) ->
    testo finto nuovo (mappa pulita e regole di adesso). La mappa si salva prima del file; il file si scrive in modo
    atomico; un file già rifatto (la sua impronta è nella sessione) si salta. Stampa solo numeri."""
    from .formati import Verso, elabora_bytes
    nome = a_.sessione
    if not cassa.esiste(nome):
        sys.exit(f"Sessione «{nome}» inesistente.")
    s, nome = _sessione(a_, cassa, crea=False)
    ritorno_s = _con_precedente(cassa, s, nome)
    if ritorno_s is s:
        print("Avviso: nessuna copia della mappa precedente (si crea con «sosia mappa pulisci»): i testi si riportano "
              "ai valori veri con la mappa attuale.", file=sys.stderr)

    class Registro(Verso):
        def __init__(self, *x):
            super().__init__(*x)
            self.esiti = []

        def testo(self, t):
            e = super().testo(t)
            self.esiti.append((t, e))
            return e

    rifatti = gia = saltati = tolte = nuove = 0
    salvata, quando, in_sospeso = s._versione, time.monotonic(), False
    for f in _da_rifare(a_.percorsi):
        dati = f.read_bytes()
        if hashlib.sha256(dati).hexdigest() in s.rifatti:
            gia += 1
            continue
        ritorno, andata = Registro(ritorno_s, "ripristina"), Registro(s, "pseudonimizza")
        try:
            veri, _ = elabora_bytes(dati, f.suffix, ritorno)   # il testo vero: solo in memoria
            nuovi, _ = elabora_bytes(veri, f.suffix, andata)
        except FugaRilevata:
            saltati += 1
            continue
        finally:
            veri = None
        prima = _spostamenti(ritorno.esiti)
        for t, e in andata.esiti:
            vecchi = prima.get(t, [])
            vecchi = vecchi.pop(0) if vecchi else []
            adesso = sorted((x, y) for x, y, _, _ in e.sostituzioni)
            tolte += _fuori(vecchi, adesso)
            nuove += _fuori(adesso, sorted(vecchi))
        tolte += sum(len(x) for v in prima.values() for x in v)
        s.rifatti.add(hashlib.sha256(nuovi).hexdigest())
        in_sospeso = True
        # prima la mappa (con i finti nuovi), poi il file: un'interruzione non perde nulla. Se la mappa non è cambiata
        # si salva al più ogni 30 secondi (le impronte dei file rifatti; un file rifatto e non ancora annotato si rifà
        # uguale)
        if s._versione != salvata or time.monotonic() - quando > 30:
            cassa.salva(s, nome)
            salvata, quando, in_sospeso = s._versione, time.monotonic(), False
        if nuovi != dati:
            _scrivi_atomico(f, nuovi)
        rifatti += 1
    if in_sospeso:
        cassa.salva(s, nome)
    print(f"File rifatti: {rifatti}")
    print(f"File già rifatti: {gia}")
    if saltati:
        print(f"File non rifatti (sarebbe rimasto un dato vero; lasciati com'erano): {saltati}")
    print(f"Sostituzioni tolte: {tolte}")
    print(f"Sostituzioni nuove: {nuove}")


if __name__ == "__main__":
    principale()

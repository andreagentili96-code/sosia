"""Cassaforte delle mappe: solo in locale, cifrate, con scadenza.

Formato del file (.sosia): JSON con intestazione in chiaro (versione, id, scadenza, metodo) e dati cifrati
con AES-256-GCM. L'intestazione è dato autenticato (AAD): non si può allungare la scadenza senza la chiave.

Chiave:
- «dpapi» (predefinito su Windows): chiave casuale di 32 byte protetta con DPAPI dell'utente Windows
  (CryptProtectData). Il file si apre solo con lo stesso utente sullo stesso PC.
- «parola»: chiave derivata con scrypt da una parola d'ordine (variabile SOSIA_PAROLA o argomento).
"""
from __future__ import annotations

import base64
import ctypes
import datetime as dt
import hashlib
import json
import logging
import os
import re
import secrets
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .sessione import Configurazione, Sessione, SessioneScaduta

_log = logging.getLogger("sosia.cassaforte")


def cartella_predefinita() -> Path:
    base = os.environ.get("SOSIA_CASSAFORTE")
    if base:
        return Path(base)
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "sosia" / "sessioni"
    return Path.home() / ".local" / "share" / "sosia" / "sessioni"


# ------------------------------------------------------------------ DPAPI
class _BLOB(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _blob(b: bytes) -> _BLOB:
    buf = ctypes.create_string_buffer(b, len(b))
    blob = _BLOB(len(b), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    blob._tieni = buf  # il buffer deve vivere quanto la struttura
    return blob


def _dpapi(dati: bytes, proteggi: bool) -> bytes:
    if sys.platform != "win32":
        raise RuntimeError("DPAPI esiste solo su Windows: usare il metodo «parola»")
    crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32
    ingresso, uscita = _blob(dati), _BLOB()
    entropia = _blob(b"sosia-v1")
    fn = crypt32.CryptProtectData if proteggi else crypt32.CryptUnprotectData
    ok = fn(ctypes.byref(ingresso), None, ctypes.byref(entropia), None, None, 0x1, ctypes.byref(uscita))
    if not ok:
        raise OSError("DPAPI ha rifiutato l'operazione (utente o PC diversi?)")
    try:
        return ctypes.string_at(uscita.pbData, uscita.cbData)
    finally:
        kernel32.LocalFree(uscita.pbData)


def _scrypt(parola: str, sale: bytes) -> bytes:
    return hashlib.scrypt(parola.encode("utf-8"), salt=sale, n=2 ** 15, r=8, p=1, maxmem=64 * 1024 * 1024, dklen=32)


class CassaforteIllegibile(RuntimeError):
    """Il file della sessione esiste ma non si apre (parola d'ordine o utente Windows diversi, file troncato o guasto).
    Il file resta com'è: non si sovrascrive e non si elimina."""


class ConflittoSessione(RuntimeError):
    """Un altro scrittore ha salvato la stessa sessione con voci diverse: vale quella già su disco.
    `conflitti` elenca campo e chiave di ogni voce in disaccordo (il messaggio non contiene dati)."""

    def __init__(self, messaggio: str, conflitti=()):
        super().__init__(messaggio)
        self.conflitti = list(conflitti)


class BloccoOccupato(TimeoutError):
    """Il file della sessione è tenuto da un altro processo oltre l'attesa consentita."""


class ConfigurazioneIncompatibile(ValueError):
    """Su una sessione già salvata si è chiesta un'opzione che cambierebbe il significato della sua mappa
    (quali date si spostano). La sessione non si tocca: serve un'altra sessione, oppure eliminare questa."""


_DATE = {True: "tutte", "tutte": "tutte", "nascita": "nascita", False: "nessuna", "nessuna": "nessuna", None: "nessuna"}
_FORZA_SANITARI = {"lascia": 0, "segnala": 1, "sostituisci": 2}


def allinea_configurazione(s: Sessione, richiesta: Configurazione, esplicite=None, nome: str = "") -> list[str]:
    """Opzioni chieste per una sessione che esiste già (riga di comando, proxy): mai ignorate in silenzio.
    - Quelle che proteggono di più (--fuga, --aziende, --sanitari sostituisci, IBAN con banca casuale, scadenza più
      vicina, data di oggi non dichiarata) si applicano alla sessione e restano con lei.
    - Quelle che proteggono di meno non tolgono la protezione già scelta: resta quella salvata, con un avviso.
    - Le date (--date) cambiano il significato della mappa: se diverse, ConfigurazioneIncompatibile.
    `esplicite`: i campi chiesti davvero (None = tutti, come nel proxy). Restituisce gli avvisi da mostrare."""
    c, avvisi = s.config, []
    chi = f"«{nome}»" if nome else s.id

    def chiesto(campo):
        return esplicite is None or campo in esplicite

    def applica(campo, testo, valore):
        setattr(c, campo, valore)
        avvisi.append(f"Sessione {chi}: {testo} applicato anche alla sessione esistente (resta per le prossime volte).")

    def resta(testo):
        avvisi.append(f"Sessione {chi}: resta {testo}, scelto quando è stata creata (una protezione non si toglie a "
                      "metà pratica: per farlo usare un'altra sessione).")

    vecchie, nuove = _DATE.get(c.date, c.date), _DATE.get(richiesta.date, richiesta.date)
    if chiesto("date") and nuove != vecchie:
        raise ConfigurazioneIncompatibile(
            f"La sessione {chi} è stata creata con le date «{vecchie}» e ora si chiedono le date «{nuove}»: cambierebbe il "
            "significato della mappa. Usare un'altra sessione, eliminare questa, oppure ripetere senza l'opzione delle date.")
    if chiesto("modalita") and richiesta.modalita != c.modalita:
        if richiesta.modalita == "fuga":
            applica("modalita", "il modo «a prova di fuga» è", "fuga")
        elif c.modalita == "fuga":
            resta("il modo «a prova di fuga»")
    if chiesto("aziende") and richiesta.aziende != c.aziende:
        if richiesta.aziende:
            applica("aziende", "la sostituzione delle ragioni sociali è", True)
        else:
            resta("la sostituzione delle ragioni sociali")
    if chiesto("sanitari") and richiesta.sanitari != c.sanitari:
        if _FORZA_SANITARI.get(richiesta.sanitari, 0) > _FORZA_SANITARI.get(c.sanitari, 0):
            applica("sanitari", f"il trattamento «{richiesta.sanitari}» dei dati sanitari è", richiesta.sanitari)
        else:
            resta(f"il trattamento «{c.sanitari}» dei dati sanitari")
    if chiesto("iban_banca") and richiesta.iban_banca != c.iban_banca:
        if richiesta.iban_banca == "casuale":
            applica("iban_banca", "la banca casuale negli IBAN finti è", "casuale")
        else:
            resta(f"la banca «{c.iban_banca}» negli IBAN finti")
    if chiesto("dichiara_oggi") and richiesta.dichiara_oggi != c.dichiara_oggi:
        if not richiesta.dichiara_oggi:
            applica("dichiara_oggi", "il silenzio sulla data di oggi è", False)
        else:
            resta("il silenzio sulla data di oggi")
    if esplicite is not None and "scadenza_ore" in esplicite:  # il proxy non la chiede: vale quella della sessione
        nuova = dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=richiesta.scadenza_ore)
        if nuova < dt.datetime.fromisoformat(s.scadenza):
            s.scadenza = nuova.isoformat()
            c.scadenza_ore = richiesta.scadenza_ore
            avvisi.append(f"Sessione {chi}: la scadenza è stata anticipata a {s.scadenza[:16].replace('T', ' ')} UTC.")
        else:
            avvisi.append(f"Sessione {chi}: la scadenza resta {s.scadenza[:16].replace('T', ' ')} UTC "
                          "(una sessione esistente non si allunga).")
    return avvisi


# Nomi di dispositivo di Windows, anche con le cifre in apice: «COM¹» è riservato quanto «COM1».
_RISERVATI = {"CON", "PRN", "AUX", "NUL", *(f"{p}{i}" for p in ("COM", "LPT") for i in (*"0123456789", "¹", "²", "³"))}
_RE_CON_IMPRONTA = re.compile(r"^[\w-]*~[0-9a-f]{12}$")
_tenuti: dict[str, list] = {}  # file di blocco -> [thread, rientri, gettone] (blocco rientrante nello stesso thread)
_tenuti_mutex = threading.Lock()


def _impronta(dati: bytes) -> str:
    return hashlib.sha256(dati).hexdigest()


class Cassaforte:
    attesa_blocco = 60.0    # secondi di attesa massima per il file di blocco di una sessione
    blocco_vecchio = 300.0  # un blocco non rinnovato da tanto è di un processo morto: si rompe

    def __init__(self, cartella: str | Path | None = None, metodo: str | None = None, parola: str | None = None):
        self.cartella = Path(cartella) if cartella else cartella_predefinita()
        self.parola = parola if parola is not None else os.environ.get("SOSIA_PAROLA")
        self.metodo = metodo or ("parola" if self.parola else ("dpapi" if sys.platform == "win32" else "parola"))
        if self.metodo == "parola" and not self.parola:
            raise ValueError("Metodo «parola» senza parola d'ordine: impostare SOSIA_PAROLA")
        if self.metodo == "parola" and len(self.parola) < 12:
            raise ValueError("La parola d'ordine deve avere almeno 12 caratteri")

    def _file(self, nome: str) -> Path:
        """Un nome, un file. I nomi già sicuri (lettere, cifre, «-», «_», al massimo 64) restano come prima; gli altri
        tengono un prefisso leggibile più un'impronta del nome intero («pratica-2024/1» → «pratica-20241~…»)."""
        if not nome:
            raise ValueError("nome di sessione non valido")
        sicuro = "".join(c for c in nome if c.isalnum() or c in "-_")
        if sicuro == nome and len(nome) <= 64 and nome.upper() not in _RISERVATI:
            return self.cartella / f"{nome}.sosia"
        f = self.cartella / f"{sicuro[:40]}~{_impronta(nome.encode('utf-8'))[:12]}.sosia"
        if not f.exists() and _RE_CON_IMPRONTA.match(nome) and (self.cartella / f"{nome}.sosia").exists():
            return self.cartella / f"{nome}.sosia"  # nome preso dall'elenco (il nome del file stesso)
        return f

    # ------------------------------------------------------------------ blocco tra processi
    @contextmanager
    def blocco(self, nome: str):
        """Tiene il file di blocco della sessione (anche fra processi diversi) per un carica-modifica-salva."""
        with self._blocco(self._file(nome)):
            yield

    @contextmanager
    def _blocco(self, f: Path):
        lock = f.with_name(f.name + ".lock")
        chiave = os.path.normcase(os.path.abspath(lock))
        io = threading.get_ident()
        with _tenuti_mutex:
            t = _tenuti.get(chiave)
            rientro = bool(t and t[0] == io)
            if rientro:
                t[1] += 1
        if rientro:
            try:
                os.utime(lock)  # chi lavora a lungo lo tiene vivo
            except OSError:
                pass
        else:
            gettone = self._prendi(lock)
            with _tenuti_mutex:
                _tenuti[chiave] = [io, 1, gettone]
        try:
            yield
        finally:
            with _tenuti_mutex:
                t = _tenuti[chiave]
                t[1] -= 1
                if t[1] == 0:
                    del _tenuti[chiave]
            if t[1] == 0:
                try:
                    if lock.read_text(encoding="utf-8") == t[2]:  # solo il proprio (se fosse stato rotto e ripreso)
                        lock.unlink()
                except OSError:
                    pass

    def _prendi(self, lock: Path) -> str:
        lock.parent.mkdir(parents=True, exist_ok=True)
        gettone = f"{os.getpid()} {threading.get_ident()} {secrets.token_hex(8)}"
        limite = time.monotonic() + self.attesa_blocco
        while True:
            try:
                fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except (FileExistsError, PermissionError):  # Windows: PermissionError se il blocco sta per sparire
                try:
                    eta = time.time() - lock.stat().st_mtime
                except OSError:
                    eta = None
                if eta is not None and eta > self.blocco_vecchio:
                    try:
                        lock.unlink()
                    except OSError:
                        pass
                    continue
                if time.monotonic() > limite:
                    raise BloccoOccupato(f"Il file della sessione «{lock.name[:-5]}» è in uso da un altro processo: "
                                         "riprovare più tardi") from None
                time.sleep(0.02)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as h:
                h.write(gettone)
            return gettone

    # ------------------------------------------------------------------ lettura e scrittura
    @staticmethod
    def _leggi(f: Path) -> bytes:
        for i in range(40):
            try:
                return f.read_bytes()
            except PermissionError:  # Windows: file appena sostituito da un altro processo
                if i == 39:
                    raise
                time.sleep(0.05)

    def _decifra(self, dati: bytes, nome: str, f: Path) -> tuple[dict, dict]:
        try:
            j = json.loads(dati.decode("utf-8"))
            testa = j["testa"]
            if testa["metodo"] == "dpapi":
                chiave = _dpapi(base64.b64decode(testa["chiave"]), False)
            else:
                if not self.parola:
                    raise ValueError("serve la parola d'ordine (SOSIA_PAROLA)")
                chiave = _scrypt(self.parola, base64.b64decode(testa["sale"]))
            aad = json.dumps(testa, sort_keys=True).encode()
            chiaro = AESGCM(chiave).decrypt(base64.b64decode(j["nonce"]), base64.b64decode(j["dati"]), aad)
            d = json.loads(chiaro.decode("utf-8", "surrogatepass"))
            dt.datetime.fromisoformat(testa["scadenza"])
            return d, testa
        except Exception as e:
            motivo = type(e).__name__ + (f": {e}" if str(e) and not isinstance(e, (KeyError, json.JSONDecodeError)) else "")
            raise CassaforteIllegibile(
                f"Il file della sessione «{nome}» ({f.name}) non si apre ({motivo}): parola d'ordine o utente Windows "
                "diversi, oppure file troncato o guasto. Il file non è stato modificato.") from e

    @staticmethod
    def _annota(s: Sessione, f: Path, dati: bytes):
        """Ricorda sulla sessione com'era il file quando lo si è letto o scritto (per riconoscere chi l'ha cambiato)."""
        st = f.stat()
        s.__dict__.setdefault("_origini_cassaforte", {})[os.path.normcase(os.path.abspath(f))] = (
            (st.st_mtime_ns, st.st_size), _impronta(dati))

    @staticmethod
    def _origine(s: Sessione, f: Path):
        return s.__dict__.get("_origini_cassaforte", {}).get(os.path.normcase(os.path.abspath(f)))

    def cambiata(self, sessione: Sessione, nome: str) -> bool:
        """Vero se il file su disco non è più quello letto o scritto da questa sessione (o è sparito)."""
        f = self._file(nome)
        o = self._origine(sessione, f)
        try:
            st = f.stat()
        except FileNotFoundError:
            return o is not None
        if o is None:
            return True
        if (st.st_mtime_ns, st.st_size) == o[0]:
            return False
        try:
            return _impronta(self._leggi(f)) != o[1]
        except FileNotFoundError:
            return True

    def salva(self, sessione: Sessione, nome: str | None = None) -> Path:
        """Salva sotto blocco. Se il file è cambiato da quando la sessione è stata letta, prima si uniscono le voci
        dell'altro scrittore (ConflittoSessione, dopo il salvataggio, se qualche voce era in disaccordo).
        Un file che non si apre non si sovrascrive mai (CassaforteIllegibile)."""
        self.cartella.mkdir(parents=True, exist_ok=True)
        nome = nome or sessione.id
        f = self._file(nome)
        conflitti = []
        with self._blocco(f):
            if f.exists():
                dati = self._leggi(f)
                o = self._origine(sessione, f)
                if o is None or o[1] != _impronta(dati):
                    disco, _ = self._decifra(dati, nome, f)
                    if disco.get("id") != sessione.id:
                        raise ConflittoSessione(f"Con il nome «{nome}» è già salvata un'altra sessione: non la sovrascrivo "
                                                "(caricarla, oppure eliminarla prima)")
                    conflitti = sessione.unisci(disco)
            nuovo = self._cifra(sessione)
            self._scrivi(f, nuovo)
            self._annota(sessione, f, nuovo)
        if conflitti:
            raise ConflittoSessione(f"La sessione «{nome}» è stata cambiata anche da un altro processo e {len(conflitti)} voci "
                                    "non concordano: vale la versione già salvata. I testi pseudonimizzati da questa copia "
                                    "dopo il caricamento vanno rifatti.", conflitti)
        return f

    def _cifra(self, sessione: Sessione) -> bytes:
        chiaro = json.dumps(sessione.a_dizionario(), ensure_ascii=False).encode("utf-8", "surrogatepass")
        testa = {"versione": 1, "id": sessione.id, "scadenza": sessione.scadenza, "metodo": self.metodo}
        if self.metodo == "dpapi":
            chiave = secrets.token_bytes(32)
            testa["chiave"] = base64.b64encode(_dpapi(chiave, True)).decode()
        else:
            sale = secrets.token_bytes(16)
            testa["sale"] = base64.b64encode(sale).decode()
            chiave = _scrypt(self.parola, sale)
        aad = json.dumps(testa, sort_keys=True).encode()
        nonce = secrets.token_bytes(12)
        cifrato = AESGCM(chiave).encrypt(nonce, chiaro, aad)
        return json.dumps({"testa": testa, "nonce": base64.b64encode(nonce).decode(),
                           "dati": base64.b64encode(cifrato).decode()}).encode("utf-8")

    @staticmethod
    def _scrivi(f: Path, nuovo: bytes):
        """Scrittura atomica: file temporaneo e sostituzione (un'interruzione lascia il file di prima, intero)."""
        tmp = f.with_name(f"{f.name}.{secrets.token_hex(6)}.tmp")  # nome unico: due scrittori non si pestano
        try:
            tmp.write_bytes(nuovo)
            for i in range(100):
                try:
                    os.replace(tmp, f)
                    break
                except PermissionError:  # Windows: qualcuno sta leggendo il file proprio adesso
                    if i == 99:
                        raise
                    time.sleep(0.05)
        finally:
            if tmp.exists():
                tmp.unlink()

    # ------------------------------------------------------------------ copia della mappa prima della pulizia
    def _file_precedente(self, nome: str) -> Path:
        """Copia della mappa com'era prima di «sosia mappa pulisci»: cifrata come la sessione, accanto a lei, con
        un'estensione che l'elenco delle sessioni non legge."""
        f = self._file(nome)
        return f.with_name(f.name + ".prima")

    def salva_precedente(self, prima: Sessione, nome: str) -> Path:
        """Salva (cifrata) la mappa `prima` della pulizia. Se una copia c'è già (una pulizia precedente) le due si
        uniscono: restano anche le voci tolte allora, così «sosia rifai» riporta ai valori veri anche i testi più vecchi.
        Sulle voci in disaccordo vale `prima`, la più recente."""
        f = self._file_precedente(nome)
        with self._blocco(self._file(nome)):
            vecchia = self.leggi_precedente(nome)
            if vecchia is not None and vecchia.id == prima.id:
                vecchia.unisci(prima.a_dizionario())
                prima = vecchia
            self.cartella.mkdir(parents=True, exist_ok=True)
            self._scrivi(f, self._cifra(prima))
        return f

    def leggi_precedente(self, nome: str, ner=None) -> Sessione | None:
        """La mappa salvata prima della pulizia (sola lettura, anche se scaduta), oppure None se non c'è."""
        f = self._file_precedente(nome)
        if not f.exists():
            return None
        d, _ = self._decifra(self._leggi(f), nome, f)
        try:
            return Sessione.da_dizionario(d, ner)
        except Exception as e:
            raise CassaforteIllegibile(f"La copia della mappa precedente di «{nome}» ({f.name}) ha un contenuto non "
                                       f"valido ({type(e).__name__}). Il file non è stato modificato.") from e

    def carica(self, nome: str, ner=None) -> Sessione:
        f = self._file(nome)
        with self._blocco(f):
            dati = self._leggi(f)
            d, testa = self._decifra(dati, nome, f)
            if dt.datetime.now(dt.timezone.utc) > dt.datetime.fromisoformat(testa["scadenza"]):
                self._elimina_file(f)  # solo dopo la decifratura: la scadenza è quella autentica della sessione
                self._elimina_file(self._file_precedente(nome))
                raise SessioneScaduta(f"Sessione «{nome}» scaduta: file eliminato")
            try:
                s = Sessione.da_dizionario(d, ner)
            except Exception as e:
                raise CassaforteIllegibile(f"Il file della sessione «{nome}» ({f.name}) ha un contenuto non valido "
                                           f"({type(e).__name__}). Il file non è stato modificato.") from e
            self._annota(s, f, dati)
            return s

    def leggi_sola(self, nome: str, ner=None) -> Sessione:
        """Sessione in sola lettura, per i controlli (sosia verifica): nessun blocco preso, nessun file scritto né
        eliminato, nemmeno se la sessione è scaduta (carica la eliminerebbe). La sessione restituita non va salvata."""
        f = self._file(nome)
        if not f.exists():
            raise FileNotFoundError(f"Sessione «{nome}» inesistente")
        d, _ = self._decifra(self._leggi(f), nome, f)
        try:
            return Sessione.da_dizionario(d, ner)
        except Exception as e:
            raise CassaforteIllegibile(f"Il file della sessione «{nome}» ({f.name}) ha un contenuto non valido "
                                       f"({type(e).__name__}). Il file non è stato modificato.") from e

    @contextmanager
    def sessione_bloccata(self, nome: str, ner=None, config=None):
        """`with cassa.sessione_bloccata("pratica") as s:` carica (o crea), cede la sessione e la salva, tutto sotto
        il blocco del file: gli altri processi aspettano. Tenerla per un documento alla volta, non per un lotto intero.
        Con `config` su una sessione esistente vale allinea_configurazione (più protezione sì, date diverse no)."""
        f = self._file(nome)
        with self._blocco(f):
            s = None
            if f.exists():
                try:
                    s = self.carica(nome, ner)
                except SessioneScaduta:
                    s = None
            if s is not None and config is not None:
                for avviso in allinea_configurazione(s, config, nome=nome):
                    _log.warning("%s", avviso)
            if s is None:
                s = Sessione(config, ner=ner)
            try:
                yield s
            finally:
                self.salva(s, nome)

    def esiste(self, nome: str) -> bool:
        return self._file(nome).exists()

    def elimina(self, nome: str) -> bool:
        f = self._file(nome)
        if not f.exists():
            return False
        with self._blocco(f):
            self._elimina_file(self._file_precedente(nome))  # la copia di prima della pulizia se ne va con la sessione
            return self._elimina_file(f)

    @staticmethod
    def _elimina_file(f: Path) -> bool:
        if not f.exists():
            return False
        try:  # sovrascrittura prima della cancellazione (utile su dischi tradizionali, non garantita su SSD)
            f.write_bytes(secrets.token_bytes(f.stat().st_size))
        finally:
            f.unlink()
        return True

    def elenco(self) -> list[dict]:
        out = []
        if not self.cartella.exists():
            return out
        for f in sorted(self.cartella.glob("*.sosia")):
            try:
                t = json.loads(f.read_text(encoding="utf-8"))["testa"]
                scaduta = dt.datetime.now(dt.timezone.utc) > dt.datetime.fromisoformat(t["scadenza"])
                out.append({"nome": f.stem, "scadenza": t["scadenza"], "metodo": t["metodo"], "scaduta": scaduta})
            except Exception:
                out.append({"nome": f.stem, "errore": "file illeggibile"})
        return out

    def pulisci(self) -> int:
        n = 0
        for v in self.elenco():
            if v.get("scaduta"):
                n += self.elimina(v["nome"])
        return n

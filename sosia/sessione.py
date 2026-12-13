"""Cuore dello scudo: la sessione tiene la mappa reale ↔ finto, pseudonimizza e ripristina.

Principi:
- coerenza: la mappa vale per tutta la sessione (più documenti, più turni di chat);
- nomi a livello di parola: ogni nome di battesimo e ogni cognome ha il suo alias, così «Mario Rossi»,
  «Rossi», «M. Rossi», «ROSSI MARIO» e «Anna Rossi» (stessa famiglia) restano coerenti da soli;
- schemi con controllo: i finti hanno caratteri di controllo validi e lo stesso formato;
- date: spostamento costante (vedi date.py);
- ripristino prudente: ciò che non è certo si segnala, non si indovina.
"""
from __future__ import annotations

import copy
import datetime as dt
import itertools
import logging
import random
import re
import secrets
import unicodedata
from dataclasses import asdict, dataclass, field

from . import dati, generatori as G, validatori as V
from . import dati_en as DE
from . import giuridico as GIU
from . import inglese as EN
from . import medicina as MED
from . import prefiltro as PF
from . import riconoscitori as R
from . import tabelle as TAB
from .dati import norm
from .intervalli import Intervalli, Zone
from .termini import calcola as calcola_termine
from .date import DataTrovata, convenzione_date, date_ocr, formato_lungo, nascita_prima, scegli_delta, sposta, trova_date, RE_SENTENZA

log = logging.getLogger("sosia")

_NOMI_STATI = "|".join(sorted(DE.US_STATES.values(), key=len, reverse=True)).replace("{", "{{").replace("}", "}}")
TIPI_EN = ("SSN", "ITIN", "NINO", "NHS", "ROUTING", "SORTCODE", "CONTO", "PASSAPORTO", "PATENTE", "VIN", "CATASTO")
TIPI_SCHEMA = ("CF", "IBAN", "PIVA", "CARTA", "TELEFONO", "IP", "TARGA", "DOCUMENTO", "CODICE", "PRATICA", "NUMERO", "CAP") + TIPI_EN
# tipi degli schemi che il ripristino legge (trova_schemi con solo_ritorno=True deve produrli tutti)
_TIPI_RITORNO = ("CF", "IBAN", "PIVA", "CARTA", "TELEFONO", "TARGA", "DOCUMENTO", "PRATICA", "CODICE") + TIPI_EN
_CIFRE = {"PIVA", "CARTA", "NUMERO", "SSN", "ITIN", "NHS", "ROUTING", "SORTCODE"}
_FONTI_EN = {"title", "cue", "label", "last-first", "dictionary", "first-name", "surname"}
_SANTI = {"san", "santa", "santo", "sant'", "s.", "ss.", "beata", "beato", "madonna"}
# Parole di funzione che sono anche nomi di battesimo: con la maiuscola e accanto a un cognome sono il nome («Nello»)
_NOMI_FUNZIONE = {"nello"}
# una O, l o I accanto a una cifra o a un separatore: forse una data letta male dall'OCR («I943», «2l.02», «17.lO.1997»)
_RE_LETTERA_IN_CIFRE = re.compile(r"[\d./-][OolI]|[OolI][\d./-]")
# «In Fede», «Buon Natale», «Buona Pasqua»: formule in cui un nome che è anche una parola è la parola
_FORMULE_NOME_PAROLA = {"in", "buon", "buona", "buone", "buoni"}

# Origine di un nome per scegliere gli alias: elenchi solo italiani contro elenchi inglesi (scritti a mano, ONS, Census).
_IT_NOMI = {norm(x) for x in dati.NOMI_M + dati.NOMI_F} | dati.NOMI_UFF
_IT_COGNOMI = {norm(x) for x in dati.COGNOMI} | dati.COGNOMI_UFF
_EN_NOMI_BASE = {norm(x) for x in DE.FIRST_M + DE.FIRST_F}
_EN_NOMI = _EN_NOMI_BASE | DE.NOMI_UFF_M | DE.NOMI_UFF_F
_EN_COGNOMI_BASE = {norm(x) for x in DE.SURNAMES}
# cellulare italiano scritto all'italiana («340 177 7355», «340/1777355», «3401777355», «+39 340…»), anche in un testo
# inglese: prima riceveva un finto americano «212-555-01xx» che poi compariva come «+39 2125550117» nei testi italiani
_CELLULARE_IT = re.compile(r"(?:(?:\+|00)39[ \t]?)?3[1-9]\d(?:[ \t/]?\d{3}[ \t]?\d{3,4}|\d{6,7}|-\d{6,7}|\.\d{3}\.\d{2}\.\d{2})")
# inizio di una riga di chat esportata, subito prima del mittente: «[08/10/24, 13:42] », «08/10/2024, 13:42 - »
_MITTENTE_CHAT = re.compile(r"(?:^|\n)\[?\d{1,2}[/.]\d{1,2}[/.]\d{2,4},?[ \t]+\d{1,2}:\d{2}(?::\d{2})?\]?[ \t]*(?:-[ \t]*)?$")
_PAROLE_MINUSCOLE = None  # parole italiane e inglesi, anche quelle che sono nomi («rosa», «sara», «mark»): vedi _min_sicuro
# parole comuni che sono anche cognomi e mancano dall'elenco delle parole: in minuscolo («il mare è calmo») restano parole
_COMUNI_COGNOMI = frozenset("mare vino neve monte pietra vento olio latte oro legno sasso colle orto corvo".split())


def _parole_minuscole() -> frozenset:
    global _PAROLE_MINUSCOLE
    if _PAROLE_MINUSCOLE is None:
        righe = dati._righe_diz("parole_comuni_it.txt") + dati._righe_diz("parole_comuni_en.txt")
        _PAROLE_MINUSCOLE = (frozenset(norm(r) for r in righe) | PF.LESSICO | PF.AMBIGUI | DE.COMMON_WORDS
                             | dati.NON_NOMI | dati.LUOGHI_IT | GIU.PAROLE_FUNZIONE | _COMUNI_COGNOMI)
    return _PAROLE_MINUSCOLE
_EN_COGNOMI = _EN_COGNOMI_BASE | DE.COGNOMI_UFF


# Origine di un luogo, con la stessa logica: comuni italiani (e i nomi inglesi delle grandi città italiane) contro i
# luoghi britannici (elenco scritto a mano e OS Open Names) e americani. Frazioni e località ISTAT valgono meno.
_IT_LUOGHI_FORTI = ({norm(r.split(";")[0]) for f in ("comuni_it.txt", "istat_comuni.txt") for r in dati._righe_diz(f)}
                    | {norm(c[0]) for c in dati.COMUNI}
                    | {norm(x) for x in "Milan Rome Florence Venice Naples Turin Genoa Padua Mantua Leghorn".split()})
_IT_LUOGHI_DEBOLI = {norm(r.split(";")[0]) for f in ("frazioni_it.txt", "istat_localita.txt") for r in dati._righe_diz(f)}
_UK_LUOGHI = {norm(c) for c, _ in DE.LUOGHI_UK} | {norm(c[0]) for c in DE.UK_TOWNS} | DE.LUOGHI_GB_UFF
_US_LUOGHI = {norm(c) for c, _ in DE.LUOGHI_US} | {norm(c[0]) for c in DE.US_CITIES}
_UK_CITTA, _US_CITTA = {norm(c[0]) for c in DE.UK_TOWNS}, {norm(c[0]) for c in DE.US_CITIES}
_UK_MANO, _US_MANO = {norm(c) for c, _ in DE.LUOGHI_UK}, {norm(c) for c, _ in DE.LUOGHI_US}


def _origine_parola(w: str, cognome: bool) -> str | None:
    """«it», «en» oppure None (in entrambi gli elenchi o in nessuno). Un nome che è negli elenchi italiani e non in
    quello inglese scritto a mano è italiano anche se compare nel Census o nell'ONS («Rossi», «Mario»)."""
    w = norm(w)
    it = w in (_IT_COGNOMI if cognome else _IT_NOMI)
    base = w in (_EN_COGNOMI_BASE if cognome else _EN_NOMI_BASE)
    en = w in (_EN_COGNOMI if cognome else _EN_NOMI)
    if it and not base:
        return "it"
    if en and not it:
        return "en"
    return None


def origine_nome(nomi: list[str], cognome: str | None) -> str | None:
    """Decide il cognome; se non basta, i nomi di battesimo."""
    if cognome:
        o = _origine_parola(cognome.split()[-1], True)
        if o:
            return o
    origini = {_origine_parola(w, False) for w in nomi} - {None}
    return origini.pop() if len(origini) == 1 else None


def _lingua_frase(testo: str, pos: int) -> str | None:
    """Lingua della frase che contiene `pos`, solo se i segnali bastano (almeno due parole riconosciute)."""
    a = max(testo.rfind(c, 0, pos) for c in ".!?\n") + 1
    fini = [i for i in (testo.find(c, pos) for c in ".!?\n") if i >= 0]
    parole = EN.RE_PAROLE.findall(testo[a:min(fini) if fini else len(testo)].lower())
    it = sum(w in EN._IT for w in parole)
    en = sum(w in EN._EN and w not in EN._IT for w in parole)
    if it + en < 2 or it == en:
        return None
    return "it" if it > en else "en"


ISTRUZIONI_MARCATORI = (
    "Non conosci la data di oggi e non devi indovinarla. Quando una risposta dipende da oggi, scrivi un marcatore "
    "che verrà calcolato sul computer dell'utente: ⟦OGGI⟧ per la data di oggi; ⟦ETA:gg/mm/aaaa⟧ per l'età di chi è "
    "nato in quella data; ⟦GIORNI:gg/mm/aaaa⟧ per quanto manca a quella data o quanto tempo è passato; "
    "⟦SCADENZA:gg/mm/aaaa⟧ per dire se un termine è scaduto. Usa le date come compaiono nel documento. "
    "Se devi calcolare la scadenza di un termine che parte da una data (giorni, mesi o anni) non fare tu il conto: scrivi "
    "⟦TERMINE:gg/mm/aaaa; +30 giorni⟧ (anche «+6 mesi», «+5 anni», «-20 giorni» a ritroso). Per i termini processuali "
    "italiani aggiungi «; processuale» (proroga se cade di sabato o in un festivo) oppure «; feriale» (proroga e "
    "sospensione feriale di agosto): ⟦TERMINE:gg/mm/aaaa; +6 mesi; feriale⟧. Le date del documento sono spostate: se la materia "
    "è soggetta alla sospensione usa sempre «feriale», anche se il termine non sembra toccare agosto, e non spiegare il conto mese "
    "per mese. Per dire se quel termine è scaduto: ⟦SCADENZA:gg/mm/aaaa; +6 mesi; feriale⟧. "
    "Se scrivi una data che non è nel documento, indicala sempre con giorno, mese e anno. "
    "Le annotazioni [età N anni] o [age N] nel documento sono già calcolate rispetto a oggi.")
RE_MARCATORE = re.compile(r"⟦\s*(?P<tipo>OGGI|ETA|ETÀ|GIORNI|SCADENZA|TERMINE)\s*(?::\s*(?P<arg>[^⟧]{1,70}))?⟧", re.I)
RE_SEGNAPOSTO = re.compile(r"⟦S\d+⟧")
# Caratteri che un modello legge come quelli comuni e le regole no: spazi non separabili e stretti, invisibili (a
# larghezza zero, trattino morbido, BOM), legature dei PDF («ﬁ», «ﬀ»), lettere e cifre a larghezza piena, accenti
# scomposti (NFD, testi da macOS e da alcuni PDF). Vedi Sessione._pseudonimizza_normalizzato.
_SPAZI_STRANI = frozenset("              　")
_INVISIBILI = frozenset("​‌‍⁠﻿­")
_STRANI = re.compile("[" + "".join(sorted(_SPAZI_STRANI | _INVISIBILI)) + "ﬀ-ﬆ！-～̀-ͯ]")
_PEZZO_STRANO = re.compile("(?s:.)[̀-ͯ]+|[" + "".join(sorted(_SPAZI_STRANI | _INVISIBILI))
                           + "ﬀ-ﬆ！-～]")


# Vie note il cui nome è anche una città, una parola, un nome o un personaggio («via Roma», «Corso Garibaldi», «Piazza
# Dante»): in una sessione grande la via di un documento faceva cambiare la parola in tutti i successivi («Roma, 12
# marzo» diventava «degli Abeti, 12 marzo», «come scrisse Dante» → «come scrisse dei Gabbiani»). Da sole si
# sostituiscono solo dopo il tipo di strada («via», «P.zza», «Corso») o prima del civico.
_PRIMA_DI_VIA = re.compile(r"(?i)(?<![\w.])(?:" + "|".join(re.escape(p) for p in sorted(dati.PREFISSI_STRADA, key=len, reverse=True))
                           + r")[ \t]+(?:(?:di|del|della|dei|degli|delle|dello|d['’]|dell['’])[ \t]*)?$")
_CIVICO_DOPO_VIA = re.compile(r"(?i),?[ \t]*(?:n\.|n°|nr\.?|civ\.?)?[ \t]*\d{1,4}(?:[ \t]?/[ \t]?[a-z0-9]{1,3}|[a-z](?![a-z]))?"
                              r"(?![\d.,/\-]\d|\d|[ \t]*(?:gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|"
                              r"settembre|ottobre|novembre|dicembre|gen|feb|mar|apr|mag|giu|lug|ago|set|ott|nov|dic)\b)")


_TIPI_NUMERICI_INCOLLABILI = frozenset(("PRATICA", "DOCUMENTO", "CODICE", "NUMERO", "CAP"))


def _via_pubblica(reale: str) -> bool:
    n = norm(reale)
    ultima = n.split()[-1] if n.split() else n
    return any(x in dati.LUOGHI_IT or x in dati.CELEBRI or x in PF.PAROLE_COMUNI or x in R.NOMI or x in R.COGNOMI
               for x in (n, ultima))


def _contesto_via(testo: str, a: int, b: int) -> bool:
    return bool(_PRIMA_DI_VIA.search(testo, max(0, a - 40), a) or _CIVICO_DOPO_VIA.match(testo, b))


def _normalizza(testo: str) -> tuple[str, list, list]:
    """Testo normalizzato (vedi _STRANI) e, per ogni suo carattere, inizio e fine del pezzo dell'originale da cui
    viene. Gli invisibili spariscono; il resto del testo si copia a blocchi."""
    out, inizi, fini, cur = [], [], [], 0
    for m in _PEZZO_STRANO.finditer(testo):
        a, b = m.span()
        out.append(testo[cur:a])
        inizi.extend(range(cur, a))
        fini.extend(range(cur + 1, a + 1))
        c = testo[a]
        if c in _INVISIBILI:
            r = ""
        elif c in _SPAZI_STRANI:
            r = " "
        elif "ﬀ" <= c <= "ﬆ":
            r = unicodedata.normalize("NFKC", c)
        elif "！" <= c <= "～":
            r = chr(ord(c) - 0xFEE0)
        else:
            r = c
        if b - a > 1:  # lettera e accenti scomposti: si ricompongono (NFC)
            r = unicodedata.normalize("NFC", r + testo[a + 1:b])
        out.append(r)
        inizi.extend([a] * len(r))
        fini.extend([b] * len(r))
        cur = b
    out.append(testo[cur:])
    inizi.extend(range(cur, len(testo)))
    fini.extend(range(cur + 1, len(testo) + 1))
    return "".join(out), inizi, fini
# Nomi letti male dalla scansione: «Espos1to», «FE0RANTE» (cifra al posto di una lettera), «ESPOSlTO» (l al posto di I),
# «Esp osito» (spazio in mezzo). Se la forma pulita è una persona nota, la variante prende lo stesso alias con lo
# stesso difetto («Zanard1», «Zan ardi»): la persona resta riconoscibile e il ripristino ridà la forma letta.
_L_OCR = dati.LETTERE_MAIUSCOLE + dati.LETTERE_MINUSCOLE
_RE_OCR_CIFRA = re.compile(rf"(?<![\w])[{_L_OCR}]+[01][{_L_OCR}01]*(?![\w])")
_RE_OCR_ELLE = re.compile(r"(?<![\w])[A-Z]+l[A-Zl]*(?![\w])")
_RE_OCR_SPEZZATA = re.compile(rf"(?<![\w])(?=([{dati.LETTERE_MAIUSCOLE}][{dati.LETTERE_MINUSCOLE}]*) "
                              rf"([{dati.LETTERE_MINUSCOLE}]{{2,}})(?![\w])|([{dati.LETTERE_MAIUSCOLE}]+) "
                              rf"([{dati.LETTERE_MAIUSCOLE}]{{2,}})(?![\w]))")
# «Ross i», «ROSS I»: l'ultima lettera staccata dal resto della parola (vale solo per una persona già nota)
_RE_OCR_CODA = re.compile(rf"(?<![\w])([{dati.LETTERE_MAIUSCOLE}][{dati.LETTERE_MINUSCOLE}]{{3,}}) ([{dati.LETTERE_MINUSCOLE}])"
                          rf"(?![\w'’])|(?<![\w])([{dati.LETTERE_MAIUSCOLE}]{{4,}}) ([{dati.LETTERE_MAIUSCOLE}])(?![\w'’.])")
_GEMELLE_OCR = {"0": "o", "1": "il", "l": "i"}
# «Lu-\ncia», «BAR-\nBIERI»: una parola sillabata a fine riga (il trattino e l'a capo restano nel finto)
_RE_OCR_SILLABATA = re.compile(rf"(?<![\w-])([{dati.LETTERE_MAIUSCOLE}][{_L_OCR}]*)-[ \t]*\r?\n[ \t]*"
                               rf"([{dati.LETTERE_MINUSCOLE}]+|[{dati.LETTERE_MAIUSCOLE}]+)(?![\w])")
# «S I M O N A   M E M O L I»: lettere spaziate dei PDF, almeno tre, la prima maiuscola
_RE_OCR_SPAZIATA = re.compile(rf"(?<![\w])[{dati.LETTERE_MAIUSCOLE}](?: [{_L_OCR}]){{2,}}(?![\w])")
_RE_SPAZI_FRA = re.compile(r"[ \t]{2,}")


def _testo_ricomposto(testo: str, a: int, b: int, sost: list) -> str:
    """testo[a:b] con i pezzi ricomposti (`sost`: [(inizio, fine, forma pulita)], ordinati) al loro posto."""
    out, cur = [], a
    for x, y, p in sost:
        if a <= x and y <= b:
            out += [testo[cur:x], p]
            cur = y
    out.append(testo[cur:b])
    return "".join(out)
_PREPOSIZIONI_LUOGO = {"a", "ad", "da", "per", "in", "verso", "di", "presso", "tra", "fra"}
RE_ANNOTAZIONE_ETA = re.compile(r" ?\[(?:età \d{1,3} ann[oi]|age \d{1,3})\]")


# tipi di dato che in un testo tabellare non attraversano mai un TAB o un a capo (sarebbero due celle o due righe)
_TIPI_CELLA = frozenset(("TELEFONO", "CODICE", "PRATICA", "NUMERO", "CATASTO", "DOCUMENTO", "CARTA", "TARGA"))


def _tocca(s, intervalli: list) -> bool:
    """Lo span `s` si sovrappone a uno degli intervalli (ordinati e disgiunti): basta guardare l'ultimo che comincia
    prima della fine dello span."""
    from bisect import bisect_left
    k = bisect_left(intervalli, (s.fine,))
    return k > 0 and intervalli[k - 1][1] > s.inizio


def _dentro_un_codice(a: int, b: int, codici: list) -> bool:
    """any(x <= a and b <= y and b - a < y - x for x, y in codici), senza scorrere tutti i codici di un foglio lungo
    quando la zona [a, b) non sta neanche vicino a uno di essi."""
    from bisect import bisect_right
    if not isinstance(codici, _Codici):
        codici = _Codici(codici)
    k = bisect_right(codici.inizi, a)
    if k == 0 or codici.max_fine[k - 1] < b:
        return False
    return any(x <= a and b <= y and b - a < y - x for x, y in codici.ordinati[:k])


class _Codici:
    __slots__ = ("ordinati", "inizi", "max_fine")

    def __init__(self, codici):
        self.ordinati = sorted(codici)
        self.inizi = [x for x, _ in self.ordinati]
        self.max_fine, m = [], -1
        for _, y in self.ordinati:
            m = max(m, y)
            self.max_fine.append(m)

class _Intervalli:
    """Domande su una lista di intervalli (a, b) in tempo logaritmico: in un testo intero di centinaia di migliaia di
    caratteri, «any(a < fine and inizio < b for a, b in fermi)» per ogni occorrenza rendeva il lavoro quadratico.
    Stesse risposte di quei confronti."""
    __slots__ = ("inizi", "max_fine")

    def __init__(self, intervalli):
        ordinati = sorted(intervalli)
        self.inizi = [a for a, _ in ordinati]
        self.max_fine, m = [], -1
        for _, b in ordinati:
            m = max(m, b)
            self.max_fine.append(m)

    def tocca(self, inizio: int, fine: int) -> bool:
        """C'è un (a, b) con a < fine e inizio < b?"""
        from bisect import bisect_left
        k = bisect_left(self.inizi, fine)
        return k > 0 and self.max_fine[k - 1] > inizio

    def contiene(self, inizio: int, fine: int) -> bool:
        """C'è un (a, b) con a <= inizio e fine <= b?"""
        from bisect import bisect_right
        k = bisect_right(self.inizi, inizio)
        return k > 0 and self.max_fine[k - 1] >= fine


def _fuori_dai_fermi(persone: list, fermi: list) -> list:
    """Le parole di una persona che cadono in una zona intoccabile si tolgono («Anna Brafumardu Pres.»: resta
    «Anna Brafumardu»); la persona resta se le rimane almeno una parola."""
    out = []
    zone = Zone(fermi)
    for p in persone:
        if not zone.tocca(p.inizio, p.fine):
            out.append(p)
            continue
        if p.ruoli:
            continue
        parole = [w for w in p.parole if not zone.tocca(w[0], w[1])]
        if parole:
            out.append(R.PersonaCandidata(parole[0][0], parole[-1][1], parole, p.genere, p.confidenza, p.fonte))
    return out


# ---------------------------------------------------------------- ragioni sociali
_RE_FORMA = re.compile(r"(?<![\w])(?:" + dati.FORME_SOCIETARIE + r")(?![\w])", re.I)
_FORMA_PERSONE = re.compile(r"(?i)s\.?\s?n\.?\s?c\.?|s\.?\s?a\.?\s?s\.?|s\.?\s?s\.?|società semplice")
_SEP_RAGIONE = r"(?:[ \t]+|[ \t]*\r?\n[ \t]*)"   # «EDILTECNICA\nGIORDANO S.R.L.»: intestazione spezzata o OCR
_RE_PAROLA_RAGIONE = re.compile(r"(?<![\w&'’.-])[^\W\d_][\w&'’.-]*")


def _chiave_ragione(nome: str) -> str:
    return re.sub(r"\s+", " ", norm(nome)).strip()


def _parole_ragione(nome: str) -> list[str]:
    return [w for w in (norm(re.sub(r"[^\w'’]", "", p)) for p in nome.split()) if len(w) > 1]


def _ragione_registrabile(nome: str) -> bool:
    """Una ragione sociale si ricorda (e lega le sue varianti) solo se non può essere il nome di una persona: almeno
    una parola che non è un nome né un cognome («Ediltecnica Giordano» sì, «Mario Rossi» o «Giordano» no)."""
    if len(nome.split()) < 2 or re.search(r"\d", nome):
        return False
    return any(len(w) >= 3 and w not in R.NOMI and w not in R.COGNOMI for w in _parole_ragione(nome))


def _nomina_persona(nome: str, forma: str) -> bool:
    """La ragione sociale nomina una persona: società di persone col cognome di un socio («Russo & C. S.n.c.») o
    nome fatto solo di nomi e cognomi («Mario Rossi S.r.l.»)."""
    parole = _parole_ragione(nome)
    noti = [w for w in parole if w in R.NOMI or w in R.COGNOMI]
    return bool(noti) and (_FORMA_PERSONE.fullmatch(forma.strip()) is not None or len(noti) == len(parole))


_FORMA_DOPO_RAGIONE = r"(?P<forma>[ \t]*(?:,[ \t]*)?(?:" + dati.FORME_SOCIETARIE + r"))?"


def _regex_ragione(nome: str):
    """Regex di una ragione sociale nota in tutte le sue forme, e la sua forma corta senza la coda dei soci."""
    parole = nome.split()
    pezzi = [re.escape(parole[0])] + [
        f"(?:{re.escape(w)}|{re.escape(w[0])}\\.)" if len(w) > 2 and w[0].isalpha() else re.escape(w) for w in parole[1:]]
    # «Termoidraulica Russo & C.» si scrive anche «la Termoidraulica Russo»: la coda dei soci è facoltativa
    j = next((i for i, w in enumerate(parole) if i >= 2 and w in ("&", "e")), None)
    corta = None
    if j is not None:
        corta = _chiave_ragione(" ".join(parole[:j]))
        corpo = _SEP_RAGIONE.join(pezzi[:j]) + "(?:" + _SEP_RAGIONE + _SEP_RAGIONE.join(pezzi[j:]) + ")?"
    else:
        corpo = _SEP_RAGIONE.join(pezzi)
    return re.compile(r"(?P<nome>" + corpo + ")" + _FORMA_DOPO_RAGIONE + r"(?![\w])", re.I), corta


def _abbrevia(reale: str, finto: str) -> str:
    """«Ediltecnica G.» con la ragione «Ediltecnica Giordano» → «Borealis C.» se il finto della ragione è «Borealis
    Consulting»: le parole abbreviate restano abbreviate."""
    fw = finto.split()
    out = []
    for i, w in enumerate(reale.split()):
        abbreviata = re.fullmatch(r"[^\W\d_]{1,3}\.", w) is not None
        if i < len(fw) or abbreviata:
            f = fw[min(i, len(fw) - 1)]
            out.append(f[0] + "." if abbreviata else f)
    return " ".join(out)


_OCR_CIFRE = str.maketrans("OoIl", "0011")
_RE_DATA_O_ANNO = re.compile(r"(?:0?[1-9]|[12]\d|3[01])[/.\-](?:0?[1-9]|1[0-2])[/.\-](?:19|20)?\d\d|(?:19|20)\d\d")


def _data_ocr(v: str) -> bool:
    """«I5/O3/2015», «2O20»: una data o un anno con lettere al posto delle cifre (O per 0, I e l per 1)."""
    return (not v.isdigit() and any(c in "OoIl" for c in v) and sum(c.isdigit() for c in v) >= 2
            and _RE_DATA_O_ANNO.fullmatch(v.translate(_OCR_CIFRE)) is not None)


def _stessi_separatori(w: str, reale: str) -> bool:
    """«9368 / 2021» e «1234/2021»: stesse cifre e lettere per numero e posizione, stessi separatori a meno degli spazi."""
    forma = lambda x: re.sub(r"[0-9A-Za-z]", "x", re.sub(r"\s", "", x))  # noqa: E731
    return "\n" not in w and "\n" not in reale and re.sub(r"[^ \t]", "", w) != re.sub(r"[^ \t]", "", reale) and forma(w) == forma(reale)


class FugaRilevata(RuntimeError):
    """Dopo la sostituzione è rimasto un dato originale: il testo non va inviato."""


class SessioneScaduta(RuntimeError):
    pass


@dataclass
class Configurazione:
    modalita: str = "bilanciata"          # «bilanciata» oppure «fuga» (sostituisce di più nel dubbio)
    # Ragioni sociali (S.r.l., S.p.A.…). False: restano vere, intere e uguali in ogni documento (si cambiano solo i
    # nomi delle persone già note che contengono); True: tutte finte, salvo le intoccabili; «persone»: finte solo
    # quelle che nominano una persona (società di persone e ditte col nome o il cognome del titolare), le altre vere.
    aziende: bool | str = False
    citta: bool = True
    date: bool | str = True               # True/«tutte»; «nascita» = solo date di nascita (agenti con date vere); False
    anni_contesto: bool = True            # «nel 2019», «anno 2020»
    conserva_settimana: bool = True       # Δ multiplo di 7
    settimane_min: int = 26
    settimane_max: int = 156
    iban_banca: str = "casuale"           # «casuale» o «mantieni» (stesso ABI)
    sanitari: str = "segnala"             # «segnala», «sostituisci», «lascia»
    scadenza_ore: int = 168
    margine_anni_ripristino: int = 2
    blocca_fughe: bool = True             # in modalità fuga: errore se resta un dato originale
    fuga_sensibili: bool = False          # True: testi sanitari e legali «a prova di fuga» in automatico (senza errore)
    seme: int | None = None               # solo per prove riproducibili
    dichiara_oggi: bool = False           # True: dice al modello la «data di oggi» spostata (Δ ricavabile dal fornitore)
    ner_modo: str = "pieno"               # «pieno»: modello su tutto il testo; «auto»: solo dove servono (proxy)
    eta_locale: bool = True               # accanto alle date di nascita: «⟦età N anni⟧» calcolata sul PC
    # Denominazioni che non vanno mai sostituite né spezzate («Villa dei Fiori»: una struttura, non il sig. Villa),
    # senza distinzione fra maiuscole e minuscole. Si salvano con la sessione.
    intoccabili: tuple[str, ...] = ()
    # Espressioni regolari di ciò che non va mai toccato: sigle e riferimenti interni («[fonte:ab12cd34 p.3]» si
    # protegge con r"\[fonte:[^\]]*\]"). Si salvano con la sessione.
    schemi_intoccabili: tuple[str, ...] = ()
    # Archivi di atti: enti pubblici e uffici giudiziari con il loro luogo («Tribunale di Salerno», «ASL Salerno»,
    # «ASL SA/1», «INPS di Salerno», «Comune di Salerno») e i numeri degli atti (sentenze, ruoli R.G./N.R.G./RGNR,
    # delibere DGR/DGRC, decreti, repertori, protocolli) restano veri e identici in tutti i documenti. Non sono dati
    # personali; la città di nascita o di residenza di una persona resta sostituita. Spento di serie: senza, il numero
    # della propria causa e la città dell'ufficio si sostituiscono (con un solo finto in ogni forma).
    atti_pubblici: bool = False


@dataclass
class Esito:
    testo: str
    sostituzioni: list = field(default_factory=list)   # (inizio, fine, nuovo, tipo) nelle coordinate del testo d'ingresso
    conteggi: dict = field(default_factory=dict)
    avvisi: list = field(default_factory=list)
    incerti: list = field(default_factory=list)        # [{"testo", "inizio", "fine", "motivo"}]
    # Solo in memoria, per il banco di prova: (tipo, originale, nuovo). Non va mai scritto nei registri.
    dettagli: list = field(default_factory=list, repr=False)


def _titolo_prima(testo: str, a: int) -> bool:
    """Un titolo («avv.», «Sig.ra», «Dott.») subito prima della posizione `a`, o all'inizio del nome stesso."""
    if R.RE_TITOLO.match(testo, a):
        return True
    finestra = testo[max(0, a - 20):a]
    return any(m.end() == len(finestra) for m in R.RE_TITOLO.finditer(finestra))


def _caso_parola(campione: str, parola: str) -> str:
    lettere = [c for c in campione if c.isalpha()]
    if len(lettere) > 1 and all(c.isupper() for c in lettere):
        return parola.upper()
    if lettere and all(c.islower() for c in lettere):
        return parola.lower()
    if lettere and lettere[0].isupper() and parola[:1].islower():
        return parola[:1].upper() + parola[1:]
    return parola


def _preposizione_davanti(w: str) -> bool:
    """«da DESIDERIO», «di ROSSI»: la particella in minuscolo davanti a un cognome tutto maiuscolo è una preposizione."""
    par, _, resto = w.partition(" ")
    return par.islower() and par in ("da", "di", "de", "del", "della", "dal", "dalla", "lo", "la", "li") and resto.isupper()


def _nome_dopo(testo: str, fine: int, parola: str) -> bool:
    """«BONIFICO A FAVORE DI FASANO PATRIZIA»: subito dopo c'è un nome di battesimo con le stesse maiuscole."""
    m = re.match(r"[ \t]([^\W\d_][\w'’]+)", testo[fine:fine + 40])
    return bool(m and norm(m.group(1)) in R.NOMI and m.group(1).isupper() == parola.isupper())


def _anni_compiuti(nascita: dt.date, oggi: dt.date) -> int:
    return oggi.year - nascita.year - ((oggi.month, oggi.day) < (nascita.month, nascita.day))


_PARTICELLE_MINUSCOLE = {"al", "alla", "di", "del", "della", "dei", "delle", "in", "sul", "sulla", "de", "da", "e", "of",
                         "the", "upon", "on", "le", "la"}


def applica_caso(campione: str, parola: str, per_parola: bool = False) -> str:
    """Trasferisce maiuscole e minuscole; per i nomi, parola per parola se il numero di parole coincide («di Bergamo»)."""
    if parola.isupper() and len(parola) > 1 and campione[:1].isupper() and any(c.islower() for c in campione):
        parola = " ".join(w.lower() if i and w.lower() in _PARTICELLE_MINUSCOLE else w[:1] + w[1:].lower()
                          for i, w in enumerate(parola.split()))  # «CERRO AL LAMBRO» scritto «Ravenna» → «Cerro al Lambro»
    pc, pp = campione.split(), parola.split()
    if per_parola and len(pc) == len(pp) > 1:
        return " ".join(_caso_parola(a, b) for a, b in zip(pc, pp))
    lettere = [c for c in campione if c.isalpha()]
    if len(lettere) > 1 and all(c.isupper() for c in lettere):
        return parola.upper()
    if lettere and all(c.islower() for c in lettere):
        return parola.lower()
    return parola


def classe_caso(s: str) -> str:
    """«upper» (lettere quasi tutte maiuscole: «MACLEOD-Wood»), «lower», altrimenti «title»."""
    lettere = [c for c in s if c.isalpha()]
    if not lettere:
        return "title"
    if all(c.islower() for c in lettere):
        return "lower"
    if len(lettere) > 1 and sum(c.isupper() for c in lettere) / len(lettere) > 0.5:
        return "upper"
    return "title"


_CIFRE_OCR = str.maketrans("OIl", "011")


def _caso_email(reale: str, finto: str) -> str:
    """Maiuscole di un'email vera con maiuscole miste portate sul finto, pezzo per pezzo (pezzi tra «.», «@», «_», «-»,
    «+»): «Mario.Rossi@gmail.com» → «Fausto.Ferrandi@gmail.com». Un pezzo misto dentro («marioRossi», «tiscaIi») ha
    le maiuscole negli stessi punti. Il finto ha sempre almeno una maiuscola e una minuscola, come il vero."""
    def pezzo(r: str, f: str) -> str:
        if r.isupper():
            return f.upper()
        if r.islower() or not any(c.isalpha() for c in r):
            return f.lower()
        if r[:1].isupper() and (r[1:].islower() or not any(c.isalpha() for c in r[1:])):
            return f[:1].upper() + f[1:].lower()
        return "".join(c.upper() if i < len(r) and r[i].isupper() else c.lower() for i, c in enumerate(f))
    sep = r"([._@+\-]+)"
    pr, pf = re.split(sep, reale), re.split(sep, finto)
    out = "".join(pezzo(a, b) if i % 2 == 0 else b for i, (a, b) in enumerate(zip(pr, pf))) if len(pr) == len(pf) \
        else pezzo(reale, finto)
    if out == out.lower() or out == out.upper():  # la maiuscola è caduta su una cifra: la prima lettera
        i = next((k for k, c in enumerate(out) if c.isalpha()), None)
        if i is not None:
            out = out[:i] + (out[i].lower() if out == out.upper() else out[i].upper()) + out[i + 1:]
    return out


def canon(tipo: str, s: str) -> str:
    if tipo in ("CF", "IBAN", "TARGA", "DOCUMENTO", "CODICE", "NINO", "PASSAPORTO", "PATENTE", "VIN", "CATASTO", "CONTO"):
        return re.sub(r"[\s\-./]", "", s).upper()
    if tipo == "PRATICA":
        return re.sub(r"\s", "", s).upper()
    if tipo in _CIFRE:
        return re.sub(r"\D", "", re.sub(r"^IT", "", s.strip(), flags=re.I))
    if tipo == "TELEFONO":
        # «366 6I23413»: le cifre lette male dall'OCR contano, e restano diverse da quelle giuste (lo stesso numero
        # scritto pulito altrove ha un suo finto: ciascuno torna com'era)
        d = re.sub(r"[^\dOIl]", "", s)
        if d.startswith("0039") and len(d) > 11:
            d = d[4:]
        elif d.startswith("39") and len(d) > 10 and s.strip().startswith(("+", "39")):
            d = d[2:]
        return d
    if tipo in ("EMAIL", "DOMINIO", "IP"):
        return s.strip().lower()
    return re.sub(r"\s+", " ", norm(s)).strip()


class _Lettera:
    """Una lettera di iniziali con la posizione del cognome che la segue (le sole cose che servono a chi la usa)."""
    __slots__ = ("_g", "_a", "_b", "cognome")

    def __init__(self, g: str, a: int, b: int, cognome: int):
        self._g, self._a, self._b, self.cognome = g, a, b, cognome

    def group(self, i: int = 0) -> str:
        return self._g

    def start(self, i: int = 0) -> int:
        return self._a

    def end(self, i: int = 0) -> int:
        return self._b


def _iniziali(trovate):
    """Corrispondenze delle iniziali: «M.» davanti al cognome o «A.» davanti a «M. Rossi»."""
    for m in trovate:
        k = 1 if m.group(1) else 2
        coda = re.match(r"\.\s?(?:[A-Za-z]\.\s?)?", m.string[m.end(k):])
        yield _Lettera(m.group(k), m.start(k), m.end(k), m.end(k) + coda.end())


_MESI_COGNOME = {"aprile", "maggio", "marzo", "settembre", "agosto", "gennaio"}
_PRIMA_DEL_MESE = {"a", "ad", "di", "da", "in", "il", "fino", "entro", "dal", "del", "nel", "al", "mese", "inizio", "fine",
                   "metà", "meta", "tra", "fra", "per", "dopo", "prima", "scorso", "prossimo", "ogni", "come"}
_MESI_PERSONA_CACHE: list = [None, {}]  # l'ultimo testo guardato e, per mese, la risposta


def _mese_cognome_nel_testo(testo: str, a: int, b: int, k: str, w: str) -> bool:
    """«Il sig. Antonio Agosto … Agosto ha firmato.»: un mese che nello stesso testo è il cognome di una persona (dopo un
    nome di battesimo o un titolo), scritto con la maiuscola iniziale lontano da numeri e preposizioni, è quella persona.
    In italiano i mesi si scrivono in minuscolo; nelle date («12 Agosto 2024», «a Maggio») resta il mese."""
    if k not in _MESI_COGNOME or not w[:1].isupper() or w.isupper():
        return False
    if re.search(r"\d[ \t./-]*$", testo[max(0, a - 4):a]) or re.match(r"[ \t,]*(?:\d|'\d)", testo[b:b + 4]):
        return False
    if R._precedente(testo, a) in _PRIMA_DEL_MESE:
        return False
    if _MESI_PERSONA_CACHE[0] is not testo:
        _MESI_PERSONA_CACHE[:] = [testo, {}]
    v = _MESI_PERSONA_CACHE[1].get(k)
    if v is None:
        v = False
        for m in re.finditer(rf"(?<![\w'’])(?i:{re.escape(k)})(?![\w'’])", testo):
            prima = re.search(r"([^\W\d_]+)[ \t]+$", testo[max(0, m.start() - 30):m.start()])
            if R.RE_TITOLO.search(testo[max(0, m.start() - 14):m.start()]) or (
                    prima and prima.group(1)[:1].isupper() and norm(prima.group(1)) in R.NOMI
                    and norm(prima.group(1)) not in dati.NOMI_PAROLA):
                v = True
                break
        _MESI_PERSONA_CACHE[1][k] = v
    return v


def _iniziale_accanto(testo: str, a: int, b: int) -> bool:
    """«L. Verdi», «M.T. Verdi», «Verdi L.»: un'iniziale maiuscola puntata subito prima o subito dopo la parola."""
    return bool(re.search(r"(?<![\w.])[A-Z]\.(?:[ \t]?[A-Z]\.){0,2}[ \t]?$", testo[max(0, a - 12):a])
                or re.match(r"[ \t][A-Z]\.(?![\w.])", testo[b:b + 4]))


def _alternanza(parti: list, rango: dict | None = None) -> str:
    """Alternativa di molti valori, divisa per iniziale: «(?=[Mm])(?:Mario|Marta…)|(?=[Rr])(?:…)». Il motore prova un
    gruppo solo se la lettera corrisponde: con mille alias il ripristino non prova mille rami a ogni posizione.
    Dentro ogni gruppo resta l'ordine dato (dal più lungo); `cifre` = il valore può cominciare con un numero (CAP, civico).
    `rango` = posto di ogni gruppo quando `parti` è solo una scelta di tutte le voci della mappa: i gruppi restano
    nell'ordine che avrebbero con la mappa intera."""
    gruppi: dict = {}
    for iniziale, cifre, pat in parti:
        g = gruppi.setdefault(iniziale.lower(), [set(), [], []])
        g[0] |= {iniziale.lower(), iniziale.upper()} | ({"0-9"} if cifre else set())
        b = unicodedata.normalize("NFD", iniziale.lower())[:1]
        for v in _VARIANTI.get(b, ()):  # «Èrica» si trova anche scritto «Erica»
            g[0] |= {v, v.upper()}
        g[1].append(pat)
        g[2].append(bool(cifre))
    rami = []
    for chiave, (lettere, pats, con_cifre) in (gruppi.items() if rango is None else sorted(gruppi.items(), key=lambda kv: rango[kv[0]])):
        classe = "".join(sorted(re.escape(c) if c != "0-9" else c for c in lettere if c))
        if classe and any(con_cifre) and not all(con_cifre) and not chiave.isdigit():
            # davanti a una cifra possono corrispondere solo i valori che cominciano con un numero (CAP, civico): gli
            # altri (un alias «Mario» nel gruppo della città «Milano», che comincia con la stessa lettera) non si provano
            # a ogni numero del testo. Davanti a una lettera si provano tutti, nell'ordine di prima.
            pezzi, corsa = [], []
            for p, c in zip(pats, con_cifre):
                if c:
                    if corsa:
                        pezzi.append("(?![0-9])(?:" + "|".join(corsa) + ")")
                        corsa = []
                    pezzi.append(p)
                else:
                    corsa.append(p)
            if corsa:
                pezzi.append("(?![0-9])(?:" + "|".join(corsa) + ")")
            rami.append(f"(?=[{classe}])(?:" + "|".join(pezzi) + ")")
            continue
        rami.append(f"(?=[{classe}])(?:" + "|".join(pats) + ")" if classe else "(?:" + "|".join(pats) + ")")
    return "|".join(rami)


# ---------------------------------------------------------------------- ricerca veloce nella mappa
# Gli schemi con tutte le voci della mappa costano in proporzione alla mappa, sia a compilarli sia a usarli: con una
# sessione riusata per migliaia di documenti il tempo cresceva a ogni documento. Qui si scelgono prima, con un indice,
# le sole voci che compaiono nel testo; lo schema si compila con quelle, nello stesso ordine di prima. Una voce
# scartata non può corrispondere in nessun punto del testo, quindi il risultato è identico a quello dello schema intero.
#
# La scelta non deve mai scartare una voce che lo schema troverebbe. Testo e voci si «piegano» allo stesso modo:
# via spazi, trattini, punti e barre (gli schemi li accettano in più forme: «\s+», «[\s\-./]?»), e ogni carattere
# ridotto come fa il motore `re` con re.I (minuscola semplice più le sue equivalenze: «ſ»/«s», «ı»/«i»…). Le tabelle
# sono quelle interne di CPython; se mancano la scelta si spegne e si torna allo schema con tutte le voci.
try:
    import _sre
    from re import _casefix as _re_casefix
    _MINUSCOLA = _sre.unicode_tolower
    _EQUIVALENTI: dict = {}
    for _a, _altri in _re_casefix._EXTRA_CASES.items():
        _classe = {_a, *_altri}
        for _x in list(_classe):
            _classe |= {_x, *_re_casefix._EXTRA_CASES.get(_x, ())}
        for _x in _classe:
            _EQUIVALENTI[_x] = min(min(_classe), _EQUIVALENTI.get(_x, _x))
    SCELTA_VELOCE = _MINUSCOLA(ord("A")) == ord("a")
except Exception:  # altro interprete o versione senza queste tabelle: resta la strada lenta, sempre giusta
    SCELTA_VELOCE = False


class _Piega(dict):
    """Tabella per str.translate, riempita un carattere alla volta."""

    def __missing__(self, o: int):
        c = chr(o)
        if c.isspace() or c in "-./'’":
            v = None
        else:
            v = _MINUSCOLA(o)
            b = unicodedata.normalize("NFD", chr(v))[0]
            if b != chr(v) and b.isascii():
                v = ord(b)
            v = _EQUIVALENTI.get(v, v)
        self[o] = v
        return v


_PIEGA = _Piega()


def _varianti() -> dict:
    out: dict = {}
    # Latin-1, Latin Extended-A e B: anche la «ț» e la «ș» con la virgola sotto dei nomi rumeni («Ionuț», «Ștefan»)
    for o in range(0xC0, 0x250):
        c = chr(o).lower()
        b = unicodedata.normalize("NFD", c)[0]
        if b != c and b.isascii() and b.isalpha():
            out.setdefault(b, {b}).add(c)
    return out


_VARIANTI = _varianti()


def schema_flessibile(superficie: str) -> str:
    """Schema di un valore vero che accetta le altre grafie dello stesso nome: con o senza accenti, con l'apostrofo
    dritto o curvo, con l'accento scritto come apostrofo («Nicolò» = «Nicolo» = «NICOLO'»)."""
    parole = []
    for w in superficie.split():
        out = []
        for i, c in enumerate(w):
            if c in "'’":
                out.append("['’]")
                continue
            b = unicodedata.normalize("NFD", c.lower())[0]
            # varianti solo dove l'accento cade davvero: ultima lettera («Bertè») o lettera già accentata («Müller»);
            # classi su ogni lettera rallenterebbero la costruzione dello schema
            # e la «i» o la «u» accanto a un'altra vocale, dove lo spagnolo mette l'accento: «Maria» = «María», «Garcia»,
            # «Raul»
            iato = b in "iu" and any(0 <= j < len(w) and w[j].lower() in "aeiou" for j in (i - 1, i + 1))
            if b in _VARIANTI and (i == len(w) - 1 or b != c.lower() or iato):
                out.append("[" + "".join(sorted(_VARIANTI[b])) + "]")
                if b != c.lower() and i == len(w) - 1:
                    out.append("['’]?")  # «BERTE'» per «Bertè»
            else:
                out.append(re.escape(c))
        parole.append("".join(out))
    return r"\s+".join(parole)
_PEZZO = 6             # le voci lunghe si cercano dal loro inizio di 6 caratteri, poi si verificano per intero
_FINESTRA = 60000      # i testi molto lunghi si guardano a finestre: la memoria non cresce con il testo


def _poche(forme: int, lunghezza: int) -> bool:
    """Vero se costa meno cercare le forme una per una nel testo che spezzare il testo in pezzi (tempi misurati:
    circa 0,8 ns per carattere a ricerca, circa 350 ns per carattere per spezzare)."""
    return forme * (75 + lunghezza) < 440 * lunghezza


class _Impronta:
    """Un testo piegato e i suoi pezzi di n caratteri, calcolati una volta sola per testo."""
    __slots__ = ("s", "_pezzi")

    def __init__(self, testo: str):
        self.s = testo.translate(_PIEGA) if SCELTA_VELOCE else ""
        self._pezzi: dict = {}

    def pezzi(self, n: int) -> list:
        """Elenco di insiemi: tutti i pezzi di n caratteri del testo piegato."""
        s = self.s
        if len(s) <= _FINESTRA:
            g = self._pezzi.get(n)
            if g is None:
                g = self._pezzi[n] = [{s[i:i + n] for i in range(len(s) - n + 1)}]
            return g
        return ({s[i:i + n] for i in range(a, min(a + _FINESTRA, len(s) - n + 1))} for a in range(0, len(s), _FINESTRA))


class _Indice:
    """Voci della mappa (solo aggiunte) da ritrovare in un testo senza scorrerle tutte."""

    def __init__(self):
        self.voci: list = []       # ciò che serve a chi cerca; il primo elemento è la chiave d'ordine
        self.chiavi: list = []     # forma piegata della voce
        self.lunghe: dict = {}     # primi _PEZZO caratteri -> [numeri di voce]
        self.corte: dict = {}      # lunghezza (3…_PEZZO-1) -> {forma piegata -> [numeri di voce]}
        self.sempre: list = []     # forme di meno di 3 caratteri: candidate sempre
        self.ultime = None         # (insieme, elenco) delle voci dell'ultimo schema compilato

    def aggiungi(self, superficie: str, voce: tuple) -> int:
        i = len(self.voci)
        self.voci.append(voce)
        q = superficie.translate(_PIEGA) if SCELTA_VELOCE else ""
        self.chiavi.append(q)
        if len(q) < 3:
            self.sempre.append(i)
        elif len(q) < _PEZZO:
            self.corte.setdefault(len(q), {}).setdefault(q, []).append(i)
        else:
            self.lunghe.setdefault(q[:_PEZZO], []).append(i)
        return i

    def candidati(self, imp: _Impronta) -> list:
        """Numeri delle voci che possono comparire nel testo (mai una in meno), nell'ordine delle chiavi d'ordine."""
        if not SCELTA_VELOCE:
            return sorted(range(len(self.voci)), key=lambda i: self.voci[i][0])
        out = list(self.sempre)
        s, chiavi = imp.s, self.chiavi
        for n, d in self.corte.items():
            if _poche(len(d), len(s)):
                for q in d:
                    if q in s:
                        out += d[q]
                continue
            for g in imp.pezzi(n):
                for q in ([q for q in d if q in g] if len(d) <= len(g) else [q for q in g if q in d]):
                    out += d[q]
        d = self.lunghe
        if _poche(len(d), len(s)):
            for p in d:
                if p in s:
                    out += [i for i in d[p] if chiavi[i] in s]
        else:
            visti = set()
            for g in imp.pezzi(_PEZZO):
                for p in ([p for p in d if p in g] if len(d) <= len(g) else [p for p in g if p in d]):
                    if p not in visti:
                        visti.add(p)
                        out += [i for i in d[p] if chiavi[i] in s]
        voci = self.voci
        out = sorted(set(out), key=lambda i: voci[i][0])
        return out

    def per_schema(self, imp: _Impronta) -> list:
        """Come `candidati`, ma se le voci di adesso stanno tutte fra quelle dell'ultima volta rende quelle: lo schema
        è lo stesso e non si ricompila (secondo giro del controllo di ritorno, risposta del modello, flusso a pezzi).
        Voci in più non cambiano il risultato: non possono corrispondere in nessun punto del testo."""
        scelte = self.candidati(imp)
        if not scelte:
            return scelte
        if self.ultime is not None and self.ultime[0].issuperset(scelte):
            return self.ultime[1]
        self.ultime = (frozenset(scelte), scelte)
        return scelte


_TIPI_NOTI = frozenset(("CITTA", "VIA", "AZIENDA", "PRATICA", "DOCUMENTO", "CODICE", "EMAIL", "NUMERO", "TARGA", "SANITARIO", "CAP") + TIPI_EN)
_TIPI_FINTI = frozenset(("CITTA", "VIA", "AZIENDA", "EMAIL", "DOMINIO", "URL", "UTENTE", "PRATICA", "SANITARIO", "NUMERO", "IP", "CAP", "DOCUMENTO", "CODICE", "TARGA") + TIPI_EN)
_TIPI_CORTI = frozenset(TIPI_EN + ("CODICE",))
_TIPI_VERIFICA = ("IBAN", "CF", "PIVA", "EMAIL", "TELEFONO", "INDIRIZZO")   # verifica_uscita
_CLASSI_VERIFICA = ("finto", "vero_rimasto", "sconosciuto")
# codici personali: vincono sul numero di un atto che li tocca
_TIPI_PERSONALI = frozenset(("CF", "IBAN", "TELEFONO", "DOCUMENTO", "CARTA", "EMAIL", "UTENTE", "PASSAPORTO", "PATENTE",
                             "SSN", "NINO", "NHS", "CONTO", "PIVA"))
_TIPI_NUMERICI = ("TELEFONO", "PIVA", "CODICE", "NUMERO", "PRATICA", "DOCUMENTO", "CARTA", "IBAN", "CF")


# date in cifre, per il controllo dei telefoni di verifica_uscita: «02/03/2021», «2.3.21», «2021-03-02 00:00:00»
_RE_DATA_VERIFICA = re.compile(r"(?<!\d)(?:\d{1,2}[ \t]?[/.\-][ \t]?\d{1,2}[ \t]?[/.\-][ \t]?(?:\d{4}|\d{2})"
                               r"|(?:19|20)\d\d-\d\d-\d\d(?:[ T]\d\d:\d\d(?::\d\d)?)?)(?!\d)")


def _telefono_in(gruppo: str, c: str) -> bool:
    """Il numero `c` (cifre, senza prefisso internazionale) è un numero intero dentro `gruppo` (cifre con spazi, punti,
    barre, trattini): comincia all'inizio di un gruppo di cifre (o subito dopo +39/0039) e finisce alla fine di un
    gruppo. Non basta che le cifre compaiano in fila: «12/2021 1234567» non contiene il telefono «2021123456»."""
    cifre, inizi, fini = [], set(), set()
    for m in re.finditer(r"\d+", gruppo):
        n = len(cifre)
        inizi.add(n)
        if m.group(0).startswith("39") and (n == 0 and gruppo.lstrip().startswith("+")):
            inizi.add(n + 2)
        if n == 0 and m.group(0).startswith("0039"):
            inizi.add(n + 4)
        cifre.extend(m.group(0))
        fini.add(len(cifre))
    s = "".join(cifre)
    i = s.find(c)
    while i >= 0:
        if i in inizi and i + len(c) in fini:
            return True
        i = s.find(c, i + 1)
    return False
_TIPI_A_CARATTERI = frozenset(("DOCUMENTO", "CODICE", "TARGA") + TIPI_EN)
_TIPI_NOME = ("CITTA", "VIA", "AZIENDA", "SANITARIO")   # finti fatti di parole: mai uguali a un nome o a un luogo vero
# finti che possono prendere una cifra in più quando le forme della stessa lunghezza sono finite
_TIPI_ALLUNGABILI = frozenset(("PRATICA", "NUMERO", "CODICE", "DOCUMENTO", "TARGA", "EMAIL", "DOMINIO", "CAP",
                               "CONTO", "PASSAPORTO", "PATENTE", "VIN", "CATASTO", "SORTCODE"))


def _coda(voci, da: int) -> list:
    """Le voci di un dizionario (o delle sue coppie) dalla numero `da` in poi, nello stesso ordine. Si leggono
    dal fondo: il costo dipende da quante sono, non da quante le precedono (con `islice` si scorreva tutta la mappa
    a ogni valore nuovo)."""
    quante = len(voci) - da
    if quante <= 0:
        return []
    return list(itertools.islice(reversed(voci), quante))[::-1]


class _Crescente:
    """Dati ricavati da un dizionario o da una lista della mappa che cresce solo in coda: si aggiornano con le sole
    voci nuove. Si rifanno da capo se l'oggetto non è più lo stesso (sessione ricaricata, unisci), se ha meno voci di
    quelle già lette, se la voce letta per ultima non è più al suo posto (voci tolte o spostate) o se cambia l'oggetto
    `legato` da cui i dati dipendono anche (per esempio la mappa delle unità). Solo in memoria."""
    __slots__ = ("voci", "n", "ultima", "legato", "n_legato", "dati")

    def __init__(self):
        self.voci = self.ultima = self.legato = self.dati = None
        self.n = self.n_legato = 0

    def nuove(self, voci, vuoto, legato=None) -> list:
        """Le voci (chiavi, per un dizionario) da aggiungere ai dati; `vuoto()` crea i dati quando si riparte."""
        n_legato = len(legato) if legato is not None else 0
        if (self.voci is not voci or len(voci) < self.n or self.legato is not legato or n_legato < self.n_legato
                or (self.n and _coda(voci, self.n - 1)[0] is not self.ultima)):
            self.voci, self.n, self.ultima, self.legato, self.dati = voci, 0, None, legato, vuoto()
        self.n_legato = n_legato
        nuove = _coda(voci, self.n)
        if nuove:
            self.n, self.ultima = len(voci), nuove[-1]
        return nuove


class _Indici:
    """Tutto ciò che si ricava dalla mappa per cercare in fretta. Sta solo in memoria: non si salva mai, e si rifà da
    sé quando la sessione viene ricaricata (da_dizionario) o quando la mappa non è più quella da cui è nato."""

    def __init__(self, s: "Sessione"):
        self.unita, self.unita_finte, self.valori, self.valori_finti = s.unita, s.unita_finte, s.valori, s.valori_finti
        self.n_unita = self.n_finte = self.n_valori = self.n_usati_finte = self.n_usati_valori = 0
        self.noti = _Indice()          # voce: (ordine, superficie vera, tipo, chiave)
        self.finti = _Indice()         # voce: (ordine, superficie finta, tipo, chiave)
        self.rango_noti: dict = {}     # iniziale -> posto del gruppo nello schema intero
        self.rango_finti: dict = {}
        self.cognomi_f: dict = {}      # norm(cognome finto) -> norm reale (come nel ripristino delle iniziali)
        self.ind_cognomi_f = _Indice()  # voce: (posto, norm(cognome finto))
        self.cognomi_f_doppi = False   # due cognomi veri con lo stesso finto: niente scelta, si usano tutti
        self.fughe: list = []          # (tipo, forma da cercare, classe) nell'ordine di `valori`
        self.usati: set = set()        # forme finte già prese (vedi _usati_finti)
        self.citta_finte: set = set()
        self.citta_vere: set = set()    # comuni italiani entrati in mappa come città vere (nomi come in dati.COMUNI)
        self.n_tipi_finti = 0
        self.finti_per_tipo: dict = {}  # tipo -> forme canoniche finte (per i dati «simili ma non identici»)
        self.vicini: dict = {}          # tipo -> (quanti finti indicizzati, {forma con al più 2 lettere tolte -> [finti]})
        self.alias_simili: set = set()  # alias di almeno 5 lettere (vedi _sospetti)
        self.alias_meno_una: set = set()   # gli stessi con una lettera tolta
        self.alias_cambiata: set = set()   # (posto, alias senza la lettera in quel posto)

    @staticmethod
    def _tolte(x: str) -> set:
        uno = {x[:i] + x[i + 1:] for i in range(len(x))}
        due = {y[:i] + y[i + 1:] for y in uno for i in range(len(y))}
        return {x} | uno | due

    def simile_finto(self, tipo: str, c: str) -> bool:
        """Come any(_lev(cf, c, 2) <= 2 for cf in finti_per_tipo[tipo]), senza scorrerli tutti: due forme a distanza
        al più 2 hanno in comune una forma con al più due lettere tolte da ciascuna; le candidate si verificano una per
        una. L'indice cresce con i soli finti nuovi (finti_per_tipo cresce solo in coda, e si rifà con _Indici)."""
        elenco = self.finti_per_tipo.get(tipo, ())
        n, tab = self.vicini.get(tipo, (0, {}))
        if n < len(elenco):
            for cf in elenco[n:]:
                for k in self._tolte(cf):
                    tab.setdefault(k, []).append(cf)
            self.vicini[tipo] = (len(elenco), tab)
        if not tab:
            return False
        viste = set()
        for k in self._tolte(c):
            for cf in tab.get(k, ()):
                if cf not in viste:
                    viste.add(cf)
                    if _entro(cf, c, 2):
                        return True
        return False

    def valido(self, s: "Sessione") -> bool:
        return (self.unita is s.unita and self.unita_finte is s.unita_finte and self.valori is s.valori
                and self.valori_finti is s.valori_finti and len(s.unita) >= self.n_unita
                and len(s.unita_finte) >= max(self.n_finte, self.n_usati_finte) and len(s.valori) >= self.n_valori
                and len(s.valori_finti) >= max(self.n_usati_valori, self.n_tipi_finti))

    def _alias_simile(self, f: str):
        if len(f) >= 5:
            a = norm(f)
            if a not in self.alias_simili:
                self.alias_simili.add(a)
                for i in range(len(a)):
                    senza = a[:i] + a[i + 1:]
                    self.alias_meno_una.add(senza)
                    self.alias_cambiata.add((i, senza))

    def simile(self, w: str) -> bool:
        """Come la vecchia scansione di tutti gli alias: `w` comincia con un alias e ha al più due lettere in più,
        oppure dista da un alias una sola lettera (cambiata, aggiunta o tolta)."""
        alias, n = self.alias_simili, len(w)
        if w in alias or (n >= 1 and w[:n - 1] in alias) or (n >= 2 and w[:n - 2] in alias) or w in self.alias_meno_una:
            return True
        cambiata = self.alias_cambiata
        for i in range(n):
            senza = w[:i] + w[i + 1:]
            if senza in alias or (i, senza) in cambiata:
                return True
        return False

    @staticmethod
    def _rango(rango: dict, superficie: str, ordine: tuple):
        k = superficie[:1].lower()
        if k not in rango or ordine < rango[k]:
            rango[k] = ordine

    def aggiorna(self, s: "Sessione"):
        """Aggiunge le voci nate dall'ultima volta. Il costo dipende da quante sono nuove, non dalla mappa."""
        if len(s.unita) > self.n_unita:
            for n, u in _coda(s.unita.items(), self.n_unita):
                ordine = (-len(u["r"]), 0, self.n_unita)
                self.noti.aggiungi(u["r"], (ordine, u["r"], "NOME" if u["ruolo"] == "nome" else "COGNOME", n))
                self._rango(self.rango_noti, u["r"], ordine)
                if u["ruolo"] == "cognome":
                    nf = norm(u["f"])
                    if nf in self.cognomi_f:
                        self.cognomi_f_doppi = True
                    else:
                        self.ind_cognomi_f.aggiungi(u["f"], (len(self.cognomi_f), nf))
                    self.cognomi_f[nf] = n
                self._alias_simile(u["f"])
                self.n_unita += 1
        if len(s.unita_finte) > self.n_finte:
            for nf, nr in _coda(s.unita_finte.items(), self.n_finte):
                f = s.unita[nr]["f"]
                ordine = (-len(f), 0, self.n_finte)
                self.finti.aggiungi(f, (ordine, f, "UNITA", nr))
                self._rango(self.rango_finti, f, ordine)
                self.n_finte += 1
        if len(s.valori) > self.n_valori:
            for k, v in _coda(s.valori.items(), self.n_valori):
                tipo, c = k.split("|", 1)
                if tipo in _TIPI_NOTI and len(v["r"]) >= 3 and not (tipo in _TIPI_CORTI and len(canon(tipo, v["r"])) < 5):
                    ordine = (-len(v["r"]), 1, self.n_valori)
                    self.noti.aggiungi(v["r"], (ordine, v["r"], tipo, k))
                    self._rango(self.rango_noti, v["r"], ordine)
                if tipo in _TIPI_FINTI and not (tipo in _TIPI_CORTI and len(canon(tipo, v["f"])) < 5):
                    ordine = (-len(v["f"]), 1, self.n_valori)
                    self.finti.aggiungi(v["f"], (ordine, v["f"], tipo, k))
                    self._rango(self.rango_finti, v["f"], ordine)
                if tipo in ("CF", "IBAN", "CARTA", "PIVA"):
                    if len(c) >= 8:
                        self.fughe.append((tipo, c.upper(), 0))
                elif tipo == "EMAIL":
                    self.fughe.append((tipo, v["r"].lower(), 1))
                elif tipo == "TELEFONO":
                    if len(c) >= 8:
                        self.fughe.append((tipo, c, 2))
                elif tipo == "CITTA":
                    self.citta_finte.add(v["f"])
                    if c in R.COMUNI:  # un comune vero già visto non diventa il finto di un altro
                        self.citta_vere.add(R.COMUNI[c][0])
                    self._alias_simile(v["f"])
                elif tipo == "AZIENDA":
                    self._alias_simile(v["f"])
                self.n_valori += 1
        if len(s.valori_finti) > self.n_tipi_finti:
            for k in _coda(s.valori_finti, self.n_tipi_finti):
                tipo, c = k.split("|", 1)
                self.finti_per_tipo.setdefault(tipo, []).append(c)
            self.n_tipi_finti = len(s.valori_finti)


def _differenze(originale: str, tornato: str, difflib) -> list:
    """Intervalli dell'originale che il ritorno altera. Prima per righe (veloce anche su testi lunghi), poi carattere
    per carattere solo dentro i blocchi di righe diversi."""
    righe_o = originale.splitlines(keepends=True)
    righe_t = tornato.splitlines(keepends=True)
    pos_o = [0]
    for r in righe_o:
        pos_o.append(pos_o[-1] + len(r))
    rotti = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, righe_o, righe_t, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        # stesso numero di righe (una tabella con ogni riga alterata): riga con riga, non tutto il blocco carattere per
        # carattere, che costava in modo quadratico (una rubrica di 400 righe richiedeva minuti)
        coppie = ([(i1 + d, i1 + d + 1, j1 + d, j1 + d + 1) for d in range(i2 - i1)] if i2 - i1 == j2 - j1
                  else [(i1, i2, j1, j2)])
        for a1, a2, b1, b2 in coppie:
            base = pos_o[a1]
            a_txt, b_txt = "".join(righe_o[a1:a2]), "".join(righe_t[b1:b2])
            if a_txt == b_txt:
                continue
            for op2, k1, k2, _x, _y in difflib.SequenceMatcher(None, a_txt, b_txt, autojunk=False).get_opcodes():
                if op2 != "equal":
                    rotti.append((max(0, base + k1 - 1), min(len(originale), max(base + k2, base + k1 + 1))))
    return rotti


def _lev(a: str, b: str, limite: int = 2) -> int:
    if abs(len(a) - len(b)) > limite:
        return limite + 1
    prec = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prec[j] + 1, cur[j - 1] + 1, prec[j - 1] + (ca != cb)))
        prec = cur
    return prec[-1]


def _entro(a: str, b: str, limite: int = 2) -> bool:
    """_lev(a, b, limite) <= limite, calcolato solo nella fascia |i - j| <= limite e fermandosi appena tutta la riga
    supera il limite (un cammino che esce dalla fascia costa già più del limite)."""
    la, lb = len(a), len(b)
    if abs(la - lb) > limite:
        return False
    fuori = limite + 1
    prec = [j if j <= limite else fuori for j in range(lb + 1)]
    for i in range(1, la + 1):
        ca = a[i - 1]
        cur = [fuori] * (lb + 1)
        if i <= limite:
            cur[0] = i
        lo, hi = max(1, i - limite), min(lb, i + limite)
        migliore = cur[0]
        for j in range(lo, hi + 1):
            v = prec[j - 1] + (ca != b[j - 1])
            x = prec[j] + 1
            if x < v:
                v = x
            x = cur[j - 1] + 1
            if x < v:
                v = x
            if v > fuori:
                v = fuori
            cur[j] = v
            if v < migliore:
                migliore = v
        if migliore > limite:
            return False
        prec = cur
    return prec[lb] <= limite


class Sessione:
    def __init__(self, config: Configurazione | None = None, id: str | None = None, ner=None,
                 oggi: dt.date | None = None):
        self.config = config or Configurazione()
        self.id = id or secrets.token_hex(6)
        adesso = dt.datetime.now(dt.timezone.utc)
        self.creata = adesso.isoformat()
        self.scadenza = (adesso + dt.timedelta(hours=self.config.scadenza_ore)).isoformat()
        self._rng = random.Random(self.config.seme) if self.config.seme is not None else random.SystemRandom()
        self.delta = scegli_delta(self._rng, self.config.settimane_min, self.config.settimane_max,
                                  self.config.conserva_settimana)
        self.oggi_reale = oggi or dt.date.today()
        self.unita: dict[str, dict] = {}          # norm reale -> {ruolo, r, f, g}
        self.unita_finte: dict[str, str] = {}     # norm finto -> norm reale
        self.persone: list[dict] = []             # {"nomi": [norm], "cognome": norm}
        self.valori: dict[str, dict] = {}         # "TIPO|canon reale" -> {r, f, ...}
        self.valori_finti: dict[str, str] = {}    # "TIPO|canon finto" -> chiave reale
        self.civici: dict[str, str] = {}          # "via finta|civico finto" -> civico reale
        self.cap: dict[str, str] = {}             # "città finta|cap finto" -> cap reale
        self.date_ferme: set[str] = set()
        self.date_finte: list[str] = []           # min e max delle date finte
        self.date_sup: dict[str, str] = {}
        self.date_fidate: set[str] = set()
        self.finte_note: set[str] = set()         # giorni, mesi e anni finti nati dai documenti («2023-07-17», «2023-07», «2023»)
        self.date_vere: set[str] = set()          # date="nascita": giorni veri visti nei documenti (lasciati come sono)
        self.nascite: dict[str, str] = {}         # date="nascita": data di nascita vera -> finta (ISO)
        self.segnaposti: dict[str, str] = {}   # «⟦S3⟧» -> testo vero (pezzi che con un finto non tornerebbero identici)
        self._n_segnaposto = 0
        self._segnaposti_inv = None  # [dizionario indicizzato, sua lunghezza, pezzo -> segnaposto] (solo in memoria)
        self._persone_ind = None  # [lista indicizzata, sua lunghezza, {(nomi, cognome)}] (solo in memoria)
        self._garanzia_rinviata = False  # vedi _pseudonimizza_normalizzato
        self._nascite_tab: set = set()  # date di nascita delle tabelle e dei JSON del testo in corso (solo in memoria)
        self.ragioni: dict[str, dict] = {}        # ragione sociale vera (norm) -> {"n": forma vista, "p": [partite IVA], "s": 0/1}
        self.piva_ferme: set[str] = set()         # partite IVA delle denominazioni intoccabili: restano vere
        self._indice_ragioni = None               # (numero di ragioni, prima parola -> [(chiave, regex)]) solo in memoria
        self.iniziali: dict[str, str] = {}        # "cognome reale|lettera vera" -> lettera finta        # forma finta -> forma originale («1° ottobre», «03/10»)
        self.ner = ner
        self.ner_atteso = False  # vero mentre il modello si carica: le parole sconosciute si sostituiscono per prudenza
        self._parole_testo: set = set()
        self._cache_ner: dict = {}  # impronta del testo -> entità del modello (solo in memoria): GLiNER è la parte lenta
        self._cache_esiti: dict = {}  # (impronta, modo NER) -> (versione, Esito): la storia della chat non si ricalcola
        self._registrazioni: list = []  # (versione, testo reale in minuscolo) per capire se un esito in memoria è ancora valido
        self.statistiche = {"memoria": 0, "puliti": 0, "regole": 0, "ner": 0, "ner_caratteri": 0}
        self._testo_norm = ""
        self._versione = 0
        self._ind: _Indici | None = None   # indici di ricerca sulla mappa: solo in memoria, si rifanno da soli
        self._basi = None                  # (mappa, voci contate, ultime parole degli alias): solo in memoria
        self._impronte: dict = {}          # ultimi testi «piegati» (solo in memoria)
        self._cache_stessa_data: dict = {}  # esiti di _stessa_data (solo in memoria)
        self._inversi: dict = {}           # vedi _inverso (solo in memoria)
        self._cache_cf = _Crescente()      # persone per prime sei lettere del CF (solo in memoria, vedi _persona_da_cf)
        self._cache_minuscolo = _Crescente()  # schema dei nomi in minuscolo (vedi _sostituisci_in_minuscolo)
        self.config.intoccabili = tuple(x for x in (self.config.intoccabili or ()) if x and x.strip())
        voci = sorted({re.sub(r"\s+", " ", x.strip()) for x in self.config.intoccabili}, key=len, reverse=True)
        # anche come le storpia l'OCR («Vi1la dei Fiori», «VILLA DEI FI0RI», «Villa dei Fio ri»); una lettera diversa
        # sulle parole lunghe solo nelle denominazioni di più parole (una sola parola potrebbe essere un cognome)
        self._rx_intoccabili = re.compile(r"(?<![\w])(?:" + "|".join(
            r"\s+".join(R.parola_ocr(w, None if len(x.split()) > 1 else 0) for w in x.split()) for x in voci)
            + r")(?![\w])", re.I) if voci else None
        self.config.schemi_intoccabili = tuple(x for x in (self.config.schemi_intoccabili or ()) if x)
        self._rx_schemi_intoccabili = [re.compile(x) for x in self.config.schemi_intoccabili]
        self._deboli: dict = {}            # vedi _debole (solo in memoria)
        self.cause_nostre: set = set()     # numeri delle nostre cause («812/2023»): una citazione che li contiene non si congela
        self.rifatti: set = set()          # impronte (SHA-256) dei file finti già riscritti da «sosia rifai» con questa mappa
        self._zone_giu = (None, [])        # ultimo testo e sue zone giuridiche (solo in memoria)
        self._celle = (None, [], [])       # ultimo testo e sue celle numeriche e di data (testi tabellari, solo in memoria)
        self.zone_viste: set = set()       # impronte delle citazioni e leggi lette negli originali (non il testo)
        self._minuscole_doc = None         # parole minuscole del documento in corso (solo in memoria)
        self._esauriti: set = set()        # elenchi di finti già trovati pieni (solo in memoria): si va subito alla riserva
        self.convenzione = "DMY"   # date numeriche: «DMY» (Italia, Regno Unito) o «MDY» (Stati Uniti); serve al ripristino
        self.inglese = False       # la sessione ha visto testi in inglese: il ripristino cerca anche gli schemi US/UK
        self._lingua = "it"
        self._uk = False
        self._pool_en = False

    # ------------------------------------------------------------------ utilità
    @property
    def delta_anni(self) -> int:
        return round(self.delta / 365.2425)

    def oggi_fittizio(self, oggi: dt.date | None = None) -> dt.date:
        return (oggi or dt.date.today()) + dt.timedelta(days=self.delta)

    def istruzioni_oggi(self, oggi: dt.date | None = None) -> str:
        """Testo da dare al modello. Di base NON rivela la data di oggi: i calcoli rispetto a oggi
        si fanno sul PC, con marcatori che il ripristino sostituisce con il risultato vero."""
        if self._solo_nascita or not self.config.date:
            return ""  # le date (tranne quelle di nascita) restano vere: il modello conosce già l'oggi vero
        if self.config.dichiara_oggi:
            return self.nota_oggi(oggi)
        return ISTRUZIONI_MARCATORI

    def nota_oggi(self, oggi: dt.date | None = None) -> str:
        """Riga da dare al modello in cloud: la «data di oggi» spostata come tutte le altre date."""
        return (f"Data di oggi: {formato_lungo(self.oggi_fittizio(oggi))}. "
                "Usa questa data come riferimento per età, scadenze e termini.")

    def scaduta(self) -> bool:
        return dt.datetime.now(dt.timezone.utc) > dt.datetime.fromisoformat(self.scadenza)

    def _controlla_scadenza(self):
        if self.scaduta():
            raise SessioneScaduta(f"La sessione {self.id} è scaduta: la mappa non è più utilizzabile.")

    def _toccata(self):
        self._versione += 1

    def _indici(self) -> _Indici:
        """Indici di ricerca aggiornati alla mappa di adesso (si aggiungono solo le voci nuove)."""
        ind = self._ind
        if ind is None or not ind.valido(self):
            ind = self._ind = _Indici(self)
        ind.aggiorna(self)
        return ind

    def _impronta(self, testo: str) -> _Impronta:
        imp = self._impronte.get(testo)
        if imp is None:
            if len(self._impronte) >= 4:
                self._impronte.pop(next(iter(self._impronte)))
            imp = self._impronte[testo] = _Impronta(testo)
        return imp

    def _usati_finti(self) -> set:
        """Forme finte già prese (alias e valori). L'insieme è tenuto in memoria e cresce con le sole voci nuove;
        si aggiorna soltanto qui, così chi lo ha chiesto lo vede fermo come la copia che si faceva prima."""
        ind = self._indici()
        if len(self.unita_finte) > ind.n_usati_finte:
            ind.usati.update(_coda(self.unita_finte, ind.n_usati_finte))
            ind.n_usati_finte = len(self.unita_finte)
        if len(self.valori_finti) > ind.n_usati_valori:
            ind.usati.update(k.split("|", 1)[1] for k in _coda(self.valori_finti, ind.n_usati_valori))
            ind.n_usati_valori = len(self.valori_finti)
        return ind.usati

    def _basi_alias(self) -> set:
        """Ultima parola di ogni alias di persona già dato. L'insieme sta in memoria e cresce con le voci nuove; si
        rifà da capo se la mappa non è più quella da cui è nato (sessione ricaricata)."""
        b = self._basi
        if b is None or b[0] is not self.unita or b[1] != len(self.unita):
            b = self._basi = (self.unita, len(self.unita), {norm(u["f"].split()[-1]) for u in self.unita.values()})
        return b[2]

    # ------------------------------------------------------------------ persone
    def _alias_unita(self, ruolo: str, genere: str | None, vietati: set) -> str:
        if ruolo == "nome":
            if self._pool_en:
                pool = DE.ALIAS_FIRST_F if genere == "F" else DE.ALIAS_FIRST_M
            else:
                pool = dati.ALIAS_NOMI_F if genere == "F" else dati.ALIAS_NOMI_M
        else:
            pool = DE.ALIAS_SURNAMES if self._pool_en else dati.ALIAS_COGNOMI
        finte, vere = self.unita_finte, self.unita  # le mappe si interrogano dove sono: nessuna copia a ogni alias

        def libero(x: str) -> bool:
            n = norm(x)
            return n not in finte and n not in vere and n not in vietati

        scelte = [x for x in pool if libero(x)]
        if scelte:
            return self._rng.choice(scelte)
        for _ in range(200):
            x = G.sillabe_cognome(self._rng) if ruolo == "cognome" else self._rng.choice(pool) + self._rng.choice(["ina", "etto", "ino", "ella"])
            if libero(x):
                return x
        return self._alias_riserva(ruolo, genere, libero)

    def _alias_riserva(self, ruolo: str, genere: str | None, libero) -> str:
        """Elenco degli alias finito (qui prima si sollevava «alias esauriti»): si pesca dai dizionari estesi e, finiti
        anche quelli, da forme a sillabe sempre più lunghe. Fino a questo punto nulla cambia rispetto a prima: stessi
        alias, stesso ordine, stesso stato del generatore casuale. Gli alias della riserva stanno in mappa come gli
        altri: il ripristino, il salvataggio e gli indici non li distinguono."""
        rng = self._rng
        riserva = dati.riserva_alias(ruolo, genere if ruolo == "nome" else None, self._pool_en)
        if riserva:
            for _ in range(30):
                x = rng.choice(riserva)
                if libero(x):
                    return x
        # forme a sillabe: tante sillabe centrali quante ne servono perché le forme possibili restino molte più
        # delle voci in mappa (dipende solo dalla mappa, quindi vale uguale dopo salvataggio e ricarica)
        mezzo, forme = (2, 20160) if ruolo == "cognome" else (1, 1152)
        while forme < 8 * (len(self.unita) + 1):
            mezzo, forme = mezzo + 1, forme * 12
        while True:
            for _ in range(60):
                x = G.sillabe_cognome_lungo(rng, mezzo) if ruolo == "cognome" else G.sillabe_nome(rng, genere, mezzo)
                if libero(x):
                    return x
            mezzo += 1

    def _registra_unita(self, testo_unita: str, ruolo: str, genere: str | None, vietati: set) -> dict:
        n = re.sub(r"\s+", " ", norm(testo_unita))
        if n in self.unita:
            return self.unita[n]
        if self.unita and " " not in testo_unita.strip():  # «Espos1to» trovato come nome nuovo: è l'«Esposito» già noto
            voce = self._variante_ocr(testo_unita.strip())
            if voce is not None:
                return voce
        if ruolo == "nome" and genere is None:
            genere = R.genere_nome(testo_unita) or DE.genere(testo_unita) or ("F" if n.endswith("a") else "M")
        forma = " ".join(w if not w.isupper() or len(w) < 2 else w.capitalize() for w in testo_unita.split())
        forma = re.sub(r"(['’])(\w)", lambda m: m.group(1) + m.group(2).upper(), forma)
        particelle = re.match(r"((?:(?:De|Di|Del|Della|Dello|Dei|Degli|Da|Dal|Dalla|La|Lo|Li|Le|El|Van|Von|Ben)\s+)+)", forma)
        basi = self._basi_alias()
        for _ in range(500):
            alias = self._alias_unita(ruolo, genere, vietati)
            if ruolo == "cognome" and particelle and len(forma.split()) > 1:
                alias = particelle.group(1) + alias  # «Di Bergamo» → «Di Zanoni»: stesso numero di parole
            if norm(alias) not in self.unita_finte and norm(alias.split()[-1]) not in basi:
                break
        voce = {"ruolo": ruolo, "r": forma, "f": alias, "g": genere}
        if self._min_sicuro(n, alias):
            voce["min"] = True  # «gaetano ha detto…»: in chat e appunti il nome noto scritto in minuscolo esce finto
        self.unita[n] = voce
        basi.add(norm(alias.split()[-1]))
        self._basi = (self.unita, len(self.unita), basi)
        if norm(alias) in self.unita_finte:
            self._ind = None  # un alias ripetuto riscrive una voce già vista: gli indici si rifanno da capo
        self.unita_finte[norm(alias)] = n
        self._registrazioni.append((self._versione + 1, forma.lower()))
        self._toccata()
        return voce

    @staticmethod
    def _min_sicuro(n: str, finto: str) -> bool:
        """Un nome noto vale anche scritto tutto in minuscolo («gaetano», «iovine») se né lui né il suo alias sono
        parole italiane o inglesi («rosa», «sara'», «mark», «gallo»), luoghi o parole brevi: in minuscolo esce finto e
        il ripristino lo riconosce. Gli altri restano come prima (in minuscolo solo accanto all'altra metà nota)."""
        if len(n) < 4 or " " in n or "'" in n or not n.isalpha():
            return False
        f = norm(finto)
        parole = _parole_minuscole()
        return n not in parole and f not in parole and " " not in f

    def _pulite_ocr(self, w: str) -> list:
        """Forme pulite possibili di una parola letta male («Espos1to» → «Esposito», «Esposlto»)."""
        alto = classe_caso(w) == "upper"
        scelte = []
        for c in w:
            if c == "0":
                scelte.append(("O" if alto else "o",))
            elif c == "1":
                scelte.append(("I", "L") if alto else ("i", "l"))
            elif c == "l" and alto:
                scelte.append(("I",))
            else:
                scelte.append((c,))
        forme = [""]
        for alt in scelte:
            forme = [f + a for f in forme for a in alt]
            if len(forme) > 8:
                return []
        return [f for f in forme if f != w]

    def _variante_ocr(self, w: str, pulita: str | None = None) -> dict | None:
        """Voce di una variante letta male di una persona nota: stesso alias con lo stesso difetto. `pulita`: la forma
        pulita già nota (parola spezzata); altrimenti si cerca fra le forme pulite possibili. None se non è una variante."""
        voce_p = None
        for p in ([pulita] if pulita else self._pulite_ocr(w)):
            v = self.unita.get(re.sub(r"\s+", " ", norm(p)))
            if v is not None and len(p) >= 4:
                voce_p, pulita = v, p
                break
        if voce_p is None:
            return None
        cls = classe_caso(pulita)
        f = voce_p["f"]
        finto = f.upper() if cls == "upper" else f.lower() if cls == "lower" else applica_caso(pulita, f, True)
        sep = re.search(r"-[ \t]*\r?\n[ \t]*", w)
        if re.fullmatch(r"\S(?: \S){2,}", w) and w.replace(" ", "") == pulita:  # «M E M O L I» → «Z A N A R D I»
            if " " in finto:
                return None
            rotto = " ".join(finto)
        elif sep and "\n" not in pulita:  # «Bar-\nbieri» → «Zan-\nardi»
            k = min(max(1, sep.start()), len(finto) - 1)
            rotto = finto[:k] + sep.group(0) + finto[k:]
        elif " " in w and " " not in pulita:  # «Esp osito» → «Zan ardi»; «Ross i» → «Ferrand i»
            k = min(max(1, w.index(" ") if w.index(" ") < len(w) - 2 else len(finto) - 1), len(finto) - 1)
            rotto = finto[:k] + " " + finto[k:]
        elif len(w) == len(pulita) and " " not in finto:
            out, prese = list(finto), set()
            for i, (a, b) in enumerate(zip(w, pulita)):
                if a == b:
                    continue
                gemelle = _GEMELLE_OCR.get(a, "")
                j = i if i < len(out) and out[i].lower() == b.lower() and i not in prese else next(
                    (j for j in range(1, len(out)) if out[j].lower() in gemelle and j not in prese), None)
                if j is None:  # nessuna lettera gemella nell'alias: il difetto va nella stessa posizione
                    j = min(max(1, i), len(out) - 1)
                prese.add(j)
                out[j] = a
            rotto = "".join(out)
        else:
            return None
        n, nf = re.sub(r"\s+", " ", norm(w)), re.sub(r"\s+", " ", norm(rotto))
        if rotto == finto or nf in self.unita_finte or nf in self.unita or n in self.unita_finte:
            return None
        voce = {"ruolo": voce_p["ruolo"], "r": w, "f": rotto, "g": voce_p.get("g"), "superfici": {classe_caso(w): w}}
        self.unita[n] = voce
        self.unita_finte[nf] = n
        self._registrazioni.append((self._versione + 1, w.lower()))
        self._toccata()
        return voce

    def _noti_ocr(self, testo: str) -> list:
        """Occorrenze lette male di persone note che le altre regole non hanno visto: «Espos1to», «Esp osito»."""
        if not self.unita:
            return []
        out = []
        for rx in (_RE_OCR_CIFRA, _RE_OCR_ELLE):
            for m in rx.finditer(testo):
                w = m.group(0)
                if norm(w) in self.unita or len(w) < 4 or not w[:1].isupper():
                    continue
                voce = self._variante_ocr(w)
                if voce is not None:
                    out.append(R.Span(m.start(), m.end(), "NOME" if voce["ruolo"] == "nome" else "COGNOME", w, 1.0,
                                      {"nuovo": voce["f"]}))
        for m in (*_RE_OCR_SPEZZATA.finditer(testo), *_RE_OCR_CODA.finditer(testo)):
            a, b = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
            unita = norm(a + b)
            if len(a) + len(b) < 5 or unita not in self.unita or (
                    len(a) > 1 and (norm(a) in PF.PAROLE_COMUNI or norm(a) in dati._GREZZE_IT)):
                continue  # «La rosa», «Del monte» restano parole anche se la sessione conosce un sig. Larosa
            w = a + " " + b
            voce = self.unita.get(norm(w)) or self._variante_ocr(w, a + b)
            if voce is not None and voce.get("r", "").replace(" ", "").lower() == unita:
                fine = m.start() + len(w)
                out.append(R.Span(m.start(), fine, "NOME" if voce["ruolo"] == "nome" else "COGNOME", w, 1.0,
                                  {"nuovo": self._forma_finta(voce, w, voce["f"], False)}))
        # parole sillabate a fine riga e lettere spaziate di persone note: «Bar-\nbieri», «M E M O L I»
        for a, b, pulita, tipo in self._ricomposte_ocr(testo, lambda p: re.sub(r"\s+", " ", norm(p)) in self.unita,
                                                       ("sillabata", "spaziata")):
            w = testo[a:b]
            voce = self.unita.get(re.sub(r"\s+", " ", norm(w))) or self._variante_ocr(w, pulita)
            if voce is not None and re.sub(r"[\s-]", "", voce.get("r", "")).lower() == norm(pulita):
                out.append(R.Span(a, b, "NOME" if voce["ruolo"] == "nome" else "COGNOME", w, 1.0,
                                  {"nuovo": self._forma_finta(voce, w, voce["f"], False)}))
        if out:  # «Vi1la dei Fiori», «Villa dei Fio ri»: dentro una denominazione intoccabile nessun noto la tocca
            fermi = Zone(self._fermi(testo))
            out = [x for x in out if not fermi.tocca(x.inizio, x.fine)]
        return out

    def _ricomposte_ocr(self, testo: str, buona, tipi=("cifra", "spezzata", "sillabata", "spaziata"),
                        spaziate_tutte: bool = False) -> list:
        """Parole di nome rovinate dalla lettura: [(inizio, fine, forma pulita, tipo)], disgiunte. `buona(pulita)` dice
        se la forma pulita va presa (un nome degli elenchi, una persona nota). Tipi: «cifra» («Mari0», «SlMONA»),
        «spezzata» («Gen naro»), «sillabata» («Lu-\\ncia»), «spaziata» («S I M O N A»; con `spaziate_tutte` presa
        sempre: decide chi legge le persone)."""
        out = []
        if "cifra" in tipi:
            for rx in (_RE_OCR_CIFRA, _RE_OCR_ELLE):
                for m in rx.finditer(testo):
                    w = m.group(0)
                    if len(w) < 4 or not w[:1].isupper():
                        continue
                    p = next((p for p in self._pulite_ocr(w) if buona(p)), None)
                    if p is not None:
                        out.append((m.start(), m.end(), p, "cifra"))
        if "spezzata" in tipi:
            for m in _RE_OCR_SPEZZATA.finditer(testo):
                a, b = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
                na, nb = norm(a), norm(b)
                # «Per la» (Perla), «Ma rio», «Anna maria»: pezzi che sono già parole o nomi restano come sono
                if (len(a) + len(b) < 5 or len(a) < 2 or na in PF.PAROLE_COMUNI or na in dati._GREZZE_IT or na in R.NOMI_BASE
                        or na in R.COGNOMI_BASE or nb in R.NOMI or (a.isupper() and nb in PF.PAROLE_COMUNI)
                        or not buona(a + b)):
                    continue
                out.append((m.start(), m.start() + len(a) + 1 + len(b), a + b, "spezzata"))
        if "sillabata" in tipi and "-" in testo:
            for m in _RE_OCR_SILLABATA.finditer(testo):
                a, b = m.group(1), m.group(2)
                if not ((a[1:].islower() or len(a) == 1) and b.islower() or len(a) > 1 and a.isupper() and b.isupper()):
                    continue
                p = a + b
                if len(p) >= 4 and buona(p):
                    out.append((m.start(), m.end(), p, "sillabata"))
        if "spaziata" in tipi:
            for m in _RE_OCR_SPAZIATA.finditer(testo):
                p = m.group(0).replace(" ", "")
                if spaziate_tutte or buona(p):
                    out.append((m.start(), m.end(), p, "spaziata"))
        out.sort()
        disgiunte = []
        for x in out:
            if not disgiunte or x[0] >= disgiunte[-1][1]:
                disgiunte.append(x)
        return disgiunte

    def _persone_ocr(self, testo: str, persone: list, modo: str) -> list:
        """Persone mai viste con una parola del nome rovinata dalla lettura («Sig. Mari0 Rossi», «il sig. Gen naro
        Esposito», «Lu-\\ncia Barbieri», «S I M O N A   M E M O L I»): si cercano sul testo con le parole ricomposte e
        si registrano con la forma pulita; le occorrenze rovinate prendono poi lo stesso alias con lo stesso difetto
        (_noti_ocr). Serve un nome di battesimo degli elenchi fra le parole: le parole ricomposte da sole non bastano.
        Rende le persone, con quelle nuove al posto dei pezzi letti male."""
        def buona(p: str) -> bool:
            n = norm(p)
            return (n in R.NOMI or n in R.COGNOMI) and n not in PF.PAROLE_COMUNI

        rico = self._ricomposte_ocr(testo, buona, spaziate_tutte=True)
        if not rico:
            return persone
        sost = [(a, b, p) for a, b, p, _ in rico]
        spaziate = [(a, b) for a, b, _, t in rico if t == "spaziata"]
        for (a1, b1), (a2, b2) in zip(spaziate, spaziate[1:]):  # «S I M O N A   M E M O L I»: un solo spazio fra le due
            if _RE_SPAZI_FRA.fullmatch(testo, b1, a2):
                sost.append((b1, a2, " "))
        for a, b in spaziate:  # «M E M O L I  Simona»
            m = _RE_SPAZI_FRA.match(testo, b)
            if m and not any(x == b for x, _, _ in sost) and re.match(r"[^\W\d_]", testo[m.end():m.end() + 1]):
                sost.append((b, m.end(), " "))
            m = re.search(r"[^\W\d_]([ \t]{2,})$", testo[max(0, a - 40):a])
            if m and not any(y == a for _, y, _ in sost):
                sost.append((a - len(m.group(1)), a, " "))
        sost.sort()
        pezzi, inizi, fini, cur, zone = [], [], [], 0, []
        for a, b, p in sost:
            pezzi.append(testo[cur:a])
            inizi.extend(range(cur, a))
            fini.extend(range(cur + 1, a + 1))
            if p.strip():
                zone.append((len(inizi), len(inizi) + len(p)))
            pezzi.append(p)
            inizi.extend([a] * len(p))
            fini.extend([b] * len(p))
            cur = b
        pezzi.append(testo[cur:])
        inizi.extend(range(cur, len(testo)))
        fini.extend(range(cur + 1, len(testo) + 1))
        pulito = "".join(pezzi)
        nuove = []
        for c in R.candidati_persone(pulito, modo, self._minuscole_doc if modo == "fuga" else None):
            if not any(x < y2 and x2 < y for x, y, _ in c.parole for x2, y2 in zone):
                continue
            if not any(norm(w) in R.NOMI for _, _, w in c.parole):
                continue
            parole = [(inizi[x], fini[y - 1], w) for x, y, w in c.parole]
            nuove.append(R.PersonaCandidata(parole[0][0], parole[-1][1], parole, c.genere, c.confidenza, c.fonte,
                                            [(r, inizi[x], fini[y - 1], None) for r, x, y, _ in
                                             (c.ruoli or R.ruoli(c.parole, c.genere))]))
            for r, x, y, _ in nuove[-1].ruoli:
                self._parole_ocr[(x, y)] = _testo_ricomposto(testo, x, y, sost)
        if not nuove:
            return persone
        return [p for p in persone if not any(p.inizio < q.fine and q.inizio < p.fine for q in nuove)] + nuove

    def registra_persona(self, nome: str | None, cognome: str | None, genere: str | None = None,
                         vietati: set | None = None) -> dict:
        """Registra una persona nota (es. colonne Nome/Cognome di un foglio). Restituisce gli alias."""
        vietati = vietati or set()
        nomi = []
        for parola in (nome or "").split():
            v = self._registra_unita(parola, "nome", genere or R.genere_nome(parola), vietati)
            nomi.append(norm(parola))
        cg = None
        if cognome and cognome.strip():
            self._registra_unita(cognome.strip(), "cognome", None, vietati)
            cg = re.sub(r"\s+", " ", norm(cognome.strip()))
        p = {"nomi": nomi, "cognome": cg}
        # indice in memoria delle persone già registrate: «p not in self.persone» scorreva la lista (5 ms a persona con
        # 50.000 persone in mappa)
        ind = self._persone_ind
        if ind is None or ind[0] is not self.persone or ind[1] != len(self.persone):
            ind = self._persone_ind = [self.persone, len(self.persone),
                                       {(tuple(x.get("nomi") or ()), x.get("cognome")) for x in self.persone}]
        chiave = (tuple(nomi), cg)
        if chiave not in ind[2] and (nomi or cg):
            self.persone.append(p)
            ind[1] += 1
            ind[2].add(chiave)
        if nomi and cg:  # «Mario Rossi» → «Luca Galimberti»: allora «M. Rossi» → «L. Galimberti», se la lettera è libera
            chiave, f = f"{cg}|{self.unita[nomi[0]]['r'][0].upper()}", self.unita[nomi[0]]["f"][0].upper()
            usate = {v for k, v in self.iniziali.items() if k.startswith(cg + "|")}
            if chiave not in self.iniziali and f not in usate:
                self.iniziali[chiave] = f
        return {"nome": " ".join(self.unita[n]["f"] for n in nomi) if nomi else None,
                "cognome": self.unita[cg]["f"] if cg else None}

    # ------------------------------------------------------------------ forme superficiali
    def _forma_finta(self, voce: dict, reale: str, finto: str, per_parola: bool = True) -> str:
        """Forma del finto con la stessa classe di maiuscole del vero; la forma vera si ricorda per il ritorno esatto."""
        cls = classe_caso(reale)
        out = finto.upper() if cls == "upper" else finto.lower() if cls == "lower" else applica_caso(reale, finto, per_parola)
        if classe_caso(out) != cls and cls == "title":
            out = finto
        sup = voce.setdefault("superfici", {})
        if cls not in sup:
            sup[cls] = reale
            self._toccata()
        ap = "’" if "’" in reale else "'" if "'" in reale else ""
        if ap and ap not in voce.get("apostrofi", ""):  # «L'Aquila» e «L’Aquila», «D'Amico» e «D’Amico» in documenti diversi
            voce["apostrofi"] = voce.get("apostrofi", "") + ap
            self._toccata()
        return out

    def _forma_vera(self, voce: dict, finto_visto: str, per_parola: bool = True) -> str:
        sup = voce.get("superfici", {}).get(classe_caso(finto_visto))
        # una via finta comincia anche in minuscolo («degli Speziali») ed è comunque la forma «title» della via vera
        if sup is not None and (classe_caso(finto_visto) != "title" or finto_visto[:1].isupper() or not per_parola):
            return self._apostrofo_del_testo(voce, sup)
        return self._apostrofo_del_testo(voce, applica_caso(finto_visto, voce["r"], per_parola))

    def _apostrofo_del_testo(self, voce: dict, vero: str) -> str:
        """Lo stesso valore visto con l'apostrofo dritto e con quello curvo: torna con l'apostrofo che usa il testo
        che si ripristina, se ne usa uno solo. Prima tornava sempre il primo visto: ritorno diverso, e nei documenti
        con l'altro apostrofo la città o il cognome uscivano come segnaposto ⟦S…⟧."""
        stile = getattr(self, "_apostrofo_ritorno", None)
        if stile and len(voce.get("apostrofi", "")) > 1:
            return vero.replace("'" if stile == "’" else "’", stile)
        return vero

    # ------------------------------------------------------------------ valori
    def _valore(self, tipo: str, reale: str, crea, elenco: str | None = None) -> dict:
        """Voce della mappa per un valore vero; se è nuovo, `crea` ne inventa il finto. `elenco` = nome dell'elenco
        finito da cui `crea` pesca (città italiane, vie, forma di un numero di pratica…): quando è stato trovato pieno
        una volta non lo si riprova, si va subito alla riserva."""
        chiave = f"{tipo}|{canon(tipo, reale)}"
        v = self.valori.get(chiave)
        if v is None:
            usati = self._usati_finti()
            pieno = (tipo, elenco) if elenco is not None else None
            trovato = False
            if pieno is None or pieno not in self._esauriti:
                for _ in range(500):
                    finto = crea()
                    cf = canon(tipo, finto["f"] if isinstance(finto, dict) else finto)
                    if cf not in usati and cf != canon(tipo, reale) and f"{tipo}|{cf}" not in self.valori_finti:
                        trovato = True
                        break
            if not trovato:  # mai due dati veri sullo stesso finto: il ripristino li confonderebbe
                if pieno is not None:
                    self._esauriti.add(pieno)
                finto = self._valore_riserva(tipo, reale, crea, elenco, usati)
            v = finto if isinstance(finto, dict) else {"f": finto}
            v["r"] = reale
            self.valori[chiave] = v
            self.valori_finti[f"{tipo}|{canon(tipo, v['f'])}"] = chiave
            self._registrazioni.append((self._versione + 1, str(reale).lower()))
            self._toccata()
        return v

    def _valore_riserva(self, tipo: str, reale: str, crea, elenco: str | None, usati: set):
        """Elenco dei finti finito (qui prima si ripeteva un alias già dato, o si sollevava «nessun valore finto
        libero»): si pesca da una riserva che non finisce. Fino a questo punto nulla cambia rispetto a prima: stessi
        finti, stesso ordine, stesso stato del generatore casuale. I finti della riserva stanno in mappa come gli altri
        (ripristino, salvataggio e indici non li distinguono); non coincidono con un finto già dato né con un valore
        vero già in mappa e, se sono nomi, nemmeno con un pezzo del testo che si sta leggendo."""
        rng, cr = self._rng, canon(tipo, reale)
        nome = tipo in _TIPI_NOME

        def libero(x: str) -> bool:
            cf = canon(tipo, x)
            k = f"{tipo}|{cf}"
            if cf in usati or cf == cr or k in self.valori_finti or k in self.valori:
                return False
            if tipo == "VIA" and cf in dati.parole_note():  # forma inventata che per caso è una parola o un nome vero
                return False
            return not nome or not (cf in self.unita or cf in self._testo_norm
                                    or any(f"{t}|{cf}" in self.valori for t in _TIPI_NOME))

        def pesca(livelli, senza_fine):
            """Prima i livelli finiti (elenco o funzione, tentativi); poi `senza_fine(n)`, con n che cresce quando le
            forme di quella lunghezza sono quasi tutte prese."""
            for scelte, prove in livelli:
                for _ in range(prove if scelte else 0):
                    x = scelte() if callable(scelte) else rng.choice(scelte)
                    if libero(x if isinstance(x, str) else x[0]):
                        return x
            n = 1
            while True:
                for _ in range(60):
                    x = senza_fine(n)
                    if libero(x if isinstance(x, str) else x[0]):
                        return x
                n += 1

        if tipo == "CITTA" and elenco == "it":  # i comuni dell'elenco ufficiale, poi «Comune Scalo», «Comune Terme»…
            riserva = dati.riserva_comuni()

            def composto(n):
                c = rng.choice(riserva)
                return (c[0] + "".join(" " + rng.choice(dati.SUFFISSI_LUOGO) for _ in range(n)),) + c[1:]
            c = pesca([(riserva, 40)], composto)
            return {"f": c[0], "fs": c[1], "fcap": c[2] or rng.choice(dati.COMUNI)[2], "fcod": c[3]}
        if tipo == "CITTA":
            uk = elenco == "uk"
            luoghi, base = (DE.LUOGHI_UK, DE.UK_TOWNS) if uk else (DE.LUOGHI_US, DE.US_CITIES)

            def composta(n):
                nm, zona = rng.choice(luoghi)
                return nm + "".join(" " + rng.choice(DE.SUFFISSI_UK if uk else DE.SUFFISSI_US) for _ in range(n)), zona
            c = pesca([], composta)
            vicine = [x for x in base if x[1] == c[1]] or base
            return {"f": c[0], "fs": c[1] if len(c[1]) == 2 else "", "fcap": rng.choice(vicine)[2], "fcod": "", "en": True}
        if tipo == "VIA":
            return pesca([], (lambda n: G.strada_inglese(rng, n)) if elenco == "en" else (lambda n: G.toponimo(rng, n)))
        if tipo == "AZIENDA":  # le parole degli alias combinate («Delta Trasporti»), poi marchi inventati
            return pesca([(lambda: rng.choice(dati.MARCHI_AZIENDA) + " " + rng.choice(dati.SETTORI_AZIENDA), 30)],
                         lambda n: G.marchio(rng, n) + " " + rng.choice(dati.SETTORI_AZIENDA))
        if tipo == "SANITARIO":
            return pesca([], lambda n: " ".join([rng.choice(dati.PATOLOGIE)] + rng.sample(dati.QUALIFICHE_PATOLOGIA, min(n, 6))))
        if tipo == "CODCOMUNE":  # i codici catastali dell'elenco ufficiale, poi una lettera e tre cifre
            return pesca([(lambda: rng.choice(dati.ISTAT_COMUNI)[2], 40)],
                         lambda n: rng.choice("ABCDEFGHILMZ") + G.cifre_casuali(rng, 2 + n))
        if tipo == "CAP" and re.fullmatch(r"\d{5}", reale.strip()):
            return pesca([(lambda: f"{rng.randint(0, 98):02d}" + G.cifre_casuali(rng, 3), 2000)],
                         lambda n: G.cifre_casuali(rng, 4 + n))
        if tipo == "CF" and V.RE_CF.fullmatch(canon("CF", reale)):
            return pesca([], lambda n: self._cf_inventato(reale, 10 + n))
        if tipo in _TIPI_ALLUNGABILI:  # una cifra in più («12/2027» → «123/2027»), poi due…

            def allungato(n):
                f = crea()
                return G.allunga(rng, f["f"] if isinstance(f, dict) else f, n)
            return pesca([], allungato)
        if tipo == "TELEFONO" and elenco == "en":  # le serie riservate alla finzione (555-01xx, 07700 900xxx) hanno poche
            # centinaia di numeri: finite quelle, un numero qualsiasi della stessa lunghezza (prima: «nessun valore finto libero»)
            cifre = re.sub(r"\D", "", reale)
            tieni = max(1, len(cifre) - 9)  # «+44 7…», «07…», «+1 6…»: prefisso e prima cifra restano
            return pesca([], lambda n: cifre[:tieni] + G.cifre_casuali(rng, len(cifre) - tieni))
        # codici con cifra di controllo (CF, IBAN, partita IVA, carta…): le forme possibili sono miliardi, qui non si arriva
        raise RuntimeError(f"nessun valore finto libero per il tipo {tipo}")

    def _finto_cf(self, reale: str) -> str:
        tentativi = [0]
        compatto = canon("CF", reale)
        pulito = V.cf_da_ocr(compatto, valido=False)
        if pulito and pulito != compatto and f"CF|{compatto}" not in self.valori:
            # letto male dalla scansione («BLLMRC7OA01H7O3I»): un codice valido della stessa persona finta del codice
            # pulito (stesso nome, stessa nascita), con un altro comune; il ripristino ridà la forma letta
            base = self._finto_cf(pulito)

            def sporco():
                tentativi[0] += 1
                if tentativi[0] > 50:
                    return self._cf_inventato(pulito, tentativi[0])
                primi = base[:11] + self._rng.choice(dati.COMUNI)[3]
                return primi + V.controllo_cf(primi)
            return self._valore("CF", reale, sporco)["f"]

        def crea():
            tentativi[0] += 1
            if tentativi[0] > 1:
                return self._cf_inventato(reale, tentativi[0])
            s = pulito or compatto  # «BLL MRC 70A01 H703I», «B.L.L.M.R.C…»: il nome si legge dal codice compatto
            info = V.decodifica_cf(s, self.oggi_reale)
            persona = self._persona_da_cf().get(s[:6])
            if persona is None:
                persona = (self._rng.choice(dati.ALIAS_COGNOMI), self._rng.choice(dati.ALIAS_NOMI_M + dati.ALIAS_NOMI_F))
            if info:
                nascita = info["nascita"] + dt.timedelta(days=self.delta)
                sesso = info["sesso"]
                comune = self._comune_cf(info["comune"])
            else:
                nascita = dt.date(self._rng.randint(1950, 2000), self._rng.randint(1, 12), self._rng.randint(1, 28))
                sesso, comune = self._rng.choice("MF"), self._rng.choice(dati.COMUNI)[3]
            return V.genera_cf(persona[0], persona[1], nascita, sesso, comune)
        return self._valore("CF", reale, crea)["f"]

    def _cf_inventato(self, reale: str, tentativo: int) -> str:
        """Codice fiscale finto quando quello calcolato dalla persona e dalla data è già preso. Mantiene, finché può,
        sesso e anno di nascita del vero; dal decimo tentativo è tutto inventato. Sempre valido (cifra di controllo
        giusta), anche se il vero non lo era."""
        rng = self._rng
        info = V.decodifica_cf(reale, self.oggi_reale)
        if info and tentativo < 10:
            nascita = info["nascita"] + dt.timedelta(days=self.delta + (rng.randint(-200, 200) if tentativo > 3 else 0))
            sesso = info["sesso"]
        else:
            nascita = dt.date(rng.randint(1940, 2005), rng.randint(1, 12), rng.randint(1, 28))
            sesso = rng.choice("MF")
        cognome = rng.choice(dati.ALIAS_COGNOMI)
        nome = rng.choice(dati.ALIAS_NOMI_F if sesso == "F" else dati.ALIAS_NOMI_M)
        return V.genera_cf(cognome, nome, nascita, sesso, rng.choice(dati.COMUNI)[3])

    def _persona_da_cf(self) -> dict:
        """Prime sei lettere del codice fiscale -> alias (cognome, nomi) della prima persona registrata che le dà, come
        la scansione di tutte le persone che si faceva per ogni CF nuovo. Cresce con le sole persone nuove. Dopo unisci()
        una persona può nominare un'unità che non è in mappa (voce in conflitto): la persona si salta, e se la mappa
        delle unità cresce l'indice si rifà, perché quella persona potrebbe tornare a contare al suo posto."""
        c = self._cache_cf
        if c.dati is not None and c.dati[1] and c.dati[2] != len(self.unita):
            c.voci = None  # si riparte da capo
        unita = self.unita
        for p in c.nuove(self.persone, lambda: [{}, False, 0], unita):
            if (p["cognome"] and p["cognome"] not in unita) or any(n not in unita for n in p["nomi"]):
                c.dati[1] = True
                continue
            if p["cognome"] and p["nomi"]:
                cg = unita[p["cognome"]]
                k = V.codice_cognome(cg["r"]) + V.codice_nome(" ".join(unita[n]["r"] for n in p["nomi"]))
                c.dati[0].setdefault(k, (cg["f"], " ".join(unita[n]["f"] for n in p["nomi"])))
        c.dati[2] = len(unita)
        return c.dati[0]

    def _comune_cf(self, codice_reale: str) -> str:
        reale = next((c for c in dati.COMUNI if c[3] == codice_reale), None)
        if reale:
            v = self.valori.get(f"CITTA|{canon('CITTA', reale[0])}")
            if v:
                return v["fcod"]
        return self._valore("CODCOMUNE", codice_reale, lambda: self._rng.choice(dati.COMUNI)[3], "")["f"]

    def _origine_luogo(self, nome: str, contesto: str | None = None) -> str | None:
        """«it», «uk», «us» o None (regola di prima). «Leeds» è britannica in ogni testo; «Verona» e «Roma» sono
        italiane anche se esistono città omonime negli Stati Uniti, salvo «Verona, WI» (contesto «stato»)."""
        if contesto == "cap":  # «00185 Roma»: CAP italiano, si resta sulla regola di prima
            return None
        if contesto == "stato":
            return "us"
        if contesto == "sigla":  # «Bra (CN)»: sigla di provincia italiana
            return "it"
        n = norm(nome)
        if n in _IT_LUOGHI_FORTI:
            return "it"
        uk, us = n in _UK_LUOGHI, n in _US_LUOGHI
        if uk or us:
            if n in _IT_LUOGHI_DEBOLI and self._lingua == "it":
                return "it"
            if uk and us:  # «Leeds» esiste anche in Alabama: decide la città grande, poi il paese del documento
                uk_forte, us_forte = n in _UK_CITTA, n in _US_CITTA
                if uk_forte != us_forte:
                    return "uk" if uk_forte else "us"
                if n in DE.LUOGHI_GB_UFF or n in _UK_MANO:
                    return "uk" if self._uk or n not in _US_MANO else "us"
            return "uk" if uk and not us else "us" if us and not uk else ("uk" if self._uk else "us")
        return "it" if n in _IT_LUOGHI_DEBOLI else None

    def _citta(self, nome: str, sigla: str | None = None, cap: str | None = None, contesto: str | None = None) -> dict:
        cache: dict = {}

        origine = self._origine_luogo(nome, contesto)
        estera = origine in ("uk", "us") or (origine is None and self._lingua != "it" and norm(nome) not in dati.LUOGHI_IT)
        elenco = "it" if not estera else "uk" if (origine == "uk" if origine else self._uk) else "us"

        def crea():  # gli insiemi da evitare si calcolano una volta sola per città (non a ogni tentativo)
            if "v" not in cache:
                ind = self._indici()
                cache["v"] = {nome} | ind.citta_finte | ind.citta_vere
            vietate = cache["v"]
            if estera:
                if "en" not in cache:
                    cache["en"] = vietate | {c[0] for c in DE.US_CITIES + DE.UK_TOWNS if norm(c[0]) in self._testo_norm}
                al = EN.finta_citta(self._rng, origine == "uk" if origine else self._uk, cache["en"])
                return {"f": al[0], "fs": al[1] if len(al[1]) == 2 else "", "fcap": al[2], "fcod": "", "en": True}
            if "it" not in cache:
                cache["it"] = vietate | {c[0] for c in dati.COMUNI if norm(c[0]) in self._parole_testo}
            al = G.finto_comune(self._rng, cache["it"])
            return {"f": al[0], "fs": al[1], "fcap": al[2], "fcod": al[3]}
        v = self._valore("CITTA", nome, crea, elenco)
        if sigla:
            v.setdefault("rs", sigla)
        return v

    def _inverso(self, nome: str, mappa: dict, ultimo: bool) -> dict:
        """(città o via finta, valore vero) -> CAP o civico finto, per non scorrere tutta la mappa a ogni indirizzo.
        Sta solo in memoria e si rifà da capo se la mappa non è più quella da cui è nato. `ultimo`: fra più voci
        uguali vale l'ultima (CAP) o la prima (civici), come nella scansione di prima."""
        v = self._inversi.get(nome)
        if v is None or v[0] is not mappa or v[1] != len(mappa):
            d = {}
            for k, r in mappa.items():
                a, f = k.split("|", 1)
                if ultimo:
                    d[(a, r)] = f
                else:
                    d.setdefault((a, r), f)
            v = self._inversi[nome] = (mappa, len(mappa), d)
        return v[2]

    def _cap_finto(self, citta_v: dict, cap_reale: str) -> str:
        inverso = self._inverso("cap", self.cap, ultimo=True)
        chiave_rev = inverso.get((norm(citta_v["f"]), cap_reale))
        if chiave_rev:
            return chiave_rev
        for _ in range(100):
            c = citta_v["fcap"][:3] + G.cifre_casuali(self._rng, 2)
            if f"{norm(citta_v['f'])}|{c}" not in self.cap:
                break
        else:  # i cento CAP con quelle tre cifre sono tutti presi (prima se ne riscriveva uno): cinque cifre qualsiasi
            while f"{norm(citta_v['f'])}|{c}" in self.cap:
                c = G.cifre_casuali(self._rng, 5)
        self.cap[f"{norm(citta_v['f'])}|{c}"] = cap_reale
        inverso[(norm(citta_v["f"]), cap_reale)] = c
        self._inversi["cap"] = (self.cap, len(self.cap), inverso)
        self._toccata()
        return c

    def _finto_email(self, reale: str) -> str:
        def crea():
            locale, dominio = reale.rsplit("@", 1)
            nuovo_locale = self._sostituisci_in_minuscolo(locale)
            if nuovo_locale == locale:
                nuovo_locale = G.come_classi(self._rng, locale).lower()
            else:  # «ubaldo.desantorio»: il cognome era noto, il nome no; un nome o cognome rimasto vero si cambia lo stesso
                pezzi = re.split(r"([._\-+0-9]+)", nuovo_locale)
                vecchi = set(re.split(r"[._\-+0-9]+", locale.lower()))
                nuovo_locale = "".join(
                    G.come_classi(self._rng, p).lower() if p and p.lower() in vecchi and len(p) >= 3
                    and (norm(p) in R.NOMI or norm(p) in R.COGNOMI) else p for p in pezzi)
            return f"{nuovo_locale}@{self._finto_dominio(dominio)}"
        voce = self._valore("EMAIL", reale, crea)
        f = voce["f"]
        # la stessa email in maiuscolo e in minuscolo ha una sola voce: il finto prende le maiuscole del testo (prima un
        # «…@GMAIL.COM» visto per primo usciva così anche per «…@gmail.com», non tornava e diventava un segnaposto)
        if reale == reale.lower():
            return f.lower()
        if reale == reale.upper():
            return f.upper()
        # «Mario.Rossi@gmail.com», «mario.rossi@tiscaIi.it» (la «I» dell'OCR): il finto ha le maiuscole negli stessi
        # pezzi e si ricorda quale forma vera torna da quella finta (prima: il finto in minuscolo non tornava identico
        # e diventava un segnaposto)
        cased = _caso_email(reale, f)
        forme = voce.setdefault("forme", {})
        if forme.get(cased, reale) != reale:
            return f  # un'altra forma della stessa email ha già questo finto: decide il controllo del ritorno
        if cased not in forme:
            forme[cased] = reale
            self._toccata()
        return cased

    def _finto_dominio(self, dominio: str) -> str:
        d = dominio.lower()
        if d in dati.DOMINI_PUBBLICI:
            return dominio
        parti = d.split(".")
        if len(parti) < 2:
            return dominio
        base = ".".join(parti[-2:]) if not (len(parti) >= 3 and parti[-2] in ("co", "com", "gov", "edu")) else ".".join(parti[-3:])
        def crea():
            etichetta = self._sostituisci_in_minuscolo(base.split(".")[0])
            if etichetta == base.split(".")[0]:
                etichetta = self._rng.choice(dati.ALIAS_PAROLE_DOMINIO) + str(self._rng.randint(1, 99))
            return etichetta + base[base.index("."):]
        finto_base = self._valore("DOMINIO", base, crea)["f"]
        return d[: len(d) - len(base)] + finto_base

    def _sostituisci_in_minuscolo(self, s: str) -> str:
        """Sostituisce le unità di nome note dentro stringhe minuscole (mario.rossi → luca.galimberti)."""
        if not self.unita:
            return s
        c = self._cache_minuscolo  # schema e mappa si rifanno solo quando le unità cambiano (prima: a ogni email)
        if c.nuove(self.unita, lambda: None) or c.dati is None:
            unita = sorted(self.unita.items(), key=lambda kv: -len(kv[0]))
            c.dati = (re.compile("|".join(re.escape(k.replace(" ", "")) for k, _ in unita if len(k) >= 3), re.I),
                      {k.replace(" ", ""): norm(v["f"]).replace(" ", "").replace("'", "") for k, v in unita})
        rx, mappa = c.dati
        return rx.sub(lambda m: mappa.get(norm(m.group(0)), m.group(0)), s) if rx.pattern else s

    # ------------------------------------------------------------------ pseudonimizzazione
    @property
    def _solo_nascita(self) -> bool:
        return self.config.date == "nascita"

    def _date_a_finestra(self, testo: str) -> bool:
        """Il ripristino può cambiare questo testo anche con la mappa vuota? Di serie sposta le date che vi riconosce."""
        return bool(self.config.date) and not self._solo_nascita and bool(re.search(r"\d", testo))

    def _registra_date_vere(self, testo: str):
        """date="nascita": i giorni veri lasciati come sono; una data di nascita finta non deve mai coincidere con uno di essi."""
        if not re.search(r"\d", testo):
            return
        for d in trova_date(testo, self.oggi_reale.year, False, convenzione_date(testo[:30000], EN.lingua(testo[:20000]))):
            if d.granularita == "giorno":
                self.date_vere.add(d.data.isoformat())

    def _delta_nascita(self, vera: dt.date) -> int:
        """Spostamento di una data di nascita: quello della sessione, o di qualche settimana in più se la data finta
        coinciderebbe con una data vera già vista o con la data finta di un'altra nascita. Sempre lo stesso per la stessa data."""
        k = vera.isoformat()
        if k not in self.nascite:
            occupate = self.date_vere | set(self.nascite.values())
            for passo in [0] + [s * 7 * n for n in range(1, 60) for s in (1, -1)]:
                finta = vera + dt.timedelta(days=self.delta + passo)
                if finta.isoformat() not in occupate:
                    break
            self.nascite[k] = finta.isoformat()
            self._toccata()
        return (dt.date.fromisoformat(self.nascite[k]) - vera).days

    def _libera_date_nostre(self, testo: str, date: list, schemi: list) -> list:
        """Una data dentro una citazione lasciata vera, ma nella stessa citazione di un numero della nostra causa
        («Sentenza n. 1234/2026 del Tribunale di Roma del 14 marzo 2026»): si sposta come il numero. Toglie la data
        dalle zone ferme e restituisce gli schemi aggiornati."""
        fermi = [s for s in schemi if s.tipo == "FERMO"]
        if not fermi:
            return schemi
        pratiche = [(s.inizio, s.fine) for s in schemi if s.tipo in ("PRATICA", "CODICE")]
        for d in date:
            if d.normativa or d.granularita not in ("giorno", "mese"):
                continue
            zona = next((s for s in fermi if s.inizio <= d.inizio and d.fine <= s.fine), None)
            if zona is None:
                continue
            inizio = max(0, zona.inizio - 120)
            prima = testo[inizio:d.inizio]
            stacchi = list(re.finditer(r"[;\n]|[^\W\d_]{5}\.\s", prima))
            if stacchi:
                inizio += stacchi[-1].end()
            nostro = any(inizio <= a and b <= d.inizio for a, b in pratiche)
            if not nostro:
                for m in re.finditer(r"(?<![\w/])(\d{1,6})\s?/\s?(\d{2,4})(?![\w/])|\bn\.\s*(\d{1,6})\s+del\s+(\d{4})\b", testo[inizio:d.inizio]):
                    if GIU.chiave_numero(m.group(1) or m.group(3), m.group(2) or m.group(4)) in self.cause_nostre:
                        nostro = True
                        break
            if not nostro:
                continue
            schemi = [s for s in schemi if s is not zona]
            fermi = [s for s in fermi if s is not zona]
            for a, b in ((zona.inizio, d.inizio), (d.fine, zona.fine)):
                if b > a and testo[a:b].strip():
                    nuovo = R.Span(a, b, "FERMO", testo[a:b])
                    schemi.append(nuovo)
                    fermi.append(nuovo)
        return schemi

    def _note_min(self) -> frozenset:
        """Voci della mappa che si sostituiscono anche da sole in minuscolo («marco» visto dopo un «ciao»)."""
        return frozenset(k for k, u in self.unita.items() if u.get("min"))

    def pseudonimizza(self, testo: str, usa_ner: bool | str = True, ner_massimo: int | None = None) -> Esito:
        """usa_ner: True = modello su tutto il testo; False = solo regole; «auto» = prefiltro e modello solo sulle frasi
        con parole maiuscole sconosciute (nomi rari, soprannomi, paesi piccoli). Gli esiti restano in memoria finché
        nessun dato registrato dopo compare nel testo."""
        if _STRANI.search(testo):
            return self._pseudonimizza_normalizzato(testo, usa_ner, ner_massimo)
        return self._pseudonimizza_testo(testo, usa_ner, ner_massimo)

    def _pseudonimizza_normalizzato(self, testo: str, usa_ner, ner_massimo) -> Esito:
        """Testi con spazi non separabili, caratteri invisibili (a larghezza zero, trattino morbido), legature dei PDF
        («ﬁ»), lettere a larghezza piena o accenti scomposti (NFD): un modello li legge come il testo normale, le regole
        no («Mario\\u00a0Rossi», «Ma\\u200brio», «Raﬀaele» restavano veri). Si cerca sul testo normalizzato, poi le
        sostituzioni tornano sulle posizioni dell'originale; fuori dalle sostituzioni il testo resta identico. Dove il
        finto non ridarebbe esattamente l'originale (un invisibile dentro un nome) c'è il segnaposto di sempre."""
        self._controlla_scadenza()
        normale, inizi, fini = _normalizza(testo)
        self._garanzia_rinviata = True  # il ritorno si controlla una volta sola, qui sotto sull'originale (era doppio)
        try:
            e = self._pseudonimizza_testo(normale, usa_ner, ner_massimo)
        finally:
            self._garanzia_rinviata = False
        sost = []
        for a, b, nuovo, tipo in e.sostituzioni:
            x, y = (inizi[a], fini[b - 1]) if b > a else (inizi[a] if a < len(inizi) else len(testo),) * 2
            if y - x == b - a == len(nuovo) and testo[x:y] != normale[a:b]:
                # «+39 333 123 4567»: il finto ha gli stessi gruppi; riprende gli spazi dell'originale
                nuovo = "".join(o if o in _SPAZI_STRANI and n == " " else n for o, n in zip(testo[x:y], nuovo))
            if sost and x < sost[-1][1]:  # due sostituzioni nella stessa legatura: un solo pezzo, che torna esatto
                x = min(x, sost[-1][0])
                y = max(y, sost[-1][1])
                sost[-1] = (x, y, self._segnaposto(testo[x:y], testo), "SEGNAPOSTO")
                continue
            sost.append((x, y, nuovo, tipo))
        out, cur = [], 0
        for a, b, nuovo, _ in sost:
            out += [testo[cur:a], nuovo]
            cur = b
        out.append(testo[cur:])
        finto, sost, n_segnaposti = self._garantisci_ritorno(testo, "".join(out), sost)
        conteggi, avvisi = dict(e.conteggi), list(e.avvisi)
        if n_segnaposti:
            conteggi["SEGNAPOSTO"] = conteggi.get("SEGNAPOSTO", 0) + n_segnaposti
            avvisi.append(f"{n_segnaposti} pezzi sostituiti con un segnaposto ⟦S…⟧: con un dato finto il ritorno non "
                          "sarebbe stato identico all'originale")
        return Esito(finto, sost, conteggi, avvisi, [], e.dettagli)

    def _dati_tabellari(self, testo: str):
        """Tabelle (fogli come testo, Markdown, CSV) e JSON scritti nel testo: le persone delle righe con nome e cognome
        (o nome e un altro dato personale) si registrano come fa il formato xlsx con le colonne, e le date sotto
        un'intestazione o una chiave di nascita sono date di nascita (con date="nascita" si spostano). Vedi
        tabelle.persone_tabellari."""
        self._nascite_tab = set()
        righe, nascite = TAB.persone_tabellari(testo)
        if righe:
            from .formati.xlsx import registra_riga
            for col, riga in righe:
                if "cognome" not in col.values():
                    # una colonna «Nome» senza colonna del cognome con «Ferrari Chantal Rina»: è il nominativo intero
                    # (registrato come tre nomi, «Ferrari» diventava un nome e «S. Ferrari» restava vero)
                    col = {c: ("nominativo" if t == "nome" and len((riga.get(c) or "").split()) > 1 else t)
                           for c, t in col.items()}
                for c, t in col.items():  # una parola comune che non è un nome noto («Affitto») non diventa una persona
                    v = riga.get(c)
                    if t in ("nome", "cognome", "nominativo") and v and all(
                            norm(w) in PF.PAROLE_COMUNI and norm(w) not in R.NOMI and norm(w) not in R.COGNOMI
                            for w in v.split()):
                        riga[c] = ""
                registra_riga(riga, col, self)
        for x in nascite:
            for d in trova_date(x, self.oggi_reale.year, False, self.convenzione, oggi=self.oggi_reale):
                if d.granularita == "giorno":
                    self._nascite_tab.add(d.data.isoformat())

    def _pseudonimizza_testo(self, testo: str, usa_ner, ner_massimo) -> Esito:
        self._controlla_scadenza()
        if usa_ner is True and self.config.ner_modo == "auto":
            usa_ner = "auto"
        import hashlib
        chiave = (hashlib.sha256(testo.encode("utf-8", "surrogatepass")).hexdigest(), str(usa_ner))
        voce = self._cache_esiti.get(chiave)
        if voce is not None:
            # dopo nuove voci in mappa l'esito vale solo se torna ancora identico: un alias o una data finta nati
            # dopo possono coincidere con parole vere del testo («Il fiume Ottolini»)
            if voce[0] == self._versione or (self._ancora_valido(testo, voce[0])
                                             and self.ripristina(voce[1].testo, controllo=True).testo == testo):
                self._cache_esiti[chiave] = (self._versione, voce[1])
                self.statistiche["memoria"] += 1
                return voce[1]
        self._modo = self.config.modalita
        if self._solo_nascita:
            self._registra_date_vere(testo)
        self._dati_tabellari(testo)
        if self.config.fuga_sensibili and self._modo != "fuga" and R.testo_sensibile(testo[:30000]):
            self._modo = "fuga"  # referti, cartelle, atti, sentenze: nel dubbio si sostituisce
        self._minuscole_doc = R.parole_minuscole(testo) if self._modo == "fuga" else None
        if len(testo) > 6000:  # testi lunghi (prompt di sistema, contesto, PDF): si analizzano solo i blocchi che servono
            e = self._a_blocchi(testo, usa_ner, ner_massimo)
            if len(self._cache_esiti) > 4096:
                self._cache_esiti.pop(next(iter(self._cache_esiti)))
            self._cache_esiti[chiave] = (self._versione, e)
            self._impronte.clear()  # i testi piegati servono solo durante la chiamata
            return e
        p = PF.esamina(testo, frozenset(self.unita), note_min=self._note_min())
        # senza mappa il ritorno cambia comunque le date che riconosce (date relative, «lunedì 14»): si controlla
        if p["pulito"] and ((not (self.unita or self.valori or self.date_sup or self.segnaposti) and not self._date_a_finestra(testo))
                            or self.ripristina(testo, controllo=True).testo == testo):
            e = Esito(testo)  # niente da sostituire, e il ritorno lo lascerebbe identico
            self.statistiche["puliti"] += 1
        else:
            ignote = p["ignote"] if usa_ner == "auto" else None
            e = self._pseudonimizza(testo, bool(usa_ner) and (ignote is None or bool(ignote)), None, ignote, ner_massimo)
        if len(self._cache_esiti) > 4096:
            self._cache_esiti.pop(next(iter(self._cache_esiti)))
        self._cache_esiti[chiave] = (self._versione, e)
        self._impronte.clear()
        return e

    def _a_blocchi(self, testo: str, usa_ner, ner_massimo) -> Esito:
        """Divide il testo alle righe vuote; i blocchi in cui il prefiltro non vede nulla di personale (e che il ritorno
        lascerebbe identici) restano com'erano, gli altri si analizzano a gruppi con la lingua e la convenzione delle date
        dell'intero documento. È ciò che rende veloce la prima richiesta con un prompt di sistema di 80.000 caratteri."""
        campione = testo[:20000]
        lingua = EN.lingua(campione)
        conv = convenzione_date(campione, lingua)
        pezzi = re.split(r"(\n[ \t]*\n|(?<=[.!?])[ \t]+(?=[A-Z])|\n)", testo)  # paragrafi, righe e frasi
        blocchi, cur = [], 0
        for i, pz in enumerate(pezzi):
            blocchi.append((cur, cur + len(pz), i % 2 == 1))
            cur += len(pz)
        mappa = bool(self.unita or self.valori or self.date_sup or self.segnaposti)
        minuscole = PF.parole_minuscole(testo)
        sporchi = []
        unita, note_min = frozenset(self.unita), self._note_min()
        for a, b, sep in blocchi:
            sporchi.append(None if sep else not PF.esamina(testo[a:b], unita, minuscole, note_min)["pulito"])
        # «Ieri il sig. | Brafumi ha detto…»: la divisione in frasi taglia anche dopo un titolo abbreviato; il pezzo con
        # il titolo va analizzato insieme al cognome che segue, che senza il titolo non si riconosce
        for k in range(len(blocchi) - 2, 0, -1):
            a, b, sep = blocchi[k]
            if sep and "\n" not in testo[a:b] and sporchi[k + 1] and sporchi[k - 1] is False:
                coda = testo[max(blocchi[k - 1][0], blocchi[k - 1][1] - 20):b]
                if any(m.end() == len(coda) for m in R.RE_TITOLO.finditer(coda)):
                    sporchi[k - 1] = True
        # un solo ripristino di prova, sui soli blocchi puliti (gli altri si analizzano comunque): quelli che il
        # ritorno cambierebbe vanno analizzati anche loro. Controllo incrementale: i blocchi sporchi non si rileggono.
        if mappa or self._date_a_finestra(testo):
            puliti =[(a, b) for (a, b, sep), s in zip(blocchi, sporchi) if s is False and b > a]
            prova, posizioni, cur = [], [], 0
            for a, b in puliti:
                posizioni.append((cur, a))
                prova.append(testo[a:b])
                cur += b - a + 2
            testo_prova = "\n\n".join(prova)
            toccati = Intervalli()
            from bisect import bisect_right
            inizi = [p for p, _ in posizioni]
            for x, y, n, _ in self.ripristina(testo_prova, controllo=True).sostituzioni:
                if n != testo_prova[x:y]:
                    k = bisect_right(inizi, x) - 1
                    base = posizioni[k][1] - posizioni[k][0]
                    toccati.aggiungi(x + base, y + base) if toccati.libero(x + base, y + base) else None
            for k, (a, b, sep) in enumerate(blocchi):
                if sporchi[k] is False and not toccati.libero(a, b):
                    sporchi[k] = True
        # gruppi di blocchi sporchi consecutivi (con le righe vuote in mezzo)
        gruppi, inizio = [], None
        for k, (a, b, sep) in enumerate(blocchi):
            stato = sporchi[k]
            if stato is None:
                continue
            if stato and inizio is None:
                inizio = a
            if not stato and inizio is not None:
                gruppi.append((inizio, blocchi[k - 1][0] if blocchi[k - 1][2] else a))
                inizio = None
        if inizio is not None:
            gruppi.append((inizio, len(testo)))
        uniti = []  # gruppi vicini restano insieme: date relative, intestazioni e firme devono vedere il loro contesto
        for a, b in gruppi:
            if uniti and a - uniti[-1][1] < 2000:
                uniti[-1] = (uniti[-1][0], b)
            else:
                uniti.append((a, b))
        gruppi = uniti
        out, cur, sostituzioni, conteggi, avvisi, dettagli = [], 0, [], {}, [], []
        for a, b in gruppi:
            seg = testo[a:b]
            p = PF.esamina(seg, frozenset(self.unita), note_min=note_min)
            ignote = p["ignote"] if usa_ner == "auto" else None
            e = self._pseudonimizza(seg, bool(usa_ner) and (ignote is None or bool(ignote)), None, ignote, ner_massimo,
                                    lingua=lingua, conv=conv)
            out += [testo[cur:a], e.testo]
            cur = b
            sostituzioni += [(x + a, y + a, n, t) for x, y, n, t in e.sostituzioni]
            for k2, v in e.conteggi.items():
                conteggi[k2] = conteggi.get(k2, 0) + v
            avvisi += [x for x in e.avvisi if x not in avvisi]
            dettagli += e.dettagli
        out.append(testo[cur:])
        self.statistiche["puliti"] += len([x for x in sporchi if x is False])
        return Esito("".join(out), sostituzioni, conteggi, avvisi, [], dettagli)

    def _ancora_valido(self, testo: str, versione: int) -> bool:
        nuovi = [s for v, s in self._registrazioni if v > versione]
        if not nuovi:
            return True
        basso = testo.lower()
        return not any(s and s in basso for s in nuovi)

    def _pseudonimizza(self, testo: str, usa_ner: bool, zone: list | None, ignote: list | None = None,
                       ner_massimo: int | None = None, lingua: str | None = None, conv: str | None = None) -> Esito:
        cfg = self.config
        avvisi: list[str] = []
        self.statistiche["regole"] += 1
        # Collisione: un alias già usato compare davvero nel testo nuovo (il ripristino lo confonderebbe).
        for fn in self._finti_presenti(testo):
            avvisi.append(f"collisione: un alias della sessione compare nel testo originale ({len(fn)} caratteri); "
                          "le sue occorrenze andranno verificate dopo il ripristino")
        modo = getattr(self, "_modo", cfg.modalita)
        schemi = R.trova_schemi(testo, modo, sanitari=cfg.sanitari != "lascia")
        if TAB.tabellare(testo):  # testo tabellare: un numero non attraversa due celle («00\t23704.45» non è un telefono)
            schemi = [s for s in schemi if not (s.tipo in _TIPI_CELLA and ("\t" in s.testo or "\n" in s.testo)
                                                and not s.meta.get("etichetta"))]  # «Carta:\t4532\t0151…»
        aziende_testo = R.trova_aziende(testo) if _RE_FORMA.search(testo) else []
        tutte_aziende = bool(cfg.aziende) and cfg.aziende != "persone"
        if tutte_aziende:
            schemi += aziende_testo
        elif cfg.aziende == "persone":
            schemi += [a for a in aziende_testo if _nomina_persona(a.meta["nome"], a.meta["forma"])]
        if not cfg.citta:
            schemi = [s for s in schemi if s.tipo not in ("CITTA", "CAP_CITTA")]
        # le righe di CSV col punto e virgola, la virgola o la barra si leggono come quelle a TAB (stessa lunghezza)
        persone = R.candidati_persone(TAB.celle_come_tab(testo), modo, self._minuscole_doc if modo == "fuga" else None)
        self._parole_ocr = {}  # parole di nome rovinate dalla lettura -> forma pulita con cui si registrano
        persone = self._persone_ocr(testo, persone, modo)
        # «nato a Nocera Inferiore», «Tribunale di Salerno»: una parola presa per cognome solo perché maiuscola o perché
        # è anche un cognome, dentro un luogo riconosciuto come tale, è un pezzo del luogo
        luoghi = [(x.inizio, x.fine) for x in schemi if x.tipo in ("CITTA", "CAP_CITTA", "UFFICIO") and x.confidenza >= 0.75]
        if luoghi:
            zl = _Intervalli(luoghi)
            persone = [x for x in persone if not (x.fonte in ("fuga", "cognome") and zl.contiene(x.inizio, x.fine))]
            # «Tribunale di Salerno … Salerno, lì 15/06/2020», «ASL SALERNO»: un cognome che è anche il nome di una città
            # già letta come città nello stesso testo, preso da solo (senza titolo né nome di battesimo), è quella città:
            # prima diventava un cognome finto in un punto e una città finta in un altro
            citta_doc = {norm(re.sub(r"[ \t]*\([A-Za-z]{2}\)$", "", x.testo)) for x in schemi if x.tipo in ("CITTA", "CAP_CITTA") and x.confidenza >= 0.75}
            citta_doc |= {norm(testo[a:b]) for x in schemi if x.tipo == "UFFICIO" for a, b in x.meta.get("citta", ())}
        else:
            citta_doc = set()
        # anche una città che la sessione conosce già come città (da un altro documento) e mai come persona
        def _accanto_a_persona(a: int) -> bool:  # «Anna Salerno», «l'avv. Salerno»: qui è una persona
            prima = re.search(r"([\w.'’]+)[ \t]+$", testo[max(0, a - 30):a])
            return bool(prima and (norm(prima.group(1)) in R.NOMI or R.RE_TITOLO.search(testo[max(0, a - 14):a])))

        persone = [x for x in persone if not (
            x.fonte in ("fuga", "cognome") and len(x.parole) == 1 and norm(x.parole[0][2]) in dati.LUOGHI_IT
            and (norm(x.parole[0][2]) in citta_doc or (f"CITTA|{norm(x.parole[0][2])}" in self.valori
                                                       and norm(x.parole[0][2]) not in self.unita))
            and not _accanto_a_persona(x.inizio))]
        nuove = GIU.numeri_nostri(testo)
        if not nuove <= self.cause_nostre:
            self.cause_nostre |= nuove
            self._zone_giu = (None, [])
            self._toccata()
        fermi = self._fermi(testo)
        fermi += self._piva_ferme(testo, schemi, aziende_testo)
        # Un riferimento di legge o un numero di atto non sta mai DENTRO un codice fiscale o un IBAN: «C.F.
        # P.G.L.R.H.L.8.4…» non contiene la «L. 8», «F.R.R.G.N.R.8.9…» non contiene il ruolo «N.R. 8». Prima la zona
        # ferma vinceva e il codice fiscale vero restava in chiaro.
        codici = [(x.inizio, x.fine) for x in schemi if x.tipo in ("CF", "IBAN") and x.confidenza >= 0.95]
        if codici and fermi:
            codici = _Codici(codici)
            fermi = [(a, b) for a, b in fermi if not _dentro_un_codice(a, b, codici)]
        # Un numero d'atto (anche solo dopo «n.») cede a un codice personale riconosciuto con sicurezza: «tel. n. 333
        # 1234567», «tessera n. 8038000123», «patente n. U1234567» restano dati da sostituire.
        numeri = self._ultime_zone_atti[2] if getattr(self, "_ultime_zone_atti", (None,))[0] == testo else set()
        # (non «04/11/2022» dentro la data sporca «04/11/2022/2022»: la forma di una data non è un telefono)
        personali = [(x.inizio, x.fine) for x in schemi if x.tipo in _TIPI_PERSONALI and x.confidenza >= 0.85
                     and not (x.tipo == "TELEFONO" and re.fullmatch(r"\d{1,2}/\d{1,2}/\d{4}", x.testo))]
        if numeri and personali:
            fermi = [(a, b) for a, b in fermi
                     if (a, b) not in numeri or not any(x < b and a < y for x, y in personali)]
        atti = self._zone_atti(testo)  # enti e numeri degli atti (atti_pubblici): anche brevi («ASL SA/1», «812/2023»)
        # eponimi e farmaci lasciati veri («frattura di Galeazzi»): al ritorno restano anche se sono l'alias di qualcuno
        atti = atti + [(a, b) for a, b in self._zone_mediche(testo) if re.search(r"[^\W\d_]{3}", testo[a:b])]
        brevi = set(atti)
        for a, b in self._zone_giu[1] + atti:  # citazioni e leggi lasciate vere: al ritorno restano come sono
            if b - a > 12 or (a, b) in brevi:
                imp = GIU.impronta(testo[a:b])
                if imp not in self.zone_viste:
                    self.zone_viste.add(imp)
                    self._toccata()
        if fermi:  # denominazioni intoccabili: nessun dato, nessuna persona e nessun valore noto le tocca
            zone = Zone(fermi)
            schemi = [x for x in schemi if not zone.tocca(x.inizio, x.fine)]
            persone = _fuori_dai_fermi(persone, fermi)
            celle_data = set(self._celle_di(testo)[1])  # le celle di data restano date: si spostano se la configurazione lo chiede
            schemi += [R.Span(a, b, "FERMO", testo[a:b]) for a, b in fermi if (a, b) not in celle_data]
        # Ragioni sociali già viste, in ogni loro forma (maiuscole, senza «S.r.l.», a capo, abbreviate, stessa partita
        # IVA): da sostituire hanno tutte lo stesso finto; da lasciare vere, nessun pezzo diventa una persona.
        protette = []
        for a, b, k, nf in self._zone_aziende(testo, schemi, fermi, aziende_testo):
            if tutte_aziende or (cfg.aziende == "persone" and self.ragioni[k].get("s")):
                schemi.append(R.Span(a, b, "AZIENDA", testo[a:b], 0.9,
                                     {"nome": testo[a:nf], "forma": testo[nf:b], "nome_fine": nf, "chiave": k}))
            else:
                protette.append((a, b))
        if self.ner is not None and usa_ner and ignote is not None:
            # modalità «auto»: il modello solo sulle frasi con parole sconosciute che le regole non hanno già coperto
            coperti = [(x.inizio, x.fine) for x in schemi] + [(x.inizio, x.fine) for x in persone]
            scoperte = [(a, b) for a, b in ignote if not any(x <= a and b <= y for x, y in coperti)]
            zone = PF.frasi_con(testo, scoperte, margine=160)  # un po' di contesto attorno: meno falsi positivi
            if ner_massimo is not None:
                tagliate, resto = [], ner_massimo
                for a, b in zone:
                    if resto <= 0:
                        break
                    tagliate.append((a, min(b, a + resto)))
                    resto -= b - a
                zone = tagliate
            if zone:
                persone += self._da_ner(testo, schemi, avvisi, zone)
        elif self.ner is not None and usa_ner:
            persone += self._da_ner(testo, schemi, avvisi, zone)
        lingua = lingua or EN.lingua(testo)
        self._lingua = lingua
        if lingua == "it":  # «+44 7700 900263», «+1 305 555 0187» in un testo italiano
            schemi += [x for x in EN.trova_telefoni_esteri(testo)] + EN.indirizzi_esteri(testo)
        if lingua != "it":
            self.inglese = True
            self._uk = EN.paese(testo[:20000]) == "UK"
            if lingua == "en":  # numeri italiani solo con +39: «045-123456» in un testo inglese non è un telefono
                schemi = [s for s in schemi if not (s.tipo == "TELEFONO" and s.confidenza < 0.95
                                                    and not s.testo.lstrip().startswith(("+39", "0039"))
                                                    and not _CELLULARE_IT.fullmatch(s.testo.strip()))]  # «call Mario on 340 177 7355»
                # «VIA CERTIFIED MAIL»: in inglese «via» non apre un indirizzo (salvo «Via Roma» con un nome italiano)
                schemi = [s for s in schemi if not (s.tipo == "INDIRIZZO" and not s.meta.get("en") and (
                    s.testo.split()[0].isupper() or norm(s.meta.get("via", "x").split()[0]) in DE.COMMON_WORDS))]
            schemi += [s for s in EN.trova_schemi_en(testo) if cfg.citta or s.tipo != "CITTA"]
            persone += EN.candidati_persone_en(testo)
        conv = conv or convenzione_date(testo[:30000], lingua)
        if lingua != "it" or conv == "MDY":  # «02/28/2025» in un testo breve letto come italiano: vale lo stesso
            self.convenzione = conv
        if self.ner is None and self.ner_atteso and ignote:
            # modello non ancora pronto (primi secondi dopo l'avvio): le parole maiuscole sconosciute non coperte dalle
            # regole si trattano come nomi propri, come in modalità «fuga». Meglio un falso positivo che un nome in chiaro.
            coperti = [(x.inizio, x.fine) for x in schemi] + [(x.inizio, x.fine) for x in persone]
            for a, b in ignote:
                if not any(x <= a and b <= y for x, y in coperti):
                    persone.append(R.PersonaCandidata(a, b, [(a, b, testo[a:b])], None, 0.5, "attesa-modello"))
        # anche con date=False le date si cercano: restano vere ma proteggono dai falsi «telefoni» e codici
        date = trova_date(testo, self.oggi_reale.year, cfg.anni_contesto, conv, oggi=self.oggi_reale)
        # «dott. APRILE Diego», «per Maggio Vanessa, nata a…»: il mese accanto al nome di battesimo è il cognome
        mesi_cognome = [(p.inizio, p.fine) for p in persone if any(norm(w[2]) in R._COGNOMI_DI_PAROLA for w in p.parole)
                        and (p.fonte == "iniziale" or len(p.parole) >= 2 and any(norm(w[2]) in R.NOMI for w in p.parole))]
        if mesi_cognome:
            date = [d for d in date if not (d.speciale.get("tipo") == "mese_solo"
                                            and any(a <= d.inizio and d.fine <= b for a, b in mesi_cognome))]
        if not cfg.date:
            for d in date:
                d.ferma = True
        elif self._solo_nascita:  # solo le date di nascita si spostano
            in_colonna = TAB.celle_nascita(testo)  # le celle della colonna «Data di nascita» di una tabella
            for d in date:
                d.ferma = not (d.granularita == "giorno" and (d.inizio in in_colonna or nascita_prima(testo, d.inizio)
                                                               or d.data.isoformat() in self._nascite_tab))
            # date di nascita lette male dall'OCR («nato il 2l.02.1965»): prima restavano vere
            ocr = [d for d in date_ocr(testo, self.oggi_reale.year) if nascita_prima(testo, d.inizio)
                   and not any(x.inizio < d.fine and d.inizio < x.fine and not (d.inizio <= x.inizio and x.fine <= d.fine)
                               for x in date)] if _RE_LETTERA_IN_CIFRE.search(testo) else []
            for d in ocr:
                d.ferma = False
            if ocr:  # «nata il 0l/05/1990»: la data, non un numero di pratica cambiato cifra per cifra («1l/81/1990»)
                schemi = [s for s in schemi if not (s.tipo in ("PRATICA", "CODICE", "NUMERO")
                                                    and any(d.inizio <= s.inizio and s.fine <= d.fine for d in ocr))]
            if ocr:  # «11 gennaio I943»: la data intera prende il posto di «11 gennaio»
                date = sorted([x for x in date if not any(d.inizio <= x.inizio and x.fine <= d.fine for d in ocr)] + ocr,
                              key=lambda d: d.inizio)
        else:  # la data della nostra sentenza dentro una citazione («n. 1234/2026 del Tribunale di Roma del 14 marzo 2026»)
            schemi = self._libera_date_nostre(testo, date, schemi)
        span_date = [R.Span(d.inizio, d.fine, "DATA", d.testo, 1.0, {"data": d}) for d in date]
        # «3-5/03/2026»: un intervallo di date, non un numero di pratica
        intervalli = [(d.speciale["fine"].inizio, d.speciale["fine"].fine, d.inizio) for d in date if d.speciale.get("tipo") == "inizio"]
        schemi = [s for s in schemi if not (s.tipo in ("PRATICA", "CODICE", "NUMERO")
                                            and any(g <= s.inizio and s.fine <= b for _, b, g in intervalli))]
        if not cfg.date or self._solo_nascita:
            # date e anni letti male dall'OCR («I5/O3/2015», «2O20»): con le date vere restano veri, come le altre date;
            # prima diventavano codici con lettere casuali («2M32»). Le date di nascita restano sostituite.
            schemi = [s for s in schemi if not (s.tipo in ("PRATICA", "CODICE", "NUMERO") and _data_ocr(s.testo)
                                                and not nascita_prima(testo, s.inizio))]
        # Un numero che è una data valida non è un telefono (salvo indizio esplicito «tel.»).
        zd = _Intervalli([(d.inizio, d.fine) for d in span_date])
        schemi = [s for s in schemi if not ((s.tipo == "TELEFONO" and s.confidenza < 0.95 or s.confidenza <= 0.5) and
                                            zd.tocca(s.inizio, s.fine))]
        # «DTSTART:20250310», «20250310_atto»: data, non codice (indirizzi web ed email restano interi)
        tecniche = [x for x in span_date if x.meta["data"].speciale.get("tipo") in ("tecnica", "codice")]
        for x in tecniche:
            for s in [s for s in schemi if x.inizio < s.fine and s.inizio < x.fine and s.tipo not in ("URL", "EMAIL")]:
                resto = testo[s.inizio:x.inizio] + testo[x.fine:s.fine]
                if re.search(r"\d", re.sub(r"^T\d{4,6}Z?$", "", resto)):  # la data è un pezzo di un codice: si sostituisce il codice
                    span_date = [y for y in span_date if y is not x]
                else:
                    schemi.remove(s)
        if fermi:
            persone = _fuori_dai_fermi(persone, fermi)  # anche quelle del modello
        if protette:
            persone = _fuori_dai_fermi(persone, protette)
        # «Pro forma», «PRO-FORMA», «Ad abundantiam»: mai una città (né dalle regole né dal modello)
        schemi = [s for s in schemi if not (s.tipo in ("CITTA", "CAP_CITTA") and GIU.locuzione_latina(
            s.meta.get("citta") or re.sub(r"\s*\([A-Z]{2}\)\s*$", "", s.testo)))]
        prelim = schemi + span_date + [R.Span(p.inizio, p.fine, "PERSONA", testo[p.inizio:p.fine], p.confidenza,
                                              {"cand": p}) for p in persone]
        scelti = R.arbitra(prelim)
        # Le aziende non vanno spezzate dai nomi di persona dentro la ragione sociale.
        vietati = {norm(w) for w in re.findall(r"[\w'’]+", testo)}
        self._testo_norm = norm(testo)
        # {1,60}: in una parola lunghissima ogni maiuscola rileggeva tutto il resto della parola (tempi quadratici)
        self._parole_testo = vietati | {norm(m) for m in re.findall(rf"[{dati.LETTERE_MAIUSCOLE}][\w'’]{{1,60}}(?:\s[{dati.LETTERE_MAIUSCOLE}][\w'’]+)+", testo)}
        for s in scelti:
            if s.tipo == "PERSONA":
                p = s.meta["cand"]
                nomi, cognome = [], None
                en = p.fonte in _FONTI_EN or (lingua != "it" and p.fonte in ("ner", "attesa-modello"))
                noti = all(norm(w[2]) in R.NOMI or norm(w[2]) in R.COGNOMI for w in p.parole)
                ruoli = p.ruoli or (EN.ruoli_en(p.parole) if en and (lingua != "it" or not noti) else R.ruoli(p.parole, p.genere))
                for ruolo, a, b, _ in ruoli:
                    if ruolo == "nome":
                        nomi.append(self._parole_ocr.get((a, b)) or testo[a:b])
                    else:
                        cognome = self._parole_ocr.get((a, b)) or testo[a:b]
                # «Di», «DEL», «Dl» da soli non sono mai un nome né un cognome
                nomi = [x for x in nomi if norm(x) not in GIU.PAROLE_FUNZIONE
                        or (norm(x) in _NOMI_FUNZIONE and x[:1].isupper() and cognome)]  # «Nello Tripodi», «MELIS NELLO»
                if cognome and re.sub(r"\s+", " ", norm(cognome)) in GIU.PAROLE_FUNZIONE:
                    cognome = None
                if not nomi and not cognome:
                    continue
                # Alias: in un testo italiano sempre italiani; altrimenti secondo l'origine del nome («Michael Brown»
                # inglese, «Anna Rossi» italiana) e, se l'origine è incerta, secondo la lingua della frase.
                if lingua == "it":
                    self._pool_en = False
                else:
                    origine = origine_nome(nomi, cognome)
                    if origine is None:  # origine incerta: la lingua della frase, se è chiara; altrimenti l'inglese
                        origine = _lingua_frase(testo, p.parole[0][0]) or "en"
                    self._pool_en = origine == "en"
                self.registra_persona(" ".join(nomi) or None, cognome, p.genere, vietati)
                if _titolo_prima(testo, p.inizio):  # «avv. Conte»: la voce è una persona («sosia mappa pulisci» la tiene)
                    for w in nomi + ([cognome] if cognome else []):
                        voce = self.unita.get(re.sub(r"\s+", " ", norm(w.strip())))
                        if voce is not None and not voce.get("t"):
                            voce["t"] = 1
                if p.fonte == "minuscolo":  # le occorrenze in minuscolo di questo nome vanno sostituite e ripristinate
                    for w in nomi:
                        if norm(w) in self.unita and not self.unita[norm(w)].get("min"):
                            self.unita[norm(w)]["min"] = True
                            self._toccata()
                self._pool_en = False
        # Prima le città (servono ai codici fiscali), poi il resto.
        sost: list[tuple] = []
        dettagli: list[tuple] = []
        for s in scelti:
            if s.tipo in ("CITTA", "CAP_CITTA"):
                self._prepara_citta(testo, s)
            elif s.tipo == "UFFICIO":
                for a, b in s.meta["citta"]:
                    self._citta(testo[a:b])
        for s in scelti:
            if s.tipo == "PERSONA":
                continue
            r = self._sostituto(testo, s, avvisi)
            if r is not None:
                sost.append((s.inizio, s.fine, r, s.tipo))
                dettagli.append((s.tipo, s.testo, r))
        # Occorrenze dei valori già noti (anche di documenti precedenti) e delle unità di nome.
        noti = self._occorrenze_note(testo) + self._noti_ocr(testo)
        tutti =[R.Span(a, b, t, testo[a:b], 1.0, {"nuovo": n}) for a, b, n, t in sost] + noti
        finali = R.arbitra(tutti)
        out, cur, sostituzioni, conteggi = [], 0, [], {}
        for s in finali:
            nuovo = s.meta["nuovo"]
            if nuovo is None or (s.tipo == "UFFICIO" and nuovo == s.testo):  # ufficio senza città: resta com'è
                continue
            out.append(testo[cur:s.inizio])
            out.append(nuovo)
            cur = s.fine
            sostituzioni.append((s.inizio, s.fine, nuovo, s.tipo))
            t = "PERSONA" if s.tipo in ("NOME", "COGNOME", "INIZIALE") else "CITTA" if s.tipo == "UFFICIO" else s.tipo
            conteggi[t] = conteggi.get(t, 0) + 1
            if s.tipo in ("NOME", "COGNOME", "INIZIALE"):
                dettagli.append((s.tipo, s.testo, nuovo))
        out.append(testo[cur:])
        risultato = "".join(out)
        n_segnaposti = 0
        if not self._garanzia_rinviata:  # testo normalizzato: la garanzia si fa una volta sola, sull'originale
            risultato, sostituzioni, n_segnaposti = self._garantisci_ritorno(testo, risultato, sostituzioni)
        if n_segnaposti:
            conteggi["SEGNAPOSTO"] = n_segnaposti
            avvisi.append(f"{n_segnaposti} pezzi sostituiti con un segnaposto ⟦S…⟧: con un dato finto il ritorno non "
                          "sarebbe stato identico all'originale")
        for s in scelti:
            if s.tipo == "SANITARIO" and cfg.sanitari == "segnala":
                conteggi["SANITARIO_SEGNALATO"] = conteggi.get("SANITARIO_SEGNALATO", 0) + 1
        if conteggi.get("SANITARIO_SEGNALATO"):
            avvisi.append(f"{conteggi['SANITARIO_SEGNALATO']} dati sanitari lasciati in chiaro (le persone sono "
                          "comunque sostituite); usare sanitari='sostituisci' per cambiarli")
        rilevati = [(s.tipo, s.testo) for s in scelti if s.tipo in TIPI_SCHEMA + ("EMAIL",)]
        fughe = self.controlla_fughe(testo, risultato, rilevati)
        if fughe:
            msg = f"{len(fughe)} dati originali ancora presenti dopo la sostituzione ({', '.join(sorted(set(fughe)))})"
            if cfg.modalita == "fuga" and cfg.blocca_fughe:
                raise FugaRilevata(msg)
            avvisi.append(msg)
        log.info("pseudonimizza sessione=%s sostituzioni=%s avvisi=%d", self.id,
                 {k: v for k, v in sorted(conteggi.items())}, len(avvisi))
        return Esito(risultato, sostituzioni, conteggi, avvisi, [], dettagli)

    # ------------------------------------------------------------------ controllo di invarianza
    def _garantisci_ritorno(self, originale: str, finto: str, sostituzioni: list) -> tuple[str, list, int]:
        """Andata e ritorno senza modello: ripristina(finto) deve dare l'originale byte per byte. Dove non è così, il pezzo
        (la sostituzione coinvolta, o il testo vero che il ripristino altererebbe) diventa un segnaposto ⟦Sn⟧ che torna
        esatto. Mai un testo alterato."""
        if not (self.unita or self.valori or self.date_sup or self.segnaposti):
            return finto, sostituzioni, 0
        import difflib
        usati = 0
        if "⟦" in originale and self.segnaposti:
            # segnaposti della sessione già scritti nel testo (un testo pseudonimizzato ripassato): al ritorno
            # diventerebbero il loro pezzo vero. Ognuno va coperto da un segnaposto suo, che ridà la scritta: lasciati
            # al confronto generico, quelli vicini finivano in un unico pezzo con le parole accanto.
            scritti = [(m.start(), m.end()) for m in RE_SEGNAPOSTO.finditer(originale) if m.group(0) in self.segnaposti
                       and not any(x < m.end() and m.start() < y for x, y, _, _ in sostituzioni)]
            if scritti:
                sostituzioni = sorted(sostituzioni + [(a, b, self._segnaposto(originale[a:b], originale), "SEGNAPOSTO")
                                                      for a, b in scritti])
                usati += len(scritti)
                out, cur = [], 0
                for a, b, n, _ in sostituzioni:
                    out += [originale[cur:a], n]
                    cur = b
                out.append(originale[cur:])
                finto = "".join(out)
                self._toccata()
        for _ in range(4):
            tornato = self.ripristina(finto, controllo=True).testo
            if tornato == originale:
                return finto, sostituzioni, usati
            rotti = _differenze(originale, tornato, difflib)
            # pezzi da coprire: le sostituzioni toccate, oppure il testo vero attorno al punto alterato (parole intere)
            pezzi = []
            for a, b in rotti:
                toccate = [(x, y, t) for x, y, _, t in sostituzioni if x < b and a < y]
                if toccate:
                    for x, y, t in toccate:
                        pezzi.append(self._allarga_nome(originale, x, y, sostituzioni) if t in ("NOME", "COGNOME", "INIZIALE")
                                     else (x, y))
                else:
                    while a > 0 and not originale[a - 1].isspace():
                        a -= 1
                    while b < len(originale) and not originale[b].isspace():
                        b += 1
                    # un nome vero che è anche l'alias di un'altra persona: è un nome, e il resto del nome va con lui
                    if any(norm(w) in self.unita_finte for w in re.findall(r"[^\W\d_][\w'’]*", originale[a:b])):
                        a, b = self._allarga_nome(originale, a, b, sostituzioni)
                    pezzi.append((a, b))
            pezzi.sort()
            uniti = []
            for a, b in pezzi:
                if uniti and a <= uniti[-1][1]:
                    uniti[-1] = (uniti[-1][0], max(uniti[-1][1], b))
                else:
                    uniti.append((a, b))
            nuove = [x for x in sostituzioni if not any(a < x[1] and x[0] < b for a, b in uniti)]
            for a, b in uniti:
                for x in sostituzioni:  # un segnaposto copre per intero le sostituzioni che tocca
                    if a < x[1] and x[0] < b:
                        a, b = min(a, x[0]), max(b, x[1])
                tok = self._segnaposto(originale[a:b], originale)
                nuove.append((a, b, tok, "SEGNAPOSTO"))
                usati += 1
            nuove.sort()
            pulite = []
            for x in nuove:  # due segnaposti che si sovrappongono: resta il più largo
                if pulite and x[0] < pulite[-1][1]:
                    if x[1] - x[0] > pulite[-1][1] - pulite[-1][0]:
                        pulite[-1] = x
                    continue
                pulite.append(x)
            sostituzioni = pulite
            out, cur = [], 0
            for a, b, n, _ in sostituzioni:
                out += [originale[cur:a], n]
                cur = b
            out.append(originale[cur:])
            finto = "".join(out)
            self._toccata()
        # ultima difesa: tutto il testo come segnaposto (non succede sui banchi, ma il testo alterato non deve uscire)
        tok = self._segnaposto(originale, originale)
        log.warning("controllo di invarianza: testo intero sostituito da un segnaposto")
        return tok, [(0, len(originale), tok, "SEGNAPOSTO")], usati + 1

    def _allarga_nome(self, originale: str, a: int, b: int, sostituzioni: list) -> tuple[int, int]:
        """Un pezzo di nome che diventa segnaposto porta con sé le parole di nome vere accanto, non sostituite:
        «Mario Rossi» non deve uscire «Mario ⟦S9⟧». Si allarga di al più due parole per lato, sulla stessa riga o
        oltre un solo a capo, solo su parole maiuscole che non sono parole comuni (o che sono nomi o cognomi noti)."""
        def di_nome(w: str) -> bool:
            if not w[:1].isupper() or len(w) < 2:
                return False
            n = norm(w)
            if n in R.NOMI or n in R.COGNOMI or n in self.unita:
                return True
            pulita = n.replace("0", "o").replace("1", "i")
            return n not in PF.PAROLE_COMUNI and n not in dati.NON_NOMI and pulita not in PF.PAROLE_COMUNI

        def libera(x: int, y: int) -> bool:
            return not any(s < y and x < e for s, e, _, _ in sostituzioni)

        for _ in range(2):
            m = re.search(r"([^\W_][\w'’]*)([ \t]+|[ \t]*\n[ \t]*)$", originale[max(0, a - 60):a])
            if not m:
                break
            x = a - len(m.group(0))
            if not (di_nome(m.group(1)) and libera(x, a)):
                break
            a = x
        for _ in range(2):
            m = re.match(r"([ \t]+|[ \t]*\n[ \t]*)([^\W_][\w'’]*)", originale[b:b + 60])
            if not m:
                break
            y = b + m.end()
            if not (di_nome(m.group(2)) and libera(b, y)):
                break
            b = y
        return a, b

    def _segnaposto(self, pezzo: str, evita: str = "") -> str:
        """Segnaposto di un pezzo di testo: lo stesso pezzo ha sempre lo stesso segnaposto, anche dopo aver salvato e
        riaperto la sessione (altrimenti lo stesso testo uscirebbe ogni volta diverso). Un segnaposto nuovo non è mai
        uno di quelli già scritti in `evita` (il testo originale: un testo già pseudonimizzato ripassato, o un altro
        sistema che usa la stessa grafia). La ricerca del pezzo usa un indice in memoria: con centinaia di migliaia di
        segnaposti scorrere la mappa a ogni pezzo nuovo rendeva i tempi quadratici."""
        inv = self._segnaposti_inv
        if inv is None or inv[0] is not self.segnaposti or inv[1] != len(self.segnaposti):
            indice: dict = {}
            for t, v in self.segnaposti.items():
                indice.setdefault(v, t)  # il primo, come la scansione in ordine
            inv = self._segnaposti_inv = [self.segnaposti, len(self.segnaposti), indice]
        tok = inv[2].get(pezzo)
        if tok is not None:
            return tok
        self._n_segnaposto += 1
        tok = f"⟦S{self._n_segnaposto}⟧"
        while tok in self.segnaposti or tok in evita:
            self._n_segnaposto += 1
            tok = f"⟦S{self._n_segnaposto}⟧"
        self.segnaposti[tok] = pezzo
        inv[1] += 1
        inv[2][pezzo] = tok
        return tok

    def ner_memorizzato(self, testo: str) -> bool:
        import hashlib
        return self.ner is not None and hashlib.sha256(testo.encode("utf-8", "surrogatepass")).hexdigest() in self._cache_ner

    def _da_ner(self, testo, schemi, avvisi, zone=None) -> list:
        import hashlib
        trovati = []
        try:
            for a, b in (zone if zone else [(0, len(testo))]):
                pezzo = testo[a:b]
                chiave = hashlib.sha256(pezzo.encode("utf-8", "surrogatepass")).hexdigest()
                t = self._cache_ner.get(chiave)
                if t is None:
                    t = self.ner.riconosci(pezzo)
                    self.statistiche["ner"] += 1
                    self.statistiche["ner_caratteri"] += len(pezzo)
                    if len(self._cache_ner) > 2048:
                        self._cache_ner.pop(next(iter(self._cache_ner)))
                    self._cache_ner[chiave] = t
                trovati += [{**x, "inizio": x["inizio"] + a, "fine": x["fine"] + a} for x in t]
        except Exception as e:  # il modello è un aiuto, le regole restano
            avvisi.append(f"riconoscitore NER non disponibile ({type(e).__name__}): restano le regole")
            return []
        out = []
        organizzazioni = [(x["inizio"], x["fine"]) for x in trovati if x["tipo"] == "ORGANIZZAZIONE"]
        for x in trovati:
            pezzo = testo[x["inizio"]:x["fine"]]
            if chr(10) in pezzo.strip():
                continue  # un'entità a cavallo di due righe è quasi sempre un errore del modello
            if x["tipo"] == "PERSONA":
                if any(a <= x["inizio"] and x["fine"] <= b for a, b in organizzazioni):
                    continue  # «Rosa Verde» dentro «Rosa Verde S.n.c.» è un'azienda
                parole = [(m.start() + x["inizio"], m.end() + x["inizio"], m.group(0))
                          for m in re.finditer(r"[\w'’-]+(?:\.(?=\w))?", pezzo)]
                parole = [p for p in parole if p[2][:1].isupper() and len(p[2]) > 1 and not R._non_nome(p[2])
                          and dati.norm(p[2]) not in DE.COMMON_WORDS
                          and dati.norm(p[2]) not in dati.LESSICO_NON_NOMI  # «GIUDICE ISTRUTTORE», «CONFCOMMERCIO»
                          and not re.fullmatch(r"(?:[LlDd]|[Dd]ell|[Dd]all|[Nn]ell|[Ss]ull|[Uu]n)['’][a-zà-ÿ]\S*", p[2])]  # «L'attore», «D'accordo»
                for k in range(1, len(parole)):  # «Rosa De La Cruz», «Pieter van der Berg»: le particelle vanno col cognome
                    mezzo = testo[parole[k - 1][1]:parole[k][0]]
                    pm = re.fullmatch(r"(\s+)((?:(?:van|von|der|den|de|la|le|da|di|del|della|dos|das|y|ap|bin|ibn|al)\s+)+)", mezzo, re.I)
                    if pm:
                        a = parole[k - 1][1] + len(pm.group(1))
                        parole[k] = (a, parole[k][1], testo[a:parole[k][1]])
                part = re.search(r"(?:^|[ \t(])((?:De|Di|Del|Della|Da|Dal|La|Lo|Li|Le|El|DE|DI|DEL|DELLA|DA|LA|LO|LI|D'|DELL')[ \t]?)$", testo[max(0, x["inizio"] - 8):x["inizio"]])
                if parole and part and part.group(1).strip():
                    a = x["inizio"] - len(part.group(1))
                    p0 = parole[0]
                    parole[0] = (a, p0[1], testo[a:p0[1]])  # la particella fa parte del cognome: «LA ROCCA»
                if parole:
                    out.append(R.PersonaCandidata(parole[0][0], parole[-1][1], parole, None, x.get("punteggio", 0.8), "ner"))
            elif x["tipo"] == "LUOGO" and self.config.citta:
                if not pezzo[:1].isupper() or dati.norm(pezzo) in dati.NON_NOMI or re.search(r"\d", pezzo):
                    continue
                schemi.append(R.Span(x["inizio"], x["fine"], "CITTA", pezzo, x.get("punteggio", 0.8)))
            elif x["tipo"] == "CODICE":
                v = pezzo.strip(" .,;:")
                a = x["inizio"] + pezzo.find(v)
                cifre = sum(c.isdigit() for c in v)
                if ((cifre >= 5 or (cifre >= 3 and any(c.isalpha() for c in v))) and " " not in v and len(v) <= 30
                        and not trova_date(v) and not re.search(r"[€$]|\d,\d{2}$", v)):
                    schemi.append(R.Span(a, a + len(v), "CODICE", v, x.get("punteggio", 0.8)))
            elif x["tipo"] == "ORGANIZZAZIONE" and self.config.aziende and self.config.aziende != "persone":
                schemi.append(R.Span(x["inizio"], x["fine"], "AZIENDA", pezzo, x.get("punteggio", 0.8),
                                     {"nome": pezzo, "forma": "", "nome_fine": x["fine"]}))
        return out

    def _prepara_citta(self, testo: str, s: R.Span):
        if s.tipo == "CAP_CITTA":
            m = re.match(r"(\d{5})", s.testo)
            nome = s.meta["citta"]
            sig = re.search(r"\(([A-Z]{2})\)\s*$", s.testo)
            self._citta(nome, sig.group(1) if sig else None, contesto="cap")
        elif s.meta.get("stato"):
            self._citta(s.meta["citta"], contesto="stato")
        else:
            nome = re.sub(r"\s*\([A-Z]{2}\)\s*$", "", s.testo)
            sig = re.search(r"\(([A-Z]{2})\)\s*$", s.testo)
            self._citta(nome, sig.group(1) if sig else None, contesto="sigla" if sig else None)

    def _numero_finto(self, numero: str) -> str:
        """Finto di un numero di causa o di sentenza («812»), lo stesso in ogni forma in cui il numero compare. Se la
        mappa (anche di una versione precedente) ha già il numero con l'anno («812/2023»), si riusa quel finto."""
        k = f"CODICE|{canon('CODICE', numero)}"
        if k not in self.valori:
            prefisso = (f"PRATICA|{numero}/", f"CODICE|{numero}/")
            for kk, vv in self.valori.items():
                if kk.startswith(prefisso):
                    x = re.match(r"(\d+)\s?/", str(vv["f"]))
                    if x and len(x.group(1)) == len(numero) and f"CODICE|{x.group(1)}" not in self.valori_finti:
                        return self._valore("CODICE", numero, lambda: x.group(1))["f"]
        def crea():  # «1964» come finto di «5678» sembrerebbe un anno: al ritorno non tornerebbe il numero
            for _ in range(50):
                f = G.finto_numero(self._rng, numero)
                if not re.fullmatch(r"(?:19|20)\d\d", f) or re.fullmatch(r"(?:19|20)\d\d", numero):
                    break
            return f
        return self._valore("CODICE", numero, crea)["f"]

    def _sostituto(self, testo: str, s: R.Span, avvisi: list) -> str | None:
        t, v = s.tipo, s.testo
        rng = self._rng
        if t in ("CODICE", "PRATICA") and not s.meta.get("conto"):
            # Numero di una causa: «812/2023», «812/23», «n. 812 del 2023» danno tutti lo stesso numero finto
            m = re.fullmatch(r"(\d{1,6})(\s?/\s?)(\d{2}|\d{4})", v)
            anno = GIU.anno4(m.group(3)) if m else None
            if m and anno and 1900 <= int(anno) <= self.oggi_reale.year + 1:
                # l'anno segue le date: si sposta solo se si spostano anche le date degli atti
                passo = self.delta_anni if self.config.date and not self._solo_nascita else 0
                spostato = str(int(anno) + passo)[-len(m.group(3)):]
                finto = self._valore(t, v, lambda: self._numero_finto(m.group(1)) + m.group(2) + spostato)["f"]
                if len(m.group(3)) == 4:  # «812/2023» e poi «812/23»: anche la forma corta diventa nota, con lo stesso finto
                    corto = m.group(1) + m.group(2) + m.group(3)[2:]
                    f4 = re.fullmatch(r"(\d+)(\s?/\s?)(\d{4})", str(finto))
                    if f4 and f"{t}|{canon(t, corto)}" not in self.valori:
                        cf = f4.group(1) + f4.group(2) + f4.group(3)[2:]
                        if f"{t}|{canon(t, cf)}" not in self.valori_finti:
                            self._valore(t, corto, lambda: cf)
                # «n. 1234 / 2021» dopo «n. 1234/2021»: stessa voce, ma la forma resta quella del testo (prima il ritorno
                # dava «1234/2021» e il pezzo finiva in un segnaposto ⟦S…⟧)
                fm = re.fullmatch(r"(\d+)\s?/\s?(\d+)", str(finto))
                return fm.group(1) + m.group(2) + fm.group(2) if fm else finto
            if t == "CODICE" and re.fullmatch(r"\d{1,6}", v):
                return self._numero_finto(v)
            if t == "PRATICA" and re.fullmatch(r"\d{1,6}", v) and f"PRATICA|{v}" not in self.valori:
                return self._numero_finto(v)  # «r.g. 5678 / 2019»: il numero ha lo stesso finto che ha in «5678/2019»
            mo = re.fullmatch(r"([0-9OIl]{1,6})(\s?/\s?)([0-9OIl]{2}|[0-9OIl]{4})", v)
            if mo and not (self.config.date and not self._solo_nascita):
                numero, anno = mo.group(1).translate(_OCR_CIFRE), GIU.anno4(mo.group(3).translate(_OCR_CIFRE))
                if numero.isdigit() and anno and 1900 <= int(anno) <= self.oggi_reale.year + 1:
                    # «5678/2O19», «2345/2O21» letti male dall'OCR: il numero ha il finto di «5678», l'anno resta com'è
                    # (prima: lettere e cifre a caso anche nell'anno, «7E55»)
                    return self._valore(t, v, lambda: self._numero_finto(numero) + mo.group(2) + mo.group(3))["f"]
        if t == "DATA":
            d: DataTrovata = s.meta["data"]
            if getattr(d, "ferma", False):
                return None
            if d.normativa:
                if d.granularita not in ("mese_solo", "giorno_senza_anno"):
                    self.date_ferme.add(d.data.isoformat())
                return None
            delta = self._delta_nascita(d.data) if self._solo_nascita else self.delta
            nuovo = sposta(d, testo, delta, self._lingua != "it")
            if d.speciale.get("cifre_ocr"):
                # «I2/O3/I961» e «12/03/1961» sono due testi: la forma finta dell'OCR non deve essere quella della data
                # pulita (spostata di `delta`), se no al ritorno una delle due non torna com'era
                for extra in range(1, 40):
                    nuovo = sposta(d, testo, delta + extra, self._lingua != "it")
                    if self.date_sup.get(nuovo, d.testo) == d.testo:
                        break
                delta += extra
            elif self.date_sup.get(nuovo, d.testo) != d.testo:  # «2/10/2025» e «02/10/2025» non devono dare la stessa forma finta
                nuovo = sposta(d, testo, delta, self._lingua != "it", zeri_come_originale=True)
            if nuovo not in self.date_sup:
                self.date_sup[nuovo] = d.testo
                if d.speciale.get("tipo") or d.granularita == "giorno_senza_anno":
                    self.date_fidate.add(nuovo)  # forma speciale («3 u.s.», «dal 3»): si torna solo dalla forma salvata
            finta = (d.data + dt.timedelta(days=delta)).isoformat()
            self._annota_finta(d, d.data + dt.timedelta(days=delta))
            self.date_finte = [min(self.date_finte + [finta]), max(self.date_finte + [finta])]
            if (self.config.eta_locale and not self.config.dichiara_oggi and not self._solo_nascita and d.granularita == "giorno"
                    and d.speciale.get("tipo") not in ("tecnica", "codice")
                    and nascita_prima(testo, d.inizio)):
                anni = _anni_compiuti(d.data, dt.date.today())
                if 0 <= anni < 125:
                    nuovo += f" [age {anni}]" if self._lingua == "en" else f" [età {anni} ann{'o' if anni == 1 else 'i'}]"
            return nuovo
        if t == "CF":
            return G.stampo(v, self._finto_cf(v))
        if t == "PIVA":
            f = self._valore("PIVA", v, lambda: G.finto_piva(rng))["f"]
            pref = re.match(r"IT\s?", v, re.I)
            p = pref.group(0) if pref else ""
            return p + G.stampo(v[len(p):], f)  # «128 153 304 64» → «741 852 963 01»: stessi gruppi
        if t == "IBAN":
            return G.stampo(v, self._valore("IBAN", v, lambda: G.finto_iban(rng, v, self.config.iban_banca))["f"])
        if t == "CARTA":
            return G.stampo(v, self._valore("CARTA", v, lambda: G.finta_carta(rng, v))["f"])
        if t in TIPI_EN:
            crea = {"SSN": lambda: EN.finto_ssn(rng), "ITIN": lambda: EN.finto_itin(rng), "NINO": lambda: EN.finto_nino(rng),
                    "NHS": lambda: EN.finto_nhs(rng), "ROUTING": lambda: EN.finto_aba(rng)}.get(t)
            if crea is None:
                c = canon(t, v)
                prove = [0]

                def crea():  # valori corti («foglio 9», «sezione B»): se le forme libere finiscono, un carattere in più
                    prove[0] += 1
                    extra = prove[0] // 60
                    if c.isdigit():
                        return G.cifre_casuali(rng, len(c) + extra, c[0] != "0")
                    return canon(t, G.finto_documento(rng, c + "X" * extra))
            return G.stampo(v, self._valore(t, v, crea)["f"])
        if t == "TELEFONO" and self._lingua != "it" and not _CELLULARE_IT.fullmatch(v.strip()):
            f_en = EN.finto_tel_en(rng, v)
            if f_en is not None:
                f = self._valore("TELEFONO", v, lambda: EN.finto_tel_en(rng, v), elenco="en")["f"]
                return G.stampo(v, f)
        if t == "TELEFONO" and self._lingua == "it" and R.RE_TEL_ESTERO.fullmatch(v.strip()):
            # «+41 79 555 12 34»: il prefisso del paese resta, le altre cifre cambiano e i gruppi restano (prima il
            # finto italiano non aveva la stessa forma, non tornava e diventava un segnaposto)
            c = re.sub(r"\D", "", v)
            pref = re.match(r"\s*\+(\d+)", v).group(1)
            return G.stampo(v, self._valore("TELEFONO", v, lambda: pref + G.cifre_casuali(rng, len(c) - len(pref), True))["f"])
        if t == "TELEFONO" and R.RE_TEL_VERDE.fullmatch(v):  # numero verde: il prefisso resta (800, 199…)
            c = re.sub(r"\D", "", v)
            return G.stampo(v, self._valore("TELEFONO", v, lambda: c[:3] + G.cifre_casuali(rng, len(c) - 3))["f"])
        if t == "TELEFONO" and s.meta.get("gruppo"):  # «089.234567 - 234568»: le sole cifre finali del secondo numero
            return G.stampo(v, self._valore("TELEFONO", v, lambda: G.cifre_casuali(rng, len(canon("TELEFONO", v)), True))["f"])
        if t == "TELEFONO":
            naz = canon("TELEFONO", v)
            f = self._valore("TELEFONO", v, lambda: G.finto_telefono(rng, naz.translate(_CIFRE_OCR)))["f"]
            cifre = re.sub(r"\D", "", v.translate(_CIFRE_OCR))  # «366 6I23413»: la «I» è una cifra, nel finto torna cifra
            return G.stampo(v, cifre[: len(cifre) - len(naz)] + f)
        if t == "EMAIL" and s.meta.get("rotta"):  # «nome.cognome @pec.it»: si ricompone; il ritorno esatto lo dà un segnaposto
            return self._finto_email(R.email_ricomposta(v))
        if t == "EMAIL":
            return self._finto_email(v)
        if t == "UFFICIO":  # il nome dell'ufficio resta; la città ha il finto che ha come città in ogni altra forma
            pezzi, cur = [], s.inizio
            for a, b in s.meta["citta"]:
                cv = self._citta(testo[a:b])
                pezzi += [testo[cur:a], self._forma_finta(cv, testo[a:b], cv["f"], False)]
                cur = b
            return "".join(pezzi) + testo[cur:s.fine]
        if t == "UTENTE":  # «gbertolini75» → «ggualtieri75»: il cognome noto prende il suo finto, il resto cambia
            def crea_utente():
                chi = "@" if v.startswith("@") else ""
                nudo = v[len(chi):]
                nuovo = self._sostituisci_in_minuscolo(nudo)
                vecchi = set(re.split(r"[._\-0-9]+", nudo.lower()))
                pezzi = re.split(r"([._\-0-9]+)", nuovo)
                nuovo = "".join(G.come_classi(rng, p) if p and (nuovo == nudo or p.lower() in vecchi and R._nome_in_utente(p))
                                else p for p in pezzi)
                return chi + nuovo
            return self._valore("UTENTE", v, crea_utente)["f"]
        if t == "URL":
            gia = self.valori.get(f"URL|{canon('URL', v)}")
            if gia is not None and gia["r"] == v:
                return gia["f"]
            f = self._finto_url(v)
            if f != v and gia is None and f"URL|{canon('URL', f)}" not in self.valori_finti:
                # l'URL finto si ricorda intero: torna identico (cifre casuali e pezzi finti compresi); prima un URL
                # con un dato cambiato non tornava e diventava un segnaposto
                self.valori[f"URL|{canon('URL', v)}"] = {"f": f, "r": v}
                self.valori_finti[f"URL|{canon('URL', f)}"] = f"URL|{canon('URL', v)}"
                self._registrazioni.append((self._versione + 1, v.lower()))
                self._toccata()
            return f
        if t == "IP" and ":" in v or s.meta.get("mac"):  # IPv6 e indirizzi MAC: la stessa forma, cifre esadecimali nuove
            f = self._valore("IP", v, lambda: G.finto_esadecimale(rng, v))["f"]
            return f.upper() if v == v.upper() else f.lower() if v == v.lower() else f
        if t == "IP":
            return self._valore("IP", v, lambda: G.finto_ip(rng))["f"]
        if t == "TARGA":
            if not R.RE_TARGA.fullmatch(v):  # targhe estere (UK «AB12 CDE», US «7MBD219»): stessa struttura
                return G.stampo(v, self._valore("TARGA", v, lambda: canon("TARGA", G.come_classi(rng, v)))["f"])
            return G.stampo(v, self._valore("TARGA", v, lambda: G.finta_targa(rng))["f"])
        if t == "CODICE":
            return G.stampo(v, self._valore("CODICE", v, lambda: canon("CODICE", G.finto_documento(rng, v)))["f"])
        if t == "DOCUMENTO":
            return G.stampo(v, self._valore("DOCUMENTO", v, lambda: canon("DOCUMENTO", G.finto_documento(rng, v)))["f"])
        if t == "PRATICA":
            # l'anno dentro il numero («5678/2019-A») si sposta solo se si spostano le date degli atti
            passo = self.delta_anni if self.config.date and not self._solo_nascita else 0
            f = self._valore("PRATICA", v, lambda: G.finta_pratica(rng, v, passo),
                             G.finta_pratica(G.ZERI, v, passo))["f"]
            if _stessi_separatori(v, f):  # «AB 123 / 2020» dopo «AB123/2020»: stesso finto, con gli spazi del testo
                return G.stampo(v, re.sub(r"[^0-9A-Za-z]", "", f))
            return f
        if t == "CAP" and (not re.fullmatch(r"\d{5}", v) or (self._lingua == "en" and not self._uk)):
            return self._valore("CAP", v, lambda: EN.finto_cap_en(rng, v, self._uk))["f"]
        if t == "CAP":
            return self._valore("CAP", v, lambda: rng.choice(dati.COMUNI)[2][:3] + G.cifre_casuali(rng, 2))["f"]
        if t == "NUMERO":
            return self._valore("NUMERO", v, lambda: G.finto_numero(rng, v))["f"]
        if t == "INDIRIZZO":
            m = s.meta
            pool = DE.ALIAS_STREETS if m.get("en") else dati.ALIAS_VIE
            liberi: list = []

            def scegli_via():  # le vie libere si cercano nel testo solo se la via è nuova (prima: a ogni indirizzo)
                if not liberi:
                    liberi.extend([x.strip() for x in pool if norm(x.strip()) not in self._testo_norm] or [x.strip() for x in pool])
                return rng.choice(liberi)
            via_v = self._valore("VIA", m["via"], scegli_via, "en" if m.get("en") else "it")
            if m.get("en") and not via_v.get("en"):
                via_v["en"] = True  # «123 Coral Reef Drive»: il civico sta prima della via
                self._toccata()
            via_f = self._forma_finta(via_v, m["via"], via_v["f"], False)
            if m["via"][:1].isupper() and via_f[:1].islower() and m["pref"] in ("Via", "Viale", "Piazza", "Corso", "Largo", "Vicolo", "Strada", "Piazzale"):
                pass
            if "civ" in m and m["civ_inizio"] < m["via_inizio"]:  # inglese: «940 Coral Reef Drive»
                civ_f = self._civico(via_f, m["civ"])
                return "".join([testo[s.inizio:m["civ_inizio"]], civ_f, testo[m["civ_fine"]:m["via_inizio"]], via_f,
                                testo[m["via_fine"]:s.fine]])
            pezzi = [testo[s.inizio:m["via_inizio"]], via_f]
            if "civ" in m:
                civ_f = self._civico(via_f, m["civ"])
                pezzi += [testo[m["via_fine"]:m["civ_inizio"]], civ_f, testo[m["civ_fine"]:s.fine]]
            else:
                pezzi.append(testo[m["via_fine"]:s.fine])
            return "".join(pezzi)
        if t == "CAP_CITTA":
            cap = s.testo[:5]
            nome = s.meta["citta"]
            cv = self._citta(nome)
            cap_f = self._cap_finto(cv, cap)
            i_citta = s.testo.index(nome, 5)
            resto = s.testo[i_citta + len(nome):]
            if re.search(r"\([A-Z]{2}\)", resto):
                resto = re.sub(r"\([A-Z]{2}\)", f"({cv['fs']})", resto)
            return cap_f + s.testo[5:i_citta] + self._forma_finta(cv, nome, cv["f"], False) + resto
        if t == "CITTA" and s.meta.get("stato"):  # «Sacramento, CA» → «Tulsa, OK»
            cv = self._citta(s.meta["citta"])
            st = cv.get("fs") or s.meta["stato"]
            if cv.get("fs"):
                cv.setdefault("rs", s.meta["stato"])
                if len(s.meta["stato"]) > 2:  # «Portland, Oregon» → «Tulsa, Oklahoma»
                    st = DE.US_STATES.get(cv["fs"], st)
                cv.setdefault("stati", {})[st] = s.meta["stato"]
            return self._forma_finta(cv, s.meta["citta"], cv["f"], False) + v[len(s.meta["citta"]):-len(s.meta["stato"])] + st
        if t == "CITTA":
            nome = re.sub(r"\s*\([A-Z]{2}\)\s*$", "", v)
            cv = self._citta(nome)
            resto = v[len(nome):]
            if resto:
                resto = re.sub(r"\([A-Z]{2}\)", f"({cv['fs']})", resto)
            return self._forma_finta(cv, nome, cv["f"], False) + resto
        if t == "AZIENDA":
            nome = s.meta["nome"]
            k = s.meta.get("chiave")
            if k in self.ragioni and canon("AZIENDA", nome) != k:  # forma abbreviata o diversa della stessa società
                base = self._valore("AZIENDA", self.ragioni[k]["n"], lambda: rng.choice(dati.ALIAS_AZIENDE), "")["f"]
                av = self._valore("AZIENDA", nome, lambda: _abbrevia(nome, base))
            else:
                av = self._valore("AZIENDA", nome, lambda: rng.choice(dati.ALIAS_AZIENDE), "")
            finto = applica_caso(nome, av["f"])
            pezzi = re.split(r"(\s+)", nome)
            if "\n" in nome and len(finto.split()) == len(pezzi[0::2]):  # a capo dove era a capo
                finto = "".join(finto.split()[i // 2] if i % 2 == 0 else x for i, x in enumerate(pezzi))
            return finto + testo[s.meta["nome_fine"]:s.fine]
        if t == "SANITARIO":
            if self.config.sanitari == "sostituisci":
                return applica_caso(v, self._valore("SANITARIO", v, lambda: rng.choice(
                    [p for p in dati.PATOLOGIE if norm(p) != norm(v)]), "")["f"])
            return None
        return None

    def _civico(self, via_finta: str, civ_reale: str) -> str:
        inverso = self._inverso("civici", self.civici, ultimo=False)
        gia = inverso.get((norm(via_finta), civ_reale))
        if gia is not None:
            return gia
        for _ in range(100):
            c = G.finto_civico(self._rng, civ_reale)
            if f"{norm(via_finta)}|{c}" not in self.civici and c != civ_reale:
                break
        else:  # i civici vicini a quello vero sono tutti presi (prima se ne riscriveva uno): si allarga l'intervallo
            m = re.match(r"\d+(.*)", civ_reale)
            n = 0
            while m and (f"{norm(via_finta)}|{c}" in self.civici or c == civ_reale):
                n += 1
                c = str(self._rng.randint(1, 250 * n)) + m.group(1)
        nuova = f"{norm(via_finta)}|{c}" not in self.civici
        self.civici[f"{norm(via_finta)}|{c}"] = civ_reale
        if nuova:
            inverso.setdefault((norm(via_finta), civ_reale), c)
            self._inversi["civici"] = (self.civici, len(self.civici), inverso)
        else:
            self._inversi.pop("civici", None)
        self._toccata()
        return c

    def _finto_url(self, url: str) -> str:
        m = re.match(r"(https?://)([^/:?#]+)(.*)", url, re.I)
        if not m:
            return url
        host = m.group(2)
        chiave_dom = f"DOMINIO|{canon('DOMINIO', '.'.join(host.lower().split('.')[-2:]))}"
        nuovo_host = host
        if chiave_dom in self.valori or self.config.modalita == "fuga" or self._sostituisci_in_minuscolo(host) != host:
            if host.lower() not in dati.DOMINI_PUBBLICI and not re.search(r"(?:^|\.)(?:google|linkedin|facebook|instagram|youtube|wikipedia|gov|europa|agenziaentrate|inps)\.", host.lower()):
                nuovo_host = self._finto_dominio(host)
        if R.RE_IP.fullmatch(host):  # «http://93.41.207.18:8080/admin»: l'indirizzo IP al posto del nome del sito
            nuovo_host = self._valore("IP", host, lambda: G.finto_ip(self._rng))["f"]
        resto = m.group(3)
        # codici fiscali ed email nei parametri («?cf=BRTGNN75M12F839I», «?email=lucia.ferrari@gmail.com»): lo stesso
        # finto che avrebbero fuori dall'URL (prima restavano veri)
        resto = R.RE_EMAIL.sub(lambda x: self._finto_email(x.group(0)), resto)
        resto = R.RE_CF.sub(lambda x: G.stampo(x.group(0), self._finto_cf(x.group(0)))
                            if x.group(0).isupper() or V.cf_valido(x.group(0)) else x.group(0), resto)
        resto = self._sostituisci_in_minuscolo(resto)
        resto = re.sub(r"\d{5,}", lambda x: G.cifre_casuali(self._rng, len(x.group(0))), resto)
        return m.group(1) + nuovo_host + resto

    # ------------------------------------------------------------------ occorrenze note
    def _schema_noti(self, testo: str):
        """Schema dei valori veri già noti, compilato con le sole voci che possono comparire in `testo`.
        Rende (schema o None, indice dei gruppi, voci candidate)."""
        ind = self._indici()
        voci = ind.noti.voci
        candidate = [voci[i] for i in ind.noti.per_schema(self._impronta(testo))]
        indice, parti = {}, []
        for i, (_, sup, tipo, k) in enumerate(candidate):
            pat = schema_flessibile(sup) if tipo in ("NOME", "COGNOME") else r"\s+".join(re.escape(w) for w in sup.split())
            parti.append((sup[:1], False, f"(?P<g{i}>{pat})"))
            indice[f"g{i}"] = (tipo, k)
        if not parti:
            return None, indice, candidate
        # «_» separa le parole nei nomi di file («Zampetti_Elvio_referto.pdf»); dopo un punto solo l'iniziale attaccata
        # al cognome («M.Rossi»: vedi _occorrenze_note), non un dominio o un indirizzo
        rx = re.compile(r"(?<![^\W_])(?:(?<![@.])|(?<=(?<![\w.])(?-i:[A-Z])\.))(?:" + _alternanza(parti, ind.rango_noti)
                        + r")(?![^\W_])", re.I)
        return rx, indice, candidate

    def _piva_ferme(self, testo: str, schemi: list, aziende: list) -> list:
        """Partite IVA delle denominazioni intoccabili («Villa dei Fiori S.r.l., P.IVA …»): restano vere, qui e in ogni
        altro documento. Una partita IVA già sostituita in passato tiene il suo finto (stesso vero, stesso finto)."""
        piva = [s for s in schemi if s.tipo == "PIVA"]
        if not piva or (self._rx_intoccabili is None and not self.piva_ferme):
            return []
        zone = [(m.start(), m.end()) for m in self._rx_intoccabili.finditer(testo)] if self._rx_intoccabili is not None else []
        altre = [x.inizio for x in aziende] + [s.inizio for s in piva]

        def vicina(s) -> bool:
            for a, b in zone:
                # subito dopo la denominazione (forma, sede, «C.F. e P.IVA»), senza altre società, persone o frasi in mezzo
                mezzo = testo[b:s.inizio]
                if (b <= s.inizio <= b + 120 and not any(b <= x < s.inizio for x in altre)
                        and not re.search(r"\n[ \t]*\n|[.;!?][ \t]+[A-Z]", mezzo) and not R.RE_TITOLO.search(mezzo)
                        and not re.search(r"(?i)\b(?:persona|rappresentat|titolare|ditta|socio|amministrat|tramite|nonch[eé])", mezzo)):
                    return True
                # subito prima, separata solo da segni («P.IVA 01234560652 - Villa dei Fiori»)
                if s.fine <= a and re.fullmatch(r"[\s,;:()\[\]|/\-–]*", testo[s.fine:a]):
                    return True
            return False

        out = []
        for s in piva:
            c = canon("PIVA", s.testo)
            if f"PIVA|{c}" in self.valori:
                continue
            if c not in self.piva_ferme:
                if not vicina(s):
                    continue
                self.piva_ferme.add(c)
                self._toccata()
            out.append((s.inizio, s.fine))
        return out

    def _trova_ragioni(self, testo: str) -> list:
        """Occorrenze delle ragioni sociali già viste: (inizio, fine, chiave, fine del nome). Maiuscole e minuscole,
        a capo fra le parole, con o senza forma societaria; abbreviate («Ediltecnica G. srl») solo con la forma."""
        ind = self._indice_ragioni
        if ind is None:
            ind = self._indice_ragioni = [0, {}, {}]  # voci indicizzate, prima parola -> chiavi, chiave -> regex
        if ind[0] != len(self.ragioni):  # solo le voci nuove (la mappa di un archivio ne ha migliaia)
            for k in itertools.islice(self.ragioni, ind[0], None):
                ind[1].setdefault(norm(self.ragioni[k]["n"].split()[0]), []).append(k)
            ind[0] = len(self.ragioni)
        primo, compilate, out = ind[1], ind[2], []
        for m in _RE_PAROLA_RAGIONE.finditer(testo):
            for k in primo.get(norm(m.group(0)), ()):
                if k not in compilate:  # la regex si prepara la prima volta che serve
                    compilate[k] = _regex_ragione(self.ragioni[k]["n"])
                rx, corta = compilate[k]
                x = rx.match(testo, m.start())
                if x and (x.group("forma") or _chiave_ragione(x.group("nome")) in (k, corta)):
                    out.append((x.start(), x.end(), k, x.end("nome")))
        return out

    def _zone_aziende(self, testo: str, schemi: list, fermi: list, aziende: list) -> list:
        """Registra le ragioni sociali del testo (con la partita IVA che le segue) e ne restituisce le zone:
        (inizio, fine, chiave, fine del nome)."""
        aziende = [x for x in aziende if not any(a < x.fine and x.inizio < b for a, b in fermi)]
        piva = sorted((s for s in schemi if s.tipo == "PIVA"), key=lambda s: s.inizio)

        def piva_dopo(x):
            limite = min([x.fine + 160] + [y.inizio for y in aziende if y.inizio >= x.fine])
            return next((s for s in piva if x.fine <= s.inizio < limite), None)

        for x in aziende:
            k = _chiave_ragione(x.meta["nome"])
            if k not in self.ragioni:
                if not _ragione_registrabile(x.meta["nome"]):
                    continue
                self.ragioni[k] = {"n": re.sub(r"\s+", " ", x.meta["nome"].strip()), "p": [],
                                   "s": int(_nomina_persona(x.meta["nome"], x.meta["forma"]))}
                self._toccata()
            p = piva_dopo(x)
            if p is not None and canon("PIVA", p.testo) not in self.ragioni[k]["p"]:
                self.ragioni[k]["p"].append(canon("PIVA", p.testo))
                self._toccata()
        if not self.ragioni:
            return []
        zone, occupati = [], Intervalli()
        for a, b, k, nf in sorted(self._trova_ragioni(testo), key=lambda z: (z[0], -z[1])):
            if occupati.libero(a, b) and not any(x < b and a < y for x, y in fermi):
                occupati.aggiungi(a, b)
                zone.append((a, b, k, nf))
        # un altro nome davanti alla stessa partita IVA («GIORDANO s.r.l. - P.IVA …»): è la stessa società
        per_piva = None
        for x in aziende:
            p = piva_dopo(x) if occupati.libero(x.inizio, x.fine) else None
            if p is not None:
                if per_piva is None:
                    per_piva = {c: k for k, v in self.ragioni.items() for c in v.get("p", ())}
                k = per_piva.get(canon("PIVA", p.testo))
                if k is not None:
                    occupati.aggiungi(x.inizio, x.fine)
                    zone.append((x.inizio, x.fine, k, x.meta["nome_fine"]))
        return zone

    def _fermi(self, testo: str) -> list:
        """Intervalli del testo occupati dalle denominazioni intoccabili della configurazione."""
        rx = self._rx_intoccabili
        out = [(m.start(), m.end()) for m in rx.finditer(testo)] if rx is not None else []
        for rx in self._rx_schemi_intoccabili:
            out += [(m.start(), m.end()) for m in rx.finditer(testo) if m.end() > m.start()]
        if "⟦" in testo:  # segnaposti già scritti nel testo («⟦S1000⟧»): le cifre non sono un codice da cambiare
            out += [(m.start(), m.end()) for m in RE_SEGNAPOSTO.finditer(testo)]
        # di serie: abbreviazioni, riferimenti di legge e citazioni di giurisprudenza (dati pubblici, mai finti)
        if self._zone_giu[0] != testo:
            self._zone_giu = (testo, GIU.zone(testo, self.cause_nostre))
        ferme, date = self._celle_di(testo)
        return out + self._zone_giu[1] + ferme + date + self._zone_atti(testo) + self._zone_mediche(testo)

    def _zone_mediche(self, testo: str) -> list:
        """Eponimi, farmaci con la dose, valori e codici clinici (medicina.py), da lasciare veri; non con
        sanitari="sostituisci". Una zona con dentro una persona già nota alla sessione (un cognome che non è un eponimo né
        una parola clinica) non vale: nel dubbio la persona. L'ultimo testo resta in memoria."""
        if self.config.sanitari == "sostituisci":
            return []
        t, valore = getattr(self, "_ultime_zone_mediche", (None, []))
        if t != testo:
            valore = []
            for a, b in MED.zone(testo, R.NOMI, R.COGNOMI):
                persona = False
                for w in re.findall(r"[^\W\d_]+(?:['’][^\W\d_]+)?", testo[a:b]):
                    k = norm(w)
                    u = self.unita.get(k)
                    if (u and u.get("ruolo") and k not in MED.EPONIMI_TUTTI and not MED.parola_medica(w)
                            and not self._debole(k)):
                        persona = True
                        break
                if not persona:
                    valore.append((a, b))
            self._ultime_zone_mediche = (testo, valore)
        return valore

    def _celle_di(self, testo: str) -> tuple[list, list]:
        """Celle numeriche, riferimenti di cella e numeri di documento (da non toccare) e celle di sola data di un testo
        tabellare, e riferimenti di cella anche fuori dalle tabelle (vedi tabelle.py)."""
        if self._celle[0] != testo:
            self._celle = (testo, *TAB.celle_ferme(testo))
        return self._celle[1], self._celle[2]

    def _zone_atti(self, testo: str) -> list:
        """Numeri degli atti (sempre) e, con atti_pubblici, enti con il loro luogo: da lasciare veri (l'ultimo testo
        resta in memoria)."""
        t, valore, _ = getattr(self, "_ultime_zone_atti", (None, [], set()))
        if t != testo:
            numeri = R.numeri_atti(testo)
            valore = numeri
            if self.config.atti_pubblici:
                valore = R.enti_pubblici(testo) + numeri + R.strutture_sanitarie(testo)
            self._ultime_zone_atti = (testo, valore, set(numeri))
        return valore

    def _debole(self, k: str) -> int:
        """Quanto vale da sola un'unità già in mappa: 0 un nome come gli altri; 2 una parola della lingua o del lessico
        degli atti («sentenza», «cassazione») entrata in mappa come cognome: si sostituisce solo dove un titolo o un
        nome di battesimo dice che è una persona; 1 una parola corta fuori da ogni elenco («com»): scritta tutta in
        maiuscolo è una sigla, e vale la stessa regola. Si decide sulla parola, così vale anche per le sessioni
        salvate prima di questa regola."""
        d = self._deboli.get(k)
        if d is None:
            d = 0
            if " " not in k and "-" not in k:
                if R.parola_debole(k) or k in GIU.ABBREVIAZIONI:
                    d = 2
                elif len(k) <= 4 and k not in R.NOMI and k not in R.COGNOMI:
                    d = 1
            self._deboli[k] = d
        return d

    def _contesto_di_persona(self, testo: str, a: int, b: int) -> bool:
        """Un titolo prima («il dott. Sentenza») o un nome di battesimo accanto («Sentenza Mario», «Anna COM»)."""
        if R.RE_TITOLO.search(testo[max(0, a - 14):a]) or R.RE_STUDIO_PRIMA.search(testo[max(0, a - 80):a]):
            return True  # anche «Studio Associato Verdi»
        vicine =[re.match(r",?[ \t]([^\W\d_]+)", testo[b:b + 40]),  # anche «Verdi, Anna» degli elenchi
                  re.search(r"([^\W\d_]+)[ \t]$", testo[max(0, a - 40):a])]
        giorno = norm(testo[a:b]) in R._GIORNI_NOMI  # «Domenica Esposito», «Sabato Righetti»: basta il cognome accanto
        if giorno and re.search(r"(?i)(?:nome|nominativo|paziente)[ \t]*[:\t][ \t]*$", testo[max(0, a - 20):a]):
            return True  # «NOME\tDOMENICA»
        for m in vicine:
            if m and m.group(1)[:1].isupper():
                n = norm(m.group(1))
                u = self.unita.get(n)
                if (n in R.NOMI and not R.parola_debole(n)) or (u and u["ruolo"] == "nome" and not self._debole(n)):
                    return True
                if giorno and ((n in R.COGNOMI and not R.parola_debole(n)) or (u and u["ruolo"] == "cognome" and not self._debole(n))):
                    return True
        return False

    def _occorrenza_parola(self, testo: str, a: int, b: int, k: str, w: str) -> bool:
        """L'occorrenza `w` (in testo[a:b]) della voce nota `k` è la parola della lingua e non la persona: una parola
        comune entrata in mappa senza un titolo, un nome o un'iniziale accanto («La Cassazione rigetta», «il Sole 24
        Ore»), o un nome che è anche una parola dentro una formula («In Fede», «Buon Natale»). Vale per la sostituzione
        e per il controllo delle fughe, che non devono dire cose diverse."""
        d = self._debole(k)
        if (d and (d == 2 or (w.isupper() and len(w) > 1)) and not self._contesto_di_persona(testo, a, b)
                and not (k in R.COGNOMI and not w.islower() and _iniziale_accanto(testo, a, b))
                and not (self.unita[k].get("ruolo") == "cognome" and _mese_cognome_nel_testo(testo, a, b, k, w))):
            return True
        return (self.unita[k].get("ruolo") == "nome" and k in dati.NOMI_PAROLA
                and R._precedente(testo, a) in _FORMULE_NOME_PAROLA
                and not self._contesto_di_persona(testo, a, b) and not self._cognome_accanto(testo, b))

    def _cognome_vicino(self, testo: str, a: int, b: int) -> bool:
        """Subito prima o subito dopo c'è un cognome noto alla sessione o degli elenchi curati («MELIS NELLO»)."""
        if self._cognome_accanto(testo, b):
            return True
        x = re.search(r"([^\W\d_][\w'’]*)[ \t]+$", testo[max(0, a - 40):a])
        if not x or not x.group(1)[:1].isupper():
            return False
        n = norm(x.group(1))
        u = self.unita.get(n)
        return n in R.COGNOMI_BASE or bool(u and u.get("ruolo") == "cognome")

    def _cognome_accanto(self, testo: str, b: int) -> bool:
        """Dopo il nome viene un cognome noto alla sessione o degli elenchi curati («Fede Gallo»)."""
        x = re.match(r"[ \t]+([^\W\d_]+)", testo[b:b + 40])
        if not x:
            return False
        n = norm(x.group(1))
        u = self.unita.get(n)
        return n in R.COGNOMI_BASE or bool(u and u.get("ruolo") == "cognome")

    def _coppia_minuscola(self, testo: str, a: int, b: int, k: str, finti: bool = False) -> bool:
        """«mario rossi»: in minuscolo vale solo accanto all'altra metà nota della persona (nome con cognome), scritta in
        minuscolo o no («mario ROSSI», «Mario rossi»). Con `finti`, nel ripristino: accanto all'alias dell'altra metà
        (prima «domenico iovine» usciva «saverio bonetti», non tornava e diventava un segnaposto)."""
        ruolo = self.unita[k].get("ruolo")
        dopo = re.match(r"[ \t]+([^\W\d_]+)", testo[b:b + 40])
        prima = re.search(r"([^\W\d_]+)[ \t]+$", testo[max(0, a - 40):a])
        for x in (dopo, prima):
            if x:
                n2 = norm(x.group(1))
                u2 = self.unita.get(self.unita_finte.get(n2, "")) if finti else self.unita.get(n2)
                if u2 and u2.get("ruolo") and u2.get("ruolo") != ruolo:
                    if not finti and k in _parole_minuscole() and n2 in _parole_minuscole():
                        continue  # «il vino rosa costa poco»: due parole della lingua, non la sig.ra Rosa Costa
                    return True
        return False

    def _occorrenze_note(self, testo: str) -> list:
        rx, indice, candidate = self._schema_noti(testo)
        out = []
        fermi = Zone(self._fermi(testo)) if rx is not None else None
        for m in (rx.finditer(testo) if rx is not None else ()):
            tipo, k = indice[m.lastgroup]
            w = m.group(0)
            if fermi.tocca(m.start(), m.end()):
                continue
            if testo[m.start() - 1:m.start()] == "." and m.start() > 0 and (
                    tipo != "COGNOME" or testo[m.end():m.end() + 1] == "@"):
                continue  # «M.Rossi» (anche «M.Rossi.pdf») è l'iniziale attaccata al cognome noto; «M.Roma», «M.Rossi@…» no
            if tipo == "COGNOME" and " " in w and _preposizione_davanti(w):
                # noto il notaio «Da Desiderio», ma in «bonifico da DESIDERIO NICOLA» «da» è la preposizione: vale
                # solo quel che segue, se è noto anche da solo
                m = rx.match(testo, m.start() + w.index(" ") + 1)
                if m is None:
                    continue
                tipo, k = indice[m.lastgroup]
                w = m.group(0)
            if tipo in ("NOME", "COGNOME", "CITTA", "VIA", "AZIENDA") and w.islower():
                nel_file = "_" in (testo[m.start() - 1:m.start()] + testo[m.end():m.end() + 1])  # «rossi_mario.pdf»
                if tipo in ("NOME", "COGNOME") and not self.unita[k].get("min") and self._min_sicuro(k, self.unita[k]["f"]):
                    self.unita[k]["min"] = True  # voce di una mappa salvata prima: vale come quelle nuove
                    self._toccata()
                if not (tipo in ("NOME", "COGNOME") and (self.unita[k].get("min") or nel_file
                                                         or self._coppia_minuscola(testo, m.start(), m.end(), k))):
                    continue
            if (tipo in ("PRATICA", "DOCUMENTO", "CODICE", "NUMERO", "TARGA", "CAP") + TIPI_EN
                    and (testo[m.start() - 1:m.start()] in ("/", "-", ".") and m.start() > 0
                         or re.match(r"[/\-.]\w", testo[m.end():m.end() + 2]))):
                continue  # «07/2025» (pratica) dentro la data «01/07/2025»
            if tipo in ("NOME", "COGNOME"):
                if (k in GIU.PAROLE_FUNZIONE and not (k in _NOMI_FUNZIONE and w[:1].isupper()
                                                       and self._cognome_vicino(testo, m.start(), m.end()))
                        or GIU.abbreviazione_col_punto(testo, m.end(), w)):
                    continue  # «di», «del» entrati in mappa da soli: mai più sostituiti; «Cass.», «Pres.» neanche
                if re.match(r"['’](?!s(?![\w]))[a-zà-ÿ]", testo[m.end():m.end() + 3]):
                    continue  # «Com'è», «Dov'era»: una parola elisa non è il cognome noto «Com»
                mittente = (re.match(r"(?:[ \t]+[A-ZÀ-Ý][\w'’-]+){0,2}:", testo[m.end():m.end() + 60])
                            and _MITTENTE_CHAT.search(testo, max(0, m.start() - 30), m.start()))  # anche «Blessing Okonkwo:»
                if not mittente and tipo == "NOME" and w[:1].isupper():  # «senti Blessing Okonkwo»: seguito dal cognome noto
                    dopo = re.match(r"[ \t]([A-ZÀ-Ý][\w'’-]+)", testo[m.end():m.end() + 40])
                    prima = re.search(r"([A-ZÀ-Ý][\w'’-]+)[ \t]$", testo[max(0, m.start() - 40):m.start()])  # «Okonkwo Blessing»
                    mittente = any(x and self.unita.get(norm(x.group(1)), {}).get("ruolo") == "cognome" for x in (dopo, prima))
                if not mittente and self._occorrenza_parola(testo, m.start(), m.end(), k, w):
                    continue  # «La Cassazione rigetta», «In Fede»: la parola; ma «[08/10/24, 13:42] Blessing: ok» è la persona
                if R._GIORNO_MESE_BREVE.fullmatch(w) and (R._DATA_ACCANTO.match(testo, m.end())
                                                         or re.search(r"(?<![\d.,/])\d{1,2}[ \t]$", testo[max(0, m.start() - 4):m.start()])):
                    continue  # il sig. Huang Jun è noto, ma «On Tue, 17 Jun 2025» resta una data
            prec = R._precedente(testo, m.start()) if tipo in ("NOME", "COGNOME") else ""
            if prec in _SANTI and self.config.modalita != "fuga" and not (prec == "s." and tipo == "COGNOME"):  # «S. Rossi» è un'iniziale
                continue
            if tipo == "COGNOME" and prec in _PREPOSIZIONI_LUOGO and k in dati.LUOGHI_IT and not _nome_dopo(testo, m.end(), w):
                continue  # il sig. Ferrara è noto, ma «nato a Ferrara», «per Ferrara» restano la città (non «DI FASANO ANNA»)
            if (tipo == "COGNOME" and k in dati.COGNOMI_PAROLA and R._denominazione(testo, m.end())
                    and not R.RE_TITOLO.search(testo[max(0, m.start() - 14):m.start()])):
                continue  # «Villa dei Fiori» resta una struttura anche se la sessione conosce un sig. Villa
            if tipo in ("NOME", "COGNOME"):
                nuovo = self._forma_finta(self.unita[k], w, self.unita[k]["f"], True)
                out.append(R.Span(m.start(), m.end(), tipo, w, 1.0, {"nuovo": nuovo}))
            elif tipo == "CITTA":
                if GIU.locuzione_latina(k.split("|", 1)[1]):
                    continue  # «Pro» entrato in una mappa come città (prima di questa regola): «Pro forma» resta
                out.append(R.Span(m.start(), m.end(), tipo, w, 1.0, {"nuovo": self._forma_finta(self.valori[k], w, self.valori[k]["f"], False)}))
            elif tipo == "SANITARIO" and self.config.sanitari != "sostituisci":
                continue
            elif (tipo == "VIA" and " " not in w.strip()
                  and re.match(r"[^\n]{0,40}?(?<![\w])(?i:s\.?\s?r\.?\s?l|s\.?\s?p\.?\s?a|s\.?\s?n\.?\s?c|s\.?\s?a\.?\s?s)\.?(?![\w])",
                               testo[m.end():m.end() + 50])
                  and not re.search(rf"(?i)(?<![\w])(?:{R._VIA})[ \t]+$", testo[max(0, m.start() - 20):m.start()])):
                continue  # nota «VIA INDUSTRIALE», ma «Lavanderia Industriale Aurora S.r.l.» è un aggettivo, non la via
            elif tipo == "VIA" and _via_pubblica(self.valori[k]["r"]) and not _contesto_via(testo, m.start(), m.end()):
                continue  # «via Roma 12» nota: «Roma, 12 marzo», «nato a Roma», «come scrisse Dante» restano parole
            elif tipo in ("PRATICA", "DOCUMENTO", "CODICE", "NUMERO", "TARGA", "CAP") + TIPI_EN:
                f = self.valori[k]["f"]
                out.append(R.Span(m.start(), m.end(), tipo, w, 1.0, {"nuovo": G.stampo(w, canon(tipo, f)) if tipo != "PRATICA" else f}))
            else:
                out.append(R.Span(m.start(), m.end(), tipo, w, 1.0, {"nuovo": applica_caso(w, self.valori[k]["f"])}))
        # Iniziali: «M. Rossi», «Rossi M.»
        # (non accanto a una parola comune finita in mappa: «SENTENZA N. 3», «Cassazione D.lgs.»)
        # i cognomi che sono anche parole («Verdi», «Ferro») valgono solo con la maiuscola: «L. Verdi», non «verdi»
        cognomi = [(sup, bool(self._debole(k))) for _, sup, tipo, k in candidate
                   if tipo == "COGNOME" and (not self._debole(k) or (k in R.COGNOMI and " " not in sup))]  # già dal più lungo
        if cognomi:
            alt = "|".join(rf"(?-i:{re.escape(sup[:1].upper() + sup[1:].lower())}|{re.escape(sup.upper())})" if debole
                           else r"\s+".join(re.escape(w) for w in sup.split()) for sup, debole in cognomi)
            for m in _iniziali(re.finditer(rf"(?:(?<![\w.])|(?<=(?<![\w.])[A-Z]\.)|(?<=(?<![\w.])[A-Z]\. ))((?-i:[A-Z]))\.\s?(?=(?:{alt})(?![\w]))|(?<![\w.])((?-i:[A-Z]))\.(?=\s?[A-Z]\.\s?(?:{alt})(?![\w]))", testo, re.I)):
                cg = re.match(rf"(?:{alt})", testo[m.cognome:], re.I).group(0)
                ini = self._iniziale(m.group(1), cg)
                if ini:
                    out.append(R.Span(m.start(1), m.end(1), "INIZIALE", m.group(1), 1.0, {"nuovo": ini}))
            for m in re.finditer(rf"(?<![\w])(?:{alt}),?[ \t]((?-i:[A-Z]))\.(?![\w])", testo, re.I):  # «Rossi M.», «Rossi, M.»
                cg = re.match(rf"(?:{alt})", testo[m.start():], re.I).group(0)
                ini = self._iniziale(m.group(1), cg)
                if ini:
                    out.append(R.Span(m.start(1), m.end(1), "INIZIALE", m.group(1), 1.0, {"nuovo": ini}))
        return out

    def _iniziale(self, lettera: str, cognome_reale: str) -> str | None:
        """Iniziale finta per «M. Rossi»: una corrispondenza lettera↔lettera per famiglia, sempre reversibile.
        Se nessuna persona nota ha quell'iniziale, si sceglie comunque una lettera libera della famiglia."""
        cg = re.sub(r"\s+", " ", norm(cognome_reale))
        L = lettera.upper()
        chiave = f"{cg}|{L}"
        if chiave not in self.iniziali:
            usate = {v for k, v in self.iniziali.items() if k.startswith(cg + "|")}
            libere = [c for c in "ABCDEFGILMNOPRSTV" if c not in usate and c != L] or [c for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" if c not in usate]
            if not libere:
                return None
            self.iniziali[chiave] = self._rng.choice(libere)
            self._toccata()
        f = self.iniziali[chiave]
        return f if lettera.isupper() else f.lower()

    def _finti_presenti(self, testo: str) -> list:
        """Alias della sessione che compaiono, maiuscoli, nel testo originale."""
        trovati = []
        ind = self._indici()
        voci = ind.finti.voci
        alias = [voci[i] for i in ind.finti.candidati(self._impronta(testo)) if voci[i][2] == "UNITA"]
        for _, f, _, _ in sorted(alias, key=lambda v: v[0][2]):  # nell'ordine in cui gli alias sono nati
            if re.search(rf"(?<![\w]){re.escape(f)}(?![\w])", testo):
                trovati.append(f)
        return trovati

    def controlla_fughe(self, originale: str, uscita: str, rilevati: list | None = None) -> list:
        """Tipi dei dati originali (noti alla sessione o appena rilevati) ancora presenti nel testo d'uscita."""
        fughe = []
        piatto = re.sub(r"[\s\-.]", "", uscita).upper()
        for tipo, val in rilevati or []:
            c = re.sub(r"[\s\-.]", "", val).upper()
            if len(c) >= 6 and c in piatto:
                fughe.append(tipo)
        ind = self._indici()
        if ind.fughe:  # le forme «appiattite» dei due testi si calcolano una volta sola, e solo se servono
            forme_u = (piatto, uscita.lower(), re.sub(r"\D", "", uscita))
            forme_o = [None, None, None]
            for tipo, c, classe in ind.fughe:
                if c in forme_u[classe]:
                    if forme_o[classe] is None:
                        forme_o[classe] = (re.sub(r"[\s\-.]", "", originale).upper() if classe == 0 else
                                           originale.lower() if classe == 1 else re.sub(r"\D", "", originale))
                    if c in forme_o[classe]:
                        fughe.append(tipo)
        voci = ind.noti.voci
        nomi = [voci[i] for i in ind.noti.candidati(self._impronta(uscita)) if voci[i][0][1] == 0]
        for _, _, _, n in sorted(nomi, key=lambda v: v[0][2]):  # solo i nomi che possono comparire, nell'ordine di prima
            u = self.unita[n]
            _corpo = schema_flessibile(u["r"])  # fuori dalla f-string: compatibile con Python 3.11
            pat = rf"(?<![\w]){_corpo}(?![\w])"
            for m in re.finditer(pat, uscita, re.I):
                if (m.group(0).islower() or R._precedente(uscita, m.start()) in _SANTI
                        or self._occorrenza_parola(uscita, m.start(), m.end(), n, m.group(0))):
                    continue  # lasciata di proposito: è la parola, non la persona
                if re.search(pat, originale, re.I):
                    fughe.append("PERSONA")
                    break
        return fughe

    def verifica_uscita(self, testo: str, valori: bool = False) -> dict:
        """Controllo a posteriori di un testo GIÀ pseudonimizzato, senza l'originale: ogni IBAN, codice fiscale, partita
        IVA, email, telefono e indirizzo (via con civico, CAP con città) del testo, nelle grafie che i riconoscitori
        conoscono, è «finto» (un finto della mappa), «vero_rimasto» (un valore vero della mappa: una fuga) o
        «sconosciuto» (né l'uno né l'altro: un dato mai visto da Sosia o un dato pubblico). I valori veri della mappa si
        cercano anche «appiattiti» (spazi, punti, trattini e a capo tolti: un IBAN spezzato su due righe), anche dove i
        riconoscitori non li vedono. La sessione non cambia.

        Restituisce {tipo: {classe: numero}}; con `valori=True` {tipo: {classe: [testi trovati]}}: solo per testi
        inventati (prove), perché i valori veri finirebbero a schermo o in un registro."""
        uscita = {t: {c: [] for c in _CLASSI_VERIFICA} for t in _TIPI_VERIFICA}
        trovati = [s for s in R.trova_schemi(testo) if s.tipo in _TIPI_VERIFICA or s.tipo == "CAP_CITTA"]
        if any(s.tipo == "TELEFONO" and s.confidenza < 0.95 for s in trovati):  # «05/06/1970» è una data, come per Sosia
            date = trova_date(testo, self.oggi_reale.year, True, self.convenzione, oggi=self.oggi_reale)
            trovati = [s for s in trovati if not (s.tipo == "TELEFONO" and s.confidenza < 0.95
                                                  and any(d.inizio < s.fine and s.inizio < d.fine for d in date))]
        scelti = R.arbitra(trovati)
        veri_da_schemi: dict = {}
        for s in scelti:
            tipo = "INDIRIZZO" if s.tipo == "CAP_CITTA" else s.tipo
            chiavi = self._chiavi_verifica(s)
            vera = next((k for k in chiavi if k in self.valori), None)
            # Un testo che è insieme un vero e un finto della mappa (il finto di Afragola è «Avellino», e Avellino è
            # anche la città vera di un altro documento) è con ogni probabilità il finto: Sosia sostituisce sempre il
            # vero con il suo finto, mai con sé stesso.
            if vera is not None and not any(k in self.valori_finti for k in chiavi):
                classe = "vero_rimasto"
                veri_da_schemi[vera] = veri_da_schemi.get(vera, 0) + 1
            elif vera is not None or any(k in self.valori_finti for k in chiavi):
                classe = "finto"
            else:
                classe = "sconosciuto"
            uscita[tipo][classe].append(s.testo)
        # i valori veri della mappa anche dove i riconoscitori non arrivano (spezzati su due righe, puntati, attaccati)
        ind = self._indici()
        piatto = cifre = senza_spazi = gruppi = None
        testo = re.sub(r"\[\[pagina \d+\]\]", "", testo)  # «IT60 X054\n[[pagina 2]]\n2811…» è un IBAN solo
        for tipo, c, _ in ind.fughe:
            if tipo not in _TIPI_VERIFICA:
                continue
            k = f"{tipo}|{c}"
            if k in self.valori_finti:
                continue  # è anche un finto (vedi sopra)
            if tipo == "EMAIL":
                if senza_spazi is None:
                    senza_spazi = re.sub(r"\s", "", testo).lower()
                if c not in senza_spazi:
                    continue
                pat = r"\s*".join(re.escape(x) for x in c)
                trovati = re.findall(rf"(?<![\w.+-]){pat}(?![\w-])", testo, re.I)
            elif tipo == "TELEFONO":
                if cifre is None:
                    cifre = re.sub(r"\D", "", testo)
                if c not in cifre:
                    continue
                if gruppi is None:  # numeri fatti di gruppi di cifre («081 / 123 45 67», «+39 333.123.4567»)
                    # le date non sono telefoni: «02/03/2021» ha le cifre di «02 0320 21», ma resta vera di proposito
                    senza_date = _RE_DATA_VERIFICA.sub(lambda m: " " * len(m.group(0)), testo)
                    gruppi = re.findall(r"\+?\d(?:[\d \t.\-/()]|\n(?=\d))*\d", senza_date)
                trovati = [g for g in gruppi if _telefono_in(g, c)]
            else:
                if piatto is None:
                    piatto = re.sub(r"[\s\-.]", "", testo).upper()
                if c not in piatto:
                    continue
                # spezzato da spazi, punti, trattini o a capo, ma non dentro un numero o un codice più lungo
                # («123.123456789031» non contiene la partita IVA «12345678903»)
                pat = r"[\s.\-]*".join(re.escape(x) for x in c)
                trovati = [c] * len(re.findall(rf"(?<![0-9A-Za-z])(?<![0-9][.,]){pat}(?![0-9A-Za-z])", testo, re.I))
            extra = len(trovati) - veri_da_schemi.get(k, 0)
            if extra > 0:
                uscita[tipo]["vero_rimasto"].extend(trovati[:extra])
        if valori:
            return uscita
        return {t: {c: len(v) for c, v in d.items()} for t, d in uscita.items()}

    @staticmethod
    def _chiavi_verifica(s: R.Span) -> list:
        """Chiavi della mappa sotto cui può stare il testo di un dato trovato da verifica_uscita."""
        if s.tipo == "INDIRIZZO":
            return [f"VIA|{canon('VIA', s.meta['via'])}"]
        if s.tipo == "CAP_CITTA":
            return [f"CITTA|{canon('CITTA', s.meta['citta'])}"]
        if s.tipo == "EMAIL":  # «nome.cognome @pec.it», «nome.cognome@\npec.it», «nome(at)dominio.it»
            return [f"EMAIL|{canon('EMAIL', R.email_ricomposta(s.testo))}"]
        c = canon(s.tipo, s.testo)
        chiavi = [f"{s.tipo}|{c}"]
        if s.tipo == "CF":  # «BLLMRC7OA01H7O3I»: anche la lettura pulita
            pulito = V.cf_da_ocr(c, valido=False)
            if pulito and pulito != c:
                chiavi.append(f"CF|{pulito}")
        # lo stesso numero può essere entrato in mappa con un altro tipo («082 - 58967340» preso per un codice, una
        # partita IVA letta come telefono): si guarda anche lì, solo per i numeri lunghi
        if len(re.sub(r"\D", "", s.testo)) >= 8:
            for t in _TIPI_NUMERICI:
                if t != s.tipo:
                    k = f"{t}|{canon(t, s.testo)}"
                    if k not in chiavi and len(k) > len(t) + 6:
                        chiavi.append(k)
        return chiavi

    # ------------------------------------------------------------------ ripristino
    def _schema_finti(self, testo: str, ind: _Indici):
        """Schema degli alias e dei valori finti, compilato con le sole voci che possono comparire in `testo`."""
        voci = ind.finti.voci
        indice, parti = {}, []
        for i, (_, sup, tipo, k) in enumerate(voci[j] for j in ind.finti.per_schema(self._impronta(testo))):
            pat = r"\s+".join(re.escape(w) for w in sup.split())
            if tipo in _TIPI_A_CARATTERI:  # il modello può rimettere o togliere spazi e trattini
                pat = r"[\s\-./]?".join(re.escape(c) for c in sup)
            if tipo == "VIA" and self.valori[k].get("en"):
                pat = r"(?:(?P<pc{0}>\d{{1,6}}[A-Za-z]?)[ \t]+(?:(?:N|S|E|W|NE|NW|SE|SW|North|South|East|West)\.?[ \t]+)?)?".format(i) + pat
            if tipo == "VIA":
                pat += r"(?:(?P<sc{0}>,?\s*(?:n\.\s?|n°\s?|nr\.?\s?|civ\.?\s?)?)(?P<cv{0}>\d{{1,4}}(?:\s?/\s?[A-Za-z0-9]{{1,3}}|[A-Za-z](?![A-Za-z]))?))?".format(i)
            if tipo == "CITTA":
                pat = r"(?:(?P<cp{0}>\d{{5}})[ \t]*[-–]?[ \t]*)?".format(i) + f"(?P<nm{i}>{pat})" + (r"(?:[ \t]*\((?P<pv{0}>[A-Z]{{2}})\)|,?[ \t]+(?P<st{0}>[A-Z]{{2}}|" + _NOMI_STATI + r")(?![\w]))?").format(i)
            parti.append((sup[:1], tipo == "CITTA" or (tipo == "VIA" and bool(self.valori[k].get("en"))), f"(?P<g{i}>{pat})"))
            indice[f"g{i}"] = (tipo, k, i)
        if not parti:
            return None, indice
        return re.compile(r"(?<![^\W_])(?:" + _alternanza(parti, ind.rango_finti) + r")(?![^\W_])", re.I), indice

    def ripristina(self, testo: str, contesto_anno: int | None = None, controllo: bool = False) -> Esito:
        self._controlla_scadenza()
        spans: list[R.Span] = []
        incerti: list[dict] = []
        dritti, curvi = "'" in testo, "’" in testo
        self._apostrofo_ritorno = "’" if curvi and not dritti else "'" if dritti and not curvi else None
        for m in RE_SEGNAPOSTO.finditer(testo):
            if m.group(0) in self.segnaposti:
                spans.append(R.Span(m.start(), m.end(), "CALCOLO", m.group(0), 1.0, {"nuovo": self.segnaposti[m.group(0)]}))
        # a) schemi con controllo: si normalizza e si cerca il finto
        schemi = R.trova_schemi(testo, "bilanciata", sanitari=False, solo_ritorno=True)
        if self.inglese:
            schemi += EN.trova_schemi_en(testo)
        else:
            schemi += EN.trova_telefoni_esteri(testo)
        for s in schemi:
            if s.tipo not in _TIPI_RITORNO:
                continue
            k = self.valori_finti.get(f"{s.tipo}|{canon(s.tipo, s.testo)}")
            if not k and s.tipo == "PRATICA" and s.testo.isdigit():  # «r.g. 4873 / 2019»: il numero ha il finto di un CODICE
                k = self.valori_finti.get(f"CODICE|{s.testo}")
            if k:
                reale = self.valori[k]["r"]
                if s.tipo == "TELEFONO":
                    naz_r = canon("TELEFONO", reale)
                    cifre = re.sub(r"\D", "", s.testo)
                    nuovo = G.stampo(s.testo, cifre[: len(cifre) - len(naz_r)] + naz_r)  # anche con la «I» dell'OCR
                elif s.tipo == "PIVA":
                    p = re.match(r"IT\s?", s.testo, re.I).group(0) if s.testo.upper().startswith("IT") else ""
                    nuovo = p + G.stampo(s.testo[len(p):], canon("PIVA", reale))
                else:
                    nuovo = G.stampo(s.testo, canon(s.tipo, reale)) if s.tipo != "PRATICA" else reale
                    esatto = re.sub(r"[\s\-./]", "", reale)
                    if s.tipo == "CF" and not (esatto.isupper() or esatto.islower()) and len(esatto) == len(canon("CF", s.testo)):
                        it = iter(esatto)  # «BLLMRC70A0lH703I» letto dalla scansione: torna con la sua l minuscola
                        nuovo = "".join(next(it) if c.isalnum() else c for c in s.testo)
                    if s.tipo == "PRATICA" and _stessi_separatori(s.testo, reale):  # «AB 614 / 2020» → «AB 123 / 2020»
                        nuovo = G.stampo(s.testo, re.sub(r"[^0-9A-Za-z]", "", reale))
                spans.append(R.Span(s.inizio, s.fine, s.tipo, s.testo, 1.0, {"nuovo": nuovo}))
            elif not controllo and s.tipo in ("CF", "IBAN", "CARTA", "PIVA", "TELEFONO", "SSN", "NHS", "NINO", "ROUTING"):
                c = canon(s.tipo, s.testo)
                if self._indici().simile_finto(s.tipo, c):
                    incerti.append({"testo": s.testo, "inizio": s.inizio, "fine": s.fine,
                                    "motivo": f"{s.tipo} simile a un dato finto ma non identico: non ripristinato"})
        # b) alias e valori finti esatti
        ind = self._indici()
        if ind.finti.voci:
            rx, indice = self._schema_finti(testo, ind)
            for m in (rx.finditer(testo) if rx is not None else ()):
                tipo, k, i = indice[m.lastgroup]
                w = m.group(0)
                if tipo in ("PRATICA", "CODICE", "NUMERO", "DOCUMENTO") and (
                        re.search(r"\d[/\-.]$", testo[max(0, m.start() - 2):m.start()])
                        or re.match(r"[/\-.]\d", testo[m.end():m.end() + 2])):
                    continue  # «03/11/2024»: il finto «11/2024» di una pratica non si ripristina dentro una data
                if tipo == "UNITA":
                    if (w.islower() and not self.unita[k]["f"].islower() and not self.unita[k].get("min")
                            and not self._coppia_minuscola(testo, m.start(), m.end(), k, finti=True)):
                        continue  # «sara'» (verbo) non è l'alias «Sara»; «sara bonetti» (nome e cognome finti) sì
                    spans.append(R.Span(m.start(), m.end(), "NOME", w, 1.0, {"nuovo": self._forma_vera(self.unita[k], w, True)}))
                elif tipo == "VIA":
                    v = self.valori[k]
                    via_txt = w
                    nuovo = None
                    cv = m.group(f"cv{i}")
                    if cv and re.search(r"\t|   ", m.group(f"sc{i}")):
                        # «Via del Gelso<TAB>102»: il numero è nella cella dopo, non è il civico (come all'andata)
                        via_txt = w[:m.start(f"sc{i}") - m.start()]
                        spans.append(R.Span(m.start(), m.start(f"sc{i}"), "VIA", via_txt, 1.0,
                                            {"nuovo": self._forma_vera(v, via_txt, False)}))
                        continue
                    if cv:
                        base_len = m.start(f"sc{i}") - m.start()
                        via_txt = w[:base_len]
                        civ_r = self.civici.get(f"{norm(v['f'])}|{cv}")
                        if civ_r is None:
                            incerti.append({"testo": w, "inizio": m.start(), "fine": m.end(),
                                            "motivo": "numero civico non presente nella mappa: lasciato com'è"})
                            civ_r = cv
                        nuovo = self._forma_vera(v, via_txt, False) + m.group(f"sc{i}") + civ_r
                    else:
                        nuovo = applica_caso(w, v["r"])
                    pc = m.group(f"pc{i}") if f"pc{i}" in rx.groupindex else None  # groupdict() costruiva migliaia di voci
                    if pc:  # civico prima della via (inglese): due pezzi, così un altro dato sul civico non fa perdere la via
                        civ_r = self.civici.get(f"{norm(v['f'])}|{pc}")
                        if civ_r is None:
                            incerti.append({"testo": w, "inizio": m.start(), "fine": m.end(),
                                            "motivo": "numero civico non presente nella mappa: lasciato com'è"})
                            civ_r = pc
                        resto = w[m.end(f"pc{i}") - m.start():]
                        nome_via = re.match(r"(\s+(?:(?:N|S|E|W|NE|NW|SE|SW|North|South|East|West)\.?\s+)?)(.*)", resto, re.S)
                        a_nome = m.end(f"pc{i}") + len(nome_via.group(1))
                        spans.append(R.Span(m.start(f"pc{i}"), m.end(f"pc{i}"), "CIVICO", pc, 1.0, {"nuovo": civ_r}))
                        spans.append(R.Span(a_nome, m.end(), "VIA", testo[a_nome:m.end()], 1.0,
                                            {"nuovo": self._forma_vera(v, nome_via.group(2), False)}))
                        continue
                    if not m.group(f"cv{i}"):
                        nuovo = self._forma_vera(v, w, False)
                    spans.append(R.Span(m.start(), m.end(), "VIA", w, 1.0, {"nuovo": nuovo}))
                elif tipo == "CITTA":
                    v = self.valori[k]
                    cp, pv = m.group(f"cp{i}"), m.group(f"pv{i}")
                    pezzi, inizio = [], m.start()
                    if cp and "\t" in testo[m.end(f"cp{i}"):m.start(f"nm{i}")]:
                        # «80121<TAB>Matera»: CAP e città in due celle, ognuna torna per conto suo (una cella numerica
                        # ferma non deve trascinare con sé la città)
                        cap_r = self.cap.get(f"{norm(v['f'])}|{cp}")
                        if cap_r is not None:
                            spans.append(R.Span(m.start(f"cp{i}"), m.end(f"cp{i}"), "CAP", cp, 1.0, {"nuovo": cap_r}))
                        inizio, cp = m.start(f"nm{i}"), None
                        w = testo[inizio:m.end()]
                    if cp:
                        cap_r = self.cap.get(f"{norm(v['f'])}|{cp}")
                        if cap_r is None:
                            incerti.append({"testo": cp, "inizio": m.start(f"cp{i}"), "fine": m.end(f"cp{i}"),
                                            "motivo": "CAP non presente nella mappa: lasciato com'è"})
                            cap_r = cp
                        pezzi.append((m.start(f"cp{i}"), m.end(f"cp{i}"), cap_r))
                    pezzi.append((m.start(f"nm{i}"), m.end(f"nm{i}"), self._forma_vera(v, m.group(f"nm{i}"), False)))
                    st = m.group(f"st{i}")
                    if st and st in v.get("stati", {}):
                        pezzi.append((m.start(f"st{i}"), m.end(f"st{i}"), v["stati"][st]))
                    elif st and v.get("rs") and st == v.get("fs"):
                        pezzi.append((m.start(f"st{i}"), m.end(f"st{i}"), v["rs"]))
                    if pv:
                        sig_r = v.get("rs") or next((c[1] for c in dati.COMUNI if norm(c[0]) == norm(v["r"])), pv)
                        pezzi.append((m.start(f"pv{i}"), m.end(f"pv{i}"), sig_r))
                    nuovo, cur = [], inizio
                    for a0, b0, t0 in pezzi:
                        nuovo += [testo[cur:a0], t0]
                        cur = b0
                    nuovo.append(testo[cur:m.end()])
                    spans.append(R.Span(inizio, m.end(), "CITTA", w, 1.0, {"nuovo": "".join(nuovo)}))
                elif tipo == "DOMINIO":
                    spans.append(R.Span(m.start(), m.end(), tipo, w, 1.0, {"nuovo": self.valori[k]["r"].lower()}))
                elif tipo in ("CODICE", "PRATICA") and _stessi_separatori(w, self.valori[k]["r"]):
                    # «9368 / 2021» per il finto «9368/2021»: torna «1234 / 2021», con gli spazi del testo
                    reale = re.sub(r"[^0-9A-Za-z]", "", self.valori[k]["r"])
                    spans.append(R.Span(m.start(), m.end(), tipo, w, 1.0, {"nuovo": G.stampo(w, reale)}))
                else:
                    r = self.valori[k]["r"]
                    nuovo = self.valori[k].get("forme", {}).get(w) or applica_caso(w, r)  # «Fausto.Ferrandi@…»
                    if (tipo in _TIPI_A_CARATTERI and re.search(r"\s", w) and not re.search(r"\s", r)
                            and re.sub(r"[^\W_]", "", r) == re.sub(r"[^\W_]|\s", "", w)
                            and len(re.sub(r"[\W_]", "", r)) == len(re.sub(r"[\W_]", "", w))):
                        nuovo = G.stampo(w, re.sub(r"[\W_]", "", r))  # «1123 / 2019»: torna con gli spazi come scritti
                    spans.append(R.Span(m.start(), m.end(), tipo, w, 1.0, {"nuovo": nuovo}))
            # Iniziali davanti o dopo un cognome finto
            cognomi_f = ind.cognomi_f
            if ind.cognomi_f_doppi or not SCELTA_VELOCE:
                presenti = list(cognomi_f.values())
            else:  # solo i cognomi finti che possono comparire nel testo, nell'ordine di prima
                presenti = [cognomi_f[ind.ind_cognomi_f.voci[i][1]] for i in ind.ind_cognomi_f.per_schema(self._impronta(testo))]
            if presenti:
                alt = "|".join(re.escape(self.unita[nr]["f"]) for nr in presenti)
                for m in _iniziali(re.finditer(rf"(?:(?<![\w.])|(?<=(?<![\w.])[A-Z]\.)|(?<=(?<![\w.])[A-Z]\. ))((?-i:[A-Z]))\.\s?(?=(?:{alt})(?![\w]))|(?<![\w.])((?-i:[A-Z]))\.(?=\s?[A-Z]\.\s?(?:{alt})(?![\w]))", testo, re.I)):
                    cg = re.match(rf"(?:{alt})", testo[m.cognome:], re.I).group(0)
                    self._iniziale_inversa(m, cg, cognomi_f, spans, incerti)
                for m in re.finditer(rf"(?<![\w])(?:{alt}),?[ \t]((?-i:[A-Z]))\.(?![\w])", testo, re.I):  # «Bortolin, G.»
                    cg = re.match(rf"(?:{alt})", testo[m.start():], re.I).group(0)
                    self._iniziale_inversa(m, cg, cognomi_f, spans, incerti)
        spans += self._pezzi_finti(testo, spans, incerti)
        # c) calcoli rispetto a oggi chiesti dal modello e annotazioni d'età da togliere
        spans += self._marcatori(testo, incerti)
        # d) date: spostamento inverso dentro la finestra della sessione
        spans += self._date_inverse(testo, incerti, contesto_anno)
        if self.zone_viste:  # una citazione o una legge letta così negli originali torna com'è («Trib. Roma, …»)
            # le zone si leggono come all'andata: sul testo normalizzato («INPS DI SALERNO» con lo spazio stretto
            # non era una zona, e «SALERNO», finto di un'altra città nata dopo, tornava «PERUGIA»)
            zt, zi, zf = _normalizza(testo) if _STRANI.search(testo) else (testo, None, None)
            ferme = [(a, b) for a, b in GIU.zone(zt, self.cause_nostre)
                     if b - a > 12 and GIU.impronta(zt[a:b]) in self.zone_viste]
            ferme += [(a, b) for a, b in self._zone_atti(zt) + self._zone_mediche(zt)
                      if GIU.impronta(zt[a:b]) in self.zone_viste]
            if zi is not None:
                ferme = [(zi[a], zf[b - 1]) for a, b in ferme if b > a]
            if ferme:
                zf = _Intervalli(ferme)
                spans = [s for s in spans if s.tipo == "CALCOLO" or not zf.contiene(s.inizio, s.fine)]
        if TAB.tabellare(testo):  # celle numeriche e riferimenti di cella: all'andata non si toccano, al ritorno neanche
            ferme, date_c = TAB.celle_ferme_ritorno(testo)
            if ferme or date_c:
                spans = [s for s in spans if s.tipo == "CALCOLO" or not (
                    _tocca(s, ferme) or (s.tipo != "DATA" and _tocca(s, date_c)))]
        # Un numero finto attaccato a una data non è quel numero: il finto «11/2024» di una pratica dentro la data vera
        # «08/11/2024» la faceva tornare «08/15/2024» (la mappa cresce: un testo pseudonimizzato prima, ripristinato dopo
        # altri documenti). All'andata vale la stessa regola (_occorrenze_note).
        spans = [s for s in spans if not (s.tipo in _TIPI_NUMERICI_INCOLLABILI and (
            re.search(r"\d[/\-.]$", testo[max(0, s.inizio - 2):s.inizio]) or re.match(r"[/\-.]\d", testo[s.fine:s.fine + 2])))]
        finali = R.arbitra(spans)
        out, cur, sostituzioni, conteggi = [], 0, [], {}
        for s in finali:
            out.append(testo[cur:s.inizio])
            out.append(s.meta["nuovo"])
            cur = s.fine
            sostituzioni.append((s.inizio, s.fine, s.meta["nuovo"], s.tipo))
            conteggi[s.tipo] = conteggi.get(s.tipo, 0) + 1
        out.append(testo[cur:])
        if not controllo:  # il controllo di ritorno guarda solo il testo, non gli avvisi
            incerti += self._sospetti(testo, finali)
            self._impronte.clear()
        log.info("ripristina sessione=%s ripristinati=%d incerti=%d", self.id, len(finali), len(incerti))
        return Esito("".join(out), sostituzioni, conteggi, [], incerti)

    def _mappe_pezzi(self) -> tuple[dict, dict, set, set]:
        """Parte locale finta delle e-mail -> parti locali vere; CAP finto -> CAP veri; CAP veri; parti locali vere.
        Si rifanno solo quando la mappa cresce."""
        chiave = (len(self.valori), len(self.cap))
        c = getattr(self, "_cache_pezzi", None)
        if c is None or c[0] != chiave:
            locali: dict = {}
            for k, v in self.valori.items():
                if k.startswith("EMAIL|") and "@" in v["f"] and "@" in v["r"]:
                    locali.setdefault(v["f"].rsplit("@", 1)[0].lower(), set()).add(v["r"].rsplit("@", 1)[0])
            caps: dict = {}
            for k, r in self.cap.items():
                caps.setdefault(k.split("|", 1)[1], set()).add(r)
            veri = {x.lower() for xs in locali.values() for x in xs}
            c = self._cache_pezzi = (chiave, locali, caps, set(self.cap.values()), veri)
        return c[1], c[2], c[3], c[4]

    def _pezzi_finti(self, testo: str, spans: list, incerti: list) -> list:
        """Pezzi di un dato finto riscritti dal modello: la parte locale di un'e-mail finta con un altro dominio
        («fausto.ferrandi@libero.it», «fausto.ferrandi at gmail.com») torna intera; un CAP finto da solo torna vero
        dopo la parola «CAP», altrimenti si segnala (prima tornava solo il nome dentro l'e-mail e il CAP restava finto,
        senza avviso)."""
        locali, caps, cap_veri, locali_veri = self._mappe_pezzi()
        out: list = []
        if not locali and not caps:
            return out
        occ, forti = Intervalli(), Intervalli()
        for s in spans:
            occ.aggiungi(s.inizio, s.fine)
            if s.tipo in ("EMAIL", "URL", "CALCOLO"):
                forti.aggiungi(s.inizio, s.fine)
        if locali and (("@" in testo) or "." in testo or "_" in testo):
            for m in re.finditer(r"(?<![\w.+\-@])\w[\w.+\-]*", testo):
                w = m.group(0).rstrip(".+-")
                a, b = m.start(), m.start() + len(w)
                vere = locali.get(w.lower())
                if not vere or len(vere) != 1 or not forti.libero(a, b):
                    continue
                dopo = testo[b:b + 4]
                if not (re.search(r"[._\-+0-9]", w) or dopo.startswith("@") or re.match(r"\s(?:at|AT)\s", dopo)):
                    continue
                if w.lower() in locali_veri:  # la stessa parte locale è anche quella di un'e-mail vera
                    continue
                out.append(R.Span(a, b, "EMAIL", w, 1.0, {"nuovo": applica_caso(w, next(iter(vere)))}))
        if caps:
            for m in re.finditer(r"(?<![\w.,/\-])\d{5}(?!\w|[.,/\-]\d)", testo):
                vere = caps.get(m.group(0))
                if not vere or not occ.libero(m.start(), m.end()):
                    continue
                dopo_cap = re.search(r"(?i)(?<!\w)c\.?a\.?p\.?\s*(?:è\s+|:\s*|n\.\s*)?$", testo[max(0, m.start() - 12):m.start()])
                if dopo_cap and len(vere) == 1 and m.group(0) not in cap_veri:
                    out.append(R.Span(m.start(), m.end(), "CAP", m.group(0), 1.0, {"nuovo": next(iter(vere))}))
                else:
                    incerti.append({"testo": m.group(0), "inizio": m.start(), "fine": m.end(),
                                    "motivo": "numero uguale a un CAP finto, senza la sua città: non ripristinato"})
        return out

    def _marcatori(self, testo: str, incerti: list) -> list:
        oggi = dt.date.today()
        out = [R.Span(m.start(), m.end(), "CALCOLO", m.group(0), 1.0, {"nuovo": ""}) for m in RE_ANNOTAZIONE_ETA.finditer(testo)]
        for m in RE_MARCATORE.finditer(testo):
            tipo = m.group("tipo").upper().replace("À", "A")
            if tipo == "OGGI":
                out.append(R.Span(m.start(), m.end(), "CALCOLO", m.group(0), 1.0, {"nuovo": oggi.strftime("%d/%m/%Y")}))
                continue
            date = trova_date(m.group("arg") or "", self.oggi_fittizio().year, False)
            if not date or date[0].granularita != "giorno":
                incerti.append({"testo": m.group(0), "inizio": m.start(), "fine": m.end(),
                                "motivo": "calcolo rispetto a oggi senza una data leggibile: lasciato com'è"})
                continue
            vera = self._data_vera_marcatore(date[0])
            termine, nota = m.group("arg").partition(";")[2], ""
            if tipo == "TERMINE" or termine.strip():  # anche ⟦SCADENZA:…; +6 mesi; feriale⟧: si conta dalla fine del termine
                fine = calcola_termine(vera, termine)
                if fine is None:
                    incerti.append({"testo": m.group(0), "inizio": m.start(), "fine": m.end(),
                                    "motivo": "termine illeggibile o con un conteggio discusso: da calcolare a mano"})
                    continue
                # Sulle date spostate il modello non vede se il termine attraversa agosto: si mostrano tutte e due le scadenze.
                if re.search(r"(?i)processuale", termine):
                    altra = calcola_termine(vera, re.sub(r"(?i)processuale", "feriale", termine))
                    if altra != fine:
                        nota = f" (con la sospensione feriale: {altra:%d/%m/%Y})" if altra else " (la sospensione feriale può cambiarla)"
                        incerti.append({"testo": m.group(0), "inizio": m.start(), "fine": m.end(),
                                        "motivo": "il termine attraversa la sospensione feriale: verificare se si applica"})
                vera = fine
            if tipo == "TERMINE":
                risultato = vera.strftime("%d/%m/%Y")
            elif tipo == "ETA":
                n = _anni_compiuti(vera, oggi)
                risultato = f"{n} ann{'o' if n == 1 else 'i'}"
            else:
                g = (vera - oggi).days
                if tipo == "GIORNI":
                    risultato = "oggi" if g == 0 else (f"tra {g} giorn{'o' if g == 1 else 'i'}" if g > 0 else f"{-g} giorn{'o' if g == -1 else 'i'} fa")
                else:
                    risultato = ("scade oggi" if g == 0 else f"non ancora scaduto (mancano {g} giorn{'o' if g == 1 else 'i'})"
                                 if g > 0 else f"scaduto da {-g} giorn{'o' if g == -1 else 'i'}")
            out.append(R.Span(m.start(), m.end(), "CALCOLO", m.group(0), 1.0, {"nuovo": risultato + nota}))
        return out

    def _data_vera_marcatore(self, d) -> dt.date:
        """La data vera dietro la data di un marcatore: si annulla lo spostamento solo se la data è spostata."""
        if not self.config.date:
            return d.data
        if self._solo_nascita:  # solo le date di nascita finte sono spostate; le altre sono già vere
            vere = {f: v for v, f in self.nascite.items()}
            if d.data.isoformat() in vere:
                return dt.date.fromisoformat(vere[d.data.isoformat()])
            originale = self.date_sup.get(d.testo)
            trovate = trova_date(originale, None, False, self.convenzione) if originale else []
            return trovate[0].data if len(trovate) == 1 and trovate[0].granularita == "giorno" else d.data
        return d.data - dt.timedelta(days=self.delta)

    def _iniziale_inversa(self, m, cognome_finto, cognomi_f, spans, incerti):
        nr = cognomi_f.get(norm(cognome_finto))
        if nr is None:
            return
        inversa = {v: k.split("|", 1)[1] for k, v in self.iniziali.items() if k.startswith(nr + "|")}
        vera = inversa.get(m.group(1).upper())
        if vera:
            spans.append(R.Span(m.start(1), m.end(1), "INIZIALE", m.group(1), 1.0,
                                {"nuovo": vera if m.group(1).isupper() else vera.lower()}))
        else:
            incerti.append({"testo": m.group(0), "inizio": m.start(), "fine": m.end(),
                            "motivo": "iniziale davanti a un cognome finto ma non presente nella mappa: lasciata com'è"})

    def _finestra_date(self) -> tuple[dt.date, dt.date]:
        oggi_f = self.oggi_fittizio()
        estremi = [dt.date.fromisoformat(x) for x in self.date_finte] + [oggi_f]
        marg = dt.timedelta(days=365 * self.config.margine_anni_ripristino)
        return min(estremi) - marg, max(estremi) + marg

    def _date_inverse(self, testo: str, incerti: list, contesto_anno: int | None) -> list:
        if not self.config.date:
            return []
        if self._solo_nascita:  # nessuno spostamento «a finestra»: solo le forme esatte delle date di nascita finte
            out = []
            vere = {f: v for v, f in self.nascite.items()}
            for d in trova_date(testo, contesto_anno or self.oggi_reale.year, False, self.convenzione):
                if d.testo in self.date_sup:
                    out.append(R.Span(d.inizio, d.fine, "DATA", d.testo, 1.0, {"nuovo": self.date_sup[d.testo]}))
                elif d.granularita == "giorno" and not d.normativa and d.data.isoformat() in vere:
                    # la stessa nascita finta riscritta dal modello in un'altra forma («18 luglio 1973», «1973-07-18»):
                    # una data finta di nascita non coincide mai con una data vera vista, quindi torna senza ambiguità
                    giorni = (dt.date.fromisoformat(vere[d.data.isoformat()]) - d.data).days
                    out.append(R.Span(d.inizio, d.fine, "DATA", d.testo, 1.0, {"nuovo": sposta(d, testo, giorni, self._lingua != "it")}))
            return out
        lo, hi = self._finestra_date()
        # Una data futura lontana è una scadenza calcolata dal modello (prescrizione, mutuo), non un fatto storico: torna.
        lontano = hi + dt.timedelta(days=366 * 40)
        out = []
        zone = GIU.zone(testo, self.cause_nostre)
        # date relative senza una data del documento: rispetto all'oggi fittizio, come le ha scritte il modello
        for d in trova_date(testo, contesto_anno or self.oggi_fittizio().year, self.config.anni_contesto, self.convenzione,
                            oggi=None if contesto_anno else self.oggi_fittizio()):
            if d.normativa:
                continue
            if d.granularita == "anno":
                if not (lo.year <= d.data.year <= hi.year):
                    continue
            elif not (lo <= d.data <= lontano):
                if d.granularita in ("giorno", "mese"):
                    incerti.append({"testo": d.testo, "inizio": d.inizio, "fine": d.fine,
                                    "motivo": "data fuori dalla finestra della sessione: lasciata com'è"})
                continue
            if d.data.isoformat() in self.date_ferme and d.granularita == "giorno":
                continue
            if (d.granularita == "giorno" and d.testo not in self.date_sup and RE_SENTENZA.search(testo[max(0, d.inizio - 90):d.inizio])
                    and d.data.isoformat() not in self.finte_note):
                incerti.append({"testo": d.testo, "inizio": d.inizio, "fine": d.fine,
                                "motivo": "sentenza citata dal modello, assente dai documenti: data lasciata com'è, da verificare"})
                continue
            if (d.testo not in self.date_sup and d.data.isoformat() not in self.finte_note
                    and any(a <= d.inizio and d.fine <= b for a, b in zone)):
                continue  # data di una legge o di un precedente («Trib. Milano, 5 aprile 2016»): vera, non si tocca
            if d.granularita == "mese":
                finto = d
                d = self._mese_inverso(d)
                d = self._incompleta(finto, d, incerti)
            elif d.granularita in ("anno", "giorno_senza_anno"):
                d = self._incompleta(d, d, incerti)
            nuovo = self.date_sup.get(d.testo)
            if nuovo is None or (d.testo not in self.date_fidate and d.granularita != "giorno_senza_anno"
                                 and not d.speciale.get("tipo") and not self._stessa_data(nuovo, d, -self.delta)):
                nuovo = sposta(d, testo, -self.delta, self._lingua != "it")
            out.append(R.Span(d.inizio, d.fine, "DATA", d.testo, 1.0, {"nuovo": nuovo}))
        return out

    def _annota_finta(self, d, finta: dt.date):
        n = {"giorno": 10, "mese": 7, "anno": 4}.get(d.granularita)
        if n:
            self.finte_note.add(finta.isoformat()[:n])

    def _incompleta(self, finto, d, incerti: list):
        """Mese, anno o giorno senza anno scritti dal modello. Un mese finto copre giorni di due mesi veri: se nei documenti
        c'è una data di quel mese vale il suo, altrimenti si dà la lettura più probabile con un avviso."""
        if d.speciale.get("tipo") or d.testo in self.date_sup:
            return d
        f, gran = finto.data, d.granularita
        giorni = [dt.date.fromisoformat(x) for x in self.finte_note if len(x) == 10]
        uguale = {"mese": lambda x: (x.year, x.month) == (f.year, f.month), "anno": lambda x: x.year == f.year,
                  "giorno_senza_anno": lambda x: (x.month, x.day) == (f.month, f.day)}[gran]
        veri = {x - dt.timedelta(days=self.delta) for x in giorni if uguale(x)}
        chiave = {"mese": lambda x: (x.year, x.month), "anno": lambda x: x.year, "giorno_senza_anno": lambda x: (x.month, x.day)}[gran]
        letture = {chiave(x) for x in veri}
        scritto = gran != "giorno_senza_anno" and f.isoformat()[:7 if gran == "mese" else 4] in self.finte_note
        if scritto:  # il mese o l'anno è scritto così anche nei documenti, in un'altra forma
            letture.add(chiave(d.data - dt.timedelta(days=self.delta)))
        if len(letture) == 1 and not scritto:
            vero = min(veri)
            d = copy.copy(d)
            d.data = (vero if gran == "giorno_senza_anno" else vero.replace(day=15) if gran == "mese"
                      else dt.date(vero.year, 7, 1)) + dt.timedelta(days=self.delta)
        elif len(letture) != 1:
            incerti.append({"testo": d.testo, "inizio": d.inizio, "fine": d.fine,
                            "motivo": "data incompleta scritta dal modello: ripristinata con la lettura più probabile, da verificare"})
        return d

    def _mese_inverso(self, d):
        """Il mese vero è quello che, spostato in avanti, dà il mese finto (il calcolo diretto può sbagliare di uno)."""
        for k in (0, -1, 1):
            base = d.data - dt.timedelta(days=self.delta)
            y, m = base.year, base.month + k
            y, m = (y + (m - 1) // 12, (m - 1) % 12 + 1)
            cand = dt.date(y, m, 15)
            avanti = cand + dt.timedelta(days=self.delta)
            if (avanti.year, avanti.month) == (d.data.year, d.data.month):
                d2 = copy.copy(d)
                d2.data = cand + dt.timedelta(days=self.delta)
                return d2
        return d

    def _stessa_data(self, originale: str, d, delta: int) -> bool:
        """La forma originale salvata indica la stessa data del calcolo inverso? (evita di riusarla a sproposito)"""
        attesa = d.data + dt.timedelta(days=delta)
        # la stessa forma si controlla a ogni ripristino (tre o più per documento): l'esito dipende solo da questi dati
        # (trova_date guarda anche il mese di oggi) e si tiene in memoria
        chiave = (originale, attesa, d.granularita, self.config.anni_contesto, self.convenzione, dt.date.today())
        esito = self._cache_stessa_data.get(chiave)
        if esito is None:
            if len(self._cache_stessa_data) > 8192:
                self._cache_stessa_data.clear()
            esito = self._cache_stessa_data[chiave] = self._stessa_data_calcolo(originale, d.granularita, attesa)
        return esito

    def _stessa_data_calcolo(self, originale: str, granularita: str, attesa: dt.date) -> bool:
        trovate = trova_date(originale, attesa.year, self.config.anni_contesto, self.convenzione)
        if len(trovate) != 1 or trovate[0].granularita != granularita:
            return False
        t = trovate[0].data
        if granularita == "giorno":
            return t == attesa
        if granularita == "giorno_senza_anno":
            return (t.month, t.day) == (attesa.month, attesa.day)
        if granularita == "mese":
            return (t.year, t.month) == ((attesa.replace(day=15)).year, attesa.month)
        return t.year == attesa.year

    def _sospetti(self, testo: str, finali: list) -> list:
        """Parole simili a un alias ma non identiche (alias riscritti o storpiati dal modello)."""
        coperti = [(s.inizio, s.fine) for s in finali]
        ind = self._indici()
        alias = ind.alias_simili  # tenuti in un indice: il confronto non scorre più tutti gli alias a ogni parola
        out = []
        occ = Intervalli()
        for a, b in coperti:
            occ.aggiungi(a, b)
        visti: dict = {}
        for m in re.finditer(rf"(?<![\w])[{dati.LETTERE_MAIUSCOLE}][\w'’]{{3,}}(?![\w])", testo):
            if not occ.libero(m.start(), m.start() + 1):
                continue
            w = norm(m.group(0))
            if w in alias or w in self.unita:
                continue
            if w in visti and not visti[w]:
                continue
            visti[w] = ind.simile(w)
            if visti[w]:
                out.append({"testo": m.group(0), "inizio": m.start(), "fine": m.end(),
                            "motivo": "parola simile a un alias: forse riscritta dal modello, non ripristinata"})
        return out

    def flusso(self, trattieni: int | None = None) -> "RipristinoFlusso":
        return RipristinoFlusso(self, trattieni)

    def lunghezza_massima_finto(self) -> int:
        l = [len(u["f"]) for u in self.unita.values()] + [len(v["f"]) for v in self.valori.values()]
        return max(l or [20])

    # ------------------------------------------------------------------ sostituzione dei soli valori noti
    def sostituisci_noti(self, testo: str) -> str:
        """Solo i valori già in mappa (per formule, nomi di fogli, metadati brevi)."""
        out, cur = [], 0
        for s in R.arbitra(self._occorrenze_note(testo)):
            out += [testo[cur:s.inizio], s.meta["nuovo"]]
            cur = s.fine
        out.append(testo[cur:])
        return "".join(out)

    # ------------------------------------------------------------------ persistenza
    def a_dizionario(self) -> dict:
        return {"versione": 1, "id": self.id, "creata": self.creata, "scadenza": self.scadenza, "delta": self.delta,
                "oggi_reale": self.oggi_reale.isoformat(), "config": asdict(self.config), "unita": self.unita,
                "persone": self.persone, "valori": self.valori, "civici": self.civici, "cap": self.cap,
                "date_ferme": sorted(self.date_ferme), "date_finte": self.date_finte,
                "date_sup": self.date_sup, "date_fidate": sorted(self.date_fidate), "finte_note": sorted(self.finte_note), "segnaposti": self.segnaposti, "iniziali": self.iniziali, "convenzione": self.convenzione, "inglese": self.inglese, "lingua": self._lingua,
                "cause_nostre": sorted(self.cause_nostre), "zone_viste": sorted(self.zone_viste),
                "date_vere": sorted(self.date_vere), "nascite": self.nascite,
                "ragioni": self.ragioni, "piva_ferme": sorted(self.piva_ferme), "rifatti": sorted(self.rifatti)}

    @classmethod
    def da_dizionario(cls, d: dict, ner=None) -> "Sessione":
        s = cls(Configurazione(**d["config"]), d["id"], ner, dt.date.fromisoformat(d["oggi_reale"]))
        s.creata, s.scadenza, s.delta = d["creata"], d["scadenza"], d["delta"]
        s.unita, s.persone, s.valori = d["unita"], d["persone"], d["valori"]
        s.civici, s.cap = d["civici"], d["cap"]
        s.date_ferme, s.date_finte = set(d["date_ferme"]), d["date_finte"]
        s.date_sup = d.get("date_sup", {})
        s.date_fidate = set(d.get("date_fidate", []))
        if "finte_note" in d:
            s.finte_note = set(d["finte_note"])
        else:  # sessione salvata da una versione precedente
            for forma in s.date_sup:
                for x in trova_date(forma, None, False, d.get("convenzione", "DMY")):
                    s._annota_finta(x, x.data)
        s.segnaposti = d.get("segnaposti", {})
        s._n_segnaposto = len(s.segnaposti) + 1000
        s.iniziali = d.get("iniziali", {})
        s.convenzione = d.get("convenzione", "DMY")
        s.inglese = d.get("inglese", False)
        s._lingua = d.get("lingua", "it")
        s.cause_nostre = set(d.get("cause_nostre", []))
        s.zone_viste = set(d.get("zone_viste", []))
        s.date_vere = set(d.get("date_vere", []))
        s.nascite = dict(d.get("nascite", {}))
        s.ragioni = {k: dict(v) for k, v in d.get("ragioni", {}).items()}
        s.piva_ferme = set(d.get("piva_ferme", []))
        s.rifatti = set(d.get("rifatti", []))
        s.unita_finte = {norm(u["f"]): n for n, u in s.unita.items()}
        s.valori_finti = {f"{k.split('|', 1)[0]}|{canon(k.split('|', 1)[0], v['f'])}": k for k, v in s.valori.items()}
        s._toccata()
        return s

    def unisci(self, d: dict) -> list[dict]:
        """Unisce alla mappa in memoria quella salvata nel frattempo da un altro scrittore (`d`, da a_dizionario, stessa
        sessione). Le voci che mancano da una parte si aggiungono; se la stessa voce ha valori diversi, o lo stesso finto
        indicherebbe due dati veri, vale `d` (già su disco) e la voce di questa copia finisce nei conflitti restituiti
        ({"campo", "chiave"}): mai scartata in silenzio. Le cache in memoria si rifanno."""
        if d.get("id") != self.id:
            raise ValueError("si uniscono solo due copie della stessa sessione")
        mio, out = self.a_dizionario(), copy.deepcopy(d)
        conflitti: list[dict] = []
        finti = {"unita": lambda k, v: norm(v["f"]),
                 "valori": lambda k, v: f"{k.split('|', 1)[0]}|{canon(k.split('|', 1)[0], v['f'])}"}
        for campo, finto in finti.items():  # dato vero -> voce con il suo finto «f»
            a = out.setdefault(campo, {})
            presi = {finto(k, v): k for k, v in a.items()}
            for k, v in mio[campo].items():
                if k in a:
                    if finto(k, a[k]) != finto(k, v):
                        conflitti.append({"campo": campo, "chiave": k})
                elif presi.get(finto(k, v), k) != k:
                    conflitti.append({"campo": campo, "chiave": k})
                else:
                    a[k] = v
                    presi[finto(k, v)] = k
        for campo in ("civici", "cap", "date_sup", "segnaposti", "iniziali", "nascite"):
            a = out.setdefault(campo, {})
            presi = {v: k for k, v in a.items()} if campo == "nascite" else {}
            for k, v in mio.get(campo, {}).items():
                if k not in a and presi.get(v, k) != k:  # due nascite vere con la stessa data finta
                    conflitti.append({"campo": campo, "chiave": k})
                elif k not in a:
                    a[k] = v
                    presi[v] = k
                elif a[k] != v:
                    conflitti.append({"campo": campo, "chiave": k})
        out.setdefault("persone", [])
        out["persone"] += [p for p in mio["persone"] if p not in out["persone"]]
        for campo in ("date_ferme", "date_fidate", "finte_note", "cause_nostre", "zone_viste", "date_vere", "rifatti"):
            out[campo] = sorted(set(out.get(campo, [])) | set(mio[campo]))
        estremi = list(out.get("date_finte") or []) + list(mio["date_finte"])
        out["date_finte"] = [min(estremi), max(estremi)] if estremi else []
        out["inglese"] = bool(out.get("inglese")) or mio["inglese"]
        ragioni = out.setdefault("ragioni", {})
        for k, v in mio["ragioni"].items():
            if k not in ragioni:
                ragioni[k] = v
            else:
                ragioni[k] = {**ragioni[k], "p": sorted(set(ragioni[k].get("p", [])) | set(v.get("p", [])))}
        out["piva_ferme"] = sorted(set(out.get("piva_ferme", [])) | set(mio["piva_ferme"]))
        self._adotta(type(self).da_dizionario(out, self.ner))
        return conflitti

    def _adotta(self, nuova: "Sessione"):
        """Prende la mappa di `nuova` (stessa sessione) e rifà le cache in memoria."""
        for k in ("creata", "scadenza", "delta", "unita", "unita_finte", "persone", "valori", "valori_finti", "civici",
                  "cap", "date_ferme", "date_finte", "date_sup", "date_fidate", "finte_note", "segnaposti", "iniziali",
                  "convenzione", "inglese", "_lingua", "cause_nostre", "zone_viste", "date_vere", "nascite",
                  "ragioni", "piva_ferme", "rifatti"):
            setattr(self, k, getattr(nuova, k))
        self._indice_ragioni = None
        self._n_segnaposto = max(self._n_segnaposto, nuova._n_segnaposto)
        self._ind, self._basi, self._zone_giu = None, None, (None, [])
        self._impronte, self._cache_stessa_data, self._inversi, self._deboli, self._cache_esiti = {}, {}, {}, {}, {}
        self._esauriti = set()
        self._toccata()

    def togli_unita(self, chiavi) -> int:
        """Toglie dalla mappa i nomi e i cognomi `chiavi` (chiavi di `unita`), con le persone e le iniziali che li
        usano («sosia mappa pulisci»). Le impronte dei file rifatti si azzerano: con un'altra mappa vanno rifatti."""
        chiavi = set(chiavi) & set(self.unita)
        if not chiavi:
            return 0
        d = self.a_dizionario()
        d["unita"] = {k: v for k, v in self.unita.items() if k not in chiavi}
        persone, viste = [], set()
        for p in self.persone:
            nomi = [n for n in p.get("nomi") or [] if n not in chiavi]
            cg = p.get("cognome") if p.get("cognome") not in chiavi else None
            if (nomi or cg) and (tuple(nomi), cg) not in viste:
                viste.add((tuple(nomi), cg))
                persone.append({**p, "nomi": nomi, "cognome": cg})
        d["persone"] = persone
        d["iniziali"] = {k: v for k, v in self.iniziali.items() if k.rsplit("|", 1)[0] not in chiavi}
        d["rifatti"] = []
        self._adotta(type(self).da_dizionario(d, self.ner))
        self._persone_ind = None
        self._cache_cf, self._cache_minuscolo = _Crescente(), _Crescente()
        return len(chiavi)

    def riepilogo(self) -> dict:
        """Solo conteggi: si può registrare senza rivelare nulla."""
        tipi = {}
        for k in self.valori:
            t = k.split("|", 1)[0]
            tipi[t] = tipi.get(t, 0) + 1
        return {"id": self.id, "scadenza": self.scadenza, "persone": len(self.persone),
                "unita_nome": len(self.unita), "valori": tipi, "spostamento_giorni": self.delta}


_RE_RELATIVA_FLUSSO = re.compile(r"(?i)\b(?:u\.\s?s\.|corr\.|p\.\s?v\.|ieri|domani|scors|prossim|last|next|yesterday|"
                                 r"tomorrow|ago|fa\b|\d+(?:st|nd|rd|th)\b|inst\.)")


class RipristinoFlusso:
    """Ripristino a pezzi per le risposte in streaming. Trattiene solo ciò che potrebbe ancora diventare un dato finto:
    l'ultima parola se è l'inizio di un alias o di un valore finto (anche di più parole: «Reggio Em…»), un numero o
    un'email in corso, un marcatore ⟦…⟧ aperto, un'iniziale «L.». Tutto il resto esce subito.
    Con le date «tutte» si tengono in più le ultime due parole (date e anni scritti in più pezzi)."""

    RE_PAROLA = re.compile(r"[\w@+'’./()-]+$")  # con le parentesi: «(72» e «(720)» aspettano il resto del telefono

    def __init__(self, sessione: Sessione, trattieni: int | None = None):
        self.s = sessione
        self.buf = ""
        self.uscito = 0
        self.testa = ""  # primi 1.000 caratteri usciti (forma finta): la data del documento
        self.ctx = ""  # coda del testo già uscito (forma finta): il contesto a sinistra («legge … n. 162») resta visibile
        self.incerti: list = []
        self.ripristinati = 0
        self._anno = None
        self._sup = None
        self._ver = None

    def _superfici(self) -> list:
        if self._sup is None or self._ver != self.s._versione:
            sup = {u["f"].lower() for u in self.s.unita.values()}
            sup |= {str(v["f"]).lower() for v in self.s.valori.values()}
            sup |= {k.lower() for k in self.s.date_sup}
            self._sup = sorted(x for x in sup if x)
            self._ver = self.s._versione
        return self._sup

    def _inizio_coda(self) -> int:
        b = self.buf
        n = len(b)
        if not b:
            return 0
        inizio = n - (len(b) - len(b.rstrip()))  # gli spazi finali aspettano: «1981 [età 44 anni]» si toglie con lo spazio
        aperto = max(b.rfind("⟦"), b.rfind("["))
        if aperto >= 0 and b.find("⟧" if b[aperto] == "⟦" else "]", aperto) < 0 and n - aperto < (90 if b[aperto] == "⟦" else 40):
            inizio = min(inizio, aperto - (1 if aperto > 0 and b[aperto - 1] == " " else 0))
        sup = self._superfici()
        m = self.RE_PAROLA.search(b.rstrip())
        if m:
            w = m.group(0).lower()
            if re.search(r"[\d\@]", w) or re.fullmatch(r"[a-zà-ý]\.?", w) or any(x.startswith(w.lstrip("('\"«")) for x in sup):
                inizio = min(inizio, m.start())
        # alias di più parole e iniziali («Reggio Em», «L. Galim», «De Galim»), numeri e codici a gruppi («IT60 X054 28»)
        for k in range(1, 9):
            mm = re.search(r"(?:\S+\s+){%d}\S*$" % k, b[-200:])
            if not mm:
                break
            pos = n - len(mm.group(0))
            coda = re.sub(r"\s+", " ", b[pos:].lower()).strip()
            if (any(x.startswith(coda) for x in sup) or re.fullmatch(r"[\d ()./+-]*\d[\d ()./+-]*", coda)
                    or re.fullmatch(r"(?:[a-z0-9]{2,6} )+[a-z0-9]*", coda) and re.search(r"\d", coda)
                    or re.fullmatch(r"[a-zà-ý]\. ?\S*", coda)):
                inizio = min(inizio, pos)
        if self.s.config.date and not self.s._solo_nascita:  # date e anni scritti in più pezzi
            mm = re.search(r"(?:\S+\s+){0,2}\S*\s*$", b[-120:])
            if mm:
                inizio = min(inizio, n - len(mm.group(0)))
        # «Mantova, M…»: dopo una città finta può arrivare la sigla dello stato o della provincia, che torna con lei
        coda80 = b[-80:]
        mc = re.search(r"((?:[^\s,]+ ){0,2}[^\s,]+)(?:,[ \t]*[A-Z]{0,2}|[ \t]*\(?[A-Z]{0,2})$", coda80)
        if mc and mc.group(1).lower() in sup:
            inizio = min(inizio, n - len(coda80) + mc.start(1))
        if inizio < n:  # «940 Coral…»: il civico prima della via (inglese) aspetta insieme alla via
            mc = re.search(r"\d{1,6}[A-Za-z]?[ \t]+(?:(?:N|S|E|W|NE|NW|SE|SW|North|South|East|West)\.?[ \t]+)?$", b[:inizio])
            if mc:
                inizio = mc.start()
        # margine fisso: si trattiene sempre la coda lunga quanto il dato finto più lungo (+20), tagliata a uno spazio.
        # Così un dato non esce mai a metà, qualunque sia la forma dei pezzi in arrivo.
        margine = self._margine()
        if n - margine < inizio:
            limite = max(0, n - margine)
            sp = b.rfind(" ", 0, limite + 1)
            sp2 = b.rfind("\n", 0, limite + 1)
            inizio = max(sp, sp2, 0) if max(sp, sp2) > 0 else 0
        return inizio

    def _margine(self) -> int:
        if getattr(self, "_marg_ver", None) != self.s._versione:
            self._marg = min(160, max(40, self.s.lunghezza_massima_finto() + 20))
            self._marg_ver = self.s._versione
        return self._marg

    def scrivi(self, pezzo: str) -> str:
        self.buf += pezzo or ""
        taglio = self._inizio_coda()
        if taglio <= 0:
            return ""
        sost, incerti = self._ripristina_con_contesto()
        for a, b, _, _ in sost:
            if a < taglio < b:
                taglio = a
        if taglio <= 0:
            return ""
        out, cur = [], 0
        for a, b, n, _ in sost:
            if b <= taglio:
                out += [self.buf[cur:a], n]
                cur = b
                self.ripristinati += 1
        out.append(self.buf[cur:taglio])
        self.incerti += [x for x in incerti if x["fine"] <= taglio]
        if len(self.testa) < 1000:
            self.testa = (self.testa + self.buf[:taglio])[:1000]
        self.uscito += taglio
        self.ctx = (self.ctx + self.buf[:taglio])[-160:]
        self.buf = self.buf[taglio:]
        return "".join(out)

    def _ripristina_con_contesto(self) -> tuple[list, list]:
        """Ripristino del buffer con davanti la coda già uscita; si tengono solo le sostituzioni dentro il buffer."""
        # davanti: l'inizio della risposta (data del documento, per «il 3 u.s.») e la coda già uscita
        if self.uscito <= len(self.testa):
            prima = self.testa
        elif _RE_RELATIVA_FLUSSO.search(self.buf):  # la testa serve solo alle date relative
            prima = self.testa + "\n\n" + self.ctx
        else:
            prima = self.ctx
        L = len(prima)
        es = self.s.ripristina(prima + self.buf, self._anno)
        sost = [(a - L, b - L, n, t) for a, b, n, t in es.sostituzioni if a >= L]
        if L and any(a < L < b for a, b, _, _ in es.sostituzioni):
            # un riconoscimento a cavallo del contesto (es. una data già uscita attaccata a un numero) può coprire un dato
            # del buffer: si aggiunge il ripristino del solo buffer dove il primo non ha sostituito nulla
            occ = Intervalli()
            for x, y, _, _ in sost:
                occ.aggiungi(x, y)
            for x, y, n, t in self.s.ripristina(self.buf, self._anno).sostituzioni:
                if occ.libero(x, y):
                    occ.aggiungi(x, y)
                    sost.append((x, y, n, t))
            sost.sort()
        incerti = []
        for x in es.incerti:
            if x["inizio"] >= L:
                y = dict(x)
                y["inizio"], y["fine"] = x["inizio"] - L, x["fine"] - L
                incerti.append(y)
        return sost, incerti

    def chiudi(self) -> str:
        if not self.buf:
            return ""
        sost, incerti = self._ripristina_con_contesto()
        out, cur = [], 0
        for a, b, n, _ in sost:
            out += [self.buf[cur:a], n]
            cur = b
        out.append(self.buf[cur:])
        self.ripristinati += len(sost)
        self.incerti += incerti
        self.ctx = (self.ctx + self.buf)[-160:]
        self.buf = ""
        return "".join(out)


# Nomi inglesi: gli stessi metodi e campi.
Sessione.pseudonymize, Sessione.restore = Sessione.pseudonimizza, Sessione.ripristina
Sessione.stream, Sessione.instructions = Sessione.flusso, Sessione.istruzioni_oggi
RipristinoFlusso.write, RipristinoFlusso.close = RipristinoFlusso.scrivi, RipristinoFlusso.chiudi
Esito.text = property(lambda e: e.testo)
Esito.uncertain = property(lambda e: e.incerti)
Esito.warnings = property(lambda e: e.avvisi)

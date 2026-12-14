"""Pulizia della mappa di una sessione nata con versioni precedenti («sosia mappa pulisci») e conteggio dei difetti nei
testi già prodotti («sosia verifica»). Tutto quello che esce da qui sono numeri e nomi di categorie, mai valori."""
from __future__ import annotations

import re

from . import dati
from . import giuridico as GIU
from . import prefiltro as PF
from . import riconoscitori as R
from .dati import norm
from .sessione import RE_SEGNAPOSTO, Sessione, _COMUNI_COGNOMI, _entro

DIZIONARIO = "parole del dizionario"
PROTETTE = "parole protette"
CORTI = "pezzi corti"
NUMERI = "numeri"
CATEGORIE = (DIZIONARIO, PROTETTE, CORTI, NUMERI)

_PAROLE = None
# suffissi dei nomi astratti e del lessico degli atti che il dizionario non elenca tutti («ricezione», «modificazioni»)
_SUFFISSI = ("zione", "zioni", "mento", "menti", "enza", "enze", "anza", "anze")


def _parole() -> frozenset:
    """Parole del dizionario italiano e del lessico legale (non i luoghi, non le parole inglesi)."""
    global _PAROLE
    if _PAROLE is None:
        _PAROLE = (frozenset(norm(r) for r in dati._righe_diz("parole_comuni_it.txt")) | PF.LESSICO | dati.NON_NOMI
                   | dati.LESSICO_NON_NOMI | dati._GREZZE_IT | GIU.PAROLE_FUNZIONE | GIU.ABBREVIAZIONI
                   | GIU.PAROLE_LATINE | _COMUNI_COGNOMI)
    return _PAROLE


def _forme(n: str):
    """La parola e i suoi singolari possibili («modificazioni» → «modificazione», «rossi» → «rosso»)."""
    yield n
    if len(n) < 4:
        return
    b = n[:-1]
    if n.endswith("i"):
        yield from (b + "o", b + "e", b + "a", n + "o")
        if n.endswith(("chi", "ghi")):
            yield n[:-2] + "o"
    elif n.endswith("e"):
        yield b + "a"
        if n.endswith(("che", "ghe")):
            yield n[:-2] + "a"


def parola_del_dizionario(n: str) -> bool:
    """`n` (normalizzata, una parola sola) è una parola del dizionario italiano o legale, anche al plurale."""
    if not n.isalpha():
        return False
    parole = _parole()
    if any(f in parole for f in _forme(n)):
        return True
    return len(n) >= 7 and n.endswith(_SUFFISSI)


def nome_di_persona(n: str) -> bool:
    """`n` sta negli elenchi dei nomi o dei cognomi («Rossi», «Ferro», «Conte», «Fra»)."""
    return (n in R.NOMI or n in R.COGNOMI or n in PF.AMBIGUI or n in dati.COGNOMI_PAROLA or n in dati.NOMI_PAROLA)


def _lettere(n: str) -> int:
    return sum(c.isalpha() for c in n)


class _Protette:
    def __init__(self, s: Sessione):
        voci = [re.sub(r"\s+", " ", x.strip()) for x in s.config.intoccabili or () if x and x.strip()]
        self.intere = {norm(x) for x in voci}
        self.parole = {norm(w) for x in voci for w in re.findall(r"[^\W\d_]+", x)
                       if len(w) >= 3 and norm(w) not in GIU.PAROLE_FUNZIONE}
        self.schemi = [re.compile(x) for x in s.config.schemi_intoccabili or ()]

    def intera(self, k: str, forma: str) -> bool:
        return k in self.intere or any(rx.fullmatch(forma) for rx in self.schemi)


def classifica(s: Sessione) -> dict:
    """Le voci dei nomi e dei cognomi (`unita`) che non sono dati personali, per categoria: {categoria: [chiave]}.
    - un numero puro;
    - una denominazione protetta (`intoccabili`, `schemi_intoccabili`) o una sua parola;
    - un pezzo di meno di 3 lettere;
    - una parola del dizionario italiano o legale (anche al plurale o in maiuscolo).
    Un nome o un cognome degli elenchi che è anche una parola («Rossi», «Ferro», «Conte») resta se la sessione lo ha
    visto accanto a un nome di battesimo (una persona con nome e cognome) o dopo un titolo («avv. Conte»)."""
    con_cognome = {n for p in s.persone if p.get("cognome") for n in p.get("nomi") or ()}
    con_nome = {p["cognome"] for p in s.persone if p.get("cognome") and p.get("nomi")}
    prot = _Protette(s)
    out = {c: [] for c in CATEGORIE}
    for k, v in s.unita.items():
        c = _categoria(k, v, prot, lambda: bool(v.get("t")) or k in con_cognome or k in con_nome)
        if c:
            out[c].append(k)
    return out


def _categoria(k: str, v: dict, prot: _Protette, persona) -> str | None:
    lettere = _lettere(k)
    if lettere == 0:
        return NUMERI if any(c.isdigit() for c in k) else None
    if prot.intera(k, v.get("r", k)):
        return PROTETTE
    salva = nome_di_persona(k) and persona()
    if lettere < 3:
        return None if salva else CORTI
    if " " in k or "-" in k or "'" in k:
        return None
    if k in prot.parole:
        return None if salva else PROTETTE
    if parola_del_dizionario(k):
        return None if salva else DIZIONARIO
    return None


def pulisci_mappa(s: Sessione, prova: bool = False) -> dict:
    """Conta (e, senza `prova`, toglie) le voci di `classifica`. Restituisce {categoria: numero}."""
    voci = classifica(s)
    if not prova:
        s.togli_unita(k for chiavi in voci.values() for k in chiavi)
    return {c: len(v) for c, v in voci.items()}


# ------------------------------------------------------------------ difetti nei testi già prodotti
_RE_PAROLA = re.compile(r"[^\W\d_][\w'’]*|\d+")
_RE_UFFICIO = re.compile(
    r"(?i)(?<![\w])(tribunale|trib\.|corte[ \t]+d['’][ \t]?appello|procura|a\.?[ \t]?s\.?[ \t]?l\.?|"
    r"azienda[ \t]+sanitaria[ \t]+locale|regione|comune|prefettura|questura)(?![^\W\d_])"
    r"(?:[ \t]+(?:civile|ordinario|penale|della[ \t]+repubblica))?(?:[ \t]+(?:di|del|della|dell['’]))?[ \t]*")
_UFFICI = {"trib": "tribunale", "aziendasanitarialocale": "asl"}


def variante(s: str) -> str:
    """Chiave che riunisce le grafie della stessa scritta: maiuscole, accenti, spazi e punteggiatura dell'OCR, e le
    lettere che l'OCR scambia (1/l/I, 0/O, rn/m)."""
    s = re.sub(r"[^a-z0-9]", "", norm(s))
    return s.replace("rn", "m").replace("0", "o").replace("1", "i").replace("l", "i").replace("5", "s")


def _vicine(a: str, b: str) -> bool:
    if a == b:
        return True
    if len(b) < 5:
        return False
    return _entro(a, b, 2 if len(b) >= 9 else 1)


class Difetti:
    """Conta nei testi già pseudonimizzati, con la mappa della sessione (anche unita alla copia di prima della pulizia):
    - le parole del dizionario sostituite (il finto di una voce che `classifica` mette fra le parole del dizionario, o
      un segnaposto ⟦S…⟧ di una parola del dizionario);
    - gli enti protetti (le denominazioni `intoccabili`, gli uffici pubblici con il loro luogo) scritti con più di un
      nome finto;
    - le persone con più di un nome finto per varianti della stessa scritta («Rossi», «Ross i», «R0ssi»);
    - i numeri degli atti cambiati: un numero d'atto (ruolo, sentenza, fattura, «n. 4003/2016») che è il finto di un
      numero della mappa e non anche un numero vero.
    La sessione non cambia; i risultati sono solo numeri."""

    def __init__(self, s: Sessione):
        self.s = s
        voci = classifica(s)
        self._parole = set(voci[DIZIONARIO])
        self._finti: dict = {}  # finto normalizzato -> ("U", chiave di unita) oppure ("C", città vera)
        for k, v in s.unita.items():
            self._finti.setdefault(re.sub(r"\s+", " ", norm(v["f"])), ("U", k))
        for k, v in s.valori.items():
            if k.startswith("CITTA|"):
                self._finti.setdefault(re.sub(r"\s+", " ", norm(v["f"])), ("C", v["r"]))
        self._lunghe = max((x.count(" ") + 1 for x in self._finti), default=1)
        self._segnaposti = {t for t, p in s.segnaposti.items()
                            if (ws := [norm(w) for w in re.findall(r"[^\W\d_]+", p)])
                            and all(parola_del_dizionario(w) and not nome_di_persona(w) for w in ws)}
        self._enti = []  # (chiave dell'ente, variante intera, [varianti delle parole significative])
        for x in s.config.intoccabili or ():
            parole = [variante(w) for w in re.findall(r"[^\W\d_]+", x)
                      if len(w) >= 3 and norm(w) not in GIU.PAROLE_FUNZIONE]
            self._enti.append((("I", variante(x)), variante(x), parole))
        self._varianti: dict = {}
        self.parole = 0
        self.enti: dict = {}
        self.persone: dict = {}
        self.atti = 0

    def _variante(self, k: str) -> str:
        v = self._varianti.get(k)
        if v is None:
            v = self._varianti[k] = variante(k)
        return v

    def _trovati(self, testo: str):
        """(inizio, fine, voce) dei finti della mappa nel testo, dal più lungo (al più tante parole quante il finto più
        lungo): un passaggio solo sul testo."""
        parole = [(m.start(), m.end()) for m in _RE_PAROLA.finditer(testo)]
        i = 0
        while i < len(parole):
            for n in range(min(self._lunghe, len(parole) - i), 0, -1):
                a, b = parole[i][0], parole[i + n - 1][1]
                pezzo = testo[a:b]
                if n > 1 and not re.fullmatch(r"[\w'’]+(?:[ \t]+[\w'’]+)*", pezzo):
                    continue
                voce = self._finti.get(re.sub(r"[ \t]+", " ", norm(pezzo)))
                if voce is not None:
                    yield a, b, voce
                    i += n
                    break
            else:
                i += 1

    def _atti_cambiati(self, testo: str) -> int:
        finti, veri = self.s.valori_finti, self.s.valori
        n = 0
        for a, b in R.numeri_atti(testo):
            v = testo[a:b]
            cifre = re.sub(r"\D", "", v)
            pratica = re.sub(r"\s", "", v).upper()
            chiavi = [f"PRATICA|{pratica}", f"CODICE|{cifre}", f"NUMERO|{cifre}"]
            if any(k in finti for k in chiavi) and not any(k in veri for k in chiavi):
                n += 1
        return n

    def conta(self, testo: str):
        self.atti += self._atti_cambiati(testo)
        self.parole += sum(1 for m in RE_SEGNAPOSTO.finditer(testo) if m.group(0) in self._segnaposti)
        per_posizione = {}
        for a, b, (tipo, k) in self._trovati(testo):
            finto = norm(testo[a:b])
            per_posizione[a] = (b, tipo, k, finto)
            if tipo != "U":
                continue
            if k in self._parole:
                self.parole += 1
                continue
            vk = self._variante(k)
            ente = self._ente(testo, a, b, vk)
            if ente is not None:
                self.enti.setdefault(ente, set()).add(finto)
            else:
                self.persone.setdefault(vk, set()).add(finto)
        for m in _RE_UFFICIO.finditer(testo):  # «Tribunale di Rorna», «ASL R0MA 2»: l'ufficio col luogo finto
            x = per_posizione.get(m.end())
            if x is not None:
                b, tipo, k, finto = x
                vero = k if tipo == "C" else self.s.unita[k]["r"]
                uff = re.sub(r"[^a-z]", "", norm(m.group(1)))
                self.enti.setdefault(("U", _UFFICI.get(uff, uff), variante(vero)), set()).add(finto)

    def _ente(self, testo: str, a: int, b: int, vk: str):
        """L'ente protetto di cui il finto (vero `vk`) ha preso il posto: la denominazione intera letta male, o una sua
        parola letta male con un'altra parola della denominazione lì accanto («Riccardi dei Fiori» per «Vi1la dei Fiori»)."""
        for chiave, intera, parole in self._enti:
            if _vicine(vk, intera):
                return chiave
            for j, w in enumerate(parole):
                if _vicine(vk, w):
                    altre = [x for i, x in enumerate(parole) if i != j]
                    intorno = variante(testo[max(0, a - 30):a]) + " " + variante(testo[b:b + 30])
                    if not altre or any(x in intorno for x in altre):
                        return chiave
        return None

    def risultato(self) -> dict:
        return {"parole": self.parole,
                "enti": sum(1 for v in self.enti.values() if len(v) > 1),
                "persone": sum(1 for v in self.persone.values() if len(v) > 1),
                "atti": self.atti}

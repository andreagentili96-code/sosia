"""Riconoscitori a regole: schemi con controllo (CF, IBAN, P.IVA, carte), contesto (documenti, pratiche,
indirizzi) e dizionari (nomi, cognomi, comuni). Restituiscono intervalli; non sostituiscono nulla."""
from __future__ import annotations

import functools
import re
from dataclasses import dataclass, field

from . import dati, dati_en as _DE, giuridico as _GIU, validatori as V
from .dati import norm
from .intervalli import Intervalli

dati.NON_NOMI.update(_DE.TITOLI_EN)
from .prefiltro import LESSICO as _LESSICO_PRE  # noqa: E402
from .prefiltro import PAROLE_COMUNI as _PAROLE_COMUNI  # noqa: E402

PRIORITA = {"FERMO": 13, "UFFICIO": 7, "CALCOLO": 12, "CODICE": 5, "CAP": 6, "EMAIL": 10, "IBAN": 10, "CF": 10, "URL": 10, "CARTA": 9, "PIVA": 9, "IP": 9, "UTENTE": 9, "DOCUMENTO": 8,
            "TELEFONO": 8, "TARGA": 7, "PRATICA": 7, "DATA": 6, "INDIRIZZO": 6, "CAP_CITTA": 6, "AZIENDA": 5,
            "NOME": 4, "COGNOME": 4, "INIZIALE": 4, "PERSONA": 4, "CITTA": 3, "SANITARIO": 2, "NUMERO": 1,
            "SSN": 9, "ITIN": 9, "NINO": 9, "NHS": 9, "ROUTING": 9, "SORTCODE": 8, "CONTO": 8, "PASSAPORTO": 8,
            "PATENTE": 8, "VIN": 8, "CATASTO": 7, "VIA": 6, "CIVICO": 3}


@dataclass
class Span:
    inizio: int
    fine: int
    tipo: str
    testo: str
    confidenza: float = 1.0
    meta: dict = field(default_factory=dict)


@dataclass
class PersonaCandidata:
    inizio: int
    fine: int
    parole: list  # [(inizio, fine, testo)]
    genere: str | None
    confidenza: float
    fonte: str
    ruoli: list | None = None  # ruoli già decisi dalla regola: [(ruolo, inizio, fine, None)]


_UP = dati.LETTERE_MAIUSCOLE
_LO = dati.LETTERE_MINUSCOLE
PAROLA_NOME = re.compile(
    rf"(?:(?:De['’]|DE['’]|De|Di|Del|Della|Dello|Dei|Degli|Da|Dal|Dalla|La|Lo|Li|Le|Lu|Mac|Van|Von|El|Ben|Abu|Bin|Ould|EL|DE|DI|DEL|DELLA|DA|DAL|LA|LO|LI)[ \t]+)?"  # sulla stessa riga: «DA» a fine riga non apre un cognome
    rf"(?:(?:D|L|O|Dell|Dall|Sant|DELL|DALL)['’]|D['’] (?=[{_UP}][{_LO}]))?(?:[{_UP}][{_LO}]+(?:['’][{_UP}][{_LO}]+)?|[{_UP}]{{2,}}(?:['’][{_UP}]+)?)"
    rf"(?:-[{_UP}][{_LO}]+|-[{_UP}]{{2,}})?(?![\w]|['’](?!s(?![\w]))[{_LO}])")  # «Com'è», «Dov'era», «Quest'anno»: parole elise, non nomi
# Elenchi curati (servono anche da soli) e dizionari estesi (solo accanto a un altro indizio: titolo, etichetta,
# nome + cognome). Dai dizionari estesi si tolgono le parole comuni italiane e inglesi e le voci di due lettere.
_FILTRO_DIZ = _LESSICO_PRE | _DE.COMMON_WORDS | dati.NON_NOMI
NOMI_BASE = {norm(x) for x in dati.NOMI_M + dati.NOMI_F}
COGNOMI_BASE = {norm(x) for x in dati.COGNOMI}
NOMI_M = {norm(x) for x in dati.NOMI_M} | {x for x in dati.NOMI_EXTRA_M if len(x) >= 3 and x not in _FILTRO_DIZ}
NOMI_F = {norm(x) for x in dati.NOMI_F} | {x for x in dati.NOMI_EXTRA_F if len(x) >= 3 and x not in _FILTRO_DIZ}
NOMI_M |= {x for x in dati.NOMI_UFF if len(x) >= 3 and x not in _FILTRO_DIZ and x not in _PAROLE_COMUNI and x not in NOMI_F}
NOMI = NOMI_M | NOMI_F
COGNOMI = COGNOMI_BASE | {x for x in dati.COGNOMI_EXTRA | dati.COGNOMI_UFF if len(x) >= 3 and x not in _FILTRO_DIZ
                          and (x in dati.COGNOMI_EXTRA or x not in _PAROLE_COMUNI)}
COMUNI = {norm(c[0]): c for c in dati.COMUNI}
_LUOGHI_INTITOLATI = {"via", "viale", "piazza", "corso", "largo", "liceo", "istituto", "scuola", "ospedale",
                      "policlinico", "aeroporto", "stadio", "teatro", "fondazione", "premio", "università", "universita",
                      "ponte", "galleria", "museo", "centro", "itis", "ipsia", "convitto", "collegio", "caserma",
                      "piazzale", "lungomare", "stazione", "parco", "biblioteca", "auditorium", "palazzo"}
_PREPOSIZIONI_SANTI = {"san", "santa", "santo", "sant'", "s.", "ss.", "beata", "beato", "madonna", "maria", "santissima",
                       "santissimo", "ss.ma", "ss.mo"}
# «Ospedale Maria Vittoria», «Clinica Villa Serena», «Casa di Cura Santa Rita»: dopo questi è il nome della struttura
_STRUTTURE = {"ospedale", "clinica", "policlinico", "presidio", "nosocomio", "hospice", "rsa", "poliambulatorio", "ambulatorio",
              "istituto", "fondazione", "cura", "ospedaliero", "ospedaliera"}
# «Rossi Costruzioni S.r.l.», «VILLA DEI FIORI S.R.L.», «Villa dei Fiori S.p.A.»: il nome è di una società
RE_FORMA_DOPO = re.compile(r"(?:[ \t]{1,2}(?:[" + dati.LETTERE_MAIUSCOLE + r"][\w&'’.-]*|(?:di|dei|del|della|delle|degli|e|&|DI|DEI|DEL|DELLA|DELLE|DEGLI|E)(?![\w])|d['’]\w+)){0,4}"
                           r"[ \t]{0,2}(?<![A-Za-z0-9])(?i:" + dati.FORME_SOCIETARIE + r")(?![\w])")  # non «RSS GNR…» in colonna
RE_TITOLO = re.compile(r"(?<![\w.])" + dati.TITOLI + r"\s+")  # «explanation. The»: «on.» non è un titolo
RE_INDIZIO = re.compile(r"(?<![\w])" + dati.INDIZI_PERSONA + r"[\s:,]+(?:" + dati.TITOLI + r"\s+)?", re.I)
# (?<![ \t]{3}): dentro una lunga fila di spazi o di TAB (righe di foglio con migliaia di celle vuote, PDF impaginati)
# ogni posizione era un inizio possibile che rileggeva tutta la fila: tempi quadratici (10.000 TAB, 24 secondi). Le
# stesse etichette si trovano partendo dall'inizio della fila.
RE_ETICHETTA = re.compile(r"(?:^|(?<=\n)|(?<=\|)|(?<=\t)|(?<=  ))(?<![ \t][ \t][ \t])[ \t]*" + dati.ETICHETTE_PERSONA
                          + r"[ \t]*[:\t][ \t]*", re.I | re.M)


# campi dei modelli fiscali senza i due punti: «cognome, denominazione o ragione sociale PISAPIA   nome FEDERICA»,
# «2 Cognome CAMMARANO  3 Nome GELSOMINA»; il valore è tutto maiuscolo e finisce a due spazi, al campo dopo o a capo
_VAL_MODELLO = r"[A-ZÀ-Ý][A-ZÀ-Ý'’]+(?:[ ][A-ZÀ-Ý][A-ZÀ-Ý'’]+)?"
_FINE_CAMPO = r"(?=[ \t]{2}|[ \t]*\n|[ \t]*$|[ \t]+\d{1,2}[ \t]+[A-Za-z])"
_PARTICELLE_COGNOME = {"de", "di", "del", "della", "dello", "dei", "da", "dal", "dalla", "lo", "la", "li"}
RE_CAMPO_MODELLO = re.compile(
    rf"(?<![\w])(?i:cognome)(?:,[ \t]*(?i:denominazione[ \t]+o[ \t]+ragione[ \t]+sociale))?[ \t]+(?P<v1>{_VAL_MODELLO}){_FINE_CAMPO}"
    rf"|(?<![\w])(?i:nome)[ \t]+(?P<v2>{_VAL_MODELLO}){_FINE_CAMPO}")

# le due etichette di un modulo reso testo, in un ordine o nell'altro, con o senza i due punti, sulla stessa riga o una
# per riga: «Cognome Barbieri Nome Lucia», «Nome: Gennaro Cognome: Pappalardo», «COGNOME\nBARBIERI\nNOME\nLUCIA»
_DOPO_CAMPO = r"(?:[ \t]*:[ \t]*(?:\n[ \t]*)?|[ \t]*\n[ \t]*|[ \t]+)"
_VAL_CAMPO = rf"[{_UP}][{_LO}]+(?:['’][{_UP}][{_LO}]+)?|[{_UP}]{{2,}}(?:['’][{_UP}]+)?"
RE_CAMPI_COGNOME_NOME = re.compile(
    rf"(?<![\w])(?P<e1>(?i:cognome|nome)){_DOPO_CAMPO}(?P<v1>{_VAL_CAMPO})(?:[ \t]*[,;|]?[ \t]*|[ \t]*\n[ \t]*)"
    rf"(?P<e2>(?i:cognome|nome)){_DOPO_CAMPO}(?P<v2>{_VAL_CAMPO})(?![\w'’])")
_RE_ALTRO_NOME_CAMPO = re.compile(rf"[ \t]+({_VAL_CAMPO})(?![\w'’:])")  # «NOME: CHINEDU EMMANUEL»: il secondo nome


# cella tutta maiuscola di due-quattro parole, fra TAB o colonne di spazi (scadenzari, libri soci, elenchi stampati)
RE_CELLA_MAIUSCOLA = re.compile(r"(?:^|(?<=\t)|(?<=  ))[ ]?([A-ZÀ-Ý][A-ZÀ-Ý'’]+(?: [A-ZÀ-Ý][A-ZÀ-Ý'’]+){1,3})(?=\t|  |[ ]?$)", re.M)


_RE_CODICE_ANAGRAFICA = re.compile(r"(?<![\w])(?:\d{11}|[A-Z]{6}\d{2}[A-Z]\d{2}[A-Z]\d{3}[A-Z])(?![\w])")


def _secondo_nome(dopo) -> bool:
    """Dopo il nome c'è solo un secondo nome di battesimo («Memoli Simona Assunta»), non un cognome."""
    return len(dopo) == 1 and norm(dopo[0][2]) in NOMI_BASE and norm(dopo[0][2]) not in COGNOMI


def _cella_di_anagrafica(testo: str, i: int) -> bool:
    """Nella stessa riga, dopo la cella, c'è una partita IVA o un codice fiscale: la cella è il nome del cliente."""
    fine = testo.find("\n", i)
    return bool(_RE_CODICE_ANAGRAFICA.search(testo, i, len(testo) if fine < 0 else fine))


_RIGHE_MAIUSCOLE: tuple = (None, {})  # ultimo testo letto e, per riga (inizio, fine), la risposta


def _riga_maiuscola(testo: str, i: int) -> bool:
    global _RIGHE_MAIUSCOLE
    a = testo.rfind("\n", 0, i) + 1
    b = testo.find("\n", i)
    b = b if b >= 0 else len(testo)
    memo = _RIGHE_MAIUSCOLE  # una coppia sola, sostituita intera: un altro thread non mescola i testi
    if memo[0] is not testo:  # su un testo in una riga sola ogni nome riesaminava tutta la riga
        memo = _RIGHE_MAIUSCOLE = (testo, {})
    noto = memo[1].get((a, b))
    if noto is None:
        lettere = [c for c in testo[a:b] if c.isalpha()]
        noto = memo[1][(a, b)] = len(lettere) > 8 and sum(c.isupper() for c in lettere) / len(lettere) > 0.8
    return noto


def genere_nome(parola: str) -> str | None:
    n = norm(parola)
    if n in dati.AMBIGUI_GENERE:
        return dati.AMBIGUI_GENERE[n]
    if n in NOMI_M and n not in NOMI_F:
        return "M"
    if n in NOMI_F and n not in NOMI_M:
        return "F"
    return None


_SALUTI = {"caro", "cara", "cari", "care", "carissimo", "carissima", "carissimi", "carissime", "gentile", "gentili",
           "gentilissimo", "gentilissima", "egregio", "egregia", "egregi", "spettabile", "buongiorno", "buonasera",
           "ciao", "salve", "grazie", "bravo", "brava", "complimenti", "auguri"}


def _testo_inglese(testo: str) -> bool:
    from .inglese import lingua  # qui e non in cima: inglese.py importa questo modulo
    return lingua(testo[:20000]) == "en"


def _cognome_sconosciuto(parola: str, minuscole=frozenset()) -> bool:
    """«Bracalenti» davanti a «Giuseppe»: una parola che non è italiana né un luogo né una sigla vale come cognome."""
    ultima = re.split(r"[ \t'’]", parola)[-1]
    n = norm(ultima)
    return (len(n) >= 4 and not ultima.isupper() and ultima[:1].isupper() and n not in _SALUTI and not _non_nome(ultima) and n not in dati._GREZZE_IT
            and n not in minuscole and n not in _GIU.ABBREVIAZIONI and n not in dati.LUOGHI_IT)


_PAROLE_IT = None


def _solo_inglese(parola: str) -> bool:
    """«Blessing», «Gift», «Precious»: parola inglese che in italiano non esiste (né parola, né comune, né funzione)."""
    global _PAROLE_IT
    if _PAROLE_IT is None:
        _PAROLE_IT = frozenset(norm(r) for r in dati._righe_diz("parole_comuni_it.txt"))
    n = norm(parola)
    return (n in _PAROLE_COMUNI and n not in _PAROLE_IT and n not in _GIU.PAROLE_FUNZIONE and n not in dati.NON_NOMI
            and n not in COMUNI and n not in dati.LUOGHI_IT)


_INDICE_VICINE = None
# gli scambi tipici dell'OCR fra lettere: i/l, e/c, z/x, «rn» per «m». «Cabona» (cabina), «Vasilica» (basilica) e
# «Chiapale» (chiamate) distano poco da una parola, ma con lettere che l'OCR non confonde: sono cognomi
_SCAMBI_OCR = str.maketrans({"l": "i", "c": "e", "x": "z"})


def _chiave_ocr(parola: str) -> str:
    return parola.replace("rn", "m").translate(_SCAMBI_OCR)


def _radici_ocr(parola: str) -> tuple:
    """La chiave OCR della parola, anche senza le ultime una o due lettere («QUALIFICA», qualificata: la desinenza)."""
    c = _chiave_ocr(parola)
    return c, c[:-1], c[:-2]


def _lev_entro(a: str, b: str, k: int) -> int:
    """Distanza di Levenshtein fra a e b se è al più k, altrimenti k + 1: solo la fascia |i - j| <= k della tabella, e
    si ferma appena la distanza supera k."""
    if abs(len(a) - len(b)) > k:
        return k + 1
    fuori = k + 1
    riga = [j if j <= k else fuori for j in range(len(b) + 1)]
    for i, ca in enumerate(a, 1):
        da, a_ = max(1, i - k), min(len(b), i + k)
        nuova = [fuori] * (len(b) + 1)
        nuova[0] = i if i <= k else fuori
        for j in range(da, a_ + 1):
            nuova[j] = min(riga[j] + 1, nuova[j - 1] + 1, riga[j - 1] + (ca != b[j - 1]), fuori)
        if min(nuova[max(0, da - 1):a_ + 1]) > k:
            return fuori
        riga = nuova
    return min(riga[-1], fuori)


def _indice_vicine():
    """Parole italiane e legali (non nomi né cognomi degli elenchi) e nomi e cognomi degli elenchi, raccolti per
    inizio e per fine: le parole a una o due lettere di distanza stanno quasi sempre in uno dei due gruppi."""
    global _INDICE_VICINE
    if _INDICE_VICINE is None:
        def indice(parole):
            per = {}
            for p in parole:
                if len(p) >= 4 and p.isalpha():
                    per.setdefault(("i", p[:2], len(p)), []).append(p)
                    per.setdefault(("f", p[-3:], len(p)), []).append(p)
            return per
        persone = NOMI | COGNOMI
        lingua = ({norm(r) for r in dati._righe_diz("parole_comuni_it.txt")} | dati.LESSICO_NON_NOMI) - persone
        _INDICE_VICINE = (indice(lingua), indice(persone), frozenset(r for p in lingua for r in _radici_ocr(p)))
    return _INDICE_VICINE


def _distanza_minima(n: str, per: dict, k: int, basta: int) -> int:
    """La distanza più piccola (al più k, altrimenti k + 1) fra n e le parole dell'indice; si ferma appena trova una
    parola a distanza <= basta. Prima le parole lunghe uguali (l'OCR sbaglia soprattutto una lettera per un'altra)."""
    meglio = k + 1
    for lung in sorted(range(len(n) - k, len(n) + k + 1), key=lambda x: abs(x - len(n))):
        for chiave in (("i", n[:2], lung), ("f", n[-3:], lung)):
            for p in per.get(chiave, ()):
                meglio = min(meglio, _lev_entro(n, p, min(k, meglio)))
                if meglio <= basta:
                    return meglio
    return meglio


@functools.lru_cache(maxsize=4096)
def vicina_a_parola(parola: str) -> bool:
    """«Ricorrcnte», «Sentenxa», «Motivazlone»: una parola che non è negli elenchi dei nomi e dei cognomi e dista una
    lettera (due se lunga) da una parola italiana o legale, con le lettere che l'OCR scambia o nella desinenza, è quella
    parola storpiata dall'OCR, non un cognome. Se è altrettanto vicina a un nome o a un cognome degli elenchi («Rossl»),
    nel dubbio resta un possibile cognome."""
    n = norm(parola)
    if (len(n) < 5 or not n.isalpha() or n in NOMI or n in COGNOMI or n in _PAROLE_COMUNI
            or n in _DE.COMMON_WORDS):
        return False  # le parole esatte («Rigetto», «Blessing») le regolano le altre regole
    k = 2 if len(n) >= 8 else 1
    lingua, persone, radici_ocr = _indice_vicine()
    if not any(r in radici_ocr for r in _radici_ocr(n)):
        return False
    d = _distanza_minima(n, lingua, k, 1)
    return 1 <= d <= k and _distanza_minima(n, persone, d, d) > d


def _non_nome(parola: str) -> bool:
    n = norm(parola)
    return (n in _GIU.PAROLE_FUNZIONE or n in dati.NON_NOMI or n.rstrip(".") in dati.NON_NOMI or n in COMUNI or n in _DE.COMMON_WORDS
            or n in _PAROLE_COMUNI)


# Parole che dopo un nome di battesimo restano parole anche se un titolo le precede: indirizzi e simili. Fra le parole
# che non sono mai nomi, questi sono invece anche cognomi diffusi («il sig. Paolo Sabato»).
_MAI_COGNOMI_DOPO_NOME = {"via", "viale", "piazza", "piazzale", "corso", "largo", "vicolo", "strada", "localita", "frazione"}
_COGNOMI_NON_NOMI = {"sabato", "natale", "pasqua", "gentile"}  # «il sig. Marco Gentile»
# Mesi e parole degli atti che sono anche cognomi diffusi: accanto a un nome di battesimo (dopo un titolo, scritti tutti
# in maiuscolo o prima di «nato/a») sono il cognome («dott. APRILE Diego», «Dott.ssa FIORELLA MARZO», «per Maggio
# Vanessa, nata a…», «il sig. GIUDICE MATTIA»). Da soli restano parole: «3 maggio 2019», «il Giudice», «l'avvocato».
_COGNOMI_DI_PAROLA = {"aprile", "maggio", "marzo", "settembre", "agosto", "gennaio", "giudice", "avvocato"}
RE_NATO_DOPO = re.compile(r",?[ \t]+nat[oa][ \t]")


def _cognome_parola(w: str, nome: str, titolo: bool) -> bool:
    """«il sig. Mario Gamba», «la sig.ra Anna Inglese», «Ilaria Esposito»: una parola della lingua subito dopo un nome di
    battesimo degli elenchi curati è il cognome. Dopo un titolo basta la maiuscola; senza titolo serve che la parola stia
    negli elenchi dei cognomi (qui il nome da solo non basta: «Grazie Mario Buona giornata»)."""
    n, nn = norm(w), norm(nome)
    if (titolo and n in _COGNOMI_DI_PAROLA and nn in NOMI and nn not in dati.NOMI_PAROLA and w[:1].isupper()
            and not (w.isupper() and not nome.isupper())):
        return True  # «il sig. Dino Maggio»: dopo un titolo basta un nome degli elenchi larghi
    if nn not in NOMI_BASE or nn in dati.NOMI_PAROLA or not w[:1].isupper() or (w.isupper() and not nome.isupper()):
        return False
    if n in _COGNOMI_DI_PAROLA:
        return True
    # un luogo che è anche un cognome diffuso dell'elenco curato («Mario Ferrara», «Anna Messina») chiude la persona
    if (n in _GIU.PAROLE_FUNZIONE or n in _GIU.ABBREVIAZIONI or n in _MAI_COGNOMI_DOPO_NOME
            or (n in dati.LUOGHI_IT and n not in COGNOMI_BASE) or (n in COMUNI and n not in COGNOMI) or n in dati.LESSICO_NON_NOMI or n in _DE.COMMON_WORDS):
        return False
    if n in dati.NON_NOMI or n.rstrip(".") in dati.NON_NOMI:
        # «Luca Gentile»: dopo un nome di battesimo «Gentile» è il cognome anche senza titolo (il saluto sta davanti)
        return n in _COGNOMI_NON_NOMI and (titolo or n == "gentile")
    return titolo or n in COGNOMI_BASE or n in dati.COGNOMI_EXTRA or n in dati.COGNOMI_UFF


def _cognome_citta(w: str) -> bool:
    """«Ferrara», «Messina»: un comune che è anche un cognome diffuso dell'elenco curato (non un nome di battesimo)."""
    n = norm(w)
    return (n == "gentile") or (n in COGNOMI_BASE and (n in dati.LUOGHI_IT or n in COMUNI) and n not in NOMI and n not in _GIU.PAROLE_FUNZIONE
            and n not in dati.NON_NOMI and n not in _DE.COMMON_WORDS and n not in _PAROLE_COMUNI)


def leggi_parole(testo: str, pos: int, massimo: int = 3, stesso_rigo: bool = True, dopo_nome: bool = False,
                 nome_prima: str | None = None, titolo: bool = False, mittente: bool = False) -> list:
    """Parole maiuscole consecutive a partire da pos (separate da spazi semplici). `nome_prima`: il nome di battesimo
    che precede pos; `titolo`: pos segue un titolo («sig.»). Servono a leggere un cognome che è anche una parola."""
    parole = []
    i = pos
    while len(parole) < massimo:
        m = PAROLA_NOME.match(testo, i)
        if not m:
            break
        w = m.group(0)
        if _GIU.abbreviazione_col_punto(testo, m.end(), w):
            break  # «Anna Brafumardu Pres. Rel.»: «Pres.» è il presidente, non un pezzo del cognome
        if ((parole or dopo_nome) and testo[m.end():m.end() + 1] == ":" and " " not in w and norm(w) not in COGNOMI
                and re.search(rf"[{_UP}{_LO}][ \t]*:", testo[testo.rfind("\n", 0, pos) + 1:pos])):
            # «Nominativo: Galdi Anna Qualifica: impiegata»: la parola con i due punti è l'etichetta dopo, se la persona
            # viene già da un'etichetta sulla stessa riga (non il mittente di una chat, «[…, 07:50] Paolo Treccani: …»)
            break
        if " " in w and norm(w) not in COGNOMI and norm(w.split()[-1]) in dati.LESSICO_NON_NOMI:
            break  # «ESTREMI DEL VERSAMENTO» letto «ESTR EMI DEL VERSAMENTO»: «DEL VERSAMENTO» non è un cognome
        secondo_nome = dopo_nome and not parole and norm(w) in NOMI_BASE and norm(w) not in dati.NOMI_PAROLA  # «Paolo Maria»
        # «la sig.ra Blessing Okonkwo», «il sig. Godwin Mensah»: dopo un titolo, una parola solo inglese seguita da
        # un'altra maiuscola è il nome di battesimo (nomi africani e filippini che in inglese sono parole)
        inglese_nome = ((titolo or mittente) and not parole and not w.isupper() and _solo_inglese(w)
                        and re.match(rf"[ \t][{_UP}][{_LO}]", testo[m.end():m.end() + 3]))
        if _non_nome(w) and not secondo_nome and not inglese_nome and not (parole and norm(w) in COMUNI and norm(w) in COGNOMI):
            prima = parole[0][2] if titolo and len(parole) == 1 else nome_prima if not parole else None
            if prima and " " not in w and _cognome_parola(w, prima, titolo) and not _denominazione(testo, m.end()):
                parole.append((m.start(), m.end(), w))  # il cognome chiude la persona
            elif titolo and not parole and _cognome_citta(w):
                parole.append((m.start(), m.end(), w))  # «il sig. Ferrara», «l'avv. Messina»: dopo un titolo è il cognome
            break  # «Pasquale Ferrara»: dopo un nome, un comune che è anche cognome è il cognome
        if " " not in w and not secondo_nome and not inglese_nome and vicina_a_parola(w):
            break  # «Mario Ricorrcnte»: una parola storpiata dall'OCR, non il cognome
        parole.append((m.start(), m.end(), w))
        j = m.end()
        sp = re.match(r"[ \t]{1,2}" if stesso_rigo else r"\s{1,2}", testo[j:])
        if not sp:
            break
        i = j + sp.end()
    return parole


def _persone_del_cf(testo: str) -> list:
    """«SCARPA\tSabato\t1939-09-23\tSCRSBT39P23H703X»: sulla riga di un codice fiscale, le parole maiuscole che danno
    proprio le sue tre lettere del cognome o del nome sono il cognome e il nome (anche se sono parole: «Scarpa», «Rosa»,
    «Sabato»). Due parole su due, accanto l'una all'altra: una sola coincidenza può essere un caso."""
    out = []
    if not re.search(r"[A-Za-z]{6}\d\d", testo):
        return out
    for m in RE_CF.finditer(testo):
        cf = m.group(0).upper()
        a = testo.rfind("\n", 0, m.start()) + 1
        b = testo.find("\n", m.end())
        b = len(testo) if b < 0 else b
        if b - a > 400:
            a, b = max(a, m.start() - 200), min(b, m.end() + 200)
        parole = [(x.start() + a, x.end() + a, x.group(0)) for x in re.finditer(rf"[{_UP}][\w'’]*(?:[ ][{_UP}][\w'’]+)?", testo[a:b])
                  if not any(c.isdigit() for c in x.group(0)) and not (x.start() + a >= m.start() and x.end() + a <= m.end())]
        # anche le parole da sole: «Federica Corti (C.F. CRTFRC…)» è cognome e nome, non un nome di due parole
        parole += [(p[0] + k, p[0] + k + len(w), w) for p in parole if " " in p[2]
                   for k, w in ((0, p[2].split(" ")[0]), (p[2].index(" ") + 1, p[2].split(" ")[1]))]
        cog = [p for p in parole if len(re.sub(r"\W", "", p[2])) >= 2 and V.codice_cognome(p[2]) == cf[:3]]
        nom = [p for p in parole if len(re.sub(r"\W", "", p[2])) >= 2 and V.codice_nome(p[2]) == cf[3:6]]
        # «ANTONIETTA CF FRRNNT…»: se la prima parola da sola dà già le lettere, la seconda («CF») non è un pezzo del nome
        cog = [p for p in cog if not (" " in p[2] and V.codice_cognome(p[2].split(" ")[0]) == cf[:3])]
        nom = [p for p in nom if not (" " in p[2] and V.codice_nome(p[2].split(" ")[0]) == cf[3:6])]
        for c in cog:
            for n in nom:
                if not (c[1] <= n[0] or n[1] <= c[0]) or abs(c[0] - n[0]) > 60 or re.search(r"[^\s,;]", testo[min(c[1], n[1]):max(c[0], n[0])].replace("\t", "")):
                    continue  # vicini: separati solo da spazi, TAB o una virgola
                giorno = cf[9:11].translate(str.maketrans("LMNPQRSTUV", "0123456789"))
                genere = ("F" if int(giorno) > 40 else "M") if giorno.isdigit() else None
                for p, ruolo in ((c, "cognome"), (n, "nome")):
                    out.append(PersonaCandidata(p[0], p[1], [p], genere, 0.95, "cf", [(ruolo, p[0], p[1], None)]))
    return out


_GIORNI_NOMI = {"sabato", "domenica"}
RE_PRIMA_DI_NATO = re.compile(rf"(?<![\w'’])(?P<p>[{_UP}][{_LO}'’]+(?:[ \t][{_UP}][{_LO}'’]+){{1,2}}),?[ \t]+nat[oa][ \t]+(?:a|il|in)(?![\w])")


def _con_giorno_nome(testo: str, parole: list) -> list:
    """«Inf. Domenica Esposito», «Sabato Righetti, nato il…», «PUDDU DOMENICA»: Sabato e Domenica sono anche nomi di
    battesimo. Con la maiuscola, sulla stessa riga e attaccati a una persona ne fanno parte; dopo la persona, non se li
    segue una parola minuscola («Rossi Domenica mattina»)."""
    a, b = parole[0][0], parole[-1][1]
    caso = parole[0][2].isupper()
    m = re.search(r"(?<![\w'’])([^\W\d_]+)[ \t]$", testo[max(0, a - 16):a])
    n = norm(m.group(1)) if m else ""
    # anche un nome di battesimo degli elenchi larghi davanti a un cognome noto, dopo un punto («Inf. Cinzia Esposito»)
    nome = (len(parole) == 1 and n in NOMI and norm(parole[0][2]) in COGNOMI_BASE and not _non_nome(n)
            and n not in _PAROLE_COMUNI and n not in _DE.COMMON_WORDS and n not in dati.LESSICO_NON_NOMI)
    if m and (n in _GIORNI_NOMI or nome) and m.group(1)[:1].isupper() and (m.group(1).isupper() == caso or not caso):
        i = a - 1 - len(m.group(1))
        parole = [(i, i + len(m.group(1)), m.group(1))] + parole
    m = re.match(r"[ \t]([^\W\d_]+)(?![\w'’])(?![ \t]+[a-zà-ù])", testo[b:b + 14])
    if (m and norm(m.group(1)) in _GIORNI_NOMI and m.group(1)[:1].isupper()
            and (m.group(1).isupper() == parole[-1][2].isupper() or parole[-1][2].isupper())):  # anche «RINALDI Domenica»
        parole = parole + [(b + 1, b + 1 + len(m.group(1)), m.group(1))]
        b = parole[-1][1]
        m = re.match(r"[ \t]([^\W\d_]+)(?![\w'’])", testo[b:b + 24])  # «FORMISANO DOMENICA FILOMENA»: il secondo nome
        if m and norm(m.group(1)) in NOMI and not _non_nome(m.group(1)) and m.group(1).isupper() == parole[-1][2].isupper():
            parole = parole + [(b + 1, b + 1 + len(m.group(1)), m.group(1))]
    # «Rizzo\tDonato Enzo\t…»: il secondo nome di battesimo in fondo alla cella o alla riga fa parte della persona
    b = parole[-1][1]
    m = re.match(r" ([^\W\d_]+)(?=[\t\n,;]|$)", testo[b:b + 30])
    if (m and norm(parole[-1][2]) in NOMI_BASE and norm(m.group(1)) in NOMI_BASE and norm(m.group(1)) not in dati.NOMI_PAROLA
            and not _non_nome(m.group(1)) and m.group(1)[:1].isupper() and m.group(1).isupper() == parole[-1][2].isupper()):
        parole = parole + [(b + 1, b + 1 + len(m.group(1)), m.group(1))]
    return parole


def _inizio_frase(testo: str, i: int) -> bool:
    prima = testo[max(0, i - 4):i]
    if i == 0 or re.search(r"(?:[.!?:;\n\"«(]\s*|^\s*)$", prima) or prima.endswith("\n"):
        return True
    # riga di una risposta citata: «> > Gentile sig. …» comincia la frase come «Gentile sig. …»
    return prima.endswith(("> ", ">")) and bool(_RIGA_CITATA.search(testo, max(0, i - 40), i))


_RIGA_CITATA = re.compile(r"(?:^|\n)[ \t]*(?:>[ \t]*)+$")
# giorni e mesi abbreviati delle intestazioni delle email, seguiti da una cifra o da un altro pezzo della data
_GIORNO_MESE_BREVE = re.compile(r"(?i)mon|tue|wed|thu|fri|sat|sun|jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec|"
                                r"lun|mer|gio|ven|sab|dom|gen|mag|giu|lug|ago|set|ott|dic")
_DATA_ACCANTO = re.compile(r"\.?,?[ \t]*(?:\d{1,2}(?!\d)(?![ \t]?\d)|\d{4}(?!\d)|[IlO]\d(?!\d)|(?i:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|gen|mag|giu|lug|ago|set|ott|dic)\b)")


def _precedente(testo: str, i: int) -> str:
    m = re.search(r"([\w'’.]+)\s+$", testo[max(0, i - 20):i])
    return norm(m.group(1)) if m else ""


def _titolo_e_iniziale(testo: str, i: int) -> bool:
    """«Prof.ssa S. Sanna», «dott. S. Russo»: prima del nome c'è un'iniziale «S.» preceduta da un titolo, non «San»."""
    m = re.search(r"(?<![\w.])[Ss]\.[ \t]*$", testo[max(0, i - 6):i])
    if not m:
        return False
    a = max(0, i - 6) + m.start()
    return bool(RE_TITOLO.search(testo[max(0, a - 14):a]))


def _dopo_struttura(testo: str, i: int) -> bool:
    """«Ospedale Maria Vittoria», «Clinica Villa Serena», «Casa di Cura Santa Rita»: nome di una struttura sanitaria."""
    parole = re.findall(r"[\w'’.]+", testo[max(0, i - 30):i])[-2:]
    return any(re.split(r"['’]", norm(w))[-1] in _STRUTTURE for w in parole)


def _genere_contesto(testo: str, inizio: int) -> str | None:
    prima = testo[max(0, inizio - 30):inizio].lower()
    # il titolo subito prima vale più di uno più indietro: «La sig.ra Anna Bianchi e il sig. Luigi Verdi»
    if not prima.rstrip().endswith(dati.TITOLI_FEMMINILI) and re.search(r"\b(?:sig\.|signor|dott\.|dottor|prof\.|mr\.)\s*$", prima):
        return "M"
    for t in dati.TITOLI_FEMMINILI:
        if t in prima:
            return "F"
    if re.search(r"\b(?:sig\.|signor|dott\.|dottor|prof\.|il sottoscritto|nato|mr\.)\s*$", prima):
        return "M"
    return None


RE_SENSIBILE = re.compile(
    r"(?i)\b(?:diagnosi|anamnesi|referto|terapia|paziente|ricovero|dimissione|cartella\s+clinica|esame\s+obiettivo|posologia|"
    r"patient|diagnosis|discharge|medication|prescri\w+|clinical|symptoms?|allerg\w+|psichiatr\w+|psycholog\w+|"
    r"tribunale|ricorso|sentenza|decreto|udienza|querela|denuncia|citazione|avv\.|imputat\w+|convenut\w+|attore|"
    r"court|plaintiff|defendant|petitioner|respondent|claimant|hearing|witness|affidavit|attorney|solicitor|probate|custody)\b")


def testo_sensibile(testo: str) -> bool:
    """Testi sanitari o legali: almeno tre parole diverse del lessico clinico o giudiziario."""
    return len({m.group(0).lower() for m in RE_SENSIBILE.finditer(testo)}) >= 3


# ------------------------------------------------------------------ persone
def _parola_del_testo(w: str, minuscole: set | frozenset) -> bool:
    """La parola (o la sua ultima parte) compare anche scritta in minuscolo nello stesso documento: è una parola
    della lingua («RIGETTO» e «rigetto»), non un nome proprio. Non vale per i nomi e i cognomi degli elenchi."""
    return bool(minuscole) and re.split(r"[ '’]", w)[-1].lower() in minuscole


RE_MINUSCOLA_SCIOLTA = re.compile(r"(?<![\w'’@./\\_-])[a-zà-ÿ]{3,}(?![\w@_]|[.\-/]\w)")


def parole_minuscole(testo: str) -> frozenset:
    """Parole scritte in minuscolo nel testo corrente (non i pezzi di indirizzi email, siti e nomi di file)."""
    return frozenset(RE_MINUSCOLA_SCIOLTA.findall(testo))


def _denominazione(testo: str, fine: int) -> bool:
    """«Villa dei Fiori», «COSTA DEGLI ULIVI»: la parola apre una denominazione (particella e poi una parola maiuscola
    che non è un luogo né un nome), non è il cognome di una persona."""
    m = re.match(rf"[ \t]+(?i:dei|degli|delle|del|della|dello|dell['’]|d['’])[ \t]*([{_UP}][\w'’]+)", testo[fine:fine + 40])
    if not m:
        return False
    n = norm(m.group(1))
    return n not in dati.LUOGHI_IT and n not in dati.COMUNI_UFF and n not in NOMI and n not in COGNOMI_BASE


def parola_debole(n: str) -> bool:
    """`n` (già normalizzata) è una parola della lingua o del lessico degli atti e non sta negli elenchi curati dei
    nomi e dei cognomi: come nome di persona vale solo dove un titolo o un nome di battesimo lo dice."""
    return n not in NOMI_BASE and n not in COGNOMI_BASE and (
        _non_nome(n) or n in dati.LESSICO_NON_NOMI or n in dati._GREZZE_IT)


class _Pezzo:
    """Un pezzo di una parola composta col trattino, con la stessa interfaccia di una corrispondenza."""
    def __init__(self, a, w):
        self._a, self._w = a, w

    def group(self, _=0):
        return self._w

    def start(self):
        return self._a

    def end(self):
        return self._a + len(self._w)


def _pezzi_fuga(testo: str):
    """Le parole maiuscole del testo; un composto col trattino che contiene una parola comune («Sentenza-Brafumardu»,
    nomi di pagine e di file) si legge pezzo per pezzo, così la parola comune non diventa parte di un cognome."""
    for m in PAROLA_NOME.finditer(testo):
        w = m.group(0)
        if "-" in w and " " not in w and any(parola_debole(norm(x)) for x in w.split("-")):
            a = m.start()
            for x in w.split("-"):
                yield _Pezzo(a, x)
                a += len(x) + 1
        else:
            yield m


RE_STUDIO = re.compile(r"(?<![\w])(?i:studio)[ \t]+(?i:legale|notarile|tecnico|medico|commerciale|professionale|associato|"
                       r"avv\.|avvocati|dentistico)(?:[ \t]+(?i:associato|tributario|internazionale))?[ \t]+(?=[A-ZÀ-Ý])")
# subito prima di un cognome: «Studio Associato |Verdi», «Studio legale Rossi & |Bianchi»
RE_STUDIO_PRIMA = re.compile(RE_STUDIO.pattern[:-len(r"(?=[A-ZÀ-Ý])")] + r"(?:[A-ZÀ-Ý][\w'’]*[ \t]*(?:&|e|,)[ \t]+){0,3}$")
_AGGETTIVO = re.compile(r"(?:ic[oaie]|al[ei]|ari[oa]|iv[oa]|ens[ei])$")


# parola di una causale bancaria subito prima di «DI»/«DA»: lì è la preposizione, non l'inizio di un cognome
# («BONIFICO A FAVORE DI DESIDERIO RAFFAELE», «BONIFICO SEPA DA DESIDERIO RAFFAELE»)
_RE_CAUSALE_PRIMA = re.compile(r"(?i)(?<![\w])(?:favore|bonifico|bonif\.|bon\.|sepa|disposizione|disp\.|ordine|conto|"
                               r"accredito|addebito|rimborso|pagamento|versamento|incasso|giroconto)[ \t]+$")


class _DopoPreposizione:
    """La parte di un match dopo la preposizione: si comporta come il match per start(), end() e group(0)."""
    __slots__ = ("_a", "_b", "_w")

    def __init__(self, a: int, b: int, w: str):
        self._a, self._b, self._w = a, b, w

    def start(self, *_):
        return self._a

    def end(self, *_):
        return self._b

    def group(self, *_):
        return self._w


def _dopo_causale(m):
    """«BON. DA LUCIA BARBIERI», «BONIFICO A FAVORE DI MARIO ROSSI»: dopo la causale «DA»/«DI» è la preposizione
    davanti al nome di battesimo, non l'inizio di un cognome («Da Lucia»)."""
    w = m.group(0)
    sp = w.find(" ")
    if sp < 0 or w[:sp].upper() not in ("DA", "DI", "DE", "DAL") or norm(w[sp + 1:].strip()) not in NOMI:
        return m
    if not _RE_CAUSALE_PRIMA.search(m.string, max(0, m.start() - 20), m.start()):
        return m
    r = w[sp:].lstrip(" \t")
    return _DopoPreposizione(m.end() - len(r), m.end(), r)


# causale in maiuscolo subito prima del nome («VS DISPOSIZIONE DI BONIFICO A: VALLE GELSOMINA»): lì anche un nome fuori
# dall'elenco curato è una persona, non una parola di un titolo
_RE_CAUSALE_ANTE = re.compile(r"(?:BONIFICO|FAVORE|ORDINANTE|BENEFICIARIO|DISPOSIZIONE)(?![\w])[^\n]{0,30}$")
_RE_CAUSALE_ANTE_I = re.compile(r"(?i)(?<![\w])(?:bonifico|favore|ordinante|beneficiario|disposizione|rimborso)(?![\w])"
                                r"[^\n]{0,30}$")  # «Bonifico a Riva Vincenzo»: la sig.ra Riva, non una riva


_INIZIO_VOCE = re.compile(r"(?:^|[;:\n])[ \t]*$")  # inizio di una voce di elenco (con pos: «^» solo a inizio testo)


def _nome_davanti(testo: str, i: int, parola: str) -> bool:
    """Subito prima di `i` c'è un nome di battesimo con le stesse maiuscole di `parola` («VINCENZO RIVA»)."""
    m = re.search(r"([^\W\d_]+)[ \t]+$", testo[max(0, i - 30):i])
    return bool(m and norm(m.group(1)) in NOMI_BASE and m.group(1).isupper() == parola.isupper())


_COSTE = {"costa azzurra", "costa smeralda", "costa brava", "costa rica"}  # tratti di costa col nome di una donna
_RE_ROMANO = re.compile(r"[IVX]{2,5}")
_RE_ROMANO_DOPO = re.compile(r"[ \t]+[IVX]{2,5}(?![\w'’.])")


def candidati_persone(testo: str, modalita: str = "bilanciata", minuscole: set | frozenset | None = None) -> list[PersonaCandidata]:
    """`minuscole`: parole scritte in minuscolo nel documento intero (se il testo ne è un pezzo); servono a non
    scambiare per nome una parola comune in maiuscolo o a inizio frase."""
    out: list[PersonaCandidata] = []
    if minuscole is None:
        minuscole = parole_minuscole(testo) if modalita == "fuga" else frozenset()

    def aggiungi(parole, fonte, conf, genere=None):
        if not parole:
            return
        parole = _con_giorno_nome(testo, parole)
        if len(parole) >= 2 and fonte in ("dizionario", "cognome+nome") and norm(" ".join(p[2] for p in parole)) in dati.LUOGHI_IT:
            return  # «San Giovanni», «Santa Croce»: un luogo, non una persona
        pm_ = re.search(r"([\w'’]+)[ \t]+$", testo[max(0, parole[0][0] - 25):parole[0][0]])
        if pm_ and norm(pm_.group(1) + " " + " ".join(p[2] for p in parole)) in dati.LUOGHI_IT:
            return  # «Reggio Emilia»: «Emilia» qui è un pezzo del nome della città
        # Scarta persone celebri (vie, scuole, ospedali) se l'indizio è debole.
        if any(norm(p[2]) in dati.CELEBRI for p in parole) and _precedente(testo, parole[0][0]) in _LUOGHI_INTITOLATI:
            return
        if _precedente(testo, parole[0][0]) in _PREPOSIZIONI_SANTI and not _titolo_e_iniziale(testo, parole[0][0]):
            return
        if fonte != "titolo" and _dopo_struttura(testo, parole[0][0]):
            return
        if fonte == "dizionario" and len(parole) >= 2 and (
                (norm(parole[0][2]) in _LUOGHI_INTITOLATI and norm(parole[0][2]) not in COGNOMI_BASE)
                or norm(" ".join(p[2] for p in parole[:2])) in _COSTE):
            return  # «Teatro Massimo», «Ponte Vittorio», «Aeroporto Leonardo», «Costa Azzurra»: un luogo, non «Cognome Nome»
        romano = next((i for i, p in enumerate(parole) if _RE_ROMANO.fullmatch(p[2])), None)
        if romano is None and _RE_ROMANO_DOPO.match(testo, parole[-1][1]):
            romano = len(parole)
        if romano is not None and fonte != "titolo":
            if all(norm(p[2]) in NOMI_BASE for p in parole[:romano]):
                return  # «Federico II», «Giovanni Paolo II», «Carlo III»: solo nomi e il numero romano, un sovrano o un papa
            parole = parole[:romano]  # «Mario Rossi III»: il numero romano non è un pezzo del cognome
            if not parole:
                return
        if RE_FORMA_DOPO.match(testo, parole[-1][1]):
            return
        g = genere or _genere_contesto(testo, parole[0][0])
        out.append(PersonaCandidata(parole[0][0], parole[-1][1], parole, g, conf, fonte))

    for m in RE_TITOLO.finditer(testo):
        t = m.group(0).strip().lower()
        g = "F" if any(t.startswith(x) for x in dati.TITOLI_FEMMINILI) else None
        parole = leggi_parole(testo, m.end(), titolo=True)
        d = None if parole else re.match(r"[ \t]*([{0}][{1}]+|[{0}]+)[ \t]+(?=[{0}])".format(_UP, _LO), testo[m.end():m.end() + 40])
        if d and norm(d.group(1)) in _GIORNI_NOMI:  # «Dott. Sabato Lanzetta»: dopo un titolo il giorno è il nome
            seguito = leggi_parole(testo, m.end() + d.end(), titolo=True)
            if seguito:
                parole = [(m.end() + d.start(1), m.end() + d.end(1), d.group(1))] + seguito
        aggiungi(parole, "titolo", 0.95, g)
    for m in RE_STUDIO.finditer(testo):  # «Studio Legale Amato», «Studio legale Rossi & Bianchi»: i cognomi dei professionisti
        pos = m.end()
        for _ in range(4):
            parole = leggi_parole(testo, pos, titolo=True)
            m2 = PAROLA_NOME.match(testo, pos) if not parole else None
            if m2 and norm(m2.group(0)) in COGNOMI:  # «Studio Associato Verdi e Neri»: un cognome che è anche una parola
                parole = [(m2.start(), m2.end(), m2.group(0))]
            if not parole or not all(norm(p[2]) in COGNOMI or norm(p[2]) in NOMI or (
                    _cognome_sconosciuto(p[2], minuscole) and not _AGGETTIVO.search(norm(p[2]))) for p in parole):
                break  # «Studio Medico Pediatrico»: una parola, non un cognome
            aggiungi(parole, "titolo", 0.9)
            sep = re.match(r"[ \t]*(?:&|e|,|and)[ \t]+", testo[parole[-1][1]:])
            if not sep:
                break
            pos = parole[-1][1] + sep.end()
    for m in RE_INDIZIO.finditer(testo):
        if re.match(r"(?i)nat[oa]\s+a\b", m.group(0)):
            continue  # «nato a Nocera Inferiore»: dopo c'è un luogo (lo prendono le regole delle città), non una persona
        parole = leggi_parole(testo, m.end())
        if not parole:
            continue
        noto = any(norm(p[2]) in NOMI or norm(p[2]) in COGNOMI for p in parole)
        if not noto and (re.search(r"\n[ \t]*\n", m.group(0))
                         or any(norm(p[2]) in dati.LESSICO_NON_NOMI or _parola_del_testo(p[2], minuscole) for p in parole)):
            continue  # «RESISTENTE», riga vuota, «SVOLGIMENTO DEL PROCESSO»; «Grazie, Rigetta…» con «rigetta» nel testo
        # «il paziente Pelavecchi R.»: un cognome sconosciuto seguito dall'iniziale del nome è una persona
        iniziale = re.match(r"[ \t]+[A-Z]\.(?![\w.])", testo[parole[-1][1]:])
        forte = len(parole) >= 2 or noto or bool(iniziale)
        if forte or modalita == "fuga":
            aggiungi(parole, "indizio", 0.9 if forte else 0.6)
    for m in RE_ETICHETTA.finditer(testo):
        parole = leggi_parole(testo, m.end(), massimo=4)
        if not parole and re.search(r"(?i)cognome", m.group(0)):  # «Cognome: Ferrara»: un comune che è un cognome noto
            c = PAROLA_NOME.match(testo, m.end())
            if c and norm(c.group(0)) in COGNOMI and re.match(r"[ \t]*(?:\n|$)", testo[c.end():]):
                parole = [(c.start(), c.end(), c.group(0))]
        g = PAROLA_NOME.match(testo, m.end())
        if not parole and g and norm(g.group(0)) in _GIORNI_NOMI and re.search(r"(?i)nome|nominativo|paziente", m.group(0)):
            parole = [(g.start(), g.end(), g.group(0))]  # «NOME\tDOMENICA»: qui è il nome di battesimo
        if parole and not all(norm(p[2]) in dati.LESSICO_NON_NOMI for p in parole):
            aggiungi(parole, "etichetta", 0.9)
    for m in RE_CELLA_MAIUSCOLA.finditer(testo):  # «BRUNO NUNZIA», «APICELLA GIANPAOLO ANGELO»: la cella di un elenco
        ws = [(m.start(1) + x.start(), m.start(1) + x.end(), x.group(0)) for x in re.finditer(r"[^ ]+", m.group(1))]
        ns = [norm(w[2]) for w in ws]
        if (any(n in NOMI for n in ns) and all(n in NOMI or n in COGNOMI for n in ns)
                and not any(n in dati.LESSICO_NON_NOMI or n in dati.NON_NOMI or n in dati.LUOGHI_IT for n in ns)):
            aggiungi(ws, "etichetta", 0.85)
        elif (len(ns) == 2 and any(n in NOMI and n not in dati.NOMI_PAROLA for n in ns)
              and not any(n in dati.LESSICO_NON_NOMI or n in dati.NON_NOMI for n in ns)
              and all(n in NOMI or n in COGNOMI or n not in _PAROLE_COMUNI and n not in dati.LUOGHI_IT for n in ns)
              and _cella_di_anagrafica(testo, m.end())):
            aggiungi(ws, "etichetta", 0.85)  # «VOLLARO NUNZIA   76462190810», «GRECO CRESCENZO   VLLNNZ72P53H703S»
    for m in RE_CAMPO_MODELLO.finditer(testo):  # «2 Cognome CAMMARANO  3 Nome GELSOMINA» (CU, F24): campi senza i due punti
        parole = [(m.start(k), m.end(k), m.group(k)) for k in ("v1", "v2") if m.group(k)]
        if not any(norm(p[2]) in dati.LESSICO_NON_NOMI or norm(p[2]) in dati.NON_NOMI and norm(p[2]) not in _PARTICELLE_COGNOME
                   for p in parole):
            aggiungi(parole, "etichetta", 0.9)
    for m in RE_CAMPI_COGNOME_NOME.finditer(testo):  # «Cognome Barbieri Nome Lucia»: le etichette dicono i ruoli
        e1, e2 = m.group("e1").lower(), m.group("e2").lower()
        parole = [(m.start(k), m.end(k), m.group(k)) for k in ("v1", "v2")]
        ns = [norm(p[2]) for p in parole]
        if e1 == e2 or any(n in ("nome", "cognome") or n in dati.LESSICO_NON_NOMI or n in dati.NON_NOMI
                           or (n in _PAROLE_COMUNI and n not in NOMI and n not in COGNOMI) for n in ns):
            continue
        etichette = [e1, e2]
        if e2 == "nome":  # «NOME: CHINEDU EMMANUEL»: gli altri nomi di battesimo sulla stessa riga sono della persona
            while len(parole) < 4:
                x = _RE_ALTRO_NOME_CAMPO.match(testo, parole[-1][1])
                if not x or norm(x.group(1)) not in NOMI or x.group(1).isupper() != m.group("v2").isupper():
                    break
                parole.append((x.start(1), x.end(1), x.group(1)))
                etichette.append("nome")
        prima = len(out)
        aggiungi(parole, "etichetta", 0.95)
        if len(out) > prima:
            out[-1].ruoli = [(e, a, b, None) for e, (a, b, _) in zip(etichette, parole)]
    # Dizionario: un nome di battesimo vicino a una parola maiuscola.
    for m in map(_dopo_causale, PAROLA_NOME.finditer(testo)):
        w = m.group(0)
        n = norm(w)
        if n not in NOMI or " " in w:
            continue
        dopo = leggi_parole(testo, m.end() + 1, massimo=2, dopo_nome=True, nome_prima=w) if testo[m.end():m.end() + 1] == " " else []
        if testo[m.end():m.end() + 1] == "\n" and n in NOMI_BASE and n not in dati.NOMI_PAROLA:
            # l'OCR va a capo fra nome e cognome («sig. Edoardo↵Pellegrini»): vale se a capo c'è un cognome dell'elenco
            sotto = leggi_parole(testo, m.end() + 1, massimo=1, dopo_nome=True, nome_prima=w)
            if sotto and norm(sotto[0][2]) in COGNOMI_BASE and norm(sotto[0][2]) not in NOMI and sotto[0][2].isupper() == w.isupper():
                dopo = sotto
        if w.isupper() and n not in NOMI_BASE and _riga_maiuscola(testo, m.start()) and not (
                dopo and re.match(r"(?:DE|DI|DEL|DELLA|DA|DAL|LA|LO|LI)[ \t]", dopo[0][2])) and not _RE_CAUSALE_ANTE.search(
                    testo, max(0, m.start() - 45), m.start()):
            continue  # titoli in maiuscolo («DATI CATASTALI»): solo i nomi dell'elenco curato (o «GIACINTA DE ROSA»)
        if (w.isupper() and dopo and " " in dopo[0][2] and _riga_maiuscola(testo, m.start())
                and norm(dopo[0][2]) not in COGNOMI  # «MARIO DI MAIO»: «Di Maio» è un cognome intero
                and (_non_nome(dopo[0][2].split()[-1]) or norm(dopo[0][2].split()[-1]) not in COGNOMI)):
            continue  # «VERB ALE DI RIUNIONE», «RICEV UTA DI AVVENUTA CONSEGNA» (OCR): un titolo, non «Ale Di Riunione»
        prima = None
        pm = re.search(rf"((?:(?:De['’]|DE['’]|De|Di|Del|Della|Lo|La|Li|Da|Dal|Dalla|DE|DI|DEL|DELLA|LO|LA|LI|DA)[ \t])?(?:D['’]|Dall['’]|Dell['’]|DALL['’]|DELL['’])?"
                       rf"(?:[{_UP}][{_LO}]+|[{_UP}]{{2,}})(?:['’][{_UP}][{_LO}]+)?)[ \t]$", testo[max(0, m.start() - 40):m.start()])
        citta_cognome = (pm and _cognome_citta(pm.group(1)) and n in NOMI_BASE
                         and (norm(pm.group(1)) != "gentile" or RE_NATO_DOPO.match(testo, m.end())  # non il saluto «GENTILE ANNA,»
                              or (w.isupper() and not re.match(r"[ \t]*[,:;!]", testo[m.end():m.end() + 3]))
                              # «Presente Gentile Luca, …»: una parola sullo stesso rigo davanti, non il saluto d'apertura
                              or re.search(r"[\w)][ \t]+$", testo[max(0, m.start() - len(pm.group(0)) - 30):m.start() - len(pm.group(0))]))
                         and (n not in dati.NOMI_PAROLA or w.isupper())
                         and pm.group(1).isupper() == w.isupper() and not dopo
                         and not RE_PREP_LUOGO_IT.search(testo, max(0, m.start() - len(pm.group(0)) - 12), m.start() - len(pm.group(0))))
        if pm and (not _non_nome(pm.group(1)) or citta_cognome):
            # «Ferrara Antonio ha telefonato», «FERRARA ROSA, nata a…»: un comune che è anche un cognome diffuso,
            # davanti a un nome di battesimo e non dopo «a», «di», «per», è il cognome
            prima = (m.start() - len(pm.group(0)), m.start() - 1, pm.group(1))
            par = re.match(r"(?:DE|DI|DEL|DELLA|LO|LA|LI|DA)[ \t]", prima[2])
            if par and norm(prima[2]) not in COGNOMI and (norm(prima[2][par.end():]) in COGNOMI or _RE_CAUSALE_PRIMA.search(
                    testo, max(0, prima[0] - 20), prima[0])):
                # «BONIFICO A FAVORE DI BARBIERI ANNA»: «DI» è la preposizione, il cognome è «BARBIERI» (prima «DI
                # BARBIERI» era un'altra persona, con un altro cognome finto)
                prima = (prima[0] + par.end(), prima[1], prima[2][par.end():])
            # «Russo Spena Paolo»: davanti c'è un altro cognome dell'elenco curato, è il doppio cognome
            dc = re.search(rf"(?<![\w'’])([{_UP}][{_LO}]+|[{_UP}]{{2,}})[ ]$", testo[max(0, prima[0] - 30):prima[0]])
            if (dc and " " not in prima[2] and dc.group(1).isupper() == prima[2].isupper() and norm(dc.group(1)) in COGNOMI_BASE
                    and norm(dc.group(1)) not in NOMI and not _non_nome(dc.group(1)) and norm(prima[2]) not in NOMI):
                prima = (prima[0] - len(dc.group(0)), prima[1], testo[prima[0] - len(dc.group(0)):prima[1]])
        elif not pm and n in NOMI_BASE and (testo[m.start() - 2:m.start()] in (", ", ",\t")
                                            or testo[m.start() - 3:m.start()] == "\t\t\t"):
            # «Rossi, Mario», «"Bianchi, Anna" <…>»: rubriche e Outlook, il cognome davanti e la virgola. Solo un cognome
            # dell'elenco che non è un nome, una città o una parola («Grazie, Anna», «Milano, Mario»); un cognome che
            # è anche una parola o un comune vale solo davanti a un nome che non è una parola. Anche fra due celle
            # di CSV tra virgolette («"Rossi","Mario"», letto come «Rossi<TAB><TAB><TAB>Mario»)
            sep = 3 if testo[m.start() - 3:m.start()] == "\t\t\t" else 2
            pv = re.search(rf"(?<![\w'’-])([{_UP}][{_LO}]+|[{_UP}]{{2,}})$", testo[max(0, m.start() - 30):m.start() - sep])
            c = pv and norm(pv.group(1))
            debole = pv and (c in dati.COGNOMI_PAROLA or c in dati.COMUNI_UFF)
            # «Destinatari: Rossi, Mario; Verdi, Anna»: in un elenco (dopo «:» o «;», a inizio riga) vale anche un
            # cognome che è una parola, davanti a un nome che non lo è
            a_pv = pv and m.start() - sep - len(pv.group(1))
            voce = pv and c in dati.COGNOMI_PAROLA and n not in dati.NOMI_PAROLA and _INIZIO_VOCE.search(testo, max(0, a_pv - 20), a_pv)
            if (pv and (c in COGNOMI_BASE or voce) and c not in NOMI_BASE and c not in dati.LUOGHI_IT and not _non_nome(pv.group(1))
                    and not (debole and n in dati.NOMI_PAROLA) and pv.group(1).isupper() == w.isupper()):
                prima = (m.start() - sep - len(pv.group(1)), m.start() - sep, pv.group(1))
        elif pm and norm(pm.group(1)) in _COGNOMI_DI_PAROLA and n in NOMI_BASE and n not in dati.NOMI_PAROLA:
            a = m.start() - len(pm.group(0))
            if not re.search(r"\d[ \t]*$", testo[max(0, a - 4):a]) and (
                    (pm.group(1).isupper() and w.isupper()) or RE_TITOLO.search(testo[max(0, a - 14):a])
                    or RE_NATO_DOPO.match(testo, m.end())):
                prima = (a, m.start() - 1, pm.group(1))  # «dott. APRILE Diego», «per Maggio Vanessa, nata a…»
        if (dopo and " " in dopo[0][2] and w.isupper() and norm(dopo[0][2].split()[-1]) in dati.NON_NOMI
                and norm(dopo[0][2]) not in COGNOMI and norm(dopo[0][2].split()[-1]) not in COGNOMI):
            continue  # «VERB ALE DI UDIENZA» (l'OCR spezza «VERBALE»): particella e parola comune, non un cognome
        if (prima and dopo and w.isupper() and prima[2].isupper() and norm(re.split(r"[ '’]", prima[2])[-1]) in COGNOMI
                and norm(dopo[0][2]) not in COGNOMI and norm(dopo[0][2]) not in NOMI):
            aggiungi([prima, (m.start(), m.end(), w)], "dizionario", 0.85)  # «ROSSI MARIO VS DISP.»: il cognome è davanti
        elif (prima and dopo and w.isupper() and prima[2].isupper() and norm(prima[2]) in COGNOMI and norm(prima[2]) not in NOMI
              and dopo[0][2].isupper() and norm(dopo[0][2]) in NOMI
              and _RE_CAUSALE_ANTE.search(testo, max(0, prima[0] - 45), prima[0])):
            aggiungi([prima, (m.start(), m.end(), w), dopo[0]], "dizionario", 0.85)  # «A FAVORE DI TORTORA GELSOMINA PATRIZIA»
        elif dopo and norm(dopo[0][2]) not in NOMI and (norm(dopo[0][2]) not in dati.NON_NOMI or norm(dopo[0][2]) in _COGNOMI_DI_PAROLA):
            aggiungi([(m.start(), m.end(), w)] + dopo[:1 if norm(dopo[0][2]) in NOMI else 2][:2], "dizionario", 0.85)
        elif dopo and norm(dopo[0][2]) in NOMI and len(dopo) > 1:
            aggiungi([(m.start(), m.end(), w)] + dopo, "dizionario", 0.85)  # «Maria Grazia Esposito»
        elif (dopo and len(dopo) == 1 and n not in dati.NOMI_PAROLA and norm(dopo[0][2]) in COGNOMI_BASE
              and (n in NOMI_BASE or w.istitle() and n not in COGNOMI_BASE and norm(dopo[0][2]) not in NOMI_BASE)  # «Crescenzo Ricci»
              and (norm(dopo[0][2]) not in NOMI_BASE or norm(dopo[0][2]) in dati.COGNOMI_PAROLA)
              and dopo[0][2].isupper() == w.isupper()):
            aggiungi([(m.start(), m.end(), w), dopo[0]], "dizionario", 0.85)  # «Ilaria Esposito», «Pierpaolo Romano»
        elif prima and (w.isupper() or prima[2].isupper() or norm(prima[2]) in COGNOMI or norm(prima[2]) in _COGNOMI_DI_PAROLA or (
                n in NOMI_BASE and n not in dati.NOMI_PAROLA and (not dopo or _secondo_nome(dopo))
                and _cognome_sconosciuto(prima[2], minuscole))):
            # «ROSSI MARIO», «Rossi Mario», «Bracalenti Giuseppe», «Memoli Simona Assunta» (con il secondo nome)
            aggiungi([prima, (m.start(), m.end(), w)] + (dopo[:1] if dopo and _secondo_nome(dopo) else []), "dizionario", 0.8)
        elif n not in dati.NOMI_PAROLA and n in NOMI_BASE and (not _inizio_frase(testo, m.start()) or modalita == "fuga"):
            aggiungi([(m.start(), m.end(), w)], "nome-solo", 0.7)
        elif n not in dati.NOMI_PAROLA and n in NOMI_BASE and re.match(r"[ \t]*[,:]", testo[m.end():]):
            aggiungi([(m.start(), m.end(), w)], "nome-solo", 0.7)  # «Giulia, ti scrivo…»
    # Cognomi frequenti da soli (non parole comuni).
    for m in PAROLA_NOME.finditer(testo):
        w = m.group(0)
        n = norm(w)
        if n in COGNOMI_BASE and n not in NOMI and (n not in dati.COGNOMI_PAROLA or modalita == "fuga"):
            if n in _GIU.PAROLE_FUNZIONE or _GIU.abbreviazione_col_punto(testo, m.end(), w):
                continue  # «Di talché», «IN NOME DEL POPOLO», «Cass.»: mai un cognome da solo
            if n in _GIU.ABBREVIAZIONI and not RE_TITOLO.search(testo[max(0, m.start() - 14):m.start()]):
                continue  # «PRO-SOLVENDO», «Est»: un cognome solo con un titolo accanto
            if _inizio_frase(testo, m.start()) and n in dati.COGNOMI_PAROLA:
                continue
            if n in dati.COGNOMI_PAROLA and not RE_TITOLO.search(testo[max(0, m.start() - 14):m.start()]):
                if _denominazione(testo, m.end()):
                    continue  # «Villa dei Fiori»: una struttura, non il sig. Villa
                if (n in dati.LUOGHI_IT or n in dati.COMUNI_UFF) and RE_PREP_LUOGO_IT.search(testo[max(0, m.start() - 12):m.start()]):
                    continue  # «nato a Salerno», «Tribunale di Salerno»: qui è la città
            dopo = leggi_parole(testo, m.end() + 1, massimo=1) if testo[m.end():m.end() + 1] == " " else []
            if dopo and norm(dopo[0][2]) not in COGNOMI:
                aggiungi([(m.start(), m.end(), w)] + dopo, "cognome+nome", 0.75)
            else:
                aggiungi([(m.start(), m.end(), w)], "cognome", 0.75)
    # Chat esportate: «[08/10/2025, 18:36] Fede: …» — chi parla è una persona.
    for m in RE_CHAT.finditer(testo):
        parole = leggi_parole(testo, m.start("chi"), massimo=3, mittente=True)  # «[…] Blessing Okonkwo: …»
        if parole:
            aggiungi(parole, "chat", 0.9)
        elif _nome_minuscolo(m.group("chi").strip()):  # «[08/10/25, 18:36] marco: …»
            a = m.start("chi") + m.group("chi").find(m.group("chi").strip())
            w = m.group("chi").strip()
            out.append(PersonaCandidata(a, a + len(w), [(a, a + len(w), w)], None, 0.85, "minuscolo",
                                        [("nome", a, a + len(w), None)]))
    # nomi scritti in minuscolo dopo un saluto o una parentela: «ciao marco», «grazie giulia», «zia carmela», «hi tom»
    for m in RE_CUE_MINUSCOLO.finditer(testo):
        w = m.group("n")
        parentela = re.match(r"(?i)zi[oa]|nonn[oa]|cugin[oa]|uncle|aunt|auntie|nan|grand", m.group(0)) is not None
        if _nome_minuscolo(w, parentela):
            out.append(PersonaCandidata(m.start("n"), m.end("n"), [(m.start("n"), m.end("n"), w)], None, 0.8, "minuscolo",
                                        [("nome", m.start("n"), m.end("n"), None)]))
    for a, b in soprannomi(testo):
        aggiungi([(a, b, testo[a:b])], "soprannome", 0.9)
    # parentela: «assistita dal figlio Dmytro», «her son Kevin», «la moglie Halina»
    for m in RE_PARENTELA.finditer(testo):
        parole = leggi_parole(testo, m.end(), massimo=3)
        if parole and not (len(parole) == 1 and norm(parole[0][2]) in _DE.COMMON_WORDS):
            aggiungi(parole, "indizio", 0.85)
    # saluti e firme su una riga da sola: «Mo,» in apertura, «Rhi» dopo «Cheers,»
    lung_senza_coda = None  # len(testo.rstrip()), calcolata una volta sola e solo se serve
    for m in RE_RIGA_UNA_PAROLA.finditer(testo):
        w = m.group("n")
        if _non_nome(w) or norm(w) in _DE.COMMON_WORDS or norm(w) in _LESSICO_PRE:
            continue
        e = m.start()  # la riga prima, senza copiare tutto il testo che precede (prima: una copia per ogni riga)
        while e > 0 and testo[e - 1].isspace():
            e -= 1
        precedente = testo[testo.rfind("\n", 0, e) + 1:e]
        if lung_senza_coda is None and len(w) <= 4:
            lung_senza_coda = len(testo.rstrip())
        if m.group("virgola") or RE_CONGEDO.search(precedente) or (len(w) <= 4 and m.end() >= lung_senza_coda - 2):
            aggiungi([(m.start("n"), m.end("n"), w)], "firma", 0.8)
    for m in RE_CONGEDO_IN_RIGA.finditer(testo):  # «Cheers, Mo», «Un saluto, Fede»
        w = m.group("n")
        if not (_non_nome(w) or norm(w) in _DE.COMMON_WORDS):
            aggiungi([(m.start("n"), m.end("n"), w)], "firma", 0.8)
    # «Dwayne "Deej" Hunter», «Immacolata (Imma) Ruocco»: nome, soprannome, cognome
    for m in RE_NOME_SOPRANNOME_COGNOME.finditer(testo):
        a, c = m.group("a"), m.group("c")
        if _non_nome(a) or _non_nome(c.split()[-1]) or norm(c.split()[-1]) in _DE.COMMON_WORDS:
            continue
        if norm(a) not in NOMI and norm(c.split()[-1]) not in COGNOMI:
            continue
        parole = [(m.start("a"), m.end("a"), a), (m.start("c"), m.end("c"), c)]
        out.append(PersonaCandidata(m.start("a"), m.end("a"), parole, _genere_contesto(testo, m.start()), 0.9, "soprannome",
                                    [("nome", m.start("a"), m.end("a"), None), ("cognome", m.start("c"), m.end("c"), None)]))
    # «Kenji and Ruth Nakagawa», «Patrick and Colleen O'Donnell»: il primo nome porta lo stesso cognome
    for m in RE_COPPIA_NOMI.finditer(testo):
        a, b, c = m.group("a"), m.group("b"), m.group("c")
        if not (norm(b) in NOMI and (norm(a) in NOMI or norm(c) in COGNOMI)) or _non_nome(a) or _non_nome(c):
            continue
        parole = [(m.start("a"), m.end("a"), a), (m.start("c"), m.end("c"), c)]
        out.append(PersonaCandidata(m.start("a"), m.end("a"), parole, None, 0.85, "coppia",
                                    [("nome", m.start("a"), m.end("a"), None), ("cognome", m.start("c"), m.end("c"), None)]))
    # «G. Rosa, consigliere», «dott. G. Righetti», «C. G. Okafor»: iniziali e poi un cognome, anche se è una parola
    for m in RE_INIZIALI_COGNOME.finditer(testo):
        c = m.group("c")
        ultimo = c.split()[-1]
        # «Rimborso a G. Cammarano», «Bonifico a S. D'Angelo»: dopo la causale di un movimento è chi riceve o paga
        causale = _RE_CAUSALE_ANTE_I.search(testo, max(0, m.start() - 45), m.start())
        titolo = RE_TITOLO.search(testo[max(0, m.start() - 14):m.start()])  # «Prof.ssa S. Sanna» è una persona
        if _precedente(testo, m.start()) in _PREPOSIZIONI_SANTI and not titolo:
            continue  # «S. Giorgio», «SS. Annunziata»
        if m.group("i").strip().upper() in ("S.", "SS.") and not titolo and not (
                causale and (norm(c) not in NOMI or re.match(r"D['’]", c)) and " " not in c  # «S. D'Angelo», non «S. Antonio»
                and norm(c) not in dati.LUOGHI_IT):
            continue
        conosciuto = norm(c) in COGNOMI or norm(ultimo) in COGNOMI or norm(ultimo) in NOMI or (
            norm(ultimo) in _COGNOMI_DI_PAROLA and ultimo[:1].isupper()  # «Geom. P. Maggio», «dott. N. Marzo»
            and RE_TITOLO.search(testo[max(0, m.start() - 12):m.start() + 1]) is not None)
        if not conosciuto and (_non_nome(ultimo) or norm(ultimo) in _DE.COMMON_WORDS):
            continue
        if (not conosciuto and not RE_TITOLO.search(testo[max(0, m.start() - 12):m.start() + 1])
                and not re.match(r"[ \t]*[,;)\n]", testo[m.end():])
                and not (causale and re.match(r"(?:\t|[ ]{3,}|[ \t]*$)", testo[m.end():]))):
            continue
        out.append(PersonaCandidata(m.start("c"), m.end("c"), [(m.start("c"), m.end("c"), c)], None, 0.85, "iniziale",
                                    [("cognome", m.start("c"), m.end("c"), None)]))
    # «Presente Ferrandi M.», «ROSSI M. ha dichiarato»: un cognome seguito dall'iniziale del nome, senza titolo
    for m in RE_COGNOME_INIZIALE.finditer(testo):
        c = m.group("c")
        n = norm(c.split()[-1])
        if _GIU.abbreviazione_col_punto(testo, m.end("c"), c) or n in _GIU.PAROLE_FUNZIONE or n in _GIU.ABBREVIAZIONI:
            continue
        if n in _SALUTI and " " not in c:
            continue  # «Gentile H. Müller,», «Caro M. Rossi»: il saluto, poi l'iniziale del nome del destinatario
        if n in dati.COGNOMI_PAROLA and re.search(rf"(?<![\w]){re.escape(n)}(?![\w])", testo):
            continue  # «Villa A.» quando il testo parla anche di una «villa»: nel dubbio la parola
        noto = n in COGNOMI and (n in dati.COGNOMI_PAROLA or not _non_nome(c.split()[-1]))
        if not noto and (not _cognome_sconosciuto(c, minuscole) or _testo_inglese(testo)):
            continue  # «Coverage A.», «Exhibit B.»: in inglese «Parola X.» non indica una persona
        out.append(PersonaCandidata(m.start("c"), m.end("c"), [(m.start("c"), m.end("c"), c)], None, 0.8, "iniziale",
                                    [("cognome", m.start("c"), m.end("c"), None)]))
    # «causa Rossi c/ Bianchi», «Ferraioli c. Amendola»: le parti di una causa sono cognomi (non enti, sigle o parole)
    if "c/" in testo or "c." in testo:
        for m in RE_PARTI_CAUSA.finditer(testo):
            for k in ("a", "b"):
                c = m.group(k)
                ultimo = norm(c.split()[-1])
                if (ultimo in dati.LUOGHI_IT and ultimo not in COGNOMI_BASE) or (
                        ultimo not in COGNOMI and (_non_nome(c.split()[-1]) or not _cognome_sconosciuto(c, minuscole))):
                    break  # «INPS c/ Comune», «Roma c/ Milano»: un ente o un luogo rende incerta la coppia
            else:
                for k in ("a", "b"):
                    out.append(PersonaCandidata(m.start(k), m.end(k), [(m.start(k), m.end(k), m.group(k))], None, 0.85,
                                                "iniziale", [("cognome", m.start(k), m.end(k), None)]))
    out += _persone_del_cf(testo)
    # «che Sabato Colombo, nato a Apiro»: le parole maiuscole subito prima di «, nato a/il» sono la persona, anche se
    # sono parole o nomi celebri (non i luoghi e le parole che non sono mai nomi: «Napoli, nata il» non è nessuno)
    for m in RE_PRIMA_DI_NATO.finditer(testo):
        parole = [(x.start(), x.end(), x.group(0)) for x in re.finditer(r"\S+", m.group("p"))]
        parole = [(a + m.start("p"), b + m.start("p"), w) for a, b, w in parole]
        while parole and _non_nome(parole[0][2]) and norm(parole[0][2]) not in _GIORNI_NOMI and norm(parole[0][2]) not in NOMI:
            parole.pop(0)
        if (parole and all(norm(w) in NOMI or norm(w) in COGNOMI or norm(w) in _GIORNI_NOMI for _, _, w in parole)
                and not any(norm(w) in dati.LUOGHI_IT and norm(w) not in COGNOMI for _, _, w in parole)):
            aggiungi(parole, "nato", 0.9)
    if modalita == "fuga":
        # Ogni sequenza maiuscola a metà frase che non è una parola nota è trattata come nome proprio.
        for m in _pezzi_fuga(testo):
            w = m.group(0)
            if _inizio_frase(testo, m.start()) or _non_nome(w) or len(w) < 3:
                continue
            if _GIORNO_MESE_BREVE.fullmatch(w) and _DATA_ACCANTO.match(testo, m.end()):
                continue  # «On Wed, 20 Nov 2024 at 17:53», «Il giorno ven 23 mag 2025»: la data di una risposta citata
            if _GIU.abbreviazione_col_punto(testo, m.end(), w) or (
                    norm(w) in _GIU.ABBREVIAZIONI and not RE_TITOLO.search(testo[max(0, m.start() - 14):m.start()])):
                continue  # «Cass. civ.», «Presidente Est.», «PRO SOLUTO»
            if w.isupper() and (len(w) <= 4 or _riga_maiuscola(testo, m.start())):
                continue  # sigle (ASL, INPS, RG) e intestazioni in maiuscolo («LETTERA DI DIMISSIONE»)
            ultima = re.split(r"[ '’]", w)[-1]
            if (not ultima or _non_nome(ultima) or norm(ultima) in _DE.COMMON_WORDS or norm(w) in dati.LUOGHI_IT
                    or norm(w) in _DE.LUOGHI_EN or norm(ultima) in _PAROLE_COMUNI):
                continue  # «DI DIMISSIONE», «SOLICITOR'S», «California»
            if norm(ultima) not in NOMI_BASE and norm(ultima) not in COGNOMI_BASE and (
                    norm(ultima) in dati._GREZZE_IT or norm(ultima) in dati.LESSICO_NON_NOMI or norm(w) in dati.REGIONI
                    or _parola_del_testo(w, minuscole)):
                continue  # parola del dizionario che è anche un cognome raro («Fiori»), regione, parola usata in minuscolo
            if _denominazione(testo, m.end()) and not RE_TITOLO.search(testo[max(0, m.start() - 14):m.start()]):
                continue  # «Villa dei Fiori», «Poggio delle Rose»: una struttura
            aggiungi([(m.start(), m.end(), w)], "fuga", 0.5)
    # «Montefalcone di Val Fortore», «CAPRIATI A VOLTURNO»: le parole che con quelle vicine formano il nome di un comune
    # non sono una persona (ma solo per le regole deboli: dopo un titolo o un'etichetta la persona resta)
    out = [c for c in out if c.fonte not in ("dizionario", "fuga") or not _dentro_comune(testo, c.inizio, c.fine)]
    return out + _quattro_parole(testo, out, minuscole)


def _quattro_parole(testo: str, out: list, minuscole) -> list:
    """«Maria Grazia Esposito Abate», «Anna Maria Russo Spena»: due persone del dizionario che hanno in comune una
    parola sono una persona sola di quattro parole (due nomi e il doppio cognome). Le ultime due parole sono il
    cognome se la penultima è un cognome dell'elenco curato."""
    diz = sorted((c for c in out if c.fonte == "dizionario" and c.ruoli is None), key=lambda c: c.inizio)
    nuove = []
    for a in diz:  # «Maria Grazia Russo Spena»: il secondo cognome non sta negli elenchi
        if len(a.parole) == 3 and norm(a.parole[2][2]) in COGNOMI_BASE and testo[a.fine:a.fine + 1] == " ":
            m = PAROLA_NOME.match(testo, a.fine + 1)
            if (m and " " not in m.group(0) and m.group(0).isupper() == a.parole[2][2].isupper()
                    and norm(m.group(0)) not in NOMI and (norm(m.group(0)) in COGNOMI or _cognome_sconosciuto(m.group(0), minuscole))
                    and not _non_nome(m.group(0))):
                nuova = _persona_di_quattro(list(a.parole) + [(m.start(), m.end(), m.group(0))], a.genere)
                if nuova:
                    nuove.append(nuova)
    if len(diz) < 2:
        return nuove
    per_inizio = {}
    for c in diz:
        per_inizio.setdefault(c.parole[0][:2], []).append(c)
    for a in diz:
        for i in range(1, len(a.parole)):
            for b in per_inizio.get(a.parole[i][:2], ()):
                comuni = len(a.parole) - i
                if (b is a or len(b.parole) <= comuni or len(a.parole) + len(b.parole) - comuni != 4
                        or [p[:2] for p in a.parole[i:]] != [p[:2] for p in b.parole[:comuni]]):
                    continue
                parole = list(a.parole) + list(b.parole[comuni:])
                nuova = _persona_di_quattro(parole, a.genere)
                if nuova:
                    nuove.append(nuova)
    return nuove


def _persona_di_quattro(parole: list, genere):
    if len({p[2].isupper() for p in parole}) > 1:
        return None
    ns = [norm(p[2]) for p in parole]
    cognomi = 2 if ns[2] in COGNOMI_BASE and ns[3] not in NOMI_BASE else 1
    if any(n not in NOMI for n in ns[:4 - cognomi]):
        return None  # davanti al cognome vanno solo nomi di battesimo
    r = [("nome", p[0], p[1], None) for p in parole[:4 - cognomi]]
    r.append(("cognome", parole[4 - cognomi][0], parole[-1][1], None))
    return PersonaCandidata(parole[0][0], parole[-1][1], parole, genere, 0.86, "dizionario", r)


def _dentro_comune(testo: str, a: int, b: int) -> bool:
    x = max(0, a - 40)
    parole = [(m.start() + x, m.end() + x, m.group(0)) for m in re.finditer(r"[\w'’]+", testo[x:b + 30])]
    dentro = [k for k, p in enumerate(parole) if a <= p[0] and p[1] <= b]
    if not dentro:
        return False
    i0, j0 = dentro[0], dentro[-1]
    for i in range(max(0, i0 - 3), i0 + 1):
        for j in range(j0, min(len(parole), j0 + 3)):
            if (i < i0 or j > j0) and parole[i][2][:1].isupper() and _comune_intero(" ".join(p[2] for p in parole[i:j + 1])):
                return True
    return False


RE_NOME_SOPRANNOME_COGNOME = re.compile(
    rf"(?<![\w])(?P<a>[{_UP}][{_LO}'’-]+)[ \t]+(?:[\"“«][^\"”»\n]{{1,20}}[\"”»]|\([ \t]*[\"“]?[{_UP}][^()\n]{{0,18}}?[\"”]?[ \t]*\))[ \t]+"
    rf"(?P<c>(?:(?:Van|van|Von|von|De|de|Der|der|Den|den|Da|Di|Del|Della|Dalla|Lo|La|Le|Mac|O['’])[ \t]+)*"
    rf"(?:Mc|Mac|O['’]|D['’])?[{_UP}][{_LO}'’]+(?:-[{_UP}][{_LO}'’]+)?)(?![\w])")
RE_COPPIA_NOMI = re.compile(rf"(?<![\w])(?P<a>[{_UP}][{_LO}-]+)[ \t]+(?:and|e|&)[ \t]+(?P<b>[{_UP}][{_LO}-]+)[ \t]+"
                            rf"(?P<c>(?:Mc|Mac|O['’]|D['’])?[{_UP}][{_LO}'’]+(?:-[{_UP}][{_LO}'’]+)?)(?![\w])")
RE_INIZIALI_COGNOME = re.compile(rf"(?<![\w.])(?P<i>(?:[A-Z]\.[ \t]?){{1,3}})(?P<c>(?:(?:Lo|La|Li|De|Di|Del|Della|Dalla|Van|Mc)[ \t])?"
                                 rf"(?:Mc|Mac|O['’]|D['’]|Dell['’]|Dall['’])?[{_UP}][{_LO}'’]{{2,}}(?:-[{_UP}][{_LO}'’]+)?)(?![\w'’]|\.\w)")
RE_COGNOME_INIZIALE = re.compile(rf"(?<![\w.'’])(?P<c>(?:(?:Lo|La|Li|De|Di|Del|Della|Dalla|LO|LA|LI|DE|DI|DEL|DELLA)[ \t])?"
                                 rf"(?:[{_UP}][{_LO}'’]{{2,}}|[{_UP}]{{3,}}))[ \t](?P<i>[A-Z]\.)(?![\w.])(?![ \t]?[A-Z]\.)")
_COGNOME_PARTE = rf"(?:(?:De|Di|Del|Della|Lo|La|Li|Da)[ \t])?(?:D['’])?[{_UP}][{_LO}]+(?:['’][{_UP}][{_LO}]+)?"
RE_PARTI_CAUSA = re.compile(rf"(?<![\w'’])(?P<a>{_COGNOME_PARTE})[ \t]+c(?:/[ \t]*|\.[ \t]+)(?P<b>{_COGNOME_PARTE})(?![\w'’])")
RE_CUE_MINUSCOLO = re.compile(r"(?i:\b(?:ciao|grazie|ehi|hey|hi|hello|thanks|thx|cheers|dai|saluta(?:mi)?|auguri|bravo|brava|"
                              r"complimenti|zio|zia|nonno|nonna|cugino|cugina|uncle|aunt|auntie|nan|grandpa|grandma)\b)[ \t]*,?[ \t]+"
                              r"(?P<n>[a-zà-ÿ][a-zà-ÿ'’]{2,14})(?![\w'’])")


_NOMI_EN_BASE = {norm(x) for x in list(_DE.FIRST_M) + list(_DE.FIRST_F)}


def _nome_minuscolo(w: str, parentela: bool = False) -> bool:
    """«marco», «giulia», «tom»: un nome degli elenchi curati scritto in minuscolo che non è anche una parola comune.
    Dopo una parentela («zia carmela») valgono anche i nomi che sono parole."""
    n = norm(w)
    return (w.islower() and " " not in w and (n in NOMI_BASE or n in _NOMI_EN_BASE) and n not in _PAROLE_COMUNI
            and n not in _LESSICO_PRE and n not in _DE.COMMON_WORDS and n not in dati.NON_NOMI
            and (parentela or n not in dati.NOMI_PAROLA))


RE_CHAT = re.compile(r"^\[[^\]\n]{6,30}\][ \t]*(?P<chi>[^:\n]{2,40}):", re.M)
RE_PARENTELA = re.compile(r"(?<![\w])(?i:(?:(?:dal(?:la)?|del(?:la)?|il|la|al(?:la)?|suo|sua|his|her|their|my|our)\s+|(?=zi[oa]\s|nonn[oa]\s|cugin[oa]\s|mamma\s|papà\s|nipote\s))"
                          r"(?:figli[oa]|moglie|marito|madre|padre|fratello|sorella|nipote|nonn[oa]|zi[oa]|cognat[oa]|suocer[oa]|cugin[oa]|mamma|papà|"
                          r"compagn[oa]|fidanzat[oa]|convivente|badante|son|daughter|wife|husband|mother|father|brother|sister|"
                          r"grandson|granddaughter|nephew|niece|uncle|aunt|cousin|partner|fianc[ée]e?|carer|stepson|stepdaughter))"
                          r"[ \t]+(?=[" + dati.LETTERE_MAIUSCOLE + r"])")
RE_RIGA_UNA_PAROLA = re.compile(rf"(?m)^[ \t>]*(?P<n>[{_UP}][{_LO}'’-]{{1,14}})(?P<virgola>,)?[ \t]*$")
RE_CONGEDO = re.compile(r"(?i)(?:cheers|thanks|thank\s+you|regards|best(?:\s+wishes)?|cordiali\s+saluti|saluti|un\s+saluto|"
                        r"grazie|a\s+presto|ciao|love|yours|sincerely|xx?)[ \t!,.]*$")
RE_CONGEDO_IN_RIGA = re.compile(r"(?i:\b(?:cheers|thanks|regards|best|ciao|grazie|un\s+saluto|saluti))[ \t]*,[ \t]*"
                                rf"(?P<n>[{_UP}][{_LO}'’-]{{1,14}})[ \t]*$", re.M)
RE_TRA_VIRGOLETTE = re.compile(rf"[\"“«]\s?(?P<n>[{_UP}][\w'’-]{{1,20}})\s?[\"”»]")
RE_DETTO = re.compile(rf"(?i:\b(?:dett[oa]|soprannominat[oa]|chiamat[oa]\s+da\s+tutti|per\s+gli\s+amici|per\s+tutti|known\s+as|known\s+locally\s+as|known\s+to\s+[\w ]{{1,40}}?\s+as|aka|a\.k\.a\.|alias|chiamat[oa](?=\s+[\"“«])|chiamat[oa]\s+in\s+famiglia|"
                      rf"nicknamed|goes\s+by|called)\b)[ \t]*[\"“«]?(?P<n>[{_UP}][\w'’-]{{1,20}})")
_PAROLA_MAIUSCOLA_PRIMA = re.compile(rf"(?:[{_UP}][\w'’.-]*|sig\.|sig\.ra|sig\.na|dott\.|dott\.ssa)[ \t]*\(?[ \t]*$", re.I)


def soprannomi(testo: str) -> list[tuple[int, int]]:
    """Soprannomi: «Dave "Dazza" Pritchard», «Mancini Gianluca ("Gianni")», «sig. "Toni" Leone», «detta "Mariagrazia"»."""
    out = []
    for m in RE_TRA_VIRGOLETTE.finditer(testo):
        if _non_nome(m.group("n")) or norm(m.group("n")) in _DE.COMMON_WORDS:
            continue
        pm = re.search(r"([\w'’.-]+)[ \t]*\(?[ \t]*$", testo[max(0, m.start() - 25):m.start()])
        prec = pm.group(1) if pm else ""
        titolo = re.fullmatch(r"(?i)sig\.(?:ra|na)?|dott\.(?:ssa)?|avv\.|mr\.?|mrs\.?|ms\.?|dr\.?|signor[ae]?", prec) is not None
        nome_prima = prec[:1].isupper() and not _non_nome(prec) and norm(prec) not in _DE.COMMON_WORDS
        dm = re.match(rf"[ \t]+([{_UP}][\w'’-]+)", testo[m.end():])
        nome_dopo = dm is not None and not _non_nome(dm.group(1)) and norm(dm.group(1)) not in _DE.COMMON_WORDS
        if titolo or nome_prima or nome_dopo:
            out.append((m.start("n"), m.end("n")))
    for m in RE_DETTO.finditer(testo):
        if not _non_nome(m.group("n")):
            out.append((m.start("n"), m.end("n")))
    for m in RE_SOPRANNOME_PRIMA.finditer(testo):  # «Gigi (Luigi Valle…)», «il Marchino, Marco Serra»
        g = "n" if m.group("n") else "n2"
        w = m.group(g)
        if not _non_nome(w) and norm(w) not in _DE.COMMON_WORDS and norm(w) not in _LESSICO_PRE:
            out.append((m.start(g), m.end(g)))
    for m in RE_NOME_PARENTESI.finditer(testo):  # «del figlio Gennaro (Rino)»
        if norm(m.group("p")) in NOMI and not _non_nome(m.group("n")) and norm(m.group("n")) not in _DE.COMMON_WORDS:
            out.append((m.start("n"), m.end("n")))
    return out


RE_SOPRANNOME_PRIMA = re.compile(rf"(?:(?<![\w])(?P<n>[{_UP}][{_LO}]{{1,12}})[ \t]*\((?=[{_UP}][{_LO}]+[ \t]+[{_UP}][{_LO}]+)|"
                                 rf"(?<![\w])(?:il|la|lo|l['’])[ \t]+(?P<n2>[{_UP}][{_LO}]{{2,12}}),[ \t]+(?=[{_UP}][{_LO}]+[ \t]+[{_UP}][{_LO}]+))")
RE_NOME_PARENTESI = re.compile(rf"(?P<p>[{_UP}][{_LO}]+)[ \t]*\([ \t]*(?P<n>[{_UP}][{_LO}'’-]{{1,15}})[ \t]*\)")


def ruoli(parole: list, genere: str | None = None) -> list[tuple]:
    """Divide le parole di una persona in nomi e cognome. Restituisce [(ruolo, inizio, fine, testo)]."""
    if not parole:
        return []
    tipi = ["nome" if norm(p[2]) in NOMI else "cognome" for p in parole]
    if all(t == "cognome" for t in tipi) and len(parole) == 2 and parole[0][2].isupper() != parole[1][2].isupper():
        tipi = ["cognome", "nome"] if parole[0][2].isupper() else ["nome", "cognome"]  # «KOVALENKO Yuliya»
    elif all(t == "cognome" for t in tipi) and len(parole) >= 2:
        tutte_maiuscole = all(p[2].isupper() for p in parole)
        tipi = (["cognome"] * (len(parole) - 1) + ["nome"]) if tutte_maiuscole else (["nome"] + ["cognome"] * (len(parole) - 1))
    if all(t == "nome" for t in tipi) and len(parole) >= 2:
        # «Rossi Mario» con cognome che è anche un nome (es. «Martino Paolo»): l'ultima parola nota è il nome.
        # «Ricci Maria», «Esposito Maria»: la prima è un cognome dell'elenco curato e l'ultima no, quindi è il nome
        if parole[0][2].isupper() or (len(parole) == 2 and norm(parole[0][2]) in COGNOMI_BASE
                                      and norm(parole[1][2]) not in COGNOMI_BASE and norm(parole[1][2]) in NOMI_BASE):
            tipi[0] = "cognome"
        else:
            tipi[-1] = "cognome"
    out = []
    # Cognome composto: parole consecutive di tipo cognome diventano un'unica unità.
    i = 0
    while i < len(parole):
        if tipi[i] == "cognome":
            j = i
            while j + 1 < len(parole) and tipi[j + 1] == "cognome":
                j += 1
            out.append(("cognome", parole[i][0], parole[j][1], None))
            i = j + 1
        else:
            out.append(("nome", parole[i][0], parole[i][1], None))
            i += 1
    return out


# ------------------------------------------------------------------ schemi
# (?<![…%']): dopo un apostrofo o un «%» la parte prima della chiocciola sarebbe cominciata prima (sono fra i suoi
# caratteri); senza, in una lunga fila di «l'l'l'…» ogni apostrofo era un inizio che rileggeva tutta la fila
RE_EMAIL = re.compile(r"(?<![\w.+%'-])[A-Za-z0-9._%+'-]+@(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,24}(?![\w-])")
# Indirizzi rovinati dalla scansione o dall'a capo: spazi attorno alla chiocciola o al punto del dominio, «(at)», una
# virgola al posto del punto, la parte prima della chiocciola spezzata da «-» e a capo.
_LOCALE = r"[A-Za-z0-9._%+'-]+"
# Anche «c.rossi [at] libero [dot] it», «c.rossi(at)libero(dot)it» e l'a capo di una risposta citata
# («m.rossi@\n> yahoo.it»): prima restavano veri.
_AT_PAR = r"[ \t]?[(\[{][ \t]?(?i:at|chiocciola)[ \t]?[)\]}][ \t]?"
_DOT_PAR = r"[ \t]?[(\[{][ \t]?(?i:dot|punto)[ \t]?[)\]}][ \t]?"
_A_CAPO = r"(?:\n(?:[ \t]*>)*)?"  # a capo, con i segni «>» della citazione all'inizio della riga dopo
RE_EMAIL_ROTTA = re.compile(
    r"(?<![\w.+%'-])" + _LOCALE + r"(?:-\n" + _LOCALE + r"|,(?=[A-Za-z])" + _LOCALE + r")*"
    r"(?:[ \t]*" + _A_CAPO + r"[ \t]*@[ \t]*" + _A_CAPO + r"[ \t]*|" + _AT_PAR + r")"
    r"(?:[A-Za-z0-9-]+(?:\.|[ \t]\.[ \t]?|" + _DOT_PAR + r"|\.[ \t](?=(?:it|com|org|net|eu|gov|edu|info|legal|pro)(?![\w.-]))))+"
    r"[A-Za-z]{2,24}(?![\w-])")
# Indirizzi scritti a parole: «mario punto rossi chiocciola gmail punto com», «rossi underscore mario at libero dot it»
_SEP_PAROLA = r"[ \t]+(?i:punto|dot|underscore|trattino)[ \t]+"
RE_EMAIL_PAROLE = re.compile(
    r"(?<![\w.+@-])[A-Za-z0-9][A-Za-z0-9._-]*(?:" + _SEP_PAROLA + r"[A-Za-z0-9][A-Za-z0-9._-]*)*"
    r"[ \t]+(?i:chiocciola|at)[ \t]+[A-Za-z0-9][A-Za-z0-9-]*(?:[ \t]+(?i:punto|dot)[ \t]+[A-Za-z0-9-]+)*"
    r"[ \t]+(?i:punto|dot)[ \t]+(?i:it|com|org|net|eu|info|biz|gov|edu|legal|pro|ch|de|fr|es|uk|ro|ma|cn)(?![\w])")
_INDIZIO_EMAIL_PAROLE = re.compile(r"(?i)[ \t](?:chiocciola|at)[ \t]+[a-z0-9-]+[ \t]+(?:punto|dot)[ \t]")


_RE_EMAIL_DOM_SPEZZATO = re.compile(r"(?<![\w.+-])[A-Za-z0-9._%+-]+[ \t]?@[ \t]?[A-Za-z0-9.-]+(?:[ \t][A-Za-z0-9.-]+){1,3}")


# PDF con spaziatura larga: «m a r i o . r o s s i @ e s e m p i o . i t» (una lettera alla volta, anche più spazi)
_UNA = r"[A-Za-z0-9._%+-](?![A-Za-z0-9])"
RE_EMAIL_SPAZIATA = re.compile(rf"(?<![A-Za-z0-9._%+-])[A-Za-z0-9](?![A-Za-z0-9])(?:[ \t]+{_UNA}){{1,63}}[ \t]*@[ \t]*"
                               rf"[A-Za-z0-9](?![A-Za-z0-9])(?:[ \t]+{_UNA}){{3,63}}")


def email_spaziate(testo: str) -> list:
    out = []
    for m in RE_EMAIL_SPAZIATA.finditer(testo):
        v = m.group(0).rstrip(" \t.")
        if RE_EMAIL.fullmatch(re.sub(r"\s+", "", v)):
            out.append(Span(m.start(), m.start() + len(v), "EMAIL", v, 0.95, {"rotta": True}))
    return out


def email_dominio_spezzato(testo: str) -> list:
    """OCR: il dominio spezzato da uno spazio («rossi@ali ce.it», «zhouy@ho tm ail.it», «m.rossi@tiscali.i t»).
    Si accetta solo se, tolti gli spazi, il dominio è uno di quelli pubblici noti (o la loro PEC)."""
    out = []
    for m in _RE_EMAIL_DOM_SPEZZATO.finditer(testo):
        resto = m.group(0).split("@", 1)[1]
        inizio_dom = m.start() + len(m.group(0)) - len(resto.lstrip())  # «sabatinol @ fastw ebnet.it»
        pezzi = resto.lstrip().replace("\t", " ").split(" ")
        for k in range(len(pezzi), 1, -1):  # dal più lungo: «ho tm ail.it» prima di «ho tm»
            dom = "".join(pezzi[:k]).lower().rstrip(".")
            dopo_punto = (all(p.endswith(".") for p in pezzi[:k - 1]) and "." not in pezzi[0].rstrip(".")
                          and not any(p[:1].isupper() for p in pezzi[1:k])) and re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,6}", dom)
            if dom in dati.DOMINI_PUBBLICI or dom.startswith("pec.") and dom[4:] in dati.DOMINI_PUBBLICI or dopo_punto:
                # «mario.rossi@esempio. postacert.it»: lo spazio dopo un punto del dominio (PDF, OCR)
                fine = inizio_dom + len(" ".join(pezzi[:k]).rstrip("."))
                out.append(Span(m.start(), fine, "EMAIL", testo[m.start():fine], 0.95, {"rotta": True}))
                break
    return out


def email_ricomposta(v: str) -> str:
    """L'indirizzo scritto in una forma rotta o a parole, rimesso in forma normale («nome.cognome@dominio.it»)."""
    v = re.sub(r"\n(?:[ \t]*>)*", "\n", v)
    v = re.sub(_AT_PAR, "@", re.sub(r"-\n", "", v))
    v = re.sub(_DOT_PAR, ".", v)
    v = re.sub(r"[ \t]+(?i:chiocciola|at)[ \t]+", "@", v)
    v = re.sub(r"[ \t]+(?i:punto|dot)[ \t]+", ".", v)
    v = re.sub(r"[ \t]+(?i:underscore)[ \t]+", "_", v)
    v = re.sub(r"[ \t]+(?i:trattino)[ \t]+", "-", v)
    return re.sub(r"\s+", "", v).replace(",", ".")
# uno spazio o un a capo della scansione dentro il dominio («@esempio-p osta.it»): vale solo se finisce con un dominio
# di primo livello noto, e allora l'indirizzo intero resta vero senza questo
RE_EMAIL_DOMINIO_SPEZZATO = re.compile(
    r"(?<![\w.+%'-])" + _LOCALE + r"@(?:[A-Za-z0-9-]+\.)*[A-Za-z0-9-]+[ \t]?\n?[ \t]?(?<=[^@][ \t\n])[A-Za-z0-9-]+"
    r"(?:\.[A-Za-z0-9-]+)*\.(?:it|lt|com|org|net|eu|gov|edu|info|legal|pro)(?![\w-])")  # «lt»: «it» letto male
# il pezzo «nome.cognome » subito prima di un indirizzo spezzato dalla scansione (non «www.sito.it info@…»)
RE_PEZZO_LOCALE = re.compile(r"(?<![\w.@/:-])[A-Za-z0-9]+(?:[._][A-Za-z0-9]+)+(?<!\.it)(?<!\.com)(?<!\.org)(?<!\.net)"
                             r"(?<!\.eu)(?<!\.gov)(?<!\.info)(?:[ \t]|\r?\n)$")
RE_URL = re.compile(r"\bhttps?://[^\s<>\"')\]]+", re.I)
# tra i gruppi anche spazi doppi, tabulazioni e spazi unificatori (testo dai PDF, dai fogli di calcolo, da Word); con
# questi separatori si prende solo un codice che passa il controllo (vedi trova_schemi)
_SEP_GRUPPI = "[ \t    ]"
_RE_SEP_STRANO = re.compile("[\t    ]|  ")
RE_IBAN = re.compile(rf"(?<![A-Z0-9])[A-Z]{{2}}[    ]?\d{{2}}(?:(?:{_SEP_GRUPPI}{{1,3}}|-)?[A-Z0-9]){{11,32}}")
RE_IBAN_MINUSCOLO = re.compile(r"(?<![A-Za-z0-9])[a-z]{2}[ ]?\d{2}(?:[ \-]?[a-z0-9]){11,32}")
_DC = "[0-9LMNPQRSTUVlmnpqrstuv]"
RE_CF_GRUPPI = re.compile(rf"(?<![A-Za-z0-9])[A-Za-z]{{3}}[ ]?[A-Za-z]{{3}}[ ]?{_DC}{{2}}[A-EHLMPR-Ta-ehlmpr-t]{_DC}{{2}}[ ]?"
                          rf"[A-Za-z]{_DC}{{3}}[A-Za-z](?![A-Za-z0-9])")
RE_CF = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]{6}[0-9LMNPQRSTUVlmnpqrstuv]{2}[A-EHLMPR-Ta-ehlmpr-t][0-9LMNPQRSTUVlmnpqrstuv]{2}[A-Za-z][0-9LMNPQRSTUVlmnpqrstuv]{3}[A-Za-z](?![A-Za-z0-9])")
# Codice fiscale sporcato dalla scansione: O al posto di 0, I o l al posto di 1 (e il contrario fra le lettere).
# Vale solo se, rimesso a posto, ha la cifra di controllo giusta.
_DO = "[0-9LMNPQRSTUVlmnpqrstuvOoIi]"
_LO_CF = "[A-Za-z0158]"
# nome del file di una fattura elettronica: «IT» + codice fiscale del trasmittente + «_» + progressivo
RE_CF_CASELLE = re.compile(r"(?<![A-Za-z0-9])(?:[A-Z0-9] ){15}[A-Z0-9](?![A-Za-z0-9])")
RE_CF_FILE = re.compile(r"(?<![A-Za-z0-9])IT(?P<cf>[A-Z]{6}\d{2}[A-Z]\d{2}[A-Z]\d{3}[A-Z])(?=_[A-Za-z0-9]{1,5}(?![A-Za-z0-9]))")
RE_CF_OCR = re.compile(rf"(?<![A-Za-z0-9]){_LO_CF}{{6}}{_DO}{{2}}[A-EHLMPR-Ta-ehlmpr-t]{_DO}{{2}}{_LO_CF}{_DO}{{3}}{_LO_CF}(?![A-Za-z0-9])")
# «BRBLCU90E41 F2O5G»: spezzato in gruppi e letto male insieme (vale solo con la cifra di controllo giusta)
RE_CF_OCR_GRUPPI = re.compile(rf"(?<![A-Za-z0-9]){_LO_CF}{{3}}[ ]?{_LO_CF}{{3}}[ ]?{_DO}{{2}}[A-EHLMPR-Ta-ehlmpr-t]{_DO}{{2}}[ ]?"
                              rf"{_LO_CF}{_DO}{{3}}{_LO_CF}(?![A-Za-z0-9])")
# «C.F.», «CF», «cod. fisc.», «codice fiscale»: dopo l'etichetta il codice si legge anche spezzato da spazi, punti o a capo
RE_ETICHETTA_CF = re.compile(r"(?i)(?<![\w])(?:c\.\s?f\.|c\.?f\b|cod(?:ice)?\.?\s*fisc(?:ale\b|\.))")


def _cf_dopo_etichetta(testo: str, i: int) -> tuple[int, int] | None:
    """Inizio e fine di 16 caratteri alfanumerici dopo un'etichetta del codice fiscale, con al più tre separatori
    (spazio, punto, trattino, a capo) fra un carattere e l'altro."""
    n, j, k = len(testo), i, 0
    while j < n and k < 4 and testo[j] in " \t\n:.-":
        j, k = j + 1, k + 1
    inizio, presi, sep, fine = j, 0, 0, j
    while j < n and presi < 16:
        c = testo[j]
        if c.isascii() and c.isalnum():
            presi, sep, j = presi + 1, 0, j + 1
            fine = j
        elif c in " \t.-\n" and presi and sep < 3:
            sep, j = sep + 1, j + 1
        else:
            break
    if presi != 16 or (fine < n and testo[fine].isascii() and testo[fine].isalnum()):
        return None
    return inizio, fine


RE_PIVA = re.compile(r"(?<![\w])(?:IT\s?)?\d{11}(?!\d)")
RE_PIVA_OCR = re.compile(r"(?<![\w])(?=[\dOIl]*[OIl])[\dOIl]{11}(?![\w])")
_CIFRE_OCR_PIVA = str.maketrans("OIl", "011")
# dopo l'etichetta anche a gruppi: «P.IVA 128 153 304 64», «Partita I.V.A. n. 128.153.304.64» (prima restavano vere)
RE_PIVA_CTX = re.compile(r"(?:p\.?\s?i\.?v\.?a\.?|partita\s+i\.?v\.?a\.?|c\.?f\.?\s*/\s*p\.?\s?iva|vat|codice\s+fiscale)\s*(?:n\.?|n°|:)?\s*"
                         rf"(?P<v>(?:IT\s?)?\d(?:(?:{_SEP_GRUPPI}{{1,3}}|[ .]|[ \t]*\n[ \t]*)?\d){{10}})(?!\d)", re.I)  # anche spezzata a capo
RE_CARTA = re.compile(r"(?<![\d\w])[3-6]\d{3}(?:[ \-_]?\d){9,15}(?!\d)")
RE_CARTA_SPAZI = re.compile(rf"(?<![\d\w])[3-6]\d{{3}}(?:{_SEP_GRUPPI}{{1,3}}\d{{4}}){{2,3}}(?:{_SEP_GRUPPI}{{1,3}}\d{{1,3}})?(?!\d)")
# con spazi doppi o tabulazioni (colonne di un foglio) una carta solo a gruppi di quattro e dopo la sua etichetta;
# con gli spazi unificatori basta il gruppo di quattro
_RE_CARTA_A_QUATTRO = re.compile(r"\d{4}(?:(\s{1,3})\d{4}){2,3}(?:\1\d{1,3})?")
_RE_ETICHETTA_CARTA = re.compile(r"(?i)(?:carta|card|visa|mastercard|amex|maestro|postepay|pan)(?![\w])[^\n\d]{0,20}$")
RE_TEL_INT = re.compile(r"(?<![\w+])(?:\+|00)\s?39[\s.\-/]?\(?(?:3\d{2}|0\d{1,3})\)?(?:[\s.\-/]?\d){5,8}(?!\d)")
# «(081) 7819402»: anche il prefisso tra parentesi fa parte del numero (prima restava vero e il resto era un codice)
RE_TEL_NAZ = re.compile(r"(?<![\w+/.,\-])(?<!\d[ ])(?:\(0\d{1,3}\)[ \t]?|(?:3[1-9]\d|0\d{1,3})(?:[ \t]?/[ \t]?|[\s.\-/])?)"
                        r"\d(?:[\s.\-/]?\d){5,7}(?!\d|[.,\-]\d|[ ]\d{3,})")
RE_TEL_DOPPIO = re.compile(r"(?<![\w+/.,\-])(?P<a>0\d{1,3}[./]\d{5,8})(?:[ \t]+-?[ \t]*|[ \t]*-[ \t]*)"
                           r"(?P<b>(?:0\d{1,3}[./])?\d{6,8})(?!\d|[.,/]\d)")
# una cella intera di un CSV con la virgola («Camilla,Olivieri,361 9960308,76165.29»): RE_TEL_NAZ non parte dopo una
# virgola e non finisce prima di «,7» (sarebbero decimali); qui la virgola segue una cella che non è un numero
RE_TEL_CELLA_CSV = re.compile(r"(?:(?<=^)|(?<=,))[ \t]*\"?(?P<v>(?:\+39[ .]?)?(?:3[1-9]\d|0\d{1,3})"
                              r"[ .\-/]?\d(?:[ .\-]?\d){5,7})[ \t]*(?=\"?,|\"?[ \t]*\r?$)", re.M)
# numeri esteri con il prefisso del paese e le cifre a gruppi («+41 79 555 12 34», «+33 1 42 68 53 00»); +39 è di
# RE_TEL_INT, +1 e +44 dei telefoni inglesi (inglese.trova_telefoni_esteri)
RE_TEL_ESTERO = re.compile(r"(?<![\w+])\+(?!39|44|1[ .\-(])[1-9]\d{0,2}(?:[ .\-]\d{1,4}){2,6}(?![\d\w]|[.,]\d)")
RE_TEL_VERDE = re.compile(r"(?<![\w+/.,\-])(?:800|803|199|840|848|892|895|899)(?:[ .]?|[ \t]?/[ \t]?)\d{3}[ .]?\d{3,4}(?![\d])")
RE_TEL_CTX = re.compile(r"(?:tel(?:efono)?|cell(?:ulare)?|fax|mob(?:ile)?|whatsapp|recapito)\.?\s*(?:n\.?|:)?\s*(?P<v>\+?(?:\d|(?-i:O)(?=\d))(?:[ .\-/]?(?-i:[\dOIl])){5,15})(?![\w])", re.I)
# dopo «tel.» anche le cifre lette male dall'OCR («366 6I23413», «0894l13229»): O, I e l al posto di 0 e 1
RE_IP = re.compile(r"(?<![\d.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\d.]|\.\d)")
# IPv6 intero («2001:0db8:…:8329», otto gruppi) o abbreviato con «::» («fe80::1ff:fe23:4567:890a»), e indirizzi MAC
# («00:1A:2B:3C:4D:5E», «3c-a9-f4-12-7b-e0»): prima restavano veri o se ne rovinava a caso un gruppo
_HEX4 = "[0-9A-Fa-f]{1,4}"
RE_IPV6 = re.compile(rf"(?<![\w:.])(?:(?:{_HEX4}:){{7}}{_HEX4}|(?:{_HEX4}:){{1,6}}:(?:{_HEX4}:){{0,5}}{_HEX4}|"
                     rf"(?:{_HEX4}:){{1,7}}:|::(?:{_HEX4}:){{0,6}}{_HEX4})(?![\w:]|\.\d)")
RE_MAC = re.compile(r"(?<![\w:.\-])[0-9A-Fa-f]{2}([:\-])[0-9A-Fa-f]{2}(?:\1[0-9A-Fa-f]{2}){4}(?![\w:.\-])")
_LT = "A-HJ-NPR-TV-Z"
RE_TARGA = re.compile(rf"(?<![A-Z0-9])[{_LT}]{{2}}\s?\d{{3}}\s?[{_LT}]{{2}}(?![A-Z0-9])")
# dopo «targa», «targato», «tg.»: anche moto (AB 12345), ciclomotori (X2B4CD), targhe con la provincia (MI 5A1234),
# in minuscolo o con i trattini
RE_TARGA_CTX = re.compile(
    r"(?i:(?<![\w])(?:targ(?:a|he|at[oaie])|tg\.))[ \t]*(?:(?i:n)(?:\.|°|r\.?)?[ \t]*)?[:\-]?[ \t]*"
    r"(?P<v>(?i:[a-z]{2}[ \-]?\d{3}[ \-]?[a-z]{2}|[a-z]{2}[ \-]?[0-9a-z]{4,6}|[a-z0-9]{5,8}))(?![\w])")
RE_DOC_FORMA = re.compile(r"(?<![A-Z0-9])(?:C[A-Z]\d{5}[A-Z]{2}|A[A-Z]\s?\d{7}|[A-Z]{2}\d{7}|U1[A-Z0-9]{7}[A-Z]|8[ ]?0[ ]?3[ ]?8[ ]?0(?:[ ]?\d){15})(?![A-Z0-9])")
# la tessera sanitaria anche a gruppi («80380 00000 12345 67890»); dopo l'etichetta anche la carta d'identità
# elettronica come è stampata («CIE n° CA 12345 AB»)
RE_DOC_CTX = re.compile(
    r"(?:carta\s+d['’]identit[aà](?:\s+elettronica)?|\bC\.?\s?I\.?E?\.?|documento(?:\s+di\s+(?:riconoscimento|identit[aà]))?|"
    r"passaporto|patente(?:\s+di\s+guida)?|tessera\s+sanitaria|permesso\s+di\s+soggiorno|codice\s+(?:utente|cliente|paziente)|"
    r"badge|matricola|tessera)\s*[:\-]?\s*(?:[A-E][12]?[ \t]+)?(?:n(?:\.|°|umero|r\.?)?\s*)?[:\-]?\s*(?=(?P<v>C[A-Z][ ]\d{5}[ ]?[A-Z]{2}|[A-Z0-9][A-Z0-9]{4,20})(?![A-Za-z0-9]|[.,]\d))", re.I)
RE_PRATICA_CTX = re.compile(
    r"(?:pratica|fascicolo|protocollo|prot\.|n\.\s?r\.\s?g\.|r\.\s?g\.(?:\s?n\.\s?r\.)?|rgnr|sinistro|polizza|"
    r"contratto|ordine|fattura|cartella(?:\s+clinica)?|nosologico|ricovero|posizione|ricorso|procedimento|causa|"
    r"verbale|rapporto|denuncia|denunce|segnalazione|ticket|richiesta|rif\.|riferimento|codice\s+pratica|cod\.|preventivo|"
    r"registro|offerta|commessa|ordinativo)(?:[ \t]+(?:inps|inail|asl|clienti|denunce|generale|d'ordine))?[ \t.]*"
    r"(?:n(?:\.|°|umero|r\.?)?\s*)?[:\-]?\s*"
    # «AB 123 / 2020»: sigla, numero e anno separati da spazi (prima restava vero accanto al finto di «AB123/2020»)
    r"(?=(?P<v>(?-i:[A-Z]{1,4})[ \t]\d{1,8}[ \t]?/[ \t]?\d{2,4}(?![\w/])|[A-Z0-9][A-Z0-9/\-.]{2,30}[A-Z0-9])(?![A-Za-z0-9]|[.,]\d))", re.I)
RE_CATASTO = re.compile(
    r"(?i:(?<![\w])(?:foglio|fg|f\.|particell[ae]|part|p\.lla|mappal[ei]|map|subaltern[oi]|sub|sezione(?:\s+urbana|\s+censuaria)?|sez)\.?)"
    r"[ \t]*(?:n\.?|n°|nr\.?)?[ \t]*[:\-]?[ \t]*(?P<v>\d{1,5}(?:/\d{1,4})?(?![\w/!\]])|[A-Z]{1,2}(?![\w!\]]))")
# «Foglio2!B16», «[[foglio Foglio1]]»: un foglio di calcolo, non il foglio del catasto
RE_CATASTO_VICINO = re.compile(r"(?i)\b(?:foglio|fg\.|particell|mappal|subaltern|catast)")
RE_CATASTO_ALTRI = re.compile(r"[ \t]*(?:,|\be\b|-)[ \t]*(?P<v>\d{1,5})(?![\w/])")
RE_CIVICO = re.compile(r"(?P<sep>,?\s*(?:n\.\s?|n°\s?|nr\.?\s?|civ\.?\s?)?)(?P<civ>\d{1,4}(?!\d)(?:\s?/\s?[A-Za-z0-9]{1,3}|[A-Za-z](?![A-Za-z]))?)")
RE_CAP_CITTA = re.compile(rf"(?<![\w\-/])(?P<cap>\d{{5}})[ \t]*[-–]?[ \t]*(?P<citta>[{_UP}][\w'’]+(?:[ \t](?:[{_UP}][\w'’]+|(?:dell|all|l|d)['’][{_UP}][\w]*|di|del|sul|sull['’]|in|de['’]|de)){{0,3}})(?:[ \t]*\((?P<prov>[A-Z]{{2}})\))?")
_LUOGO = (rf"[{_UP}][\w'’]+(?:[ \t](?:[{_UP}][\w'’]+|(?:dell|all|l)['’][{_UP}]\w*|di|del|della|dei|delle|la|LA|d['’]\w+|in|sul|sull['’]\w+|al|alla|de['’]|de|"
          rf"sopra|sotto|IN|DI|DEL|DELLA|SUL|AL)){{0,4}}")
_LUOGO_CORTO = _LUOGO.replace(r"[\w'’]+", r"[\w'’]{1,60}", 1)  # per le ricerche su tutto il testo (vedi RE_CITTA_SIGLA)
_PARTICELLE_LUOGO = {"di", "del", "della", "dei", "delle", "la", "in", "sul", "al", "alla", "de", "sopra", "sotto"}
RE_CITTA_CTX = re.compile(rf"(?<![\w])(?i:nat[oa]\s+a|nat[oa]/[ao]\s+a[ \t]*:|nat[oa]\s+il\s+[\w./\- ]{{4,22}}?\s+(?:a|in)|res(?:idente|\.)\s+(?:a|in)|domiciliat[oa]\s+(?:a|in)|"
                          rf"con\s+sede\s+(?:legale\s+)?(?:a|in)|sit[oa]\s+in|abitante\s+a|vive\s+a|trasferit[oa]\s+a|comune\s+di|"
                          rf"frazione|fraz\.|localit[aà]['’]?|loc\.|quartiere|rione|borgata)\s+(?P<citta>{_LUOGO})(?:[ \t]*\((?P<prov>[A-Z]{{2}})\))?")
# «Termoidraulica Russo & C. S.n.c.», «Esposito e Figli S.n.c.»: «&» ed «e» uniscono i nomi dei soci (prima il nome
# era solo «C.» e il cognome del socio restava vero)
# (la forma può stare a capo, come la spezza l'OCR: «Officine Meccaniche Sarnesi↵S.p.A.»)
RE_AZIENDA = re.compile(rf"(?P<nome>(?:[{_UP}][\w&'’.-]*[ \t]+(?:(?:&|e)[ \t]+)?){{0,3}}?[{_UP}][\w&'’.-]*)(?:[ \t]+|[ \t]*\n[ \t]*)"
                        rf"(?P<forma>{dati.FORME_SOCIETARIE})(?![\w])")
# Coordinate bancarie scritte a parte (atti notarili, mastrini): «ABI 05428 CAB 76170», «c/c n. 1000/00012345»
RE_ABI_CAB = re.compile(r"(?<![\w])(?:(?i:cod(?:ice)?\.?[ \t]*)?(?i:abi|cab)(?i:/sp[o0]rtello)?|A\.B\.I\.|C\.A\.B\.|"
                        r"(?i:c[o0]dice[ \t]+banca(?:/p[o0]ste(?:/agenzia)?)?))[ \t]*(?:n\.|:)?[ \t]*(?P<v>\d{5})(?!\d)")
RE_CONTO_CTX = re.compile(r"(?<![\w])(?:(?i:c/c|c\.c\.|conto[ \t]+corrente|conto[ \t]+bancario|conto[ \t]+di[ \t]+deposito)|CC)"
                          r"[ \t]*(?:(?i:n\.|n°|nr\.?|num\.|numero)[ \t]*)?:?[ \t]*(?P<v>\d[\d/.\-]*\d)(?![\w/\-]|[.,]\d)")
RE_CAP_ETICHETTA = re.compile(r"(?i:\bc\.?a\.?p\.?)\s*(?:[:.]|(?i:è|e'))?\s*(?P<v>\d{5})(?!\d)")
RE_CARTA_MASCHERATA = re.compile(r"(?<![\d*])\d{4}[ -]?[\d*]{4}[ -]?[\d*]{4}[ -]?[\d*]{3,4}(?![\d*])")
# {1,60}: in una parola lunghissima senza spazi (un blocco base64 di un allegato, un JSON compresso) ogni maiuscola era
# un inizio che rileggeva tutto il resto della parola: tempi quadratici. Nessun nome di luogo è così lungo.
RE_CITTA_SIGLA = re.compile(rf"(?P<citta>[{_UP}][\w'’]{{1,60}}(?:[ \t](?:[{_UP}][\w'’]+|de['’](?=[ \t]))){{0,3}})[ \t]*\((?P<prov>[A-Z]{{2}})\)")
RE_CITTA_DATA = re.compile(rf"^[ \t]*(?P<citta>[{_UP}][\w'’]+(?:[ \t][{_UP}][\w'’]+){{0,2}}),[ \t]*(?:l[ìi][ \t]+)?(?:\d{{1,2}}[ \t]+[a-z]+[ \t]+\d{{4}}|\d{{1,2}}[/.]\d{{1,2}}[/.]\d{{2,4}})", re.M)
RE_CITTA_ETICHETTA = re.compile(rf"(?i:luogo\s+di\s+nascita|comune\s+di\s+(?:nascita|residenza)|citt[aà]\s+di\s+(?:nascita|residenza)|residenza|domicilio|citt[aà]|comune|localit[aà]|sede|residente|ubicazione(?:\s+del\s+rischio)?)[ \t]*:(?:[ \t]*|[ \t]*\n[ \t]*)(?P<citta>{_LUOGO})")  # anche a capo
RE_CITTA_PRIMA_VIA = re.compile(rf"(?P<citta>{_LUOGO_CORTO})[ \t]*,[ \t]*(?=(?i:via|viale|piazza|piazzale|corso|largo|vicolo|strada|localit[aà]|loc\.|frazione|fraz\.|quartiere)\b)")


# Uffici giudiziari ed enti pubblici: il nome dell'ufficio non è un dato personale e resta com'è; la città dopo il
# nome si sostituisce come città (mai come cognome), con lo stesso finto in ogni forma: «Tribunale di X», «TRIBUNALE
# DI X», «Trib. X», «Corte d'Appello di X», «Corte di Appello di X», «C.d.A. X», «T.A.R. Regione - X».


_CLASSI_OCR = {"i": "[il1I|]", "l": "[il1I|]", "I": "[IL1l|]", "L": "[IL1l|]", "o": "[o0]", "O": "[O0]",
               "m": "(?:m|rn)", "M": "(?:M|RN)"}


def parola_ocr(parola: str, tolleranza: int | None = None) -> str:
    """Schema della parola come la storpia l'OCR: 1/l/I e 0/O scambiati, «rn» per «m», spazi singoli dentro la parola
    («Tribu nale», «R o m a»). Sulle parole lunghe (7 lettere e più) anche una lettera qualsiasi diversa, due da 10 in
    su (mai la prima): «Tribunalc», «Sanitarla». Serve solo dentro il nome di un ente o di una denominazione protetta,
    mai per riconoscere un cognome. Lo schema non ha ripetizioni annidate: il confronto resta lineare."""
    if tolleranza is None:
        tolleranza = 2 if len(parola) >= 10 else 1 if len(parola) >= 7 else 0
    classi = [_CLASSI_OCR.get(c, re.escape(c)) for c in parola]
    qualsiasi = ["[^\\W_]"] * len(parola)
    n = len(parola)

    def da(i: int, resto: int) -> str:
        if i == n:
            return ""
        spazio = "[ \\t]?" if 0 < i < n - 1 else ""  # lo spazio va dopo la lettera i, prima della successiva
        esatta = classi[i] + spazio + da(i + 1, resto)
        if resto and i > 0:
            return "(?:" + esatta + "|" + qualsiasi[i] + spazio + da(i + 1, resto - 1) + ")"
        return esatta

    return da(0, tolleranza)


_UFFICI = (parola_ocr("tribunale") +
           r"(?:[ \t]+(?:civile|penale|ordinario|amministrativo[ \t]+regionale|per[ \t]+i[ \t]+minorenni|dei[ \t]+minorenni|"
           r"di[ \t]+sorveglianza|del[ \t]+riesame|del[ \t]+lavoro|fallimentare))*|trib\.|" +
           parola_ocr("corte") + r"[ \t]+(?:d['’][ \t]?|di[ \t]+)(?:" + parola_ocr("appello") + r"|app\.|assise(?:[ \t]+(?:d['’][ \t]?|di[ \t]+)appello)?)|c\.[ \t]?d\.[ \t]?a\.|cda|"
           r"(?:ufficio[ \t]+del[ \t]+)?giudice[ \t]+di[ \t]+pace|g\.[ \t]?d\.[ \t]?p\.|gdp|"
           r"procura(?:[ \t]+generale)?(?:[ \t]+della[ \t]+repubblica)?|questura|prefettura|"
           r"t\.[ \t]?a\.[ \t]?r\.|tar|commissione[ \t]+tributaria(?:[ \t]+(?:provinciale|regionale))?|"
           r"corte[ \t]+di[ \t]+giustizia[ \t]+tributaria(?:[ \t]+di[ \t]+(?:primo|secondo)[ \t]+grado)?|"
           r"a\.[ \t]?s\.[ \t]?l\.|asl|inps|inail|agenzia[ \t]+delle[ \t]+entrate|ordine[ \t]+degli[ \t]+avvocati|"
           r"consiglio[ \t]+dell['’]ordine[ \t]+degli[ \t]+avvocati|camera[ \t]+di[ \t]+commercio|unep")
_SEQ_UFFICIO = rf"[{_UP}][\w'’]+(?:[ \t](?:[{_UP}][\w'’]+|(?i:di|del|della|dei|delle|in|sul|al|alla|de)(?![\w])|d['’]\w+)){{0,4}}"
RE_UFFICIO = re.compile(rf"(?<![\w.])(?P<uff>(?i:{_UFFICI}))(?![\w])"
                        rf"(?P<mezzo>[ \t]+(?i:presso[ \t]+il[ \t]+tribunale[ \t]+)?(?:(?i:di|d[l1]|del|della|per[ \t]+il|per[ \t]+la|per[ \t]+l['’])[ \t]*|[-–][ \t]*)?)"
                        rf"(?P<luogo>{_SEQ_UFFICIO})")
# (la sezione può andare a capo, come la spezza l'OCR: «TAR Campania, sezione↵staccata di Salerno»)
_SPAZIO_O_A_CAPO = r"(?:[ \t]+|[ \t]*\n[ \t]*)"
RE_SEDE_UFFICIO = re.compile(rf"(?P<mezzo>[ \t]*(?:[-–,][ \t]*)?(?i:(?:sez(?:ione|\.){_SPAZIO_O_A_CAPO}(?:staccata{_SPAZIO_O_A_CAPO})?"
                             rf"|sede[ \t]+)(?:di{_SPAZIO_O_A_CAPO})?)?)(?P<luogo>{_SEQ_UFFICIO})")


def _luogo_ufficio(seq: str, sicuro: bool) -> str:
    """Il nome di luogo all'inizio di `seq`: il più lungo che sta negli elenchi dei luoghi; altrimenti, se una
    preposizione lo introduce (`sicuro`), le parole fino alla prima che è una parola comune («Salerno Sezione Lavoro»)."""
    parole = seq.split()
    for k in range(len(parole), 0, -1):
        n = norm(" ".join(parole[:k]))
        if n in dati.LUOGHI_IT or n in dati.COMUNI_UFF or (k > 1 and n in dati.LOCALITA_UFF):
            return " ".join(parole[:k])
    if not sicuro:
        return ""
    tenute = []
    for w in parole:
        if w[:1].islower():
            if not tenute:
                break
            tenute.append(w)
            continue
        if norm(w) in dati.NON_NOMI or norm(w) in _PAROLE_COMUNI or norm(w) in dati._GREZZE_IT or norm(w) in dati.REGIONI:
            break
        tenute.append(w)
    while tenute and tenute[-1][:1].islower():
        tenute.pop()
    return " ".join(tenute)


RE_UFFICIO_SOLO = re.compile(r"(?<![\w.])(?i:(?:suprema[ \t]+)?corte[ \t]+(?:suprema[ \t]+)?(?:di[ \t]+cassazione|dei[ \t]+conti|costituzionale|"
                             r"d['’][ \t]?assise|di[ \t]+giustizia(?:[ \t]+dell['’]unione[ \t]+europea)?|europea[ \t]+dei[ \t]+diritti[ \t]+dell['’]uomo)|"
                             r"consiglio[ \t]+di[ \t]+stato|consiglio[ \t]+superiore[ \t]+della[ \t]+magistratura|giudice[ \t]+di[ \t]+pace|"
                             r"casa[ \t]+di[ \t]+cura|agenzia[ \t]+delle[ \t]+entrate|guardia[ \t]+di[ \t]+finanza)(?![\w])")


def uffici(testo: str) -> list[Span]:
    """Uffici con la loro città: un solo intervallo «UFFICIO» che protegge il nome dell'ufficio (e la regione dopo
    «T.A.R.») e porta in `meta` dove sta la città da sostituire. Gli uffici senza città («Corte dei Conti») hanno un
    intervallo senza città: nessuna parola del nome diventa una persona."""
    out = [Span(m.start(), m.end(), "UFFICIO", m.group(0), 0.95, {"citta": []}) for m in RE_UFFICIO_SOLO.finditer(testo)]
    for m in RE_UFFICIO.finditer(testo):
        seq, a = m.group("luogo"), m.start("luogo")
        citta = []
        if norm(seq.split()[0]) in dati.REGIONI or norm(" ".join(seq.split()[:2])) in dati.REGIONI:  # «T.A.R. Campania - Salerno»
            k = 2 if norm(" ".join(seq.split()[:2])) in dati.REGIONI else 1
            fine = a + len(" ".join(seq.split()[:k]))
            if " ".join(seq.split()[:k]) != testo[a:fine]:
                continue
            resto = " ".join(seq.split()[k:])
            sede = (re.match(rf"[ \t]+(?P<mezzo>)(?P<luogo>{_SEQ_UFFICIO})", testo[fine:]) if resto else None) or RE_SEDE_UFFICIO.match(testo, fine)
            if sede:
                base = fine if resto else 0
                c = _luogo_ufficio(sede.group("luogo"), bool(sede.group("mezzo").strip()))
                if c:
                    ca = base + sede.start("luogo")
                    citta.append((ca, ca + len(c)))
                    fine = ca + len(c)
        else:
            con_prep = bool(m.group("mezzo").strip())
            c = _luogo_ufficio(seq, con_prep)
            if not c or testo[a:a + len(c)] != c:
                continue
            citta.append((a, a + len(c)))
            fine = a + len(c)
        out.append(Span(m.start(), fine, "UFFICIO", testo[m.start():fine], 0.95, {"citta": citta}))
    return out


# ------------------------------------------------------------------ enti pubblici e numeri degli atti (atti_pubblici)
# Con Configurazione(atti_pubblici=True) l'ente con il suo luogo resta vero e intero: «Tribunale di Salerno», «ASL
# Salerno», «ASL SA/1», «ASL Napoli 1 Centro», «INPS di Salerno», «Agenzia delle Entrate - Direzione Provinciale di
# Salerno», «Comune di Salerno». La città di una persona («nato a Salerno», «residente in Salerno») resta un dato.
_DI_OCR = r"(?:d[i1l]|del|della|dell['’]|DI|DEL|DELLA|DELL['’])"
_ENTI = (_UFFICI + r"|tribunale[ \t]+(?:di[ \t]+)?sorveglianza|"
         r"a\.[ \t]?s\.[ \t]?p\.|asp|a\.?[ \t]?u\.?[ \t]?s\.?[ \t]?l\.|ausl|u\.[ \t]?s\.[ \t]?l\.|usl|ulss|asst|ats|asur|asrem|"
         r"a\.[ \t]?o\.[ \t]?u\.|aou|a\.[ \t]?o\.[ \t]?r\.[ \t]?n\.|aorn|a\.[ \t]?o\.|(?-i:AO|Ao)|irccs|" +
         parola_ocr("azienda") + r"[ \t]+(?:" + parola_ocr("sanitaria") + r"(?:[ \t]+(?:" + parola_ocr("locale") + r"|provinciale|territoriale))?|ospedaliera(?:[ \t]+universitaria)?|"
         r"ospedaliero[ \t-]+universitaria|(?:unit[aà]|u\.)[ \t]+sanitaria[ \t]+locale|socio[ \t-]+sanitaria[ \t]+territoriale)|"
         r"(?-i:" + "|".join(parola_ocr(w, 0) for w in ("Regione", "REGIONE", "Provincia", "PROVINCIA", "Comune", "COMUNE")) + r"|Citt[aà][ \t]+[Mm]etropolitana|CITT[AÀ][ \t]+METROPOLITANA)|"
         r"agenzia[ \t]+delle[ \t]+entrate(?:[ \t]*[-–][ \t]*riscossione)?|ordine[ \t]+(?:degli|dei)[ \t]+[a-zà-ù]+(?:[ \t]+[a-zà-ù]+){0,4}?|"
         r"ispettorato(?:[ \t]+(?:territoriale|provinciale|regionale))?[ \t]+del[ \t]+lavoro|ufficio[ \t]+territoriale[ \t]+del[ \t]+governo|"
         r"avvocatura[ \t]+(?:distrettuale[ \t]+)?dello[ \t]+stato|corte[ \t]+dei[ \t]+conti(?:[ \t]*[-–,]?[ \t]*sezione[ \t]+(?:giurisdizionale|regionale)[ \t]+(?:di[ \t]+controllo[ \t]+)?per[ \t]+la)?|"
         r"tribunale[ \t]+amministrativo[ \t]+regionale(?:[ \t]+(?:per[ \t]+la|del|della))?|tar|"
         # uffici dei registri e degli archivi citati negli atti notarili, nelle visure e nelle relazioni di c.t.u.
         r"conservatoria(?:[ \t]+dei[ \t]+registri[ \t]+immobiliari)?|ufficio[ \t]+provinciale(?:[ \t]+del[ \t]+territorio)?|"
         r"distretto[ \t]+notarile|consiglio[ \t]+notarile|archivio[ \t]+notarile(?:[ \t]+distrettuale)?|"
         r"registro[ \t]+delle[ \t]+imprese|ufficio[ \t]+del[ \t]+registro")
# dopo il nome: «di», «sede di», «- Direzione Provinciale di», «presso il Tribunale di», un trattino
_MEZZO_ENTE = (rf"[ \t]*(?:[-–,][ \t]*)?(?:(?i:(?:direzione|ufficio|sede|sezione|sez\.)(?:[ \t]+(?:provinciale|regionale|territoriale|"
               rf"distaccata|staccata|locale))?)[ \t]+(?:{_DI_OCR}[ \t]+)?|(?i:presso[ \t]+(?:il|la)[ \t]+[a-zà-ù' ]{{3,40}}?[ \t]+di)[ \t]+|"
               rf"(?i:per[ \t]+(?:il|la|l['’])|di|d[1l]|del|della|dell['’]|dei)[ \t]*)?")


def _a_capo_ocr(schema: str) -> str:
    """Lo stesso schema, con un solo a capo ammesso dove c'è uno spazio: l'OCR va a capo a metà del nome dell'ente
    («l'ASL↵Salerno», «la Corte↵d'Appello di Salerno», «il Giudice di Pace di↵Salerno»). Una riga vuota no."""
    return (schema.replace("[ \\t]+", "(?:[ \\t]+(?:\\n[ \\t]*)?|\\n[ \\t]*)").replace("[ \\t]*", "[ \\t]*(?:\\n[ \\t]*)?")
            .replace("[a-zà-ù' ]", "[a-zà-ù' \\n]"))


RE_ENTE = re.compile(rf"(?<![\w.])(?P<ente>(?i:{_a_capo_ocr(_ENTI)}))(?![\w])(?P<mezzo>{_a_capo_ocr(_MEZZO_ENTE)})(?P<luogo>{_SEQ_UFFICIO})?")
# «ASL SA/1», «ASL NA 2 Nord», «ASL Napoli 1 Centro», «ASL Salerno (SA)»: codice, numero e zona dopo il luogo
RE_CODA_ENTE = re.compile(r"(?:[ \t]*/?[ \t]?\d{1,2}(?![\d/]))?(?:[ \t]+(?i:centro|nord|sud|est|ovest|nord[ \t-]+(?:est|ovest)|sud[ \t-]+(?:est|ovest)))?"
                          r"(?:[ \t]*\([A-Z]{2}\))?")
RE_SIGLA_ENTE = re.compile(r"[ \t]+(?:[A-Z]{2}[ \t]?/?[ \t]?\d{1,2}|[A-Z][a-z][ \t]?/[ \t]?\d{1,2})(?![\w/])")
_LUOGO_PERSONA = re.compile(r"(?i)(?:\bnat[oa]|\bresident[ei]|\bdomiciliat[oaie]|\bsit[oaie]|\bubicat[oaie]|\babitant[ei]|\btrasferit[oaie]|"
                            r"\bimmobil[ei]|\bterren[oi]|\bfabbricat[oi]|\bcatast\w*|\bcensit[oaie]|\bnel(?:la)?|\bdel\s+territorio)\s*$")
_ENTI_LOCALI = re.compile(r"(?i)regione|provincia|comune|citt")
_TITOLO_DOPO = re.compile(r"(?i)(?:dott|dr|avv|prof|sig|ing|geom|rag|arch)\.?(?:ssa|ra)?(?![\w])")


def _luogo_ente(seq: str, con_prep: bool) -> str:
    """Il luogo dopo il nome dell'ente: il più lungo che sta negli elenchi dei luoghi o delle regioni; un luogo
    sconosciuto solo dopo una preposizione, e mai una parola che è un nome o un cognome (una persona non si congela)."""
    parole = seq.split()
    for k in range(min(len(parole), 5), 0, -1):
        n = norm(" ".join(parole[:k]))
        if n in dati.LUOGHI_IT or n in dati.COMUNI_UFF or n in dati.REGIONI or (k > 1 and n in dati.LOCALITA_UFF):
            return " ".join(parole[:k])
    if not con_prep:
        return ""
    tenute = []
    for w in parole[:3]:
        n = norm(w)
        if (w[:1].islower() or n in NOMI or n in COGNOMI or n in dati.NON_NOMI or n in _PAROLE_COMUNI
                or n in dati._GREZZE_IT or _TITOLO_DOPO.fullmatch(w)):
            break
        tenute.append(w)
    return " ".join(tenute[:1]) if tenute else ""


def enti_pubblici(testo: str) -> list[tuple[int, int]]:
    """Intervalli «ente + luogo» da lasciare veri (solo con atti_pubblici). Senza luogo l'ente da solo non si
    congela: le parole dell'ente non sono comunque mai persone né luoghi."""
    out = []
    for m in RE_ENTE.finditer(testo):
        ente = m.group("ente")
        if _ENTI_LOCALI.match(ente) and _LUOGO_PERSONA.search(testo[max(0, m.start() - 30):m.start()]):
            continue  # «residente nel Comune di Eboli», «immobile sito nel Comune di Eboli»: il luogo di una persona
        fine = m.end("ente")
        seq = m.group("luogo")
        if seq:
            con_prep = bool(m.group("mezzo").strip(" \t-–,"))
            luogo = _luogo_ente(seq, con_prep)
            if luogo and testo.startswith(luogo, m.start("luogo")):
                fine = m.start("luogo") + len(luogo)
                if norm(luogo) in dati.REGIONI:  # «T.A.R. Campania - Salerno», «TAR Campania, sez. Salerno»
                    sede = RE_SEDE_UFFICIO.match(testo, fine)
                    altro = _luogo_ente(sede.group("luogo"), bool(sede.group("mezzo").strip())) if sede else ""
                    if altro and testo.startswith(altro, sede.start("luogo")):
                        fine = sede.start("luogo") + len(altro)
                coda = RE_CODA_ENTE.match(testo, fine)
                fine = coda.end() if coda else fine
        if fine == m.end("ente"):
            sigla = RE_SIGLA_ENTE.match(testo, fine)  # «ASL SA/1», «Asl Sa/2», «ASL NA 2»
            if sigla and not m.group("mezzo").strip():
                fine = sigla.end()
            else:
                continue
        out.append((m.start(), fine))
    return out


# Numeri degli atti: sentenze, ordinanze, decreti, ruoli (R.G., N.R.G., RGNR), delibere (DGR, DGRC, D.C.A.),
# deliberazioni, determine, repertori, cronologici, protocolli. Anche con l'OCR («2O19», «I23»).
_CIFRA_OCR = r"[0-9OIl]"
# anche con l'anno davanti, come nei protocolli: «prot. n. 2018/197348», «Prot. 2023/45597»
_NUM_ATTO = (rf"(?:(?:19|20)\d\d[ \t]?/[ \t]?\d{{5,8}}(?![\w/])|"
             rf"(?=[0-9OIl]*\d){_CIFRA_OCR}{{1,7}}(?:[ \t]?/[ \t]?(?=[0-9OIl]*\d){_CIFRA_OCR}{{2,4}})?"
             rf"(?:[-/](?:[A-Z]{{1,3}}|\d{{1,2}}))?(?![\w/]))")
_ETICHETTA_ATTO = (r"(?:sentenz[ae]|sent\.|ordinanz[ae]|ord\.|decret[oi](?:[ \t]+(?:ingiuntiv[oi]|dirigenzial[ei]|commissarial[ei]|"
                   r"presidenzial[ei]|del[ \t]+commissario[ \t]+ad[ \t]+acta|regional[ei]|sindacal[ei]))?|d\.[ \t]?i\.|decr\.|"
                   r"provvediment[oi]|fattur[ae]|fatt\.|ft\.|r\.[ \t]?n\.[ \t]?g\.|rng|r\.(?=[ \t]*\d)|r\.[ \t]?g\.(?:[ \t]?n\.[ \t]?r\.|[ \t]?l\.|[ \t]?a\.[ \t]?c\.|[ \t]?e\.)?|n\.[ \t]?r\.[ \t]?g\.|"
                   r"rgnr|rgl|rge|rgac|r\.?g\.?[ \t]+gip|rg(?=[ \t]*(?:n\.|n°|nr\.?)?[ \t]*\d)|ruolo(?:[ \t]+generale)?|cron\.|cronologico|rep\.|repertorio|racc\.|raccolta|"
                   r"prot\.|protocollo|delibera(?:zion[ei])?|delib\.|d\.[ \t]?g\.[ \t]?r\.(?:[ \t]?c\.)?|dgrc?|d\.[ \t]?c\.[ \t]?a\.|dca|"
                   r"determin[ae](?:[ \t]+dirigenziale)?|determinazion[ei](?:[ \t]+dirigenzial[ei])?|d\.[ \t]?d\.|"
                   r"causa(?:[ \t]+civile)?|procedimento|ricorso|reg\.[ \t]?(?:ric|prov|sent|gen|part)\.|iscritt[ao][ \t]+al|"
                   # «registro 2003/45», «Registro generale n. 1234/2003», «Reg. gen. n. 1234/2003»: come il ruolo
                   r"registro(?:[ \t]+(?:generale|particolare))?)")
RE_NUMERO_ATTO = re.compile(
    rf"(?i:(?<![\w])(?:{_ETICHETTA_ATTO}))(?P<mezzo>(?:[ \t]+(?:[A-Za-zà-ù.'’]+[ \t]+){{1,6}}?(?i:n\.|n°|nr\.?|num\.?|numero)|"
    rf"[ \t]*(?i:n\.|n,|n°|nr\.?|num\.?|numero)?)[ \t]*[:.]?[ \t]*)(?P<n>{_NUM_ATTO})")
# «n. 26972 del 2008» poco dopo «Cass.», «Sez. Un.», «Tribunale», «sentenza»: il numero di un atto
# (un solo a capo dell'OCR in mezzo non conta: «Cass. Sez. Un., 11 novembre↵2008, n. 26972», «SS.UU. n.↵26972/2008»)
RE_N_DOPO_ATTO = re.compile(rf"(?i:(?<![\w])(?:n\.|n°|nr\.))[ \t]*(?:\n[ \t]*)?(?P<n>{_NUM_ATTO})")
RE_ATTO_VICINO = re.compile(r"(?i)(?:cass|sez|s\.\s?u|ss\.\s?uu|corte|tribunale|trib|sentenz|ordinanz|decret|delibera|"
                            r"dgrc?|d\.\s?g\.\s?r|ruolo|r\.\s?g|rgnr|cron|rep|giunta|consiglio|t\.?a\.?r|cons\.|"
                            r"conservatoria|trascri)(?:[^\n]|\n(?![ \t]*\n)){0,60}$")
# «n. 474/2025 R.G.»: il numero di ruolo prima della sigla; «al n. 69368 di registro particolare»: una formalità
RE_N_PRIMA_RUOLO = re.compile(rf"(?<![\w/])(?P<n>{_NUM_ATTO})[ \t]+(?:R\.[ \t]?G\.|N\.[ \t]?R\.[ \t]?G\.|RG(?![\w]))")
RE_N_REGISTRO = re.compile(rf"(?i:(?<![\w])(?:n\.|n°|nr\.))[ \t]*(?P<n>{_NUM_ATTO})[ \t]+(?i:di[ \t]+)?(?i:registro|reg\.)[ \t]+"
                           r"(?i:particolare|generale|part\.|gen\.)")


# «Viale della Repubblica, n. 7/B», «Via del Tribunale n. 7», «Piazza della Sentenza, n. 3»: il numero civico di un
# indirizzo, anche se il nome della via contiene «rep», «tribunale», «sentenza». Prima restava fermo come numero di
# un atto, e con lui restava vero l'intero indirizzo.
RE_CIVICO_DOPO_VIA = re.compile(
    r"(?<![\w.])(?i:via|viale|v\.le|piazza|p\.zza|p\.za|piazzale|piazzetta|corso|c\.so|largo|vicolo|vico|contrada|"
    r"c\.da|localit[aà]|loc\.|traversa|salita|lungomare|strada)[ \t]+(?:[a-zà-ù'’.]{1,6}[ \t]+){0,2}"  # «della», «S.»
    rf"[{_UP}0-9][\w'’.]*(?:[ \t]+[\w'’.]+){{0,4}}[ \t]*(?:,[ \t]*)?(?:(?i:n\.|n°|nr\.?|civ\.?)[ \t]*)?$")  # non «in via definitiva»


# Strutture sanitarie con il loro nome («AORN Antonio Cardarelli», «P.O. Martiri di Villa Malta», «Ospedale del Mare»,
# «Fondazione G. Pascale», «Azienda Ospedaliera "Sant'Anna e San Sebastiano"», «Policlinico di Bari»): con
# atti_pubblici restano vere e intere come gli altri enti. Il nome è una serie di parole maiuscole, particelle, numeri
# romani e iniziali, fino a un segno di punteggiatura, a un titolo o a una parola minuscola; tra virgolette, tutto.
_SP_STRUTTURA = r"(?:[ \t]+|[ \t]*\n[ \t]*)"  # uno spazio o un solo a capo («Azienda\nOspedaliera»)
_PREFISSO_STRUTTURA = (
    r"(?:(?i:ospedal[ei](?:[ \t]+(?:civile|generale|regionale|provinciale|evangelico|militare|pediatrico|maggiore|"
    r"san(?:to|ta)?))?|presidi[oa][ \t]+ospedalier[oa]|stabilimento[ \t]+ospedaliero|nosocomio|policlinico"
    r"(?:[ \t]+universitario)?|casa[ \t]+di[ \t]+cura|clinica|hospice|azienda[ \t]+ospedaliera(?:[ \t]+universitaria)?|"
    r"azienda[ \t]+ospedaliero[ \t-]+universitaria|istituto(?:[ \t]+(?:nazionale|clinico|ortopedico|neurologico|"
    r"dermopatico|ospedaliero)(?:[ \t]+tumori)?)?|fondazione)|(?-i:P\.[ \t]?O\.|A\.[ \t]?O\.(?:[ \t]?U\.|[ \t]?R\.[ \t]?N\.)?|"
    r"AOU|AORN|AOR|AO|IRCCS|I\.R\.C\.C\.S\.|ASST|RSA|ULSS|AUSL))").replace(r"[ \t]+", _SP_STRUTTURA)
_PARTICELLE_STRUTTURA = r"(?:di|del|della|dello|dei|degli|delle|e|d['’]|dell['’]|DI|DEL|DELLA|DEI|DEGLI|DELLE|E|DELL['’])"
_FINE_PAROLA_STRUTTURA = rf"(?![\w]|\.[ \t]?[{_UP}]\.|\.[a-z])"  # non «P» di «P.O.», non «S» di «S.r.l.»
_PAROLA_STRUTTURA = (rf"(?:[{_UP}]\.(?=[ \t]?[{_UP}][\w'’]{{2}})|SS\.|[IVX]{{1,5}}{_FINE_PAROLA_STRUTTURA}|\d{{1,2}}(?![\w/.,])|"
                     rf"(?!{_PREFISSO_STRUTTURA}(?![\w]))[{_UP}][\w'’]*(?:-[{_UP}][\w'’]*)?{_FINE_PAROLA_STRUTTURA})")
RE_STRUTTURA = re.compile(
    rf"(?<![\w.])(?P<pref>{_PREFISSO_STRUTTURA})(?![\w])(?P<nome>(?:{_SP_STRUTTURA})?[\"“«][^\"”»\n]{{2,80}}[\"”»]|"
    rf"(?:{_SP_STRUTTURA}(?:{_PARTICELLE_STRUTTURA}{_SP_STRUTTURA})?{_PAROLA_STRUTTURA}(?:[ \t]*{_PARTICELLE_STRUTTURA}(?=[ \t]*[{_UP}]))?){{1,6}})")


def strutture_sanitarie(testo: str) -> list[tuple[int, int]]:
    """Intervalli «struttura + nome» da lasciare veri (atti_pubblici). Senza virgolette il nome si ferma prima di un
    titolo e prima di un nome di battesimo seguito da un cognome che non apre il nome («Ospedale del Mare Esposito
    Mario»: dopo «Mare» comincia una persona)."""
    out = []
    for m in RE_STRUTTURA.finditer(testo):
        nome = m.group("nome")
        if not nome.strip():
            continue
        if re.match(r"\s*[\"“«]", nome):
            out.append((m.start(), m.end()))
            continue
        parole = [p for p in re.finditer(rf"{_PAROLA_STRUTTURA}|{_PARTICELLE_STRUTTURA}", nome)]
        fine, j, ultime = None, 0, []
        for i, p in enumerate(parole):
            w = p.group(0)
            prima = parole[i - 1] if i else None
            if ("\n" in nome[prima.end() if prima else 0:p.start()] and not re.fullmatch(_PARTICELLE_STRUTTURA, w)
                    and not (prima and re.fullmatch(_PARTICELLE_STRUTTURA, prima.group(0)))):
                break  # un a capo tra due parole piene: la riga dopo è un'altra cosa («...Grazie\nPaziente: ...»)
            if re.fullmatch(_PARTICELLE_STRUTTURA, w):
                continue
            if _TITOLO_DOPO.fullmatch(w):
                break  # «Ospedale del Mare Dott. Rossi»
            dopo = parole[i + 1].group(0) if i + 1 < len(parole) else ""
            if dopo and nome[p.end():parole[i + 1].start()].strip(" \t"):
                dopo = ""  # la parola dopo sta sulla riga seguente
            if (j > 0 and dopo[:1].isupper() and not re.fullmatch(_PARTICELLE_STRUTTURA, dopo)
                    and nome[p.end():parole[i + 1].start()].strip() == "" and _coppia_persona(w, dopo)):
                break  # «Ospedale del Mare Esposito Mario»: dopo il nome della struttura comincia una persona
            if j > 0 and not _parola_nota(w) and dopo[:1].isupper() and not re.fullmatch(_PARTICELLE_STRUTTURA, dopo):
                break  # «Ospedale del Mare Brafumardu Gennarino»: una parola che nessun elenco conosce e un'altra dopo
            fine = m.start("nome") + p.end()
            j += 1
            ultime.append((m.start("nome") + p.start(), fine, w))
        if fine and RE_DOPO_STRUTTURA_PERSONA.match(testo, fine):
            # «Ospedale del Mare Esposito, nato il…»: le ultime parole sono la persona, non la struttura
            while len(ultime) > 1 and (norm(ultime[-1][2]) in NOMI or norm(ultime[-1][2]) in COGNOMI
                                       or not _parola_nota(ultime[-1][2])):
                ultime.pop()
            fine = ultime[-1][1] if ultime else fine
        if fine:
            out.append((m.start(), fine))
    return out


RE_DOPO_STRUTTURA_PERSONA = re.compile(r"[ \t]*(?:,[ \t]*)?\(?[ \t]*(?i:nat[oa][ \t]|n\.[ \t]*a[ \t]|c\.[ \t]?f\.|cod(?:ice|\.)"
                                       r"[ \t]*fisc|residente|di[ \t]+anni|anni[ \t]+\d|classe[ \t]+\d)")


def _parola_nota(w: str) -> bool:
    """Una parola di un nome di struttura: iniziale, numero, parola della lingua, luogo, nome o cognome degli elenchi."""
    n = norm(w)
    return (len(n.rstrip(".")) <= 2 or n.isdigit() or bool(re.fullmatch(r"[ivx]+", n)) or n in NOMI or n in COGNOMI
            or n in COMUNI or n in dati.LUOGHI_IT or n in dati.CELEBRI or n in _PAROLE_COMUNI or n in _LESSICO_PRE or n in dati.NON_NOMI
            or n in dati.LESSICO_NON_NOMI or n in _DE.COMMON_WORDS)


def _coppia_persona(a: str, b: str) -> bool:
    """«Esposito Mario», «Mario Esposito»: un nome di battesimo e un cognome (o due nomi) degli elenchi curati che non
    sono anche parole («Villa», «Santa»)."""
    def nome(w):
        n = norm(w)
        return n in NOMI_BASE and n not in dati.NOMI_PAROLA
    def cognome(w):
        return norm(w) in COGNOMI_BASE  # anche «Rossi», che è pure una parola: accanto a «Mario» è una persona
    return (nome(a) and (cognome(b) or nome(b))) or (cognome(a) and nome(b))


# «n. 553/2016», «N.553/2016», «Nr. 553/2016», «numero 7781/2011», «n° 2290», «n, 4003» (l'OCR legge la virgola):
# dopo «n.» un numero di atto resta vero anche senza un'etichetta vicina
RE_N_SEMPRE = re.compile(rf"(?<![\w])(?:[nN](?:\.|°|,)|[nN][rR]\.?|(?i:num\.|numero))[ \t]*(?P<n>{_NUM_ATTO})")
# «4003/2016», «2018/197348», «4003 / 2016»: un numero con l'anno, anche da solo, è il numero di un atto
RE_N_ANNO = re.compile(r"(?<![\w/.,\-])(?P<n>\d{1,7}[ \t]?/[ \t]?(?:19|20)\d\d|(?:19|20)\d\d[ \t]?/[ \t]?\d{4,8})(?![\w/]|[.,]\d)")
# «nata nel 05/1980», «nascita: 3/1975»: mese e anno di nascita, si spostano come le date
RE_PRIMA_NASCITA = re.compile(r"(?i)(?:nat[oaie]|nascita|classe)[^\n]{0,25}$")
# «c/c n. 12345/67», «tessera n. 1234567», «tel. n. 333 …»: dopo l'etichetta di un codice personale «n.» non apre un
# atto; «AB 123 / 2020»: la sigla davanti fa del numero con l'anno un codice di pratica, che si sostituisce intero
RE_PRIMA_PERSONALE = re.compile(r"(?i)(?:c/c|conto(?:[ \t]+corrente)?|iban|abi|cab|carta|tessera|tel\.?|telefono|cell\.?|"
                                r"cellulare|fax|patente|passaporto|documento|matricola|badge|c\.?\s?f\.?|codice[ \t]+fiscale)"
                                r"[^\n\w]{0,4}(?:[\w.]+[^\n\w]{1,3}){0,2}$")
RE_SIGLA_PRIMA = re.compile(r"(?<![\w.])[A-Z]{1,4}[ \t]?$")
RE_ETICHETTA_SIGLA = re.compile(r"(?<![\w.])(?:RG|RGNR|RNG|NRG|RGL|RGE|RGAC|DGR|DGRC|DCA|N|NR)[ \t]?$")
RE_DATA_DOPO = re.compile(r"(?:[.\-][ \t]?\d|[ \t]+(?i:gen|feb|mar|apr|mag|giu|lug|ago|set|ott|nov|dic)[a-z]*\.?[ \t]+\d)")
_CIFRE_OCR = str.maketrans("OIl", "011")
# «competenza 7/2025», «del 3/2024»: mese e anno di una data, non il numero di un atto
RE_PRIMA_MESE = re.compile(r"(?i)(?<![\w])(?:il|del|dal|al|nel|a|da|entro|fino|data|mese|competenza|periodo|scadenza|"
                           r"mensilit[aà]|rata|cedolino|busta|stipendio|retribuzione|dal|tra|e)[ 	:]*$")
RE_DATA_SPORCA = re.compile(r"(?<![\w/])\d{1,2}/\d{1,2}/(?:19|20)\d\d/(?:19|20)\d\d(?![\w/])")
# un numero isolato (anche con «O», «I», «l» dell'OCR) o un numero con la barra: per la coerenza nel documento
RE_NUCLEO = re.compile(r"(?<![\w/.,\-])(?:[0-9OIl]{1,7}[ \t]?/[ \t]?[0-9]{2,8}|(?=[0-9OIl]*\d)[0-9OIl]{3,7})(?![\w/]|[.,]\d)")


def numeri_atti(testo: str) -> list[tuple[int, int]]:
    """Intervalli dei numeri degli atti e di ruolo: restano identici, sempre (anche senza atti_pubblici).

    Sono i numeri dopo un'etichetta d'atto (sentenza, ruolo, R.G., R.N.G., fattura, protocollo, delibera, ...), dopo
    «n.», «N.», «nr.», «numero», e ogni numero nella forma numero/anno. Poi la coerenza: lo stesso numero (o il solo
    numero senza l'anno, «RG n, 4003» accanto a «4003/2016») resta vero in ogni punto del documento, salvo il civico di
    una via. I codici personali (codice fiscale, IBAN, telefono, tessera) che li contengono li toglie la sessione."""
    out = []

    def civico_a(i: int) -> bool:  # «Via Sentenza n. 2», «Viale della Repubblica, n. 7/B»: il civico di una via
        return bool(RE_CIVICO_DOPO_VIA.search(testo[max(0, i - 80):i]))

    def civico(m) -> bool:
        return civico_a(m.start("n"))
    for m in RE_NUMERO_ATTO.finditer(testo):
        if re.search(r"\d", m.group("mezzo")) or "\n" in m.group("mezzo") or civico(m):
            continue
        out.append((m.start("n"), m.end("n")))
    for m in RE_N_DOPO_ATTO.finditer(testo):
        if RE_ATTO_VICINO.search(testo[max(0, m.start() - 80):m.start()]) and not civico(m):
            out.append((m.start("n"), m.end("n")))
    def personale(i: int) -> bool:
        return bool(RE_PRIMA_PERSONALE.search(testo[max(0, i - 40):i]))
    for rx in (RE_N_PRIMA_RUOLO, RE_N_REGISTRO):
        for m in rx.finditer(testo):
            if not civico(m):
                out.append((m.start("n"), m.end("n")))
    for m in RE_N_SEMPRE.finditer(testo):
        if RE_DATA_DOPO.match(testo, m.end("n")):
            continue  # «n. 18 dicembre 1982», «n. 16.01.1995»: «n.» sta per «nato», è una data
        if not civico(m) and not personale(m.start()):
            out.append((m.start("n"), m.end("n")))
    gia = set(out)
    for m in RE_N_ANNO.finditer(testo):
        if (m.start("n"), m.end("n")) in gia:
            continue
        prima = testo[max(0, m.start() - 40):m.start()]
        if re.search(r"\d[ \t]*[/.\-][ \t]*$", prima):
            continue  # «12 / 03 / 2025», «12. 03/2025»: la coda di una data
        primo = m.group("n").split("/")[0].strip()
        spezzato = re.search(r"\d[ 	]$", prima)  # «ruolo n. 33 10/2014»: l'OCR ha spezzato «3310/2014»
        mese = 1 <= int(primo) <= 12 and (primo.startswith("0") or RE_PRIMA_MESE.search(prima))
        if len(primo) <= 2 and not spezzato and (mese or RE_PRIMA_NASCITA.search(prima)):
            continue  # «competenza 07/2025», «nato nel 05/1980»: mese e anno, una data
        if RE_SIGLA_PRIMA.search(prima) and not RE_ETICHETTA_SIGLA.search(prima):
            continue  # «AB 123 / 2020»: un codice di pratica
        if not civico(m) and not personale(m.start()):
            out.append((m.start("n"), m.end("n")))
    # coerenza: lo stesso numero ha la stessa sorte in tutto il documento
    nuclei = set()
    for a, b in out:
        v = re.sub(r"\s", "", testo[a:b])
        nuclei.add(_nucleo(v))
        primo = v.split("/")[0]
        if "/" in v and re.fullmatch(r"[0-9OIl]{3,7}", primo) and not re.fullmatch(r"(?:19|20)\d\d", primo):
            nuclei.add(_nucleo(primo))
        anno = re.fullmatch(r"([0-9OIl]{1,7})/(?:19|20)(\d\d)", v)
        if anno:  # «812/2023» e poi «812/23»
            nuclei.add(_nucleo(f"{anno.group(1)}/{anno.group(2)}"))
    if nuclei:
        visti = set(out)
        for m in RE_NUCLEO.finditer(testo):
            if ((m.start(), m.end()) not in visti and _nucleo(re.sub(r"\s", "", m.group(0))) in nuclei
                    and not civico_a(m.start()) and not personale(m.start())
                    and not (RE_SIGLA_PRIMA.search(testo[max(0, m.start() - 6):m.start()])
                             and not RE_ETICHETTA_SIGLA.search(testo[max(0, m.start() - 6):m.start()]))):
                out.append((m.start(), m.end()))
    # «04/11/2022/2022»: una data letta male dall'OCR, con l'anno ripetuto; resta com'è
    out += [(m.start(), m.end()) for m in RE_DATA_SPORCA.finditer(testo)]
    return sorted(set(out))


def _nucleo(v: str) -> str:
    """Chiave di coerenza: cifre lette pulite, senza gli zeri davanti («00618/2024» e «618/2024» sono lo stesso)."""
    v = v.translate(_CIFRE_OCR)
    return re.sub(r"^0+(?=\d)", "", v)


_SEGUITO_COMUNE = re.compile(rf"(?:[ \t]+|[ \t]*\n[ \t]*)((?i:a|di|de['’]|del|in|sul|al|e)[ \t]+)?([{_UP}][\w'’]+)")


def _comune_intero(nome: str) -> bool:
    """«San Cipriano Picentino», «San Pietro al Tanagro»: il nome intero è un comune o un luogo degli elenchi."""
    n = norm(re.sub(r"\s+", " ", nome))
    return n in COMUNI or n in dati.LUOGHI_IT or n in dati.COMUNI_UFF


_SILLABA_COMUNE = re.compile(r"-[ \t]*\r?\n[ \t]*([^\W\d_]+)(?![\w'’])")


def _allunga_comune(testo: str, a: int, fine: int) -> int:
    """«nato a San Giorgio| a Cremano», «residente a Fiorano|\\nCanavese»: il nome del comune continua con «a», «de'»
    o dopo un a capo, purché il nome intero sia un comune o un luogo degli elenchi."""
    for _ in range(3):
        m = _SEGUITO_COMUNE.match(testo, fine)
        if not m:
            break
        nome = re.sub(r"\s+", " ", testo[a:m.end()])
        if norm(nome) not in dati.COMUNI_UFF and norm(nome) not in dati.LUOGHI_IT and norm(nome) not in COMUNI:
            break
        fine = m.end()
    return fine


def taglia_luogo(s: str) -> str:
    parole = s.split()
    if (len(parole) > 1 and re.fullmatch(r"(?:dell|all|l|d|sull)['’]\w+", parole[-1])
            and not _comune_intero(" ".join(parole))):
        parole.pop()  # «nato a Roma all'alba»: l'elisione minuscola in fondo non è del nome
    while parole and (parole[-1].lower() in _PARTICELLE_LUOGO or re.fullmatch(r"(?i)d['’]|sull['’]", parole[-1])
                      or (len(parole) > 1 and norm(parole[-1]) in dati.NON_NOMI)):
        parole.pop()
    return " ".join(parole)
RE_CODICE_BARRA = re.compile(r"(?<![\w/.-])[A-Z0-9]{1,8}(?:[/-][A-Z0-9]{1,10}){1,3}(?![\w/-])")
RE_NORMATIVA_VICINA = re.compile(r"(?i)(?<![\w])(?:legge|l\.|d[ \t]?\.?\s?l[ \t]?gs|d\.?\s?p\.?\s?r|d\.?\s?l\.|art[ \t]?\.|r[ \t]?e[ \t]?g[ \t]?\.|regolamento|direttiva|dpcm|circolare)\.?\s*(?:\(?u[ \t]?e\)?\s*)?(?:n\.?\s*)?$")  # «Reg . UE», «U E»: OCR
RE_NUMERO_LUNGO = re.compile(r"(?<![\w.,/])\d{6,}(?![\w,]|\.\d)")
RE_PATOLOGIE = re.compile(r"(?<![\w])(?:" + "|".join(re.escape(p) for p in sorted(dati.PATOLOGIE, key=len, reverse=True)) + r")(?![\w])", re.I)
_VIA = "|".join(re.escape(p) for p in sorted(dati.PREFISSI_STRADA, key=len, reverse=True))
# la tabulazione separa le celle di una tabella: «Via<TAB>Civico» è un'intestazione, non la via «Civico»
RE_VIA = re.compile(rf"(?<![\w])(?P<pref>(?i:{_VIA}))(?![\w]) +")
_PAROLA_VIA = re.compile(rf"(?:dei|dai|d[ei]|del|dell[aoe]|dell['’]|degli|della|dello|d['’]|delle|al|alla|San|Santa|Sant['’]|S\.|[IVXL]+|\d{{1,2}}|[{_UP}][\w'’.-]*)(?![\w])")


def _cifre(s: str) -> str:
    return re.sub(r"\D", "", s)


# nomi utente e profili social dopo la loro etichetta: «username gbertolini75», «l'utenza giovanni.bertolini»,
# «Login: gbertolini», «Telegram @gbertolini», «account Instagram @giovanni.bertolini75»
_SOCIAL = r"instagram|telegram|twitter|tiktok|facebook|skype|github|linkedin|threads|spid"
RE_ETICHETTA_UTENTE = re.compile(rf"(?<![\w@])(?i:user(?:name|[ \t]?id)?|nome[ \t]+utente|login|utenza|utente|account|"
                                 rf"handle|nickname|{_SOCIAL})(?![\w])")
RE_VALORE_UTENTE = re.compile(rf"(?:[ \t]+(?i:{_SOCIAL}))?(?P<sep>[ \t]*[:=][ \t]*|[ \t]+)"
                              r"(?P<v>@?[A-Za-z0-9][A-Za-z0-9._\-]{1,40}[A-Za-z0-9])(?![\w@\-/]|\.\w)")


def _nome_in_utente(v: str) -> bool:
    """«gbertolini», «lferrari»: un cognome noto, anche dopo l'iniziale del nome."""
    for p in re.split(r"[._\-0-9]+", v.lower()):
        if len(p) >= 4 and (p in COGNOMI or p in NOMI or (len(p) >= 5 and p[1:] in COGNOMI)) and p not in _PAROLE_COMUNI:
            return True
    return False


def utenti(testo: str) -> list[Span]:
    """Nomi utente: con una cifra, un punto o un trattino basso («gbertolini75», «giovanni.bertolini»), con la
    chiocciola dopo un social («@gbertolini»), o dopo «:» con un cognome noto dentro («Login: gbertolini»). Parole
    comuni, date e numeri dopo l'etichetta restano («Login: effettuato», «account 2024»)."""
    out = []
    for m in RE_ETICHETTA_UTENTE.finditer(testo):
        x = RE_VALORE_UTENTE.match(testo, m.end())
        if not x:
            continue
        v = x.group("v")
        nudo = v.lstrip("@")
        if sum(c.isalpha() for c in nudo) < 2 or nudo.lower() in _PAROLE_COMUNI or norm(nudo) in _LESSICO_PRE:
            continue
        if not (re.search(r"[0-9._]", nudo) or v.startswith("@") or (":" in x.group("sep") and _nome_in_utente(nudo))):
            continue
        if re.fullmatch(r"[\d.]+|v?\d+(?:\.\d+)+", nudo):  # «5.0», «v2.1»: versioni, non utenti
            continue
        out.append(Span(x.start("v"), x.end("v"), "UTENTE", v, 0.9))
    return out


def carte_spaziate(testo: str):
    """Carte di pagamento a gruppi di quattro separati da spazi doppi, tabulazioni o spazi unificatori: rende
    (corrispondenza, tra celle). Spazi doppi e tabulazioni sono anche le colonne di un foglio di importi: lì la carta
    conta solo dopo la sua etichetta («Carta:\\t4532\\t0151…»)."""
    for m in RE_CARTA_SPAZI.finditer(testo):
        v = m.group(0)
        if not _RE_SEP_STRANO.search(v) or not _RE_CARTA_A_QUATTRO.fullmatch(v):
            continue
        celle = bool(re.search(r"\t|  ", v))
        if celle and not _RE_ETICHETTA_CARTA.search(testo, max(0, m.start() - 40), m.start()):
            continue
        if V.luhn_valido(v) and 13 <= len(_cifre(v)) <= 19:
            yield m, celle


def trova_schemi(testo: str, modalita: str = "bilanciata", sanitari: bool = True, solo_ritorno: bool = False) -> list[Span]:
    """`solo_ritorno`: si saltano i riconoscitori dei tipi che il ripristino scarta (URL, EMAIL, UFFICIO, IP,
    CAP_CITTA, CITTA, CAP, luoghi, INDIRIZZO, AZIENDA, SANITARIO). Gli altri girano come sempre e nello stesso ordine:
    i riconoscitori sono indipendenti, quindi i tipi del ripristino escono identici (tests/test_velocita.py)."""
    spans: list[Span] = []
    add = spans.append
    if not solo_ritorno:
        for m in RE_URL.finditer(testo):
            add(Span(m.start(), m.end(), "URL", m.group(0)))
        def email(m, rotta):
            # «abdel.capass o35@esempio.it»: la scansione ha messo uno spazio nella parte prima della chiocciola; il
            # pezzo prima (nome.cognome, senza dominio) è dell'indirizzo
            a, w = m.start(), m.group(0)
            if "@" in w and w.index("@") <= 16 and "." not in w.split("@")[0]:
                p = RE_PEZZO_LOCALE.search(testo, max(0, a - 64), a)
                if p:
                    a, rotta = p.start(), True
            add(Span(a, m.end(), "EMAIL", testo[a:m.end()], 0.9 if rotta else 1.0, {"rotta": True} if rotta else {}))
        for m in RE_EMAIL.finditer(testo):
            email(m, False)
        if "@" in testo:
            for m in RE_EMAIL_DOMINIO_SPEZZATO.finditer(testo):  # «nome@esempio-p osta.it», «nome@esempi↵o-posta.it»
                email(m, True)
        for m in RE_EMAIL_ROTTA.finditer(testo):  # «nome.cognome @pec.it», «nome.cognome@\npec.it»: nel dubbio si sostituisce
            w = m.group(0)
            if "," in w:
                # «Esposito,carmela.esposito@pec.it», «1,Carmela,…»: le virgole di un CSV, non un punto sbagliato
                # dentro l'indirizzo («glauco,brafumardu@pec.it»); l'indirizzo comincia dopo l'ultima
                pezzi = w.split(",")
                if not w.isupper() and (len(pezzi) > 2 or any(p[:1].isupper() or p.isdigit() for p in pezzi[:-1])):
                    a = m.end() - len(pezzi[-1])
                    m = RE_EMAIL_ROTTA.match(testo, a)
                    if not m or m.end() != a + len(pezzi[-1]):
                        continue
                    w = m.group(0)
            if not RE_EMAIL.fullmatch(w):
                email(m, True)
        if "@" in testo:
            spans.extend(email_dominio_spezzato(testo))
            if " @ " in testo or "\t@" in testo or " @\t" in testo:
                spans.extend(email_spaziate(testo))
        if _INDIZIO_EMAIL_PAROLE.search(testo):
            for m in RE_EMAIL_PAROLE.finditer(testo):
                add(Span(m.start(), m.end(), "EMAIL", m.group(0), 0.9, {"rotta": True}))
        spans.extend(uffici(testo))
    for m in list(RE_IBAN.finditer(testo)) + list(RE_IBAN_MINUSCOLO.finditer(testo)):
        grezzo = m.group(0)
        minuscolo = grezzo[:2].islower()
        paese = grezzo[:2].upper()
        lung = V.LUNGHEZZE_IBAN.get(paese)
        if not lung:
            continue
        # Taglia esattamente alla lunghezza del paese (le parole maiuscole dopo l'IBAN non vanno incluse).
        n, fine = 0, m.start()
        for k, ch in enumerate(grezzo):
            if ch.isalnum():
                n += 1
                if n == lung:
                    fine = m.start() + k + 1
                    break
        if n < lung:
            continue
        val = testo[m.start():fine]
        if _RE_SEP_STRANO.search(val) and not V.iban_valido(re.sub(r"\s", "", val).upper()):
            continue  # «IT80  X030  6909 …» dai PDF: con spazi doppi o tabulazioni solo un IBAN valido
        if minuscolo and not V.iban_valido(val.upper()):
            continue  # in minuscolo solo un IBAN valido (non parole e numeri qualunque)
        conf = 1.0 if V.iban_valido(val.upper()) else 0.8
        if conf < 1.0 and re.search(r"[A-Z]{5}", val):
            continue  # «AL 31 DICEMBRE 2024 SALDO …»: parole maiuscole, non un IBAN (senza controllo giusto)
        add(Span(m.start(), fine, "IBAN", val, conf))
    for m in RE_CF_GRUPPI.finditer(testo):
        val = m.group(0)
        compatto = re.sub(r"\s", "", val)
        etichetta = re.search(r"(?i)(?:c\.\s?f\.|cod(?:ice)?\.?\s+fisc(?:ale|\.)?)[\s:]*$", testo[max(0, m.start() - 20):m.start()])
        if " " in val and (V.cf_valido(compatto) or val.isupper() or etichetta):
            add(Span(m.start(), m.end(), "CF", val, 1.0 if V.cf_valido(compatto) else 0.85))
    for m in RE_CF.finditer(testo):
        val = m.group(0)
        if not val.isupper() and not V.cf_valido(val):
            continue
        add(Span(m.start(), m.end(), "CF", val, 1.0 if V.cf_valido(val) else 0.8))
    for m in RE_CF_FILE.finditer(testo):  # «ITFRRCRI73D27I438L_00012.xml»: il file della fattura elettronica
        if V.cf_valido(m.group("cf")):
            add(Span(m.start("cf"), m.end("cf"), "CF", m.group("cf"), 1.0))
    for m in RE_CF_CASELLE.finditer(testo):  # «R V I V C N 4 4 D 1 3 H 7 0 3 Q»: le caselle del modello F24
        if V.cf_valido(m.group(0).replace(" ", "")):
            add(Span(m.start(), m.end(), "CF", m.group(0), 1.0, {"ocr": True}))
    for m in RE_CF_OCR.finditer(testo):  # «BLLMRC7OA01H7O3I»: si sostituisce come il codice pulito
        val = m.group(0)
        if (RE_CF.fullmatch(val) and (val.isupper() or V.cf_valido(val))) or sum(c.islower() for c in val) > 3:
            continue
        if V.cf_da_ocr(val):
            add(Span(m.start(), m.end(), "CF", val, 0.95, {"ocr": True}))
    for m in RE_CF_OCR_GRUPPI.finditer(testo):  # «BRBLCU90E41 F2O5G»: gli spazi e la «O» insieme
        val = m.group(0)
        compatto = val.replace(" ", "")
        if " " not in val or RE_CF.fullmatch(compatto) or sum(c.islower() for c in compatto) > 3:
            continue  # i gruppi puliti li prende RE_CF_GRUPPI
        if V.cf_da_ocr(compatto):
            add(Span(m.start(), m.end(), "CF", val, 0.95, {"ocr": True}))
    for m in RE_ETICHETTA_CF.finditer(testo):  # «C.F. B.L.L.M.R.C…», «C.F.:\nBLLMRC70A01\nH703I», «C.F. BLLMRC7OA01…»
        pos = _cf_dopo_etichetta(testo, m.end())
        if pos and V.cf_da_ocr(testo[pos[0]:pos[1]], valido=False):
            add(Span(pos[0], pos[1], "CF", testo[pos[0]:pos[1]], 1.0, {"ocr": True}))
    for m in RE_PIVA_CTX.finditer(testo):
        add(Span(m.start("v"), m.end("v"), "PIVA", m.group("v"), 1.0))
    for m in RE_PIVA.finditer(testo):
        if V.piva_valida(m.group(0)):
            add(Span(m.start(), m.end(), "PIVA", m.group(0), 0.9))
    for m in RE_PIVA_OCR.finditer(testo):  # «311l6370656», «0123456789O»: partita IVA letta dall'OCR (si cambia come codice)
        v = m.group(0)
        if sum(c.isdigit() for c in v) >= 8 and V.piva_valida(v.translate(_CIFRE_OCR_PIVA)):
            add(Span(m.start(), m.end(), "CODICE", v, 0.95))
    for m in RE_ABI_CAB.finditer(testo):  # da soli dicono banca e filiale del conto (l'IBAN finto ne ha altri)
        add(Span(m.start("v"), m.end("v"), "CODICE", m.group("v"), 0.95))
    for m in RE_CONTO_CTX.finditer(testo):
        if len(_cifre(m.group("v"))) >= 5:  # «c/c 12345/67» non è una causa del 1967: tutte le cifre cambiano
            add(Span(m.start("v"), m.end("v"), "CODICE", m.group("v"), 0.95, {"conto": True}))
    for m in RE_CARTA.finditer(testo):
        if V.luhn_valido(m.group(0)) and 13 <= len(_cifre(m.group(0))) <= 19:
            add(Span(m.start(), m.end(), "CARTA", m.group(0), 0.9))
    for m, celle in carte_spaziate(testo):  # «4532\t0151\t1283\t0366», «4532  0151 …», con gli spazi unificatori
        add(Span(m.start(), m.end(), "CARTA", m.group(0), 0.9, {"etichetta": True} if celle else {}))
    for rx in (RE_TEL_INT, RE_TEL_NAZ):
        for m in rx.finditer(testo):
            c = _cifre(m.group(0))
            if c.startswith("0039"):  # «0039 345-2122955»: il prefisso internazionale scritto con 00 non conta
                c = c[2:]
            if rx is RE_TEL_NAZ and re.fullmatch(r"\d{5,}/(?:19|20)\d\d", m.group(0)):
                continue  # «Fattura 0815512/2023», «Pratica n. 3331234/2024»: il numero di un documento con l'anno
            if 8 <= len(c) <= 13:
                add(Span(m.start(), m.end(), "TELEFONO", m.group(0), 0.9))
    if "," in testo:
        for m in RE_TEL_CELLA_CSV.finditer(testo):
            c = _cifre(m.group("v"))
            prima = testo[testo.rfind("\n", 0, m.start()) + 1:m.start()].rsplit(",", 2)
            # la cella prima non è un numero puro: «1234,333 1234567» sarebbe un importo con i decimali
            if 9 <= len(c) <= 12 and not (len(prima) > 1 and re.fullmatch(r"[ \t\"]*[\d .]*\d[ \t\"]*", prima[-2])):
                add(Span(m.start("v"), m.end("v"), "TELEFONO", m.group("v"), 0.9))
    if "+" in testo:
        for m in RE_TEL_ESTERO.finditer(testo):
            v = m.group(0)
            # «+150 000 000»: migliaia, non un telefono
            if 9 <= len(_cifre(v)) <= 15 and not re.search(r"[ .]000(?!\d)", v):
                add(Span(m.start(), m.end(), "TELEFONO", v, 0.95, {"estero": True}))
    for m in RE_TEL_VERDE.finditer(testo):
        add(Span(m.start(), m.end(), "TELEFONO", m.group(0), 0.85))
    tel_con_o = {}  # «Tel. O89.22.33.44»: dopo la «O» dell'OCR le cifre sono il telefono, non un indirizzo IP
    for m in RE_TEL_CTX.finditer(testo):
        v = m.group("v")
        taglio = re.search(r"[ \t]+(?=0\d)", v)  # «Tel. 089.2345671 089.2345672»: sono due numeri, non uno solo
        if taglio and len(_cifre(v[:taglio.start()])) >= 8:
            v = v[:taglio.start()]
        if 6 <= len(_cifre(v)) <= 13:
            add(Span(m.start("v"), m.start("v") + len(v), "TELEFONO", v, 0.95))
            if v[0] == "O":
                tel_con_o[m.start("v") + 1] = m.start("v") + len(v)
    if "0" in testo:
        # intestazioni degli studi: «Tel, 089.234567 234568», «84100 089.234567 - 234568», «089.2345671 089.2345672»:
        # due numeri di fila, il secondo anche solo con le cifre finali (stesso prefisso)
        for m in RE_TEL_DOPPIO.finditer(testo):
            a, b = m.group("a"), m.group("b")
            if not b.startswith("0") and abs(len(_cifre(b)) - len(_cifre(a.split(".")[-1].split("/")[-1]))) > 1:
                continue
            add(Span(m.start("a"), m.end("a"), "TELEFONO", a, 0.95))
            add(Span(m.start("b"), m.end("b"), "TELEFONO", b, 0.95, {} if b.startswith("0") else {"gruppo": True}))
    for m in (RE_IP.finditer(testo) if not solo_ritorno else ()):
        if tel_con_o.get(m.start(), -1) >= m.end():
            continue
        add(Span(m.start(), m.end(), "IP", m.group(0)))
    if not solo_ritorno and ":" in testo:
        for m in RE_IPV6.finditer(testo):  # una cifra e almeno due gruppi: non «std::cout», non «a::b»
            v = m.group(0)
            if any(c.isdigit() for c in v) and len([g for g in v.split(":") if g]) >= 2:
                add(Span(m.start(), m.end(), "IP", v))
    for m in (RE_MAC.finditer(testo) if not solo_ritorno else ()):
        v = m.group(0)
        if ":" in v or any(c.isalpha() for c in v):  # col trattino solo con una lettera (non un codice di sole cifre)
            add(Span(m.start(), m.end(), "IP", v, 1.0, {"mac": True}))
    if not solo_ritorno:
        spans.extend(utenti(testo))
    for m in RE_TARGA.finditer(testo):
        add(Span(m.start(), m.end(), "TARGA", m.group(0), 0.8))
    for m in RE_TARGA_CTX.finditer(testo):  # «targa AB 12345» (moto), «targato ab123cd», «targa X2B4CD» (ciclomotore)
        v = m.group("v")
        if any(c.isdigit() for c in v) and any(c.isalpha() for c in v) and not re.fullmatch(r"(?i)\d+[a-z]{1,2}", v):
            add(Span(m.start("v"), m.end("v"), "TARGA", v, 0.95))
    for m in RE_DOC_FORMA.finditer(testo):
        add(Span(m.start(), m.end(), "DOCUMENTO", m.group(0), 0.85))
    for m in RE_DOC_CTX.finditer(testo):
        v = m.group("v")
        if sum(ch.isdigit() for ch in v) >= 2:
            add(Span(m.start("v"), m.end("v"), "DOCUMENTO", v, 0.95))
    for m in RE_PRATICA_CTX.finditer(testo):
        v = m.group("v").rstrip(".-/")
        if re.fullmatch(r"(?:19|20)\d\d|\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}", v):
            continue  # un anno o una data non sono un numero di pratica («ordine 2025», «verbale 10/10/2025»)
        if sum(ch.isdigit() for ch in v) >= 2:
            add(Span(m.start("v"), m.start("v") + len(v), "PRATICA", v, 0.9))
    for m in RE_CATASTO.finditer(testo):
        if not m.group("v")[0].isdigit():  # «sezione B» solo vicino a foglio e particella (non «SEZIONE A - DATI…»)
            vicino = testo[max(0, m.start() - 80):m.end() + 80]
            if (not RE_CATASTO_VICINO.search(vicino) or re.match(r"[ \t]*[-–]", testo[m.end():])
                    or (m.group(0).split()[0].isupper() and len(m.group(0).split()[0]) > 3)):
                continue
        add(Span(m.start("v"), m.end("v"), "CATASTO", m.group("v"), 0.9))
        fine = m.end()
        while True:  # «particelle 48, 49 e 50»
            a = RE_CATASTO_ALTRI.match(testo, fine)
            if not a or not m.group("v").isdigit():
                break
            add(Span(a.start("v"), a.end("v"), "CATASTO", a.group("v"), 0.85))
            fine = a.end()
    if not solo_ritorno:
        for m in RE_CAP_CITTA.finditer(testo):
            if re.search(r"(?i)\b(?:abi|cab|c/c|conto|cin)[ \t.:]*$", testo[max(0, m.start() - 8):m.start()]):
                continue  # «ABI 05428 CAB 11101»: codici bancari, non un CAP con la città
            citta = m.group("citta")
            if any(c.isdigit() for c in citta):
                continue  # «39686I80587»: una partita IVA letta male dall'OCR, non il CAP 39686 e la città «I80587»
            # tronca alle parole che sono davvero il comune (es. «00185 Roma Tel.» → «Roma»)
            parole = citta.split()
            if norm(parole[0]) in dati.NON_NOMI and norm(parole[0]) not in dati.LUOGHI_IT and norm(parole[0]) not in dati.COMUNI_UFF:
                continue  # «Cap 80100  Indirizzo VIA INDUSTRIALE 12» (modello CU): dopo il CAP c'è l'etichetta seguente
            while parole and norm(parole[-1]) in dati.NON_NOMI:
                parole.pop()
            if not parole:
                continue
            citta = " ".join(parole)
            if (norm(citta) in dati.LESSICO_NON_NOMI and norm(citta) not in dati.LUOGHI_IT and norm(citta) not in dati.COMUNI_UFF
                    and not m.group("prov")):
                continue  # «Repertorio N. 12345 Raccolta N. 6789»: un numero seguito da una parola degli atti
            fine = m.start("citta") + len(citta)
            if m.group("prov") and m.end("citta") == m.start("citta") + len(m.group("citta")):
                if len(citta) == len(m.group("citta")):
                    fine = m.end()
            elif not m.group("prov"):  # «81975 CAPRIATI A VOLTURNO»
                lungo = _allunga_comune(testo, m.start("citta"), fine)
                if "\n" not in testo[fine:lungo]:  # il nome deve stare tutto nel testo così com'è
                    fine = lungo
                    citta = testo[m.start("citta"):fine]
            add(Span(m.start(), fine, "CAP_CITTA", testo[m.start():fine], 0.95, {"citta": citta}))
        for m in RE_CITTA_CTX.finditer(testo):
            c = taglia_luogo(m.group("citta"))
            if not c:
                continue
            fine = m.end() if m.group("prov") and c == m.group("citta") else m.start("citta") + len(c)
            fine = _allunga_comune(testo, m.start("citta"), fine)
            sill = _SILLABA_COMUNE.match(testo, fine)  # «nata a Mi-\nlano»: il comune sillabato a fine riga
            if sill and sill.group(1).islower() and _comune_intero(testo[m.start("citta"):fine] + sill.group(1)):
                prov = re.match(r"[ \t]*\([A-Z]{2}\)", testo[sill.end():sill.end() + 8])
                fine = sill.end() + (prov.end() if prov else 0)
            # il nome senza la sigla della provincia: «San Mango sul Calore (AV)»
            intero = norm(re.sub(r"\s+", " ", testo[m.start("citta"):max(fine, m.start("citta") + len(c))]
                                 if fine != m.end() or not m.group("prov") else c))
            if norm(c.split()[0]) in dati.NON_NOMI and not _comune_intero(intero):
                continue
            add(Span(m.start("citta"), fine, "CITTA", testo[m.start("citta"):fine], 0.9))
        for m in RE_CITTA_PRIMA_VIA.finditer(testo):  # «Sede: Piacenza, via Emilia 97»
            parole = m.group("citta").split()
            while parole and _non_nome(parole[0]) and not _comune_intero(" ".join(parole)):
                parole.pop(0)
            c = taglia_luogo(" ".join(parole))
            if c:
                a = m.start("citta") + m.group("citta").find(c)
                add(Span(a, a + len(c), "CITTA", c, 0.85))
    for m in RE_CARTA_MASCHERATA.finditer(testo):
        if "*" in m.group(0):
            add(Span(m.start(), m.end(), "DOCUMENTO", m.group(0), 0.9))  # carta letta in parte: «5412 75** **** 3390»
    if not solo_ritorno:
        for m in RE_CAP_ETICHETTA.finditer(testo):
            add(Span(m.start("v"), m.end("v"), "CAP", m.group("v"), 0.95))
        for m in RE_CITTA_SIGLA.finditer(testo):
            parole = m.group("citta").split()
            while parole and _non_nome(parole[0]) and norm(parole[0]) not in COMUNI and not _comune_intero(" ".join(parole)):
                parole.pop(0)  # «SAN PIETRO AL TANAGRO (SA)»: «SAN» resta col nome del comune
            if parole and m.group("prov") in dati.SIGLE_PROVINCE:
                c = " ".join(parole)
                a = m.end("citta") - len(c)
                add(Span(a, m.end(), "CITTA", testo[a:m.end()], 0.85))
        for m in RE_CITTA_ETICHETTA.finditer(testo):
            c = taglia_luogo(m.group("citta"))
            if c and not (norm(c.split()[0]) in dati.NON_NOMI and not _comune_intero(c)):
                add(Span(m.start("citta"), m.start("citta") + len(c), "CITTA", c, 0.85))
        for m in RE_CITTA_DATA.finditer(testo):
            if not _non_nome(m.group("citta").split()[0]) or norm(m.group("citta")) in COMUNI:
                add(Span(m.start("citta"), m.end("citta"), "CITTA", m.group("citta"), 0.85))
    if modalita == "fuga":
        for m in RE_CODICE_BARRA.finditer(testo):
            if sum(ch.isdigit() for ch in m.group(0)) >= 4 and not RE_NORMATIVA_VICINA.search(testo[max(0, m.start() - 30):m.start()]):
                add(Span(m.start(), m.end(), "PRATICA", m.group(0), 0.5))
    spans.extend(trova_codici(testo))
    if solo_ritorno:
        return spans
    spans.extend(luoghi_it(testo))
    spans.extend(trova_indirizzi(testo))
    if sanitari:
        for m in RE_PATOLOGIE.finditer(testo):
            add(Span(m.start(), m.end(), "SANITARIO", m.group(0), 0.9))
    if modalita == "fuga":
        for m in RE_NUMERO_LUNGO.finditer(testo):
            add(Span(m.start(), m.end(), "NUMERO", m.group(0), 0.5))
    return spans


# Codici generici (identificativi senza un formato noto): token con cifre e lettere o separatori, numeri lunghi,
# numeri dopo «n.», «no.», «#». Priorità bassa (CODICE): date, telefoni, indirizzi e schemi noti vincono sempre.
RE_TOKEN_CODICE = re.compile(r"(?<![\w.,/\-])(?=[A-Za-z0-9\-/]*\d)[A-Za-z0-9]+(?:[\-/][A-Za-z0-9]+){0,6}(?![\w/\-]|[.,]\d)")
RE_GRUPPI_4 = re.compile(r"(?<![\w])\d{4}(?:[ ]\d{4}){2,5}(?![\w])")
RE_NUMERO_DOPO_ETICHETTA = re.compile(r"(?i:(?<![\w])(?:n\.|n°|nr\.|no\.|num\.|#|rep\.|racc\.|cron\.|mat\.?|pos\.)|\bnumber\b|\bnumero\b|\bmatricola(?:\s+[a-zà-ù]+)?|\buser\s+id|\bid)"
                                      r"[ \t]*(?::[ \t]*)?(?P<v>(?:[A-Z]{1,4}[ ](?=\d{4}/\d))?(?:\d{1,3}(?:\.\d{3})+|\d{2,8}(?:[ ]\d{2,8}){1,4}|\d{3,12}(?:/\d{2,4})?))(?![\w]|[.,]\d)")
RE_NORMATIVA_EN = re.compile(r"(?i)(?:section|sec\.|§|u\.?s\.?c\.?|c\.?f\.?r\.?|act|chapter|rule|title|artt?\.|articol[oi]|comma|c\.c\.|c\.p\.c?\.|"
                             r"delibera(?:zione)?|determina|direttiva)\s*(?:n\.?\s*|no\.?\s*)?$")
RE_ANNI = re.compile(r"(?:19|20)\d\d[\-/](?:(?:19|20)?\d\d)")


_MESI_LETTERE = ("gen|genn|gennaio|feb|febb|febbraio|mar|marzo|apr|aprile|mag|maggio|giu|giugno|lug|luglio|ago|agosto|set|sett|"
                 "settembre|ott|ottobre|nov|novembre|dic|dicembre|jan|may|jun|jul|aug|sep|sept|oct|dec")
_RE_DATA_MESE_LETTERE = re.compile(rf"(?i)[0-3]?\d([/\-])(?:{_MESI_LETTERE})\1(?:(?:19|20)\d\d|\d\d)")


def _codice_plausibile(v: str) -> bool:
    cifre = sum(c.isdigit() for c in v)
    lettere = sum(c.isalpha() for c in v)
    sep = sum(c in "-/" for c in v)
    if (RE_ANNI.fullmatch(v) or re.fullmatch(r"\d{1,2}[/\-]\d{1,2}(?:[/\-]\d{2,4})?", v)
            or re.fullmatch(r"(?:19|20)\d\d[/\-]\d{1,2}[/\-]\d{1,2}", v)):
        return False  # «2019-2024», «2024/25», date
    if _RE_DATA_MESE_LETTERE.fullmatch(v):
        return False  # «12/mar/2024», «3-Apr-24», «15/GIU/2024»: una data col mese in lettere
    if lettere and not cifre >= 3:
        return False
    if lettere and re.fullmatch(r"[A-Za-z]{1,3}\d{1,2}|[A-Z]\d{3}", v):
        return False  # «A4», «F24», «H24», «B2B»; «H945» è il codice catastale di un comune
    if re.search(r"(?i)-(?:bis|ter|quater|quinquies|sexies|septies|octies)$", v):
        return False  # «412-ter»: articolo di legge
    if lettere and lettere > 3 * cifre and not sep:
        return False  # parole con un numero dentro
    if re.fullmatch(r"[a-z]+-?\d{1,3}", v):
        return False  # «covid-19», «mp3»
    if not lettere and not sep:
        return cifre >= 7
    if not lettere:
        if sep == 1 and "/" in v:  # «1000/1000» (millesimi), «4012/2915»: solo «n. 482/2025»
            return re.fullmatch(r"\d{1,6}/(?:19|20)\d\d", v) is not None
        return cifre >= 5 and (sep >= 2 or cifre >= 7)
    return cifre >= 3


# «legge 10 dicembre 2014 n. 162», «D.Lgs. 30 giugno 2003, n. 196», «D.P.R. 22/12/1986 n. 917»: il numero dopo la
# data di un atto normativo è un riferimento pubblico, non un codice da sostituire.
RE_NORMATIVA_CON_DATA = re.compile(
    r"(?i)(?<![\w])(?:legge|l\.|d\.?\s?lgs|decreto[\s-]+legislativo|decreto[\s-]+legge|d\.?\s?l\.|d\.?\s?p\.?\s?r|"
    r"d\.?\s?p\.?\s?c\.?\s?m|d\.?\s?m\.|r\.?\s?d\.|regolamento(?:\s+\(?ue\)?)?|direttiva(?:\s+\(?ue\)?)?|circolare)\.?\s+"
    r"(?:del\s+)?(?:\d{1,2}°?\s+[a-zà-ù]+\.?\s+\d{4}|\d{1,2}[./-]\d{1,2}[./-]\d{2,4})\s*(?:,\s*)?(?:n\.|n°|nr\.?|numero)?\s*$")


def _dopo_normativa(testo: str, inizio: int) -> bool:
    prima = testo[max(0, inizio - 30):inizio]
    if RE_NORMATIVA_VICINA.search(prima) or RE_NORMATIVA_EN.search(prima):
        return True
    return RE_NORMATIVA_CON_DATA.search(testo[max(0, inizio - 70):inizio]) is not None


# «anno2003», «nel2003», «Bilancio2003», «marzo2003», «Dichiarazione730/2003», «anno-2003», «anni2003-2004»,
# «prot2003/45»: l'OCR attacca l'anno (o il numero con l'anno) alla parola davanti. È una parola della lingua seguita da un anno, non un codice da sostituire.
RE_PAROLA_ANNO = re.compile(r"([A-Za-zÀ-ÖØ-öø-ÿ]{2,})-?((?:\d{1,6}/)?(?:19|20)\d\d(?:[-/]\d{1,7})?)")


def _parola_con_anno(v: str) -> bool:
    m = RE_PAROLA_ANNO.fullmatch(v)
    if not m or (v[m.end(1)] == "-" and not re.fullmatch(r"(?:19|20)\d\d", m.group(2))):
        return False  # «SENT-871/2025», «RM-2025-018834»: sigla, anno e numero col trattino sono un codice di pratica
    n = norm(m.group(1))
    if n in _GIU.PAROLE_FUNZIONE or n in dati.NON_NOMI or n in _GIU.ABBREVIAZIONI:
        return True  # «nel2003», «del2003», «marzo2003», «prot2003/45»
    if n in NOMI or n in COGNOMI:
        return False  # «rossi1985», «mario1985»: un nome utente, si sostituisce
    return n in _PAROLE_COMUNI or n in dati.LESSICO_NON_NOMI


def trova_codici(testo: str) -> list[Span]:
    out = []
    for m in RE_TOKEN_CODICE.finditer(testo):
        v = m.group(0)
        if not _codice_plausibile(v) or _parola_con_anno(v):
            continue
        prima = testo[max(0, m.start() - 30):m.start()]
        if _dopo_normativa(testo, m.start()):
            continue
        if re.fullmatch(r"\d{1,6}/(?:19|20)\d\d", v) and not re.search(r"(?i)(?:n\.|n°|nr\.|no\.|#|numero|number|prot|rif|r\.g|rep|pratica|ricorso|causa)[^\n]{0,12}$", prima):
            continue  # «482/2025» da solo può essere altro; con «n.» o «prot.» è un numero di pratica
        anno = re.search(r"(?<![0-9])(?:19|20)[0-9]{2}(?![0-9])", v) and re.search(r"[/-]", v)
        out.append(Span(m.start(), m.end(), "PRATICA" if anno else "CODICE", v, 0.7))  # con un anno: si sposta come le date
    for m in RE_GRUPPI_4.finditer(testo):
        out.append(Span(m.start(), m.end(), "CODICE", m.group(0), 0.7))
    for m in RE_NUMERO_DOPO_ETICHETTA.finditer(testo):
        if _dopo_normativa(testo, m.start()):
            continue
        out.append(Span(m.start("v"), m.end("v"), "CODICE", m.group("v"), 0.7))
    return out


RE_SEQ_LUOGO_IT = re.compile(rf"(?<![\w'’-])[{_UP}][\w'’.-]*(?:[ \t](?:[{_UP}][\w'’.-]*|(?:della|delle|dei|del|di|d['’]\w+|in|sull['’]\w+|sul|alla|al|de|sopra|sotto|ne['’]|"
                             rf"DELLA|DEL|DI|IN|SUL|AL)(?![\w'’])))*")
RE_CONTESTO_LOCALITA = re.compile(r"(?i)(?:\bCOMUNE\s+DI|\b(?-i:DI|DA|IN|A)|\bfrazione(?:\s+di)?|\bfraz\.|\blocalit[àa]|\bloc\.|\bborgo|\bcontrada|\bc\.da|"
                                  r"\bnat[oaie]\s+(?:a|in)|\bresident[ei]\s+(?:a|in)|\bdomiciliat[oaie]\s+(?:a|in)|\babita(?:nte)?\s+a|"
                                  r"\bcomune\s+di|\bpaese\s+di|\bvive\s+a|\bsit[oa]\s+in|\d{5}[ \t]+)\s*$")
RE_SIGLA_DOPO = re.compile(r"[ \t]*\((?:A[GLNOPQRT]|B[AGILNORSTZ]|C[AEHILNORSZT]|E[N]|F[CEGIMORU]|G[EOR]|I[MS]|K[R]|L[CEIOTU]|"
                           r"M[BCEIN-OST]|N[AOU]|O[GLRT]|P[ACDEGIN-OR-VZ]|R[AC-EGIMNOV]|S[AIOPRSUV]|T[AEOPNRS]|U[D]|V[ABCEIRTV])\)")
# Contesto «forte» per una località che è anche una parola comune («SOCI», «Pace», «Sale»): una preposizione sola non basta.
RE_CONTESTO_LOCALITA_FORTE = re.compile(r"(?i)(?:\bcomune\s+di|\bfrazione(?:\s+di)?|\bfraz\.|\blocalit[àa]|\bloc\.|\bborgo|\bcontrada|"
                                        r"\bc\.da|\bnat[oaie]\s+(?:a|in)|\bresident[ei]\s+(?:a|in)|\bdomiciliat[oaie]\s+(?:a|in)|"
                                        r"\babita(?:nte)?\s+a|\bvive\s+a|\bsit[oa]\s+in|\d{5}[ \t]+)\s*$")
RE_PREP_LUOGO_IT = re.compile(r"(?i)\b(?:a|ad|di|da|in|presso|verso|per|tra|fra|nel|nei|comune|frazione|località|loc\.)\s+$")


_REPARTI_COMUNI = {"medicina"}  # comuni che sono anche il nome di un reparto


def luoghi_it(testo: str) -> list[Span]:
    """Comuni, frazioni, quartieri e città straniere del dizionario. Più parole bastano da sole; una parola sola vale
    se non è ambigua (parola comune, nome o cognome), altrimenti serve una preposizione davanti («a Bra», «di Massa»)."""
    out = []
    for m in RE_SEQ_LUOGO_IT.finditer(testo):
        pos = [(x.start() + m.start(), x.end() + m.start()) for x in re.finditer(r"\S+", m.group(0))]
        i = 0
        while i < len(pos):
            preso = 0
            for k in range(min(6, len(pos) - i), 0, -1):
                a, b = pos[i][0], pos[i + k - 1][1]
                cand = testo[a:b].rstrip(".,")
                n = norm(cand)
                ufficiale = n not in dati.LUOGHI_IT and (n in dati.COMUNI_UFF or n in dati.LOCALITA_UFF)
                if (n not in dati.LUOGHI_IT and not ufficiale) or re.split(r"['’]", _precedente(testo, a))[-1] in _LUOGHI_INTITOLATI:
                    continue  # «ospedale Santa Maria Nuova», «via Roma»: non sono il comune
                if ufficiale and (not cand[:1].isupper() or (k == 1 and ((cand.isupper() and n not in dati.COMUNI_UFF) or n in dati._GREZZE_IT or n in _LESSICO_PRE
                                                                          or n in _PAROLE_COMUNI or n in dati.NON_NOMI or len(n) < 4))):
                    continue  # «del», «Tel», «Club», «Polizza»: parole, non località
                if ufficiale:  # elenchi ISTAT: solo con un contesto di luogo
                    forte = RE_CONTESTO_LOCALITA.search(testo[max(0, a - 30):a]) or RE_SIGLA_DOPO.match(testo, a + len(cand))
                    debole = n in dati.COMUNI_UFF and RE_PREP_LUOGO_IT.search(testo[max(0, a - 12):a]) and not (
                        k == 1 and (n in _LESSICO_PRE or n in _PAROLE_COMUNI or n in dati.NON_NOMI or n in NOMI_BASE or len(n) < 4))
                    if not (forte or debole):
                        continue
                    out.append(Span(a, a + len(cand), "CITTA", cand, 0.7))
                    preso = k
                    break
                if k == 1 and n in _REPARTI_COMUNI and not (RE_CONTESTO_LOCALITA_FORTE.search(testo[max(0, a - 30):a])
                                                            or RE_SIGLA_DOPO.match(testo, a + len(cand))):
                    continue
                if k == 1 and cand.isupper() and n in _NON_VIA:
                    continue  # «rif. fatt. 41/A PEC mario@pec.it», «inviato a PEC»: la posta certificata, non Peć
                if k == 1:
                    ambiguo = (n in dati.AMBIGUI_LUOGHI_IT or n in dati.NON_NOMI or n in NOMI_BASE or n in COGNOMI_BASE
                               or len(n) < 4 or n in _LESSICO_PRE)
                    if ambiguo and not RE_PREP_LUOGO_IT.search(testo[max(0, a - 12):a]):
                        continue
                    if n in COGNOMI and not RE_CONTESTO_LOCALITA_FORTE.search(testo[max(0, a - 30):a]):
                        dopo = re.match(rf"[ \t]([{_UP}][\w'’]+)", testo[a + len(cand):])
                        if dopo and norm(dopo.group(1)) in NOMI_BASE and dopo.group(1).isupper() == cand.isupper():
                            continue  # «BONIFICO A FAVORE DI FASANO PATRIZIA»: il cognome davanti al nome, non il comune
                    if ((n in _PAROLE_COMUNI or n in dati._GREZZE_IT) and n not in dati.COMUNI_UFF
                            and (cand.isupper() or _inizio_frase(testo, a) or not RE_PREP_LUOGO_IT.search(testo[max(0, a - 12):a]))
                            and not RE_CONTESTO_LOCALITA_FORTE.search(testo[max(0, a - 30):a])
                            and not RE_SIGLA_DOPO.match(testo, a + len(cand))):
                        continue  # «DEBITI DEI SOCI», «13.02.002 Soci c/versamenti»: una parola comune è una località
                        # solo con una preposizione davanti, «nato a», «frazione», il CAP…
                out.append(Span(a, a + len(cand), "CITTA", cand, 0.75))
                cap = re.match(r"[ \t]*(?:,[ \t]*)?\(?(\d{5})(?![\d/.,]\d|\d)", testo[a + len(cand):])  # «Treviso 31100», «Carpi (41012)»
                if cap:
                    x = a + len(cand) + cap.start(1)
                    out.append(Span(x, x + 5, "CAP", cap.group(1), 0.85))
                preso = k
                break
            i += preso or 1
    return out


# odonimi che sono anche cognomi ma che davanti a nomi di persona sono quasi sempre la via («Corso Vittorio Emanuele»)
_ODONIMI_COMUNI = {"via", "viale", "corso", "piazza", "piazzale", "largo", "strada", "vicolo", "contrada", "salita"}
_NON_CITTA_DOPO_VIA = {"fraz", "frazione", "loc", "localita", "piano", "scala", "sc", "int", "interno", "pal", "palazzina",
                       "edificio", "lotto", "km", "contrada", "c", "presso", "cap", "tel", "telefono", "fax", "cell",
                       "citofono", "zona", "quartiere", "rione", "isolato", "torre", "blocco", "lato", "angolo"}
_NON_VIA = {"pec", "email", "e-mail", "mail", "posta", "fax", "telefono", "web", "internet", "sms", "whatsapp", "raccomandata",
            "corriere", "app", "telematica", "portale", "sito", "piattaforma", "bonifico", "skype", "zoom", "teams"}
_PARTICELLE_VIA = {"dei", "del", "della", "delle", "degli", "dello", "dell", "di", "de", "san", "santa", "sant"}
_AVVERBI_VIA = {"subito", "presto", "ieri", "oggi", "domani", "adesso", "ora", "poi", "gia", "tutti", "tutto", "anche",
                "per", "con", "entro", "dopo", "prima", "circa", "almeno", "solo", "sempre", "mai", "terra", "mare", "aerea",
                "aria", "nave", "treno", "auto", "camion", "corriere", "cavo", "radio", "satellite", "breve",
                "alle", "alla", "allo", "agli", "ai", "al", "il", "la", "le", "lo", "gli", "un", "una", "uno", "in",
                "da", "dal", "dalle", "dalla", "su", "sul", "tra", "fra", "che", "non", "verso", "fino", "dove",
                "quando", "come", "nel", "nella", "nelle", "numero", "n", "nr", "tel", "cell"}
# «via 3 giorni», «via pec 2 volte», «corso 5 ore»: il numero dopo non è un civico
_DOPO_NUMERO_NON_CIVICO = re.compile(r"[ \t]*(?:volt[ae]|giorn[oi]|ore\b|or[ae]\b|minut|settiman|mes[ei]|ann[oi]|euro|eur\b|"
                                     r"pagin|copi[ae]|pezz|€|%|anni|km|metri|chili|kg)", re.I)
RE_VIA_MINUSCOLA = re.compile(
    r"(?<![\w])(?P<pref>via|viale|piazza|corso|vico|vicolo|largo|traversa|piazzale)[ \t]+"
    r"(?P<via>(?:(?:dei|del|della|delle|degli|dello|dell['’]|di|de|san|santa|sant['’])[ \t]*)?[a-zà-ù][a-zà-ù'’]{2,}"
    r"(?:[ \t]+(?:dei|del|della|delle|degli|di|[a-zà-ù][a-zà-ù'’]{2,}|[ivxl]+)){0,3})"
    r"[ \t]*,?[ \t]*(?:n\.?[ \t]?|nr\.?[ \t]?|civ\.?[ \t]?)?(?P<civ>\d{1,4}(?:[ \t]?/[ \t]?[a-z0-9]{1,2}|[a-z](?![a-z]))?)(?![\d.,/]\d|\d)")


RE_VIA_SENZA_PREFISSO = re.compile(
    rf"(?<![\w'’.-])(?P<via>(?:(?:Don|San|Santa|Sant['’]|S\.|de|del|della|dei|delle|degli|di)[ \t]+|dell['’])?[{_UP}][\w'’]+(?:[ \t][{_UP}][\w'’]+){{0,2}})"
    rf"[ \t]+(?P<civ>\d{{1,4}}(?:[ \t]?/[ \t]?[A-Za-z0-9]{{1,3}}|[A-Za-z](?![\w]))?)[ \t]*(?:,|-|–)[ \t]*"
    rf"(?=\d{{5}}(?!\d)|(?:interno|int\.|scala|piano|frazione|fraz\.|località|loc\.)\b|(?P<c>[{_UP}][\w'’]+(?:[ \t][{_UP}][\w'’]+){{0,2}}))")


_VIA_NUDA = (rf"(?P<via>(?:dell['’]|(?:della|dei|degli|delle|del|Don|San|Santa)[ \t]+|Sant['’])?[{_UP}][\w'’]+(?:[ \t](?:[{_UP}][\w'’]+|da|di|de|del|della)){{0,3}})"
             rf"[ \t]+(?P<civ>\d{{1,4}}(?:[ \t]?/[ \t]?[A-Za-z0-9]{{1,3}}|[A-Za-z](?![\w]))?)(?![\w]|[.,/]\d)")
RE_VIA_DOPO_CITTA = re.compile(rf"(?<![\w'’])(?P<citta>[{_UP}][\w'’]+(?:[ \t][{_UP}][\w'’]+){{0,2}}),[ \t]+(?:\d{{5}},[ \t]+)?"
                               rf"(?:(?:località|loc\.|frazione|fraz\.)[ \t]+[{_UP}][\w'’]*(?:[ \t][{_UP}][\w'’]*){{0,2}},[ \t]+)?" + _VIA_NUDA)
RE_VIA_DOPO_INDIZIO = re.compile(r"(?i:residen\w*|domicilio(?:[ \t]+fiscale)?|indirizzo|abitazione|alloggio|appartamento|"
                                 r"magazzino(?:[ \t]+e[ \t]+uffici)?|uffici|sede(?:[ \t]+legale|[ \t]+operativa)?)"
                                 r"[ \t]*(?::|[ \t](?:in|di|a|al|nel)|)[ \t]*(?:\.{2,}[ \t]*)?" + _VIA_NUDA)


RE_CORTE_UFFICIO = re.compile(r"(?i)(?:suprema[ \t]+)?(?:(?:di|d['’])[ \t]*(?:cassazione|appello|app\.|assise|giustizia|conti)|dei[ \t]+conti|"
                              r"costituzionale|europea|territoriale|suprema|penale|civile|internazionale)(?![\w])")


# Prefissi di via che sono anche cognomi diffusi: senza civico, dopo un titolo o una particella del cognome o prima di un
# nome di battesimo sono il cognome di una persona («l'Avv. Casale Mattia», «Avv. Della Corte Ugo», «Riva Paolo»).
_PREFISSI_COGNOME = {"casale", "corte", "riva", "campo", "borgo", "vico", "scali", "calata", "galleria", "rampa"}
RE_PARTICELLA_PRIMA = re.compile(r"(?<![\w])(?i:della|dalla|del|dal|de|di|da|la|lo|li)[ \t]+$")


def trova_indirizzi(testo: str) -> list[Span]:
    out = []
    for m in RE_VIA_SENZA_PREFISSO.finditer(testo):
        via = m.group("via")
        primo = via.split()[0]
        if _non_nome(primo) and norm(primo) not in ("don", "san", "santa"):
            continue
        if RE_VIA.match(testo, m.start("via")):
            continue  # «Traversa Scarpetta 29 - 00100 Roma»: c'è il prefisso, la trova RE_VIA (prima: due finti diversi)
        if norm(via) in dati.LUOGHI_IT or norm(primo) in _LESSICO_PRE:
            continue  # «Verona 12, …» è una città; «Pagina 3, …» no
        if m.group("c") is not None and norm(m.group("c")) not in dati.LUOGHI_IT:
            continue
        meta = {"via": via, "pref": "", "via_inizio": m.start("via"), "via_fine": m.end("via"),
                "civ": m.group("civ"), "civ_inizio": m.start("civ"), "civ_fine": m.end("civ")}
        out.append(Span(m.start("via"), m.end("civ"), "INDIRIZZO", testo[m.start("via"):m.end("civ")], 0.85, meta))
    for m in RE_VIA.finditer(testo):
        pref = m.group("pref")
        if pref[0].islower() and not re.match(rf"(?:(?:dei|del|della|delle|degli|dello|dell['’]|di|d['’]|al|alla|ai|agli|alle)[ \t]*)?[{_UP}0-9]",
                                              testo[m.end():m.end() + 12]):
            continue  # «via email»; ma «via dei Mille», «via del Mare» sì
        i = m.end()
        parole = []
        while len(parole) < 6:
            pm = _PAROLA_VIA.match(testo, i)
            if not pm:
                break
            w = pm.group(0)
            if w.isdigit() and parole:
                break  # è il civico
            parole.append((pm.start(), pm.end(), w))
            if w[-1] in "'’":  # «dell'Industria»: la parola dopo l'apostrofo è attaccata
                i = pm.end()
                continue
            if testo[pm.end():pm.end() + 1] != " ":
                break  # dopo una tabulazione c'è la cella seguente («Via Mazzini<TAB>Eboli»), non il resto del nome
            i = pm.end() + 1
        while parole and re.fullmatch(r"dei|dai|d[ei]|del|dell[aoe]|degli|della|dello|delle|al|alla", parole[-1][2]):
            parole.pop()
        if not parole or not any(p[2][0].isupper() or p[2][0].isdigit() for p in parole):
            continue
        civico_dopo = RE_CIVICO.match(testo, parole[-1][1])
        if civico_dopo and civico_dopo.group("civ") and re.search(r"\t|   ", testo[parole[-1][1]:civico_dopo.start("civ")]):
            civico_dopo = None  # dopo una colonna di spazi c'è l'importo, non il civico
        if pref[0].islower() and (parole[0][2].isupper() and len(parole[0][2]) <= 4 and not re.fullmatch(r"[IVXL]+", parole[0][2])
                                  or norm(parole[0][2]) in _NON_VIA
                                  or (_non_nome(parole[0][2]) and not (civico_dopo and civico_dopo.group("civ"))
                                      and norm(parole[0][2]) not in COMUNI)):
            continue  # «via PEC», «via Email»: non è un indirizzo; «via Roma 15», «via dei Tigli 3» sì
        if re.search(r"(?<![\w])(?:Della|Delle|Dalla|Della|De|Di|Del|Lo|La|DELLA|DE|DI|DEL)[ \t]+$", testo[max(0, m.start() - 8):m.start()]):
            continue  # «Della Corte Antonio», «De Piazza Mario»: il cognome, non una via
        if norm(pref) == "corte" and (RE_CORTE_UFFICIO.match(testo, m.end()) or not (civico_dopo and civico_dopo.group("civ"))
                                      and all(p[2].isupper() or _non_nome(p[2]) for p in parole if p[2][0].isupper())):
            continue  # «Corte di Cassazione», «Corte d'Appello di Napoli», «la Corte RIGETTA»: un giudice, non una via
        if pref[0].islower() and parole[0][2].isdigit() and _DOPO_NUMERO_NON_CIVICO.match(testo, parole[0][1]):
            continue  # «va via 3 giorni»: non è la «Via 3» di una città
        if norm(pref) in COGNOMI and pref[0].isupper() and (
                (norm(parole[0][2]) in NOMI_BASE or norm(pref) not in _ODONIMI_COMUNI and norm(parole[0][2]) in NOMI
                 and norm(parole[0][2]) not in dati.LUOGHI_IT)  # «RIVA NUNZIA»: un nome fuori dall'elenco curato
                and parole[0][2].isupper() == pref.isupper()
                and not (civico_dopo and civico_dopo.group("civ"))
                and (len(parole) == 1 or norm(parole[1][2]) in dati.LESSICO_NON_NOMI or norm(parole[1][2]) in dati.NON_NOMI
                     or norm(pref) not in _ODONIMI_COMUNI and all(norm(p[2]) in NOMI for p in parole))
                or _nome_davanti(testo, m.start(), pref)
                or norm(parole[0][2]) in NOMI and _RE_CAUSALE_ANTE_I.search(testo, max(0, m.start() - 45), m.start())):
            continue  # «BON. DA VINCENZO RIVA PER FATTURA», «DA RIVA VINCENZO CAUS:»: il sig. Riva, non una riva
        if norm(pref) == "corte" and (RE_CORTE_UFFICIO.match(testo, m.end()) or not (civico_dopo and civico_dopo.group("civ"))
                                      and all(p[2].isupper() or _non_nome(p[2]) for p in parole if p[2][0].isupper())):
            continue  # «Corte di Cassazione», «Corte d'Appello di Napoli», «la Corte RIGETTA»: un giudice, non una via
        par = re.search(r"(?<![\w])(?:[Dd](?:ella|alla|el|al|e|i|a)|D(?:ELLA|ALLA|EL|AL|E|I|A))[ \t]+$", testo[max(0, m.start() - 8):m.start()])
        if par and norm(par.group(0).strip() + " " + pref) in COGNOMI:
            continue  # «Della Corte Giuseppe»: un cognome, non la corte «Giuseppe»
        if (norm(pref) in _PREFISSI_COGNOME and not (civico_dopo and civico_dopo.group("civ"))
                and (norm(parole[0][2]) in NOMI or RE_PARTICELLA_PRIMA.search(testo[max(0, m.start() - 8):m.start()])
                     or RE_TITOLO.search(testo[max(0, m.start() - 14):m.start()]))):
            continue  # «l'Avv. Casale Mattia», «Casale Ester», «Avv. Della Corte Ugo»: un cognome, non una via senza civico
        if (not (civico_dopo and civico_dopo.group("civ")) and norm(pref) in COGNOMI and len(parole) <= 3
                and norm(pref) not in _ODONIMI_COMUNI  # «CORSO VITTORIO EMANUELE» resta una via
                and all(norm(p[2]) in NOMI for p in parole)):
            continue  # «CASALE ROSARIA ha depositato», «Riva Marco»: cognome e nome, non un casale o una riva
        nome_ini, nome_fine = parole[0][0], parole[-1][1]
        fine = nome_fine
        civ = RE_CIVICO.match(testo, nome_fine)
        meta = {"via": testo[nome_ini:nome_fine], "pref": pref, "via_inizio": nome_ini, "via_fine": nome_fine}
        if civ and civ.group("civ") and re.search(r"\t|   ", testo[nome_fine:civ.start("civ")]):
            civ = None  # «VIA ROMA                12,00»: dopo una colonna di spazi c'è l'importo, non il civico
        if civ and civ.group("civ"):
            fine = civ.end()
            meta.update(civ=civ.group("civ"), civ_inizio=civ.start("civ"), civ_fine=civ.end("civ"))
        out.append(Span(m.start(), fine, "INDIRIZZO", testo[m.start():fine], 0.95, meta))
        dopo = re.match(rf"[ \t]*(?:[,–-]|\ba\b|\bin\b)[ \t]*(?P<c>{_LUOGO})", testo[fine:])
        if dopo:
            c = taglia_luogo(dopo.group("c"))
            if c and norm(c.split()[0]).rstrip(".") in _NON_CITTA_DOPO_VIA:
                c = None
            if c and (not _non_nome(c.split()[0]) or norm(c) in COMUNI):
                a = fine + dopo.start("c")
                out.append(Span(a, a + len(c), "CITTA", c, 0.9))
        cap = re.match(r"[^\n]{0,25}?(?<![\d.,])(?P<cap>\d{5})(?![\d.,]\d|\d)", testo[fine:])  # «…112, 59100», «… (43036)», «…, interno 7, 10153»
        if cap:
            out.append(Span(fine + cap.start("cap"), fine + cap.end("cap"), "CAP", cap.group("cap"), 0.9))
    # Appunti scritti in fretta, tutto in minuscolo: «via posillipo 124», «corso vittorio emanuele 155», «vico lungo
    # gelso 3». Solo con il numero civico subito dopo, e mai «via pec 2 volte».
    if any(p in testo for p in ("via ", "corso ", "piazza", "vico", "viale ", "largo ", "traversa ")):
        for m in RE_VIA_MINUSCOLA.finditer(testo):
            nome = m.group("via")
            nucleo = [w for w in re.split(r"[ \t'’]+", nome) if w and norm(w) not in _PARTICELLE_VIA]
            if (not nucleo or norm(nucleo[0]) in _NON_VIA or norm(nucleo[0]) in _AVVERBI_VIA
                    or _DOPO_NUMERO_NON_CIVICO.match(testo, m.end())
                    or any(s.inizio <= m.start("pref") < s.fine for s in out if s.tipo == "INDIRIZZO")):
                continue
            meta = {"via": nome, "pref": m.group("pref"), "via_inizio": m.start("via"), "via_fine": m.end("via"),
                    "civ": m.group("civ"), "civ_inizio": m.start("civ"), "civ_fine": m.end("civ")}
            out.append(Span(m.start(), m.end(), "INDIRIZZO", m.group(0), 0.8, meta))
    # Vie senza «via» dopo una città o dopo un indizio di indirizzo: «Parma, Bixio 18», «residente in Bari, 70125,
    # Re David 220», «Domicilio fiscale: Madonna Pellegrina 40», «con sede in dell'Industria 27»
    for rx in (RE_VIA_DOPO_CITTA, RE_VIA_DOPO_INDIZIO):
        for m in rx.finditer(testo):
            via = m.group("via")
            parole = re.findall(r"[\w]+", via)
            nucleo = [w for w in parole if norm(w) not in ("dell", "della", "dei", "degli", "delle", "del", "di", "don", "san", "santa", "sant")]
            if rx is RE_VIA_DOPO_CITTA and (not nucleo or all(_non_nome(w) and norm(w) not in COGNOMI and norm(w) not in NOMI for w in nucleo)):
                if not re.match(r"(?i)dell['’]|della|dei|degli|delle|del\b", via):
                    continue
            if rx is RE_VIA_DOPO_CITTA and norm(taglia_luogo(m.group("citta")) or "") not in dati.LUOGHI_IT:
                continue
            if norm(via) in dati.LUOGHI_IT and rx is RE_VIA_DOPO_INDIZIO:
                continue
            meta = {"via": via, "pref": "", "via_inizio": m.start("via"), "via_fine": m.end("via"),
                    "civ": m.group("civ"), "civ_inizio": m.start("civ"), "civ_fine": m.end("civ")}
            out.append(Span(m.start("via"), m.end("civ"), "INDIRIZZO", testo[m.start("via"):m.end("civ")], 0.85, meta))
    # CAP subito dopo un indirizzo senza «via»: «Bixio 18, interno 4, 43125»
    for s in list(out):
        if s.tipo == "INDIRIZZO" and s.meta.get("pref") == "":
            cap = re.match(r"[^\n]{0,30}?(?<![\d.,])(?P<cap>\d{5})(?![\d.,]\d|\d)", testo[s.fine:])
            if cap and not re.search(r"(?i)tel|cell|fax|n\.|nr", cap.group(0)):
                out.append(Span(s.fine + cap.start("cap"), s.fine + cap.end("cap"), "CAP", cap.group("cap"), 0.9))
    return out


def trova_aziende(testo: str) -> list[Span]:
    out = []
    for m in RE_AZIENDA.finditer(testo):
        nome = m.group("nome").strip()
        parole = nome.split()
        while parole and norm(parole[0]) in dati.NON_NOMI:
            parole.pop(0)
        if not parole:
            continue
        nome = " ".join(parole)
        inizio = m.start("nome") + m.group("nome").find(nome)
        out.append(Span(inizio, m.end(), "AZIENDA", testo[inizio:m.end()], 0.9,
                        {"nome": nome, "forma": m.group("forma"), "nome_fine": inizio + len(nome)}))
    return out


def arbitra(spans: list[Span]) -> list[Span]:
    """Sceglie intervalli senza sovrapposizioni: vince la priorità del tipo, poi la lunghezza."""
    ordinati = sorted(spans, key=lambda s: (-PRIORITA.get(s.tipo, 0), -(s.fine - s.inizio), s.inizio))
    scelti: list[Span] = []
    occupati = Intervalli()
    for s in ordinati:
        if occupati.libero(s.inizio, s.fine):
            occupati.aggiungi(s.inizio, s.fine)
            scelti.append(s)
    return sorted(scelti, key=lambda s: s.inizio)

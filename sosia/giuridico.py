"""Lessico giuridico italiano che non si tocca mai, di serie: abbreviazioni («Cass.», «Pres.», «Ill.mo», «c.p.c.»),
riferimenti di legge in ogni forma («decreto legislativo numero 231 del 2002», «legge 23 dicembre 1994, n. 724»,
«art. 8 quater, comma 2») e citazioni di giurisprudenza usate come precedenti («Cass. civ., Sez. 3, n. 9270 del
18/03/2008», «Trib. Milano, 5 aprile 2016, n. 4321»).

Sono dati pubblici: un finto al loro posto rende la citazione falsa. Le zone trovate qui valgono come gli
`schemi_intoccabili` della configurazione, senza che chi usa Sosia debba compilarli.

Un limite voluto: una citazione che contiene il numero di una NOSTRA causa (già visto dopo «R.G.», «Cron.», «Rep.»,
«causa n.», «Sentenza n.» fuori da una citazione) non si congela: quel numero e la città restano sostituiti.
"""
from __future__ import annotations

import re

from .dati import LETTERE_MAIUSCOLE, norm

_UP = LETTERE_MAIUSCOLE
_MESI = (r"(?:gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre|"
         r"genn?\.|febb?\.|mar\.|apr\.|magg?\.|giu\.|lug\.|ago\.|sett?\.|ott\.|nov\.|dic\.)")
_DATA = rf"(?:\d{{1,2}}[./-]\d{{1,2}}[./-](?:\d{{4}}|\d{{2}})|\d{{1,2}}°?\s+{_MESI}\s+\d{{4}})"
_N = r"(?:n\.|n°|nr\.?|num\.|numero)"

# Parole che, scritte da sole, non sono mai un nome di persona: preposizioni, articoli, congiunzioni (anche come le
# scrive l'OCR: «Dl» per «DI», «lN» per «IN»).
PAROLE_FUNZIONE = frozenset(
    "di del dello della dei degli delle da dal dallo dalla dai dagli dalle de in nel nello nella nei negli nelle con "
    "col per su sul sullo sulla sui sugli sulle e ed il i gli un uno una dl ln ne".split())
# Abbreviazioni del linguaggio giuridico: seguite dal punto non sono mai un nome. Da sole, senza punto, valgono come
# nome solo con un titolo o un nome di battesimo accanto («dott. Est», «Elvira Pro»).
ABBREVIAZIONI = frozenset(
    "cass civ pen lav sez sezz trib app cost cons pres est rel cron rep ill ecc gent egr spett cfr art artt co lett "
    "cod proc disp att ord sent decr giur mass rv cit segg ss un st conf contra pro ex reg circ racc ud dep sigg "
    "ad ut sub cum vs et ab post ante supra infra iure bis ter quater sine inter ultra citra idem ibidem".split())
# Parole latine e giuridiche corte («pro forma», «ad abundantiam», «ex art.», «ut supra», «sub doc.», «Rossi vs
# Bianchi»): da sole, o seguite solo da altre parole di una locuzione latina, non sono MAI una città. Entrate in una
# mappa come città (da «Pro, 12/03/2021», «residente in Pro forma», «Pro (SA)»), ogni «Pro forma» dei documenti
# successivi diventava il nome di un comune.
PAROLE_LATINE = frozenset(
    "pro ad ex de ut sub cum vs per et ab post ante supra infra contra iure bis ter quater sine inter ultra citra "
    "idem ibidem".split())
_LOCUZIONI_LATINE = PAROLE_LATINE | frozenset(
    "forma tempore rata quota capite die diem facto hoc lite litem abundantiam colorandum relationem cuius bono domo "
    "parte nunc tunc quem quo sic officio cautelam mortis causa se fine personam".split())


def locuzione_latina(nome: str) -> bool:
    """«Pro», «PRO-FORMA», «Ad abundantiam», «Ex»: un pezzo di locuzione latina, mai una città."""
    parole = [p for p in re.split(r"[\s\-–]+", norm(nome).strip(" .,;:")) if p]
    return bool(parole) and parole[0] in PAROLE_LATINE and all(p in _LOCUZIONI_LATINE for p in parole)

# Abbreviazioni con il punto (scritte così, mai un nome). Le sigle che aprono un numero («R.G.», «Cron.») restano:
# il numero dopo è della nostra causa e si sostituisce.
_ABBR = [
    r"Ill\.\s?m[oaie]", r"ILL\.\s?M[OAIE]", r"Ecc\.\s?m[oaie]", r"ECC\.\s?M[OAIE]", r"Gent\.\s?m[oaie]", r"Spett\.(?:le)?",
    r"Sigg\.(?:ri|re)?", r"Sig\.ri", r"Egr\.", r"Ill\.", r"Ecc\.",
    r"Cass\.(?:\s?(?:[Cc]iv|[Pp]en|[Ll]av)\.)?", r"CASS\.", r"C\.\s?[Cc]ost\.", r"Corte\s+cost\.", r"Cons\.\s?(?:St\.|Stato)",
    r"[Ss]ez\.\s?[Uu]n\.", r"SS\.\s?UU\.", r"S\.\s?U\.", r"Sez\.\s?[Uu]nite", r"Trib\.", r"TRIB\.", r"App\.", r"C\.\s?App\.",
    r"Pres\.", r"PRES\.", r"Est\.", r"EST\.", r"Rel\.", r"REL\.", r"Cons\.", r"Cron\.", r"CRON\.", r"Rep\.", r"REP\.",
    r"R\.\s?G\.(?:\s?N\.(?:\s?R\.)?)?", r"N\.\s?R\.\s?G\.", r"r\.\s?g\.(?:\s?n\.)?", r"P\.\s?Q\.\s?M\.?", r"p\.\s?q\.\s?m\.?",
    r"c\.\s?p\.\s?c\.", r"c\.\s?p\.\s?p\.", r"c\.\s?p\.", r"c\.\s?c\.", r"C\.\s?P\.\s?C\.", r"C\.\s?C\.", r"c\.\s?d\.",
    r"disp\.\s?att\.", r"cod\.\s?(?:proc\.\s?)?(?:civ|pen)\.", r"[Dd]\.\s?[Ll]gs\.?", r"D\.\s?LGS\.?", r"[Dd]\.\s?[Ll]\.",
    r"[Dd]\.\s?[Pp]\.\s?[Rr]\.", r"D\.\s?M\.", r"d\.\s?m\.", r"D\.\s?P\.\s?C\.\s?M\.", r"l\.(?=\s?(?:n\.|\d))",
    r"L\.(?=\s?(?:n\.|\d))", r"[Aa]rtt?\.", r"ART\.", r"co\.(?=\s?\d)", r"lett\.", r"[Cc]fr\.", r"[Oo]rd\.", r"[Ss]ent\.",
    r"[Dd]ecr\.", r"Giur\.", r"[Mm]ass\.", r"Rv\.", r"segg\.", r"cit\.", r"[Cc]iv\.", r"[Pp]en\.",
]
RE_ABBR = re.compile(r"(?<![\w.])(?:" + "|".join(sorted(_ABBR, key=len, reverse=True)) + r")(?![\w]|\.\w)")

# Riferimenti di legge: l'atto, poi la data e/o il numero, con tutte le forme d'uso.
_REGIONI = (r"(?:abruzzo|basilicata|calabria|campania|emilia[\s-]romagna|friuli[\s-]venezia[\s-]giulia|lazio|liguria|"
            r"lombardia|marche|molise|piemonte|puglia|sardegna|sicilia|toscana|trentino[\s-]alto[\s-]adige(?:/s[üu]dtirol)?|"
            r"umbria|valle\s+d['’]\s?aosta|veneto|trento|bolzano)")
# «legge regionale Veneto», «L.R. Lombardia», «legge della Regione Campania», «legge provinciale di Bolzano»
_ATTO_REGIONE = (r"(?:legge(?:\s+(?:regionale|provinciale))?|l\.\s?r\.|l\.\s?p\.)\s+(?:(?:della|del|dell['’]|di)\s*)?"
                 r"(?:(?:regione|provincia(?:\s+autonoma)?(?:\s+di)?)\s+)?" + _REGIONI + r"(?![\w])")
_ATTO = (r"(?:" + _ATTO_REGIONE + r"|legge(?:\s+(?:regionale|provinciale|costituzionale|delega|quadro|fallimentare))?|l\.\s?r\.|l\.|"
         r"decreto[\s-]+legislativo|decreto[\s-]+legge|decreto\s+ministeriale|decreto\s+interministeriale|"
         r"decreto\s+del\s+presidente\s+della\s+repubblica|decreto\s+del\s+presidente\s+del\s+consiglio\s+dei\s+ministri|"
         r"d\.\s?lgs\.?|dlgs\.?|d\.\s?l\.|d\.\s?p\.\s?r\.?|dpr|d\.\s?m\.|d\.\s?p\.\s?c\.\s?m\.?|dpcm|r\.\s?d\.(?:\s?l\.)?|"
         r"regio\s+decreto|regolamento(?:\s+\(?(?:ue|ce|cee)\)?)?|direttiva(?:\s+\(?(?:ue|ce|cee)\)?)?|(?<!assegno\s)circolare|"
         r"t\.\s?u\.)")
_NUM_LEGGE = r"\d{1,5}(?:\s?/\s?\d{2,4})?(?:[\s-]?(?:bis|ter|quater))?(?![ \t]?\d)"  # non «n. 0306 1127 4418»
_CODA_LEGGE = rf"(?:,?\s+del(?:l['’]anno)?\s+(?:{_DATA}|\d{{4}}))"
RE_LEGGE = re.compile(
    rf"(?i)(?<![\w]){_ATTO}\s*(?:"
    rf"(?:del\s+)?{_DATA}(?:\s*(?:,\s*)?(?:{_N}\s*)?{_NUM_LEGGE})?"
    rf"|{_N}\s*{_NUM_LEGGE}{_CODA_LEGGE}?"
    rf"|{_NUM_LEGGE}{_CODA_LEGGE}?)(?![\w])")
_LATINO = r"(?:bis|ter|quater|quinquies|sexies|septies|octies|novies|decies|undecies|duodecies|terdecies)"
_CODICI = (r"(?:c\.\s?c\.|c\.\s?p\.\s?c\.|c\.\s?p\.\s?p\.|c\.\s?p\.|cod\.\s?(?:proc\.\s?)?(?:civ|pen)\.|"
           r"disp\.\s?att\.(?:\s?c\.\s?p\.\s?c\.|\s?c\.\s?c\.)?|cost\.|codice\s+(?:civile|penale|di\s+procedura\s+(?:civile|penale)))")
_ART_NUM = rf"\d{{1,4}}(?:[\s-]?{_LATINO})?"
RE_ARTICOLO = re.compile(
    rf"(?i)(?<![\w])(?:artt?\.|articol[oi])\s*{_ART_NUM}(?:\s*(?:,|e|ed|-)\s*{_ART_NUM})*"
    rf"(?:\s*(?:,\s*)?(?:comma|co\.|commi)\s*\d{{1,3}}(?:[\s-]?{_LATINO})?(?:\s*(?:,|e)\s*\d{{1,3}})*)?"
    rf"(?:\s*(?:,\s*)?lett(?:era|\.)\s*[a-z]{{1,3}}\)?)?"
    rf"(?:\s*(?:,\s*)?(?:(?:del|della|dello)\s+)?{_CODICI})?(?![\w])")

# Citazioni di giurisprudenza. Organi che non hanno una città (le loro citazioni sono sempre precedenti) e organi con
# la città (un precedente solo se c'è una data o un numero: «Tribunale di Napoli» da solo è il nostro ufficio).
_ORGANO = (r"(?:Corte\s+(?:[Ss]uprema\s+)?di\s+[Cc]assazione|CORTE\s+DI\s+CASSAZIONE|[Cc]assazione(?:\s+(?:civile|penale|civ\.|pen\.))?|"
           r"Cass\.(?:\s?(?:[Cc]iv|[Pp]en|[Ll]av)\.)?|Corte\s+[Cc]ost(?:ituzionale|\.)|C\.\s?[Cc]ost\.|"
           r"Cons\.\s?(?:St\.|Stato|di\s+Stato)|Consiglio\s+di\s+Stato|Corte\s+dei\s+[Cc]onti|C\.\s?[Cc]onti|"
           r"Corte\s+(?:di\s+)?[Gg]iust(?:izia|\.)(?:\s+(?:UE|CE|dell['’]Unione\s+europea))?|CGUE|C\.\s?G\.\s?U\.\s?E\.|"
           r"Corte\s+EDU|Corte\s+europea\s+dei\s+diritti\s+dell['’]uomo|[Ss]ez(?:ioni)?\.?\s+[Uu]n(?:ite|\.))")
_CITTA = rf"[{_UP}][\w'’]+(?:\s[{_UP}][\w'’]+)?"
_ORGANO_CITTA = (rf"(?:Trib\.|Tribunale(?:\s+(?:civile|ordinario|penale))?(?:\s+di)?|App\.|C\.\s?App\.|"
                 rf"Corte\s+(?:d['’]\s?[Aa]ppello|di\s+[Aa]ppello|[Aa]pp\.)(?:\s+di)?|T\.\s?A\.\s?R\.|TAR|"
                 rf"G\.\s?d\.\s?P\.|Giudice\s+di\s+[Pp]ace(?:\s+di)?)\s+(?P<citta>{_CITTA})")
_VOCE_SEZ = (r"(?i:sez(?:ione)?\.?|sezz\.)\s*(?:[Uu]n(?:ite|\.)|[Uu]\.?(?=[ \t,;])|[IVX]{1,4}(?:\s?-\s?\d)?|\d{1,2}(?:\s?-\s?\d)?|lav(?:oro)?\.?|"
             r"trib(?:utaria)?\.?|civ(?:ile)?\.?|pen(?:ale)?\.?|feriale|prima|seconda|terza|quarta|quinta|sesta|settima|"
             r"[a-z]{2,6}\.)")
_VOCI = [
    ("sez", _VOCE_SEZ), ("sez", r"SS\.\s?UU\.|S\.\s?U\.|[Ss]ez\.\s?[Uu]n\.|[Ss]ezioni\s+[Uu]nite"),
    ("tipo", r"(?:civ(?:ile)?|pen(?:ale)?|lav)\.?|civile|penale"),
    ("tipo", r"(?:ord(?:inanza)?|sent(?:enza)?|decr(?:eto)?|ord\.\s?interloc(?:utoria)?)\.?"),
    ("num", rf"{_DATA}"), ("num", r"\(?(?:ud|dep)\.\s*" + _DATA + r"\)?"),
    ("legame", rf"{_N}|del|dell['’]|in\s+data|depositata\s+il|pubbl(?:icata)?\.?(?:\s+il)?"),
    ("num", r"\d{1,6}(?:\s?/\s?\d{2,4})?(?![\w/])"), ("num", r"Rv\.?\s?\d{4,6}(?:\s?-\s?\d{1,2})?"), ("num", r"(?:causa\s+)?[CT]\s?[-‑–]\s?\d{1,4}/\d{2}(?:\s?P)?"),
]
_RE_VOCI = [(k, re.compile(r"(?:[ \t,;]|\n(?![ \t]*\n)){0,4}(?:" + v + r")(?![\w])")) for k, v in _VOCI]
RE_ORGANO = re.compile(r"(?<![\w])" + _ORGANO + r"(?![\w])")
# «la sentenza n. 2870/2013 della Cassazione», «ordinanza n. 4355 del 2013 delle Sezioni Unite»: l'organo dopo il numero
RE_PROVVEDIMENTO_DI_ORGANO = re.compile(
    rf"(?i:sentenza|ordinanza|sent\.|ord\.|decisione|pronuncia)\s+(?:{_N}\s*)?\d{{1,6}}(?:\s?/\s?\d{{2,4}})?"
    rf"(?:\s+del(?:l['’]anno)?\s+(?:{_DATA}|\d{{4}}))?\s*(?:,\s*)?(?:(?i:emessa|pronunciata|resa|depositata)\s+)?"
    rf"(?i:della|dalla|delle|dalle)\s+(?:(?i:suprema)\s+)?(?:{_ORGANO})")
RE_ORGANO_CITTA = re.compile(r"(?<![\w])" + _ORGANO_CITTA + r"(?![\w])")
_RE_NUMERO_IN_CITAZIONE = re.compile(rf"{_N}\s*(\d{{1,6}})(?:\s?/\s?(\d{{2,4}})|\s+del\s+(?:{_DATA}|(\d{{4}})))?|"
                                     r"(?<![\w/])(\d{1,6})\s?/\s?(\d{2,4})(?![\w/])")

# Numeri delle NOSTRE cause: ruolo generale, cronologico, repertorio, numero della causa o della sentenza.
RE_NUMERO_NOSTRO = re.compile(
    rf"(?i)(?:\br\.?\s?g\.?(?:\s?n\.?(?:\s?r\.?)?)?|\bn\.\s?r\.\s?g\.|\bruolo(?:\s+generale)?|\bcron\.|\brep\.|"
    rf"\biscritt[ao]\s+al|\bcausa(?:\s+civile)?|\bprocedimento|\bricorso|\bsentenza|\bordinanza|"
    rf"\bdecreto(?:\s+ingiuntivo)?)[ \t:]*(?:{_N}[ \t]*)?(?P<n>\d{{1,6}})(?:\s?/\s?(?P<a>\d{{2,4}})|\s+del\s+(?:{_DATA}|(?P<a2>\d{{4}})))?")


def anno4(a: str | None) -> str | None:
    if not a:
        return None
    a = re.sub(r"\D", "", a)[-4:] if len(re.sub(r"\D", "", a)) >= 4 else re.sub(r"\D", "", a)
    if len(a) == 2:
        return ("19" if int(a) > 50 else "20") + a
    return a if len(a) == 4 else None


def chiave_numero(numero: str, anno: str | None) -> str:
    """«812», «2023» → «812/2023»; senza anno: «812»."""
    a = anno4(anno)
    return f"{int(numero)}/{a}" if a else str(int(numero))


RE_TITOLO_PRIMA = re.compile(r"(?i)(?:\b(?:dott|dr|avv|prof|sig|ing|geom|rag|arch)\.(?:ssa|ra|na)?|\bdottor(?:essa)?|"
                             r"\bavvocat[oa]|\bsignor[a]?)\s+$")
# Dopo la citazione: la decisione riguarda le parti di questo atto, non è un precedente.
RE_NOSTRA_CAUSA_DOPO = re.compile(r"(?i)[ \t,]*(?:\(|,)?[ \t]*(?:tra|fra)\s+le\s+(?:stesse\s+)?parti|[ \t,]*(?:nel|in)\s+(?:presente|questo)\s+"
                                  r"(?:giudizio|processo|procedimento)|[ \t,]*(?:qui|oggi)\s+impugnat[ao]|[ \t,]*inter\s+partes|"
                                  r"[ \t]*,?\s*(?:pubblicat[ao]|depositat[ao]|notificat[ao]|passat[ao]\s+in\s+giudicato|"
                                  r"munit[ao]\s+di\s+formula)")  # «…, pubblicata il 16 dicembre 2025»: il titolo della nostra causa


# Prima della citazione: la decisione è impugnata in questo atto (è della nostra causa).
RE_IMPUGNATA_PRIMA = re.compile(r"(?i)\b(?:avverso|impugna(?:ta|to|re|ndo)?|appell(?:o|ata|ato)\s+(?:avverso|contro)|"
                                r"riform(?:a|ando)|cassa(?:re|zione\s+della))\s+(?:(?:la|il|l['’]|lo)\s*)?"
                                r"(?:(?:sentenza|ordinanza|decreto|provvedimento|decisione)\s+(?:n\.\s*\d+\S*\s+)?(?:del|della|dello|dal|dalla)\s+)?$")
RE_PROVVEDIMENTO_PRIMA = re.compile(r"(?i)\b(?:sentenza|ordinanza|decreto|provvedimento|decisione)\s+(?:resa\s+|emessa\s+|pronunciata\s+)?"
                                    r"(?:del|della|dello|dal|dalla)\s+$")


_ULTIME_CITAZIONI: tuple = (None, ())


def _citazioni(testo: str) -> list[tuple[int, int, bool]]:
    """(inizio, fine, con_città) delle citazioni di giurisprudenza. Funzione pura del testo: l'ultimo risultato resta
    in memoria (numeri_nostri e zone la chiamano di fila sullo stesso testo)."""
    global _ULTIME_CITAZIONI
    chiave, valore = _ULTIME_CITAZIONI
    if chiave is not None and chiave == testo:
        return list(valore)
    out = _citazioni_calcola(testo)
    _ULTIME_CITAZIONI = (testo, tuple(out))
    return out


def _citazioni_calcola(testo: str) -> list[tuple[int, int, bool]]:
    out = []
    for rx, con_citta in ((RE_ORGANO, False), (RE_ORGANO_CITTA, True)):
        for m in rx.finditer(testo):
            fine, pos, sostanza = m.end(), m.end(), False
            while True:
                presa = None
                for k, r in _RE_VOCI:
                    x = r.match(testo, pos)
                    if x and x.end() > pos and (presa is None or x.end() > presa[1].end()):
                        presa = (k, x)
                if presa is None or "\n\n" in presa[1].group(0):
                    break
                k, x = presa
                pos = x.end()
                if k != "legame":
                    fine = pos
                    sostanza = sostanza or k == "num"
            parola = not m.group(0).rstrip().endswith(".")  # «Cassazione», «Tribunale di Napoli»: parole intere
            if (con_citta or parola) and not sostanza:
                continue  # il nostro ufficio (la città si sostituisce); «dott. Cassazione» può essere una persona
            if RE_TITOLO_PRIMA.search(testo[max(0, m.start() - 14):m.start()]):
                continue  # «l'avv. Cassazione»: una persona con un cognome che è una parola
            if RE_NOSTRA_CAUSA_DOPO.match(testo, fine) or RE_NOSTRA_CAUSA_DOPO.match(testo, m.end()) or RE_IMPUGNATA_PRIMA.search(testo[max(0, m.start() - 40):m.start()]):
                continue  # «Cass. civ. 12/03/2024 tra le parti», «avverso la sentenza …»: la NOSTRA causa, si sostituisce
            if con_citta and RE_PROVVEDIMENTO_PRIMA.search(testo[max(0, m.start() - 30):m.start()]):
                continue  # «la sentenza del Tribunale di Latina n. 845/2022»: un giudice di merito raccontato così è la nostra causa
            out.append((m.start(), fine, con_citta))
    out += [(m.start(), m.end(), False) for m in RE_PROVVEDIMENTO_DI_ORGANO.finditer(testo)]
    return out


def numeri_nostri(testo: str, citazioni: list | None = None) -> set:
    """Chiavi («812/2023», «812») dei numeri delle nostre cause scritti fuori da una citazione."""
    citazioni = _citazioni(testo) if citazioni is None else citazioni
    leggi = [(m.start(), m.end()) for m in RE_LEGGE.finditer(testo)]
    out = set()
    for m in RE_NUMERO_NOSTRO.finditer(testo):
        if any(a <= m.start("n") < b for a, b, *_ in citazioni + leggi):
            continue
        anno = m.group("a") or m.group("a2")
        x = re.match(r"\s+del\s+(" + _DATA + r")", testo[m.end("n"):])
        if not anno and x:
            anno = re.findall(r"\d{4}|\d{2}$", x.group(1))[-1]
        out.add(chiave_numero(m.group("n"), anno))
    return out


def _chiavi_citazione(pezzo: str) -> set:
    out = set()
    for m in _RE_NUMERO_IN_CITAZIONE.finditer(pezzo):
        if m.group(1):
            anno = m.group(2) or m.group(3)
            if not anno:
                x = re.match(r"\s+del\s+(" + _DATA + r")", pezzo[m.end(1):])
                anno = re.findall(r"\d{4}|\d{2}$", x.group(1))[-1] if x else None
            out.add(chiave_numero(m.group(1), anno))
        else:
            out.add(chiave_numero(m.group(4), m.group(5)))
    return out


_ULTIME_ZONE: tuple = (None, None, ())


def zone(testo: str, nostri: set | frozenset = frozenset()) -> list[tuple[int, int]]:
    """Come _zone; l'ultimo risultato resta in memoria (il ripristino la chiama due volte sullo stesso testo)."""
    global _ULTIME_ZONE
    t, n, valore = _ULTIME_ZONE
    if t is not None and t == testo and n == nostri:
        return list(valore)
    out = _zone(testo, nostri)
    _ULTIME_ZONE = (testo, frozenset(nostri), tuple(out))
    return out


def _zone(testo: str, nostri: set | frozenset = frozenset()) -> list[tuple[int, int]]:
    """Intervalli del testo da non toccare: abbreviazioni, riferimenti di legge, citazioni di giurisprudenza.
    `nostri`: chiavi dei numeri delle nostre cause (vedi `numeri_nostri`); una citazione che ne contiene uno non si
    congela (resta solo l'abbreviazione dell'organo)."""
    out = []
    citazioni = _citazioni(testo)
    for a, b, _ in citazioni:
        if nostri and _chiavi_citazione(testo[a:b]) & set(nostri):
            continue
        out.append((a, b))
    out += [(m.start(), m.end()) for m in RE_LEGGE.finditer(testo)]
    out += [(m.start(), m.end()) for m in RE_ARTICOLO.finditer(testo)]
    out += [(m.start(), m.end()) for m in RE_ABBR.finditer(testo)]
    out += [(m.start(), m.end()) for m in RE_REPERTORIO.finditer(testo)]
    out += [(m.start(), m.end()) for m in RE_ECLI.finditer(testo)]
    return out


# Identificativo europeo della giurisprudenza («ECLI:IT:CASS:2021:12345CIV»): un riferimento pubblico, sempre vero.
RE_ECLI = re.compile(r"(?<![\w])ECLI:[A-Z]{2}:[A-Z0-9.]{1,7}:\d{4}:[A-Z0-9.]{1,25}(?![\w])")


# Repertorio e raccolta di un atto (notarile o di cancelleria): numeri di un registro pubblico, identici in ogni grafia
# («Rep. n. 4521», «repertorio 4521», «Repertorio N. 4521», «Racc. 789», «Raccolta n. 789»). Prima «Rep. n. 4521» si
# sostituiva e «repertorio 4521» restava vero accanto al suo finto.
RE_REPERTORIO = re.compile(r"(?i)(?<![\w])(?:rep\.|repertorio|racc\.|raccolta)[ \t]*(?:(?:n\.|n°|nr\.?|numero)[ \t]*)?[:.]?[ \t]*"
                           r"\d{1,7}(?:[ \t]?/[ \t]?\d{2,4})?(?![\w/])")


def impronta(pezzo: str) -> str:
    """Impronta di una citazione o di una legge (spazi e maiuscole non contano): si salva questa, non il testo."""
    import hashlib
    return hashlib.sha256(" ".join(pezzo.lower().split()).encode("utf-8", "surrogatepass")).hexdigest()[:16]


ABBREVIAZIONI_LUOGO = frozenset("fraz loc int pal sc fg mapp sub part foglio c.da".split())


def abbreviazione_col_punto(testo: str, fine: int, parola: str) -> bool:
    """«Pres.», «Cass.», «Est.», «Fraz.»: la parola è un'abbreviazione seguita dal punto (non un nome)."""
    return testo[fine:fine + 1] == "." and (norm(parola) in ABBREVIAZIONI or norm(parola) in ABBREVIAZIONI_LUOGO)

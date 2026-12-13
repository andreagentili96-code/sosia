"""Testi tabellari (fogli di calcolo e mastrini passati come testo, celle separate da TAB): le celle che contengono
solo un numero (importi, numeri di fattura e di documento, giorni, tassi, codici di conto), i riferimenti di cella
(«B12», «C3:C40», «Foglio2!B16») e i numeri di fattura o di documento nelle descrizioni sono il contenuto del documento,
non dati personali: non si toccano mai, né all'andata né al ritorno. Le celle che contengono solo una data restano
date: si spostano solo se la configurazione lo chiede (date di nascita, o tutte le date), mai come codici o telefoni.

Si guarda solo alle righe con almeno un TAB: un testo senza TAB costa una ricerca di un carattere."""
from __future__ import annotations

import re

from . import riconoscitori as R

# str() di openpyxl: «12», «1234.56», «-0.5», «1e-05»; stampe italiane: «1.234,56», «1234,56»; codici di conto
# «60.10.005»; percentuali; ore «00:00:00». Interi fino a 6 cifre e senza zeri davanti: un numero più lungo o con lo
# zero davanti può essere un documento d'identità («7741023»), un telefono, una partita IVA o una carta, e segue le
# regole di sempre.
_NUMERO = re.compile(
    r"(?:€[ ]?)?[-+]?(?:"
    r"(?:0|[1-9]\d{0,5})"
    r"|(?:0|[1-9]\d*)\.\d+(?:[eE][-+]?\d+)?"
    r"|\d(?:\.\d+)?[eE][-+]?\d+"
    r"|\d{1,3}(?:\.\d{3})+(?:,\d+)?"
    r"|\d+,\d+"
    r"|\d{1,4}(?:\.\d{1,6}){1,3}"
    r"|\d{1,2}:\d{2}(?::\d{2})?"
    r")(?:[ ]?%|[ ]?€)?")
_DATA = re.compile(r"\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2}:\d{2}(?:\.\d+)?)?|\d{1,2}[/.\-]\d{1,2}[/.\-]\d{2,4}")
# riferimenti di cella: intervalli, con il nome del foglio o con «$»; da soli fino a due lettere e quattro cifre («B12»)
_RIF = re.compile(
    r"(?<![\w$!:.])(?:(?:'[^'\n\t]{1,31}'|[A-Za-z_][\w.]{0,30})!)?(?P<c>"
    r"\$?[A-Z]{1,3}\$?[1-9]\d{0,6}:\$?[A-Z]{1,3}\$?[1-9]\d{0,6}"
    r"|(?<=!)\$?[A-Z]{1,3}\$?[1-9]\d{0,6}"
    r"|\$[A-Z]{1,3}\$?[1-9]\d{0,6}|[A-Z]{1,3}\$[1-9]\d{0,6}"
    r"|[A-Z]{1,2}[1-9]\d{0,3})(?![\w(])")
# riferimenti che non possono essere altro, anche fuori dalle tabelle: intervalli («C3:C40») e celle di un foglio
# nominato («Foglio2!B16», «'Estratto conto'!C3»). Si protegge solo la cella (gruppo «c»): il nome del foglio segue le
# regole di sempre (un foglio può chiamarsi come una persona).
_RIF_FORTE = re.compile(
    r"(?<![\w$!:.])(?:(?:'[^'\n\t]{1,31}'|[A-Za-z_][\w.]{0,30})!(?P<c>\$?[A-Z]{1,3}\$?[1-9]\d{0,6}"
    r"(?::\$?[A-Z]{1,3}\$?[1-9]\d{0,6})?)|(?P<r>\$?[A-Z]{1,3}\$?[1-9]\d{0,6}:\$?[A-Z]{1,3}\$?[1-9]\d{0,6}))(?![\w(])")
_INDIZIO_RIF = re.compile(r"[:!](?<=\d:|\w!|'!)\$?[A-Z]")  # comincia da un carattere fisso: veloce
# numero di fattura o di documento in una descrizione: «Fattura n. 120 del 11/03/2021», «Nota di credito n. 45»
_DOC = re.compile(
    r"(?i)(?<![\w])(?:fattur[ae]|fatt\.|ft\.|ft(?=[ \t])|nota\s+(?:di\s+)?credito|nota\s+(?:di\s+)?debito|n\.\s?c\.|documento|"
    r"doc\.|registrazione|reg\.|bolletta|ricevuta|scontrino|mandato|reversale|movimento|mov\.|partita|rata)"
    r"[ \t]*(?:n(?:\.|°|r\.?|um\.?|umero)?[ \t]*)?"
    # «120», «120/2021», «315/E», «FPR 253/22», «FT 2023/05784», «2022-FE-000448», «6I6/2022» (letto dall'OCR)
    r"(?P<v>(?:(?-i:[A-Z]{1,4})[ \t])?(?:(?-i:(?=[\dOIl]{0,7}\d)[1-9OIl][\dOIl]{0,7})(?:/(?:\d{2,6}|(?-i:[A-Z]{1,3})))?|(?:19|20)\d\d[/-]\d{1,6}"
    r"|(?:19|20)\d\d-(?-i:[A-Z]{1,4})-\d{1,8}))(?![\w/]|[.,]\d)")
# cella che è da sola il numero del documento, nella colonna «Doc.» di uno scadenzario: «288/P», «2019-FE-037114»
# senza sigla davanti, «15/09» o «12/10» (giorno e mese validi) è una data corta, non il numero di un documento
_DOC_SOLO = re.compile(r"(?:[A-Z]{1,4} |(?!(?:0?[1-9]|[12]\d|3[01])/(?:0?[1-9]|1[0-2])$))"
                       r"(?:[1-9]\d{0,5}/(?:[A-Z]{1,3}|\d{2}|(?:19|20)\d\d)|(?:19|20)\d\d/\d{1,6})"
                       r"|(?:19|20)\d\d-[A-Z]{1,4}-(?=[\dOIl]*\d)[\dOIl]{1,8}")  # «FPR 157/19», «102/2019», «2023-FE-06I076»
# etichette delle coordinate bancarie: la cella numerica che le segue («ABI<TAB>03545<TAB>CAB<TAB>39097») è il codice
# della banca, della filiale o del conto, non un importo (le regole di sempre la sostituiscono)
_ETICHETTA_BANCA = re.compile(r"(?i)(?:cod(?:ice)?\.?[ ]*)?(?:abi|cab|cin)(?:/sportello)?|a\.b\.i\.|c\.a\.b\.|c/c|c\.c\.|"
                              r"conto[ ]+corrente|n\.?[ ]*(?:c/c|conto)|iban")
_CODICE_CONTO = re.compile(r"\d{1,4}(?:\.\d{1,6}){1,3}(?=[ ]+[^\W\d])")
# righe di tabella: con un TAB (fogli di calcolo), o con almeno due spazi larghi fra colonne (stampe e PDF di gestionali)
_RIGA_TAB = re.compile(r"[^\n]*\t[^\n]*")
_LARGHI = re.compile(r"(?<=\S)[ ]{3,}(?=\S)")
_CELLA_TAB = re.compile(r"[^\t]+")
_CELLA_SPAZI = re.compile(r"\S+(?:[ ]\S+)*")


def tabellare(testo: str) -> bool:
    """Il testo può contenere righe di tabella (controllo di un carattere: costa quasi nulla)."""
    return "\t" in testo or "   " in testo


def _telefono(cella: str) -> bool:
    """«333.1234567», «081.123.4567»: un telefono scritto come un numero segue le regole di sempre. Con una o due cifre
    dopo la virgola o il punto finale è un importo («3132558.74»)."""
    if _TEL_3_3_4.fullmatch(cella):
        return True
    return bool(R.RE_TEL_NAZ.fullmatch(cella) or R.RE_TEL_INT.fullmatch(cella)) and not re.search(r"[.,]\d{1,2}$", cella)


# «617.555.0134», «(617) 555-0134», «+1 617 555 0134»: forma dei telefoni nordamericani, mai un codice di conto
_TEL_3_3_4 = re.compile(r"(?:\+?1[ .\-]?)?\(?\d{3}\)?[ .\-]\d{3}[ .\-]\d{4}")


# numeri letti dall'OCR con lettere al posto delle cifre («2O21», «1.548,9O», «15/O1/2O22»)
_OCR = re.compile(r"(?<![\w])(?=[\dOolI.,/:\-]*\d)(?=[\dOolI.,/:\-]*[OolI])[\dOolI][\dOolI.,/:\-]*(?<![.,/:\-])(?![\w])")
_CIFRE_OCR = str.maketrans("OolI", "0011")


def _numero(s: str) -> bool:
    """Cella (o pezzo di cella) che è solo un numero o una data, anche con gli errori tipici dell'OCR."""
    n = s.translate(_CIFRE_OCR) if s.isascii() and not s.isdigit() else s
    if n != s and (_DATA.fullmatch(n) or n.isdigit() and len(n) == 4):
        return True  # «15/O1/2O22», «2O21»: una data o un anno sporcati dall'OCR
    return bool(_NUMERO.fullmatch(n)) and not _telefono(n)


def _righe(testo: str) -> list:
    """(inizio, testo) delle righe di tabella: quelle con un TAB, e quelle con almeno due spazi larghi. Si parte dai TAB
    e dagli spazi larghi (ricerche in C), così la prosa con qualche spazio largo isolato costa quasi nulla."""
    inizi = {}
    if "\t" in testo:
        for m in _RIGA_TAB.finditer(testo):
            inizi[m.start()] = m.group(0)
    if "   " in testo:
        contati: dict = {}
        for m in _LARGHI.finditer(testo):
            a = testo.rfind("\n", 0, m.start()) + 1
            contati[a] = contati.get(a, 0) + 1
        for a, n in contati.items():
            if n >= 2 and a not in inizi:
                b = testo.find("\n", a)
                inizi[a] = testo[a:b if b >= 0 else len(testo)]
    return sorted(inizi.items())


def celle_ferme(testo: str) -> tuple[list, list]:
    """(intervalli da non toccare mai, intervalli delle celle che contengono solo una data). Celle: i pezzi fra due TAB;
    nelle righe senza TAB, i pezzi fra due o più spazi, se la riga ha almeno due spazi larghi (tre o più spazi)."""
    ferme, date = [], []
    if _INDIZIO_RIF.search(testo):  # la ricerca completa solo se c'è almeno un «C3:C» o un «!B»
        ferme = [m.span("c") if m.group("c") else m.span("r") for m in _RIF_FORTE.finditer(testo)]
    if not tabellare(testo):
        return ferme, date
    for a0, r in _righe(testo):
        etichetta = ""
        for c in (_CELLA_TAB if "\t" in r else _CELLA_SPAZI).finditer(r):
            s = c.group(0)
            if not s.strip():
                continue
            a = a0 + c.start() + (len(s) - len(s.lstrip()))
            s, prima = s.strip(), etichetta
            etichetta = s
            if not any(ch.isdigit() for ch in s):
                continue
            if _DATA.fullmatch(s):
                date.append((a, a + len(s)))
            elif _numero(s):
                if not (len(prima) <= 20 and _ETICHETTA_BANCA.fullmatch(prima.rstrip(":. "))):
                    ferme.append((a, a + len(s)))
            elif _DOC_SOLO.fullmatch(s):
                ferme.append((a, a + len(s)))
            else:
                ferme += [(a + m.start("c"), a + m.end("c")) for m in _RIF.finditer(s)]  # la sola cella
                ferme += [(a + m.start("v"), a + m.end("v")) for m in _DOC.finditer(s)]
                ferme += [(a + m.start(), a + m.end()) for m in _OCR.finditer(s) if _numero(m.group(0))]
                m = _CODICE_CONTO.match(s)  # «20.05.001 Fornitori Italia»: il codice del conto davanti alla voce
                if m:
                    ferme.append((a, a + m.end()))
    if ferme and "\t" in testo:  # «Carta:\t4532\t0151\t1283\t0366»: i gruppi della carta dopo l'etichetta non sono importi
        carte = [m.span() for m, celle in R.carte_spaziate(testo) if celle]
        if carte:
            ferme = [(a, b) for a, b in ferme if not any(x <= a and b <= y for x, y in carte)]
    ferme.sort()
    unite = []  # ordinati e disgiunti (serve alla ricerca per bisezione)
    for a, b in ferme:
        if unite and a < unite[-1][1]:
            unite[-1] = (unite[-1][0], max(b, unite[-1][1]))
        else:
            unite.append((a, b))
    return unite, date


_INTESTAZIONE_NASCITA = re.compile(r"(?i)(?:data[ ]+(?:di[ ]+)?nascita|nat[oa](?:/a)?[ ]+il|nascita|d\.[ ]?n\.|dob|"
                                   r"date[ ]+of[ ]+birth|birth[ ]?date|data[ ]+nasc\.?)")


def celle_nascita(testo: str) -> set:
    """Inizi delle celle di sola data nelle colonne intitolate «Data di nascita» («Nato il», «DOB»…) di una tabella a
    TAB: sono date di nascita anche senza «nato il» accanto. L'intestazione vale per le righe che la seguono, finché la
    tabella non si interrompe (riga vuota, riga senza TAB, «[[foglio …]]»)."""
    out: set = set()
    if "\t" not in testo or not _INTESTAZIONE_NASCITA.search(testo):
        return out
    colonne, fine = (), -2
    for m in _RIGA_TAB.finditer(testo):
        a0, r = m.start(), m.group(0)
        if a0 != fine + 1:
            colonne = ()
        fine = m.end()
        celle, pos = [], 0  # anche le celle vuote: contano per la colonna
        for s in r.split("\t"):
            celle.append((pos, s))
            pos += len(s) + 1
        nascita = tuple(i for i, (_, s) in enumerate(celle) if _INTESTAZIONE_NASCITA.fullmatch(s.strip()))
        if nascita:
            colonne = nascita
            continue
        for i in colonne:
            if i < len(celle):
                p, s = celle[i]
                if _DATA.fullmatch(s.strip()):
                    out.add(a0 + p + (len(s) - len(s.lstrip())))
    return out


def celle_ferme_ritorno(testo: str) -> tuple[list, list]:
    """Come celle_ferme, solo per i testi tabellari (al ritorno i riferimenti fuori dalle tabelle non servono)."""
    return celle_ferme(testo) if tabellare(testo) else ([], [])


# ------------------------------------------------------------------ persone e date di nascita in tabelle e JSON scritti come testo
# Un foglio passato come testo (celle unite da TAB), una tabella Markdown, un CSV o un JSON incollati in un documento:
# «Lucia | Bortolami» sotto «Nome | Cognome», o «"nome": "Lucia", "cognome": "Bortolami"», non hanno il contesto
# della prosa («il sig.», «nata a») e restavano veri. Le intestazioni e le chiavi lo danno, come fa già il formato
# xlsx con le colonne. Per non scambiare per persone i nomi di prodotti o di voci («Nome | Prezzo»), una riga conta
# solo se ha il nome e il cognome, o un nome accanto a un altro dato personale (codice fiscale, IBAN, email,
# telefono, nascita, indirizzo).
_INDIZIO_PERSONE = re.compile(r"(?i)nome|cognome|nominativ|surname|first.?name|last.?name|full.?name|nascita|birth|\bdob\b")
_CHIAVE_JSON = re.compile(r'"(?P<k>[^"\n]{1,40})"[ \t]*:[ \t]*"(?P<v>[^"\\\n]{1,80})"')
_GRAFFA = re.compile(r"[{}]")
_RUOLO_CHIAVE = {
    "nome": "nome", "first_name": "nome", "firstname": "nome", "given_name": "nome", "nome_di_battesimo": "nome",
    "name": "nome?",
    "cognome": "cognome", "last_name": "cognome", "lastname": "cognome", "surname": "cognome", "family_name": "cognome",
    "nominativo": "nominativo", "nome_cognome": "nominativo", "nome_e_cognome": "nominativo", "cognome_nome": "nominativo",
    "cognome_e_nome": "nominativo", "full_name": "nominativo", "fullname": "nominativo", "nome_completo": "nominativo",
    "sesso": "sesso", "genere": "sesso", "sex": "sesso", "gender": "sesso",
    "citta": "citta", "comune": "citta", "city": "citta", "residenza": "citta", "luogo_di_nascita": "citta",
    "luogo_nascita": "citta", "comune_di_nascita": "citta", "comune_nascita": "citta",
}
_NASCITA = re.compile(r"(?:^|_)(?:data_(?:di_)?nascita|nascita|nat[oa]_il|dob|birth_?date|date_of_birth|birthday)$")
_PERSONALE = re.compile(r"(?:^|_)(?:cf|c_f|codice_fiscale|cod_fisc|codicefiscale|fiscal_code|tax_code|iban|e_?mail|mail|pec|"
                        r"telefono|tel|cellulare|cell|phone|mobile|indirizzo|address|domicilio)$")


def _chiave(k: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", R.norm(k).strip()).strip("_")


def _ruolo(k: str) -> str | None:
    c = _chiave(k)
    if c in _RUOLO_CHIAVE:
        return _RUOLO_CHIAVE[c]
    if _NASCITA.search(c):
        return "nascita"
    if _PERSONALE.search(c):
        return "personale"
    return None


def _da_tenere(ruoli: dict) -> dict | None:
    """Le colonne (o chiavi) di una persona, se il gruppo lo merita: nome e cognome, o un nome con un dato personale."""
    tipi = set(ruoli.values())
    personale = bool(tipi & {"personale", "nascita"})
    nome = "nome" in tipi or "nominativo" in tipi or ("nome?" in tipi and "cognome" in tipi)
    if not ((nome and ("cognome" in tipi or personale)) or ("cognome" in tipi and personale)):
        return None
    return {k: ("nome" if r == "nome?" else r) for k, r in ruoli.items()
            if r in ("nome", "nome?", "cognome", "nominativo", "sesso", "citta")}


def _json(testo: str, righe: list, nascite: list):
    gruppo: dict = {}
    fine = 0

    def chiudi():
        col = _da_tenere({k: r for k, (r, _) in gruppo.items()})
        if col is not None:
            righe.append((col, {k: v for k, (_, v) in gruppo.items()}))
    for m in _CHIAVE_JSON.finditer(testo):
        if gruppo and _GRAFFA.search(testo, fine, m.start()):  # un altro oggetto
            chiudi()
            gruppo = {}
        fine = m.end()
        r = _ruolo(m.group("k"))
        if r == "nascita":
            nascite.append(m.group("v"))
        if r is not None:
            gruppo[m.group("k")] = (r, m.group("v"))
    if gruppo:
        chiudi()


def _separatore(riga: str) -> str | None:
    if "\t" in riga:
        return "\t"
    if riga.lstrip().startswith("|") and riga.count("|") >= 3:
        return "|"
    for sep in (";", ","):
        if riga.count(sep) >= 2:
            return sep
    # «Cognome;Nome», «Nome,Cognome», «Nome | Cognome | Tel» senza il bordo iniziale: con meno separatori vale solo se
    # ogni cella è corta come un'intestazione (non «Indicare nome, cognome e recapito del delegato.»)
    for sep in ("|", ";", ","):
        if sep in riga and all(0 < len(c.strip()) <= 30 and len(c.split()) <= 3 and not c.strip().endswith(".")
                               for c in riga.strip().strip("|").split(sep)):
            return sep
    return None


_RIGA_CSV = re.compile(r"[^\n]*[;|,][^\n]*")
_VIRGOLETTE_CELLA = re.compile(r'(?:(?<=^)|(?<=\t))"|"(?=\t|$)')


def celle_come_tab(testo: str) -> str:
    """Il testo con le righe di CSV («Bertolini;Giovanni;333…», «| STANZIONE FELICE | 8 |», «Esposito,Carmela,089…»)
    scritte come righe a TAB, della stessa lunghezza: le persone nelle celle si leggono come in un foglio a TAB. Vale solo
    per le righe che hanno tutte le celle corte e senza la punteggiatura della prosa («, », «: », «. »); le virgolette
    attorno a una cella e gli spazi attorno ai separatori diventano TAB."""
    if ";" not in testo and "|" not in testo and "," not in testo:
        return testo
    righe = []
    for m in _RIGA_CSV.finditer(testo):
        r = m.group(0)
        for sep in (";", "|", ","):
            if sep not in r or re.search(r"[,:.;][ ]", r.strip().strip("|")):
                continue
            celle = r.strip().strip("|").split(sep)
            if len(celle) >= 2 and all(len(c.strip()) <= 40 and len(c.split()) <= 4 for c in celle):
                r = re.sub(rf"[ ]*{re.escape(sep)}[ ]*", lambda x: "\t" * len(x.group(0)), r)
                righe.append((m.start(), _VIRGOLETTE_CELLA.sub("\t", r)))
            break
    if not righe:
        return testo
    out, cur = [], 0
    for a, r in righe:
        out += [testo[cur:a], r]
        cur = a + len(r)
    out.append(testo[cur:])
    return "".join(out)


def _celle(riga: str, sep: str) -> list:
    celle = riga.split(sep)
    if sep == "|":  # «| a | b |»: i pezzi vuoti prima e dopo i bordi non sono celle
        if celle and not celle[0].strip():
            celle = celle[1:]
        if celle and not celle[-1].strip():
            celle = celle[:-1]
    return [c.strip().strip("*_`#").strip().strip('"') for c in celle]


def _tabelle(testo: str, righe: list, nascite: list):
    from .formati.xlsx import classifica_colonne  # qui: i formati dipendono dalla sessione
    linee = testo.split("\n")
    i = 0
    while i < len(linee):
        sep = _separatore(linee[i])
        if sep is None or not _INDIZIO_PERSONE.search(linee[i]) or len(linee[i]) > 4000:
            i += 1
            continue
        intest = _celle(linee[i].rstrip("\r"), sep)
        col = classifica_colonne(dict(enumerate(intest)))
        ruoli = {c: t for c, t in col.items() if t in ("nome", "cognome", "nominativo", "sesso", "citta")}
        for c, h in enumerate(intest):
            r = _ruolo(h)
            if c not in ruoli and r in ("nascita", "personale"):
                ruoli[c] = r
        col_nascita = [c for c, r in ruoli.items() if r == "nascita"]
        tenute = _da_tenere(ruoli)
        i += 1
        if tenute is None and not col_nascita:
            continue
        while i < len(linee):
            r = linee[i].rstrip("\r")
            if sep == "|" and re.fullmatch(r"[\s|:\-]+", r):  # riga di separazione del Markdown
                i += 1
                continue
            if sep not in r or not r.strip():
                break
            celle = _celle(r, sep)
            unite = 0  # riga del Markdown spezzata dalla scansione: senza la «|» finale continua nella riga dopo
            while (sep == "|" and unite < 3 and len(celle) < len(intest) - 1 and not r.rstrip().endswith("|")
                   and i + 1 < len(linee) and linee[i + 1].strip()):
                i += 1
                unite += 1
                r = r.rstrip() + " " + linee[i].rstrip("\r").lstrip()
                celle = _celle(r, sep)
            if len(celle) < len(intest) - (1 if sep == "|" else 0):
                break
            if tenute:
                righe.append((tenute, {c: celle[c] for c in tenute if c < len(celle)}))
            nascite.extend(celle[c] for c in col_nascita if c < len(celle) and celle[c])
            i += 1


def persone_tabellari(testo: str) -> tuple[list, list]:
    """([(colonne, riga)], [testi delle celle di nascita]) delle tabelle e dei JSON del testo: colonne {chiave: ruolo}
    come classifica_colonne del formato xlsx, riga {chiave: testo}. Senza una parola da intestazione di persona (una
    ricerca sola) non si legge altro."""
    righe: list = []
    nascite: list = []
    if not _INDIZIO_PERSONE.search(testo):
        return righe, nascite
    if '":' in testo or '" :' in testo:
        _json(testo, righe, nascite)
    _tabelle(testo, righe, nascite)
    return righe, nascite

"""XLSX: stringhe condivise, stringhe in linea, formule, date numeriche, nomi dei fogli e commenti (anche a
thread, con autori e persone), senza openpyxl (che perderebbe grafici e immagini). Le intestazioni di colonna
guidano il riconoscimento: una cella «Rossi» sotto «Cognome» è un cognome anche senza contesto.

I nomi dei fogli si decidono prima delle formule e i riferimenti ('Foglio uno'!A1, Foglio!A1, Uno:Tre!A1) seguono
la stessa tabella: niente #RIF. Un nome finto che Excel non accetterebbe (oltre 31 caratteri, caratteri vietati,
doppione) diventa un segnaposto ⟦Sn⟧ della sessione, che al ritorno ridà il nome esatto: mai un nome troncato."""
from __future__ import annotations

import datetime as dt
import html
import io
import re
import zipfile

from .. import riconoscitori as R
from ..dati import norm
from ._xml import (_esc, _esc_attr, _stringa_xml, autore, testo_alternativo, trasforma_core, trasforma_drawingml,
                   trasforma_xml)

TESTO = re.compile(r"(?P<apri><t(?:\s[^>]*)?>)(?P<t>[^<]*)(?P<chiudi></t>)")
CONFINE_SI = re.compile(r"<si>|</si>|<is>|</is>")
RE_CELLA = re.compile(r"<c\s(?P<attr>[^>]*?)(?:/>|>(?P<corpo>.*?)</c>)", re.S)
RE_V = re.compile(r"<v>([^<]*)</v>")
RE_F = re.compile(r"(<f(?:\s[^>]*)?>)([^<]*)(</f>)")
RE_COMMENTI = re.compile(r"xl/comments[^/]*\.xml|xl/comments/[^/]+\.xml")
CONFINE_COMMENTO = re.compile(r"<comment[\s>]|</comment>")
RE_TC = re.compile(r"xl/threadedComments/[^/]+\.xml")
TESTO_TC = re.compile(r"(?P<apri><text(?:\s[^>]*)?>)(?P<t>[^<]*)(?P<chiudi></text>)")
CONFINE_TC = re.compile(r"<threadedComment[\s>]|</threadedComment>")
RE_PERSONE = re.compile(r"xl/persons/[^/]+\.xml")
RE_TESTO_F = re.compile(r'"(?:[^"]|"")*"')
RE_RIF_FOGLIO = re.compile(r"'((?:[^']|'')+)'!|(?<![\w.\]])([^\W\d][\w.]*(?::[^\W\d][\w.]*)?)!")
CARATTERI_VIETATI = re.compile(r"[\[\]:*?/\\]")
# 18-21 sono ore del giorno, 45-47 durate (mm:ss, [h]:mm:ss, mmss.0): non sono date e non si spostano
DATE_INCORPORATE = set(range(14, 18)) | {22} | set(range(27, 37)) | set(range(50, 59))
RE_DURATA = re.compile(r"\[(?:h+|m+|s+)\]", re.I)
RE_STAMPA = re.compile(r"(<(odd|even|first)(Header|Footer)(?:\s[^>]*)?>)([^<]*)(</\2\3>)")
RE_CODICE_STAMPA = re.compile(r'(&(?:"[^"]*"|\d+|K[0-9A-Fa-f]{6}|K\d\d[+-]\d{3}|.))', re.S)
RE_HYPERLINK = re.compile(r"<hyperlink\s[^>]*>")
RE_ATTR_LINK = re.compile(r'(\s(display|tooltip|location)=")([^"]*)(")')
RE_TARGET = re.compile(r"(\sTarget=\")(mailto:)([^\"]*)(\")", re.I)
RE_RELS = re.compile(r"xl/(?:worksheets|drawings|chartsheets)/_rels/[^/]+\.rels")
RE_PIVOT = re.compile(r"xl/pivotCache/pivotCache(?:Definition|Records)[^/]*\.xml")
RE_S_PIVOT = re.compile(r'(<s\s[^>]*?\bv=")([^"]*)(")')
RE_NUMERO_LUNGO = re.compile(r"[1-9]\d{8,}")  # telefoni, partite IVA, codici fiscali numerici scritti come numeri


def classifica_colonne(intestazioni: dict) -> dict:
    col = {}
    for c, h in intestazioni.items():
        n = norm(str(h or "")).strip()
        if not n:
            continue
        if re.search(r"\bcognome\b", n) and "nome e cognome" not in n and "cognome e nome" not in n and "cognome nome" not in n:
            col[c] = "cognome"
        elif re.fullmatch(r"nome(?: (?:di battesimo|proprio|dipendente))?|first name|given name", n):
            col[c] = "nome"
        elif re.search(r"nominativo|nome e cognome|cognome e nome|cognome nome|dipendente|lavorat|paziente|cliente|intestatari|beneficiari|full name|nome completo", n):
            col[c] = "nominativo"
        elif re.fullmatch(r"sesso|genere|sex|gender", n):
            col[c] = "sesso"
        elif re.search(r"citta|comune|residenza|luogo di nascita|localita", n):
            col[c] = "citta"
        elif re.search(r"matricola|badge|codice dipendente|cod\. dip|id dipendente|n\. pratica|numero pratica|codice cliente", n):
            col[c] = "codice"
    return col


def sembra_nome(v: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-zÀ-ÿ'’. -]{2,40}", v)) and len(v.split()) <= 4


def registra_riga(riga: dict, col: dict, s):
    genere = None
    for c, t in col.items():
        if t == "sesso":
            v = str(riga.get(c, "")).strip().upper()[:1]
            genere = v if v in ("M", "F") else None
    nome = next((str(riga[c]).strip() for c, t in col.items() if t == "nome" and riga.get(c) and sembra_nome(str(riga[c]).strip())), None)
    cognome = next((str(riga[c]).strip() for c, t in col.items() if t == "cognome" and riga.get(c) and sembra_nome(str(riga[c]).strip())), None)
    if nome or cognome:
        s.registra_persona(nome, cognome, genere)
    for c, t in col.items():
        v = str(riga.get(c) or "").strip()
        if not v:
            continue
        if t == "nominativo" and sembra_nome(v):
            parole = [(m.start(), m.end(), m.group(0)) for m in re.finditer(r"[^\s]+", v)]
            nomi, cg = [], []
            for ruolo, a, b, _ in R.ruoli(parole, genere):
                (nomi if ruolo == "nome" else cg).append(v[a:b])
            s.registra_persona(" ".join(nomi) or None, " ".join(cg) or None, genere)
        elif t == "citta" and sembra_nome(v):
            s._citta(v)


def _formati_data(styles: str) -> list[bool]:
    personalizzati = {}
    for m in re.finditer(r'<numFmt\s+numFmtId="(\d+)"\s+formatCode="([^"]*)"', styles):
        codice = html.unescape(m.group(2))
        if RE_DURATA.search(re.sub(r'"[^"]*"|\\.', "", codice)):  # [h]:mm, [mm]:ss: una durata, non una data
            personalizzati[int(m.group(1))] = False
            continue
        pulito = re.sub(r'"[^"]*"|\[[^\]]*\]|\\.', "", codice).lower()
        personalizzati[int(m.group(1))] = bool(re.search(r"[dy]", pulito)) or ("m" in pulito and "h" not in pulito and "s" not in pulito and "0" not in pulito)
    xfs = re.search(r"<cellXfs[^>]*>(.*?)</cellXfs>", styles, re.S)
    out = []
    if xfs:
        for m in re.finditer(r"<xf\s[^>]*?numFmtId=\"(\d+)\"", xfs.group(1)):
            i = int(m.group(1))
            out.append(i in DATE_INCORPORATE or personalizzati.get(i, False))
    return out


def _stringhe(ss: str) -> list[str]:
    return ["".join(html.unescape(t) for t in re.findall(r"<t(?:\s[^>]*)?>([^<]*)</t>", si))
            for si in re.findall(r"<si>(.*?)</si>", ss, re.S)]


def _col(rif: str) -> str:
    return re.match(r"[A-Z]+", rif).group(0)


def elabora(dati: bytes, verso, est: str):
    zin = zipfile.ZipFile(io.BytesIO(dati))
    nomi = zin.namelist()
    contenuti = {n: zin.read(n) for n in nomi}
    styles = contenuti.get("xl/styles.xml", b"").decode("utf-8")
    sono_date = _formati_data(styles)
    condivise = _stringhe(contenuti["xl/sharedStrings.xml"].decode("utf-8")) if "xl/sharedStrings.xml" in contenuti else []
    fogli = sorted(n for n in nomi if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n))
    colonne_codice: dict[str, set] = {}
    intestazioni: dict[str, tuple] = {}
    # 1) intestazioni → persone e città registrate prima di trasformare le stringhe
    for f in fogli:
        xml = contenuti[f].decode("utf-8")
        griglia: dict[int, dict] = {}
        for m in RE_CELLA.finditer(xml):
            attr, corpo = m.group("attr"), m.group("corpo") or ""
            rif = re.search(r'r="([A-Z]+)(\d+)"', attr)
            if not rif:
                continue
            tipo = re.search(r'\st="(\w+)"', " " + attr)
            tipo = tipo.group(1) if tipo else "n"
            v = RE_V.search(corpo)
            if tipo == "s" and v:
                testo = condivise[int(v.group(1))]
            elif tipo == "inlineStr":
                testo = "".join(html.unescape(t) for t in re.findall(r"<t(?:\s[^>]*)?>([^<]*)</t>", corpo))
            elif v:
                testo = v.group(1)
            else:
                continue
            griglia.setdefault(int(rif.group(2)), {})[rif.group(1)] = testo
        righe = sorted(griglia)
        intest = next((r for r in righe if sum(1 for x in griglia[r].values() if re.search(r"[A-Za-z]", x)) >= 2), None)
        if intest is None:
            continue
        intestazioni[f] = (intest, griglia[intest])
        col = classifica_colonne(griglia[intest])
        colonne_codice[f] = {c for c, t in col.items() if t == "codice"}
        if verso.avanti:
            for r in righe:
                if r > intest:
                    registra_riga(griglia[r], col, verso.s)
    # 2) stringhe condivise
    if "xl/sharedStrings.xml" in contenuti:
        contenuti["xl/sharedStrings.xml"] = trasforma_xml(contenuti["xl/sharedStrings.xml"].decode("utf-8"), verso,
                                                          TESTO, CONFINE_SI).encode("utf-8")
    # 2b) commenti (autori prima del testo, così il nome è già in mappa) e persone dei commenti a thread
    for n in nomi:
        if RE_PERSONE.fullmatch(n):
            contenuti[n] = _persone(contenuti[n].decode("utf-8"), verso).encode("utf-8")
    for n in nomi:
        if RE_COMMENTI.fullmatch(n):
            x = re.sub(r"(<author>)([^<]*)(</author>)", lambda m: m.group(1) + _esc(
                _autore_commento(html.unescape(m.group(2)), verso)) + m.group(3), contenuti[n].decode("utf-8"))
            contenuti[n] = trasforma_xml(x, verso, TESTO, CONFINE_COMMENTO).encode("utf-8")
        elif RE_TC.fullmatch(n):
            contenuti[n] = trasforma_xml(contenuti[n].decode("utf-8"), verso, TESTO_TC, CONFINE_TC).encode("utf-8")
    # 2c) nomi dei fogli: prima delle formule, che li citano
    fogli_map: dict[str, str] = {}
    if "xl/workbook.xml" in contenuti:
        wb, fogli_map = _nomi_fogli(contenuti["xl/workbook.xml"].decode("utf-8"), verso)
        contenuti["xl/workbook.xml"] = wb.encode("utf-8")
    # 3) fogli: stringhe in linea, formule, date numeriche, codici numerici
    giorni = verso.giorni()
    for f in fogli:
        xml = contenuti[f].decode("utf-8")
        cod = colonne_codice.get(f, set())
        riga_intest, testi_intest = intestazioni.get(f, (None, {}))

        def cella(m):
            attr, corpo = m.group("attr"), m.group("corpo")
            if corpo is None:
                return m.group(0)
            tipo = re.search(r'\st="(\w+)"', " " + attr)
            tipo = tipo.group(1) if tipo else "n"
            stile = re.search(r'\ss="(\d+)"', " " + attr)
            stile = int(stile.group(1)) if stile else 0
            rif = re.search(r'r="([A-Z]+)(\d+)"', attr)
            nuovo = corpo
            if tipo == "inlineStr":
                nuovo = trasforma_xml(nuovo, verso, TESTO, CONFINE_SI)
            nuovo = RE_F.sub(lambda x: x.group(1) + _esc(_formula(html.unescape(x.group(2)), verso, giorni, fogli_map))
                             + x.group(3), nuovo)
            if tipo == "str":
                nuovo = RE_V.sub(lambda x: "<v>" + _esc(verso.stringa(html.unescape(x.group(1)))) + "</v>", nuovo)
            if tipo == "n":
                v = RE_V.search(nuovo)
                if v and stile < len(sono_date) and sono_date[stile] and giorni:
                    try:
                        num = float(v.group(1))
                        nv = num + giorni
                        testo_v = str(int(nv)) if nv.is_integer() else repr(nv)
                        nuovo = nuovo[:v.start(1)] + testo_v + nuovo[v.end(1):]
                        verso.rapporto.conteggi["DATA"] = verso.rapporto.conteggi.get("DATA", 0) + 1
                    except ValueError:
                        pass
                elif v and rif and rif.group(1) in cod and re.fullmatch(r"\d{3,}", v.group(1)):
                    nuovo = nuovo[:v.start(1)] + _codice(v.group(1), verso) + nuovo[v.end(1):]
                elif v and RE_NUMERO_LUNGO.fullmatch(v.group(1)) and not (rif and int(rif.group(2)) == riga_intest):
                    h = testi_intest.get(rif.group(1), "") if rif else ""
                    nuovo = nuovo[:v.start(1)] + _numero_lungo(v.group(1), h, verso) + nuovo[v.end(1):]
            return f"<c {attr}>{nuovo}</c>"

        xml = RE_CELLA.sub(cella, xml)
        xml = RE_STAMPA.sub(lambda m: m.group(1) + _esc(_stampa(html.unescape(m.group(4)), verso)) + m.group(5), xml)
        xml = RE_HYPERLINK.sub(lambda m: _collegamento(m.group(0), verso, fogli_map), xml)
        contenuti[f] = xml.encode("utf-8")
    # 4) nomi definiti, grafici e tabelle pivot (citano i fogli), metadati
    if "xl/workbook.xml" in contenuti:
        wb = contenuti["xl/workbook.xml"].decode("utf-8")
        wb = re.sub(r"(<definedName[^>]*>)([^<]*)(</definedName>)",
                    lambda m: m.group(1) + _esc(_formula(html.unescape(m.group(2)), verso, 0, fogli_map)) + m.group(3), wb)
        contenuti["xl/workbook.xml"] = wb.encode("utf-8")
    for n in nomi:
        if re.fullmatch(r"xl/charts/[^/]+\.xml", n):
            contenuti[n] = re.sub(r"(<c:f>)([^<]*)(</c:f>)", lambda m: m.group(1) + _esc(
                _formula(html.unescape(m.group(2)), verso, 0, fogli_map)) + m.group(3),
                contenuti[n].decode("utf-8")).encode("utf-8")
            # titoli e caselle (a:t), valori di testo in cache (c:v): gli stessi dati delle celle
            contenuti[n] = trasforma_drawingml(contenuti[n].decode("utf-8"), verso).encode("utf-8")
        elif RE_PIVOT.fullmatch(n):
            x = re.sub(r'(<worksheetSource\s[^>]*?sheet=")([^"]*)(")', lambda m: m.group(1) + _esc_attr(
                fogli_map.get(html.unescape(m.group(2)), html.unescape(m.group(2)))) + m.group(3),
                contenuti[n].decode("utf-8"))
            contenuti[n] = RE_S_PIVOT.sub(lambda m: _attr(m, verso), x).encode("utf-8")
        elif re.fullmatch(r"xl/drawings/[^/]+\.xml", n):  # caselle di testo e forme disegnate
            x = trasforma_drawingml(contenuti[n].decode("utf-8"), verso)
            contenuti[n] = testo_alternativo(x, verso).encode("utf-8")
        elif RE_RELS.fullmatch(n):  # collegamenti «mailto:» delle celle e dei disegni
            contenuti[n] = RE_TARGET.sub(lambda m: m.group(1) + m.group(2) + _esc_attr(
                verso.stringa(html.unescape(m.group(3)))) + m.group(4), contenuti[n].decode("utf-8")).encode("utf-8")
    for n in ("docProps/core.xml", "docProps/app.xml"):
        if n in contenuti:
            x = trasforma_core(contenuti[n].decode("utf-8"), verso)
            if n == "docProps/app.xml":  # i titoli delle parti elencano i fogli
                x = re.sub(r"(<vt:lpstr>)([^<]*)(</vt:lpstr>)", lambda m: m.group(1) + _esc(
                    _titolo_parte(html.unescape(m.group(2)), verso, fogli_map)) + m.group(3), x)
            contenuti[n] = x.encode("utf-8")
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            zout.writestr(info, contenuti[info.filename])
    if any(n.startswith("xl/media/") for n in nomi) and verso.avanti:
        verso.rapporto.avvisi.append("il foglio contiene immagini NON protette (servirebbe l'OCR)")
    return out.getvalue(), est


def _codice(valore: str, verso) -> str:
    s = verso.s
    if verso.avanti:
        from .. import generatori as G
        return s._valore("NUMERO", valore, lambda: G.finto_numero(s._rng, valore))["f"]
    k = s.valori_finti.get(f"NUMERO|{valore}")
    return s.valori[k]["r"] if k else valore


def _attr(m, verso) -> str:
    n = _stringa_xml(m.group(2), verso)
    return m.group(0) if n is None else m.group(1) + _esc_attr(n) + m.group(3)


def _stampa(t: str, verso) -> str:
    """Intestazione o piè di pagina di stampa: il testo di ogni sezione (&L, &C, &R) si trasforma intero; i codici
    (&P, &D, &"Carattere,Stile", &12, &K…) restano dove sono."""
    from ._xml import ridistribuisci
    pezzi = RE_CODICE_STAMPA.split(t)
    gruppi, cur = [], []
    for i, p in enumerate(pezzi):
        if i % 2:
            if p in ("&L", "&C", "&R", "&l", "&c", "&r"):
                gruppi.append(cur)
                cur = []
        elif p:
            cur.append(i)
    gruppi.append(cur)
    for idx in gruppi:
        blocchi = [pezzi[i] for i in idx]
        if "".join(blocchi).strip():
            e = verso.testo("".join(blocchi))
            for i, n in zip(idx, ridistribuisci(blocchi, e.sostituzioni)):
                pezzi[i] = n
    return "".join(pezzi)


def _collegamento(tag: str, verso, fogli: dict) -> str:
    def attr(a):
        val = html.unescape(a.group(3))
        n = _rif_fogli(val, verso, fogli) if a.group(2) == "location" else verso.stringa(val)
        return a.group(0) if n == val else a.group(1) + _esc_attr(n) + a.group(4)
    return RE_ATTR_LINK.sub(attr, tag)


def _numero_lungo(valore: str, intestazione: str, verso) -> str:
    """Numero di 9 cifre o più in una cella numerica (telefono, partita IVA…): si riconosce con l'intestazione della
    colonna come contesto. Il finto deve restare un numero (niente zero iniziale) e tornare esatto: se no, cifre a caso
    della stessa lunghezza, come per i codici."""
    s = verso.s
    if not verso.avanti and f"NUMERO|{valore}" in s.valori_finti:
        return _codice(valore, verso)
    prefisso = f"{intestazione.strip()}: " if intestazione and intestazione.strip() else ""
    a, b = len(prefisso), len(prefisso) + len(valore)
    e = verso.testo(prefisso + valore)
    tocca = [x for x in e.sostituzioni if x[0] < b and x[1] > a]
    if not tocca:
        return valore
    esatta = next((x for x in tocca if x[0] == a and x[1] == b), None)
    if not verso.avanti:
        return esatta[2] if esatta and RE_NUMERO_LUNGO.fullmatch(esatta[2]) else valore
    if esatta and re.fullmatch(r"[1-9]\d*", esatta[2]) and s.ripristina(esatta[2]).testo == valore:
        return esatta[2]
    return _codice(valore, verso)


def _formula(f: str, verso, giorni: int, fogli: dict | None = None) -> str:
    """DATE(aaaa;mm;gg) costanti si spostano; i testi tra virgolette passano dalla mappa; i riferimenti ai fogli
    ('Foglio uno'!A1, Foglio!A1, 'Uno:Tre'!A1) prendono il nome nuovo del foglio."""
    def data(m):
        try:
            d = dt.date(int(m.group(2)), int(m.group(3)), int(m.group(4))) + dt.timedelta(days=giorni)
        except ValueError:
            return m.group(0)
        sep = m.group(5)
        return f"{m.group(1)}({d.year}{sep}{d.month}{sep}{d.day})"
    f = re.sub(r"(DATE|DATA)\((\d{4})\s*([,;])?\s*(\d{1,2})\s*[,;]\s*(\d{1,2})\)", lambda m: data(_fix(m)), f, flags=re.I)
    out, cur = [], 0
    for m in RE_TESTO_F.finditer(f):
        out += [_rif_fogli(f[cur:m.start()], verso, fogli or {}), '"' + verso.noti(m.group(0)[1:-1]) + '"']
        cur = m.end()
    out.append(_rif_fogli(f[cur:], verso, fogli or {}))
    return "".join(out)


def _serve_apice(nome: str) -> bool:
    return not re.fullmatch(r"[^\W\d][\w.]*", nome) or bool(re.fullmatch(r"[A-Za-z]{1,3}\d+|[RrCc]|[Rr]\d*[Cc]\d*", nome))


def _rif_fogli(f: str, verso, fogli: dict) -> str:
    def rif(m):
        tra_apici = m.group(1) is not None
        vecchio = m.group(1).replace("''", "'") if tra_apici else m.group(2)
        if vecchio.startswith("["):  # cartella esterna: i suoi fogli non sono questi
            return m.group(0)
        parti = vecchio.split(":")
        nuove = [fogli[p] if p in fogli else verso.noti(p) if tra_apici else p for p in parti]
        nuovo = ":".join(nuove)
        if nuovo == vecchio:
            return m.group(0)
        # apici se servono; quelli superflui dell'originale restano (così il ritorno è esatto)
        apici = any(_serve_apice(p) for p in nuove) or (tra_apici and not any(_serve_apice(p) for p in parti))
        return ("'" + nuovo.replace("'", "''") + "'!") if apici else nuovo + "!"
    return RE_RIF_FOGLIO.sub(rif, f)


def _nome_valido(nome: str, usati: set) -> bool:
    return (0 < len(nome) <= 31 and not CARATTERI_VIETATI.search(nome) and nome[0] != "'" and nome[-1] != "'"
            and nome.lower() != "history" and nome.lower() not in usati)


def _segnaposto(s, vero: str) -> str:
    """Forma corta che torna esatta (la mappa della sessione la conosce): per i nomi di foglio impossibili."""
    for tok, v in s.segnaposti.items():
        if v == vero:
            return tok
    s._n_segnaposto += 1
    tok = f"⟦S{s._n_segnaposto}⟧"
    while tok in s.segnaposti:
        s._n_segnaposto += 1
        tok = f"⟦S{s._n_segnaposto}⟧"
    s.segnaposti[tok] = vero
    s._toccata()
    return tok


def _nomi_fogli(wb: str, verso) -> tuple[str, dict]:
    """Nomi nuovi dei fogli: validi per Excel (31 caratteri, niente []:*?/\\, unici) e con ritorno esatto."""
    rx = re.compile(r'(<sheet\s[^>]*?name=")([^"]*)(")')
    vecchi = [html.unescape(m.group(2)) for m in rx.finditer(wb)]
    proposti = [verso.stringa(v) for v in vecchi]
    mappa: dict[str, str] = {}
    if verso.avanti:
        usati = {v.lower() for v, p in zip(vecchi, proposti) if p == v}  # chi non cambia tiene il suo nome
        for v, p in zip(vecchi, proposti):
            if p == v:
                continue
            if not _nome_valido(p, usati) or verso.s.ripristina(p).testo != v:
                p = _segnaposto(verso.s, v)
            usati.add(p.lower())
            mappa[v] = p
    else:
        mappa = {v: p for v, p in zip(vecchi, proposti) if p != v}
    wb = rx.sub(lambda m: m.group(1) + _esc_attr(mappa.get(html.unescape(m.group(2)), html.unescape(m.group(2))))
                + m.group(3), wb)
    return wb, mappa


def _titolo_parte(t: str, verso, fogli: dict) -> str:
    if t in fogli:
        return fogli[t]
    return _rif_fogli(t, verso, fogli) if "!" in t else t


def _autore_commento(a: str, verso) -> str:
    if a.startswith("tc="):  # autore tecnico di un commento a thread (un identificativo)
        return a
    return autore(a, verso)


def _persone(xml: str, verso) -> str:
    def persona(m):
        t = m.group(0)
        nome = re.search(r'\sdisplayName="([^"]*)"', t)
        vero = html.unescape(nome.group(1)) if nome else None

        def attr(a):
            val = html.unescape(a.group(3))
            if not val.strip():
                return a.group(0)
            if a.group(2) == "displayName" or val == vero or re.fullmatch(r"[^\W\d_]+(?:[ '’.-]+[^\W\d_]+)*", val):
                n = autore(val, verso)
            else:
                n = verso.stringa(val)
            return a.group(1) + _esc_attr(n) + a.group(4)
        return re.sub(r'(\s(displayName|userId)=")([^"]*)(")', attr, t)
    return re.sub(r"<person\s[^>]*>", persona, xml)


class _fix:
    """Adatta il match di DATE(a,m,g) alla funzione data (gruppi normalizzati)."""

    def __init__(self, m):
        self.m = m
        sep = re.search(r"[,;]", m.group(0)).group(0)
        nums = re.findall(r"\d+", m.group(0))
        self._g = {1: m.group(1), 2: nums[0], 3: nums[1], 4: nums[2], 5: sep}

    def group(self, i):
        return self._g[i] if i else self.m.group(0)

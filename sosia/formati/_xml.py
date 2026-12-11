"""Trasformazione del testo dentro XML di Office senza riscrivere l'albero (niente lxml, formattazione intatta).

Il testo di un paragrafo è spezzato in più «run» con formattazioni diverse. Si ricompone il paragrafo,
lo si trasforma intero (così «Mario» in grassetto e «Rossi» normale restano una persona) e si ridistribuisce:
ogni sostituzione va nel run in cui inizia, i caratteri sostituiti spariscono dai run successivi."""
from __future__ import annotations

import html
import re


def _esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def ridistribuisci(pezzi: list[str], sostituzioni: list[tuple]) -> list[str]:
    inizi = {a: (b, n) for a, b, n, _ in sostituzioni}
    coperti = []
    for a, b, _, _ in sostituzioni:
        coperti.append((a, b))
    out, o = [], 0
    for p in pezzi:
        buf = []
        for i in range(o, o + len(p)):
            if i in inizi:
                buf.append(inizi[i][1])
            if any(a <= i < b for a, b in coperti):
                continue
            buf.append(p[i - o])
        out.append("".join(buf))
        o += len(p)
    return out


def trasforma_xml(xml: str, verso, testo_rx: re.Pattern, confine_rx: re.Pattern) -> str:
    """testo_rx: gruppi «apri», «t», «chiudi». confine_rx: tag che chiudono un segmento (paragrafo, tab, a capo)."""
    eventi = []
    for m in testo_rx.finditer(xml):
        eventi.append((m.start(), "t", m))
    for m in confine_rx.finditer(xml):
        eventi.append((m.start(), "c", m))
    eventi.sort(key=lambda x: x[0])
    modifiche = []  # (inizio, fine, nuovo) sul testo XML
    segmento: list = []

    def chiudi():
        if not segmento:
            return
        pezzi = [html.unescape(m.group("t")) for m in segmento]
        intero = "".join(pezzi)
        if intero.strip():
            e = verso.testo(intero)
            if e.sostituzioni:
                nuovi = ridistribuisci(pezzi, e.sostituzioni)
                for m, n in zip(segmento, nuovi):
                    if n == html.unescape(m.group("t")):
                        continue
                    apri = m.group("apri")
                    if (n[:1].isspace() or n[-1:].isspace()) and "xml:space" not in apri:
                        apri = apri[:-1] + ' xml:space="preserve">'
                    modifiche.append((m.start(), m.end(), apri + _esc(n) + m.group("chiudi")))
        segmento.clear()

    for _, tipo, m in eventi:
        if tipo == "c":
            chiudi()
        else:
            segmento.append(m)
    chiudi()
    for a, b, n in sorted(modifiche, reverse=True):
        xml = xml[:a] + n + xml[b:]
    return xml


def trasforma_core(xml: str, verso) -> str:
    """Metadati docProps/core.xml e app.xml: autore, ultimo autore, titolo, oggetto, azienda…"""
    return re.sub(r"<(dc:creator|cp:lastModifiedBy|dc:title|dc:subject|dc:description|cp:keywords|cp:category|cp:contentStatus|dc:identifier|Company|Manager|HyperlinkBase)((?:\s[^>]*)?)>(.*?)</\1>",
                  lambda m: _sost_core(m, verso), xml, flags=re.S)


def _dividi(valore: str):
    parole = valore.split()
    if len(parole) >= 2:
        return parole[0], " ".join(parole[1:])
    return None, valore


def _esc_attr(s: str) -> str:
    return _esc(s).replace('"', "&quot;")


def autore(val: str, verso) -> str:
    """Un nome d'autore (metadati, revisioni, commenti) non ha contesto: all'andata si registra come persona."""
    if not val.strip():
        return val
    if verso.avanti:
        n, c = _dividi(val.strip())
        if re.fullmatch(r"[\w'’ .-]+", val.strip()) and val.strip()[:1].isupper():
            verso.s.registra_persona(n, c)
    return verso.stringa(val)


def iniziali(nome: str) -> str:
    return "".join(p[0] for p in re.findall(r"[^\W\d_][\w'’-]*", nome)).upper()


def _sost_core(m, verso):
    tag, attr, val = m.group(1), m.group(2) or "", html.unescape(m.group(3))
    if not val.strip():
        return m.group(0)
    if tag in ("dc:creator", "cp:lastModifiedBy", "Manager"):
        nuovo = autore(val, verso)
    else:
        nuovo = verso.stringa(val)
    return f"<{tag}{attr}>{_esc(nuovo)}</{tag}>"


# DrawingML (SmartArt, grafici, caselle di testo dei disegni): testo in <a:t>, paragrafi <a:p>.
TESTO_A = re.compile(r"(?P<apri><a:t(?:\s[^>]*)?>)(?P<t>[^<]*)(?P<chiudi></a:t>)")
CONFINE_A = re.compile(r"<a:p[\s>/]|</a:p>|<a:br[\s>/]|<a:tab[\s>/]")
RE_CV = re.compile(r"(<c:v>)([^<]*)(</c:v>)")
RE_NUMERO = re.compile(r"\s*[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?\s*")
# testo alternativo delle immagini e delle forme (wp:docPr, pic:cNvPr, xdr:cNvPr, v:shape alt=…)
RE_TAG_ALT = re.compile(r"<(?:\w+:)?(?:docPr|cNvPr|shape|imagedata)\s[^>]*>")
RE_ATTR_ALT = re.compile(r'(\s(?:descr|title|alt)=")([^"]*)(")')


def _stringa_xml(val: str, verso) -> str | None:
    """Testo XML (con entità): il nuovo testo già protetto, o None se non cambia."""
    vero = html.unescape(val)
    nuovo = verso.stringa(vero)
    return None if nuovo == vero else nuovo


def trasforma_drawingml(xml: str, verso) -> str:
    """Testo DrawingML e valori in cache dei grafici (c:v non numerici: i numeri restano)."""
    xml = trasforma_xml(xml, verso, TESTO_A, CONFINE_A)

    def cv(m):
        if RE_NUMERO.fullmatch(m.group(2)):
            return m.group(0)
        n = _stringa_xml(m.group(2), verso)
        return m.group(0) if n is None else m.group(1) + _esc(n) + m.group(3)
    return RE_CV.sub(cv, xml)


def testo_alternativo(xml: str, verso) -> str:
    def attr(a):
        n = _stringa_xml(a.group(2), verso)
        return a.group(0) if n is None else a.group(1) + _esc_attr(n) + a.group(3)
    return RE_TAG_ALT.sub(lambda m: RE_ATTR_ALT.sub(attr, m.group(0)), xml)


def proprieta_personalizzate(xml: str, verso) -> str:
    """docProps/custom.xml: i valori di testo delle proprietà (vt:lpwstr, vt:lpstr, vt:bstr); i nomi restano."""
    def val(m):
        n = _stringa_xml(m.group(3), verso)
        return m.group(0) if n is None else m.group(1) + _esc(n) + m.group(4)
    return re.sub(r"(<vt:(lpwstr|lpstr|bstr)>)([^<]*)(</vt:\2>)", val, xml)


def testi_xml(xml: str, verso) -> str:
    """XML di dati senza schema noto (customXml/item*.xml): ogni nodo di testo passa dalla mappa."""
    def nodo(m):
        n = _stringa_xml(m.group(1), verso)
        return m.group(0) if n is None else ">" + _esc(n) + "<"
    return re.sub(r">([^<]*[^\s<][^<]*)<", nodo, xml)

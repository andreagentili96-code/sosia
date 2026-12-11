"""DOCX: corpo, intestazioni, piè di pagina, note, commenti, revisioni (testo cancellato compreso) e metadati.
Si modifica solo il testo dentro <w:t>/<w:delText>: stili, tabelle, immagini e impaginazione restano identici.
Anche gli autori di revisioni e commenti (w:author, w:initials, word/people.xml) e gli indirizzi dei
collegamenti «mailto:» (relazioni e campi HYPERLINK) passano dalla mappa, con lo stesso finto del testo."""
from __future__ import annotations

import html
import io
import re
import zipfile

from ._xml import (_esc, _esc_attr, autore, iniziali, proprieta_personalizzate, testi_xml, testo_alternativo,
                   trasforma_core, trasforma_drawingml, trasforma_xml)

TESTO = re.compile(r"(?P<apri><w:(?:t|delText)(?:\s[^>]*)?>)(?P<t>[^<]*)(?P<chiudi></w:(?:t|delText)>)")
CONFINE = re.compile(r"<w:p[\s>/]|</w:p>|<w:tab/>|<w:br\s?[^>]*/>|<w:cr/>|<w:tc[\s>]|</w:tc>")
PARTI = re.compile(r"word/(?:glossary/)?(?:document|header\d*|footer\d*|footnotes|endnotes|comments\w*)\.xml$")
XML_WORD = re.compile(r"word/(?:glossary/)?[^/]+\.xml$")
RELS = re.compile(r"(?:word/(?:glossary/)?)?_rels/[^/]+\.rels$")
DRAWINGML = re.compile(r"word/(?:diagrams|charts)/[^/]+\.xml$")  # SmartArt e grafici
CUSTOM_XML = re.compile(r"customXml/item\d+\.xml$")
RE_FLD = re.compile(r'(<w:fldSimple\s[^>]*?w:instr=")([^"]*)(")')
INCORPORATI = re.compile(r"word/embeddings/[^/]+\.(?:xlsx|docx)$")  # dati dei grafici, oggetti incorporati
RE_TAG_AUTORE = re.compile(r"<[\w:]+\s[^>]*?\b\w+:(?:author|userId)=\"[^\"]*\"[^>]*>")
RE_ATTR = re.compile(r"(\s(\w+):(author|initials|userId)=\")([^\"]*)(\")")
RE_ISTR = re.compile(r"(<w:instrText(?:\s[^>]*)?>)([^<]*)(</w:instrText>)")
RE_MAILTO = re.compile(r"(mailto:)([^\"\s<>]+)", re.I)
RE_TARGET = re.compile(r"(\sTarget=\")(mailto:)([^\"]*)(\")", re.I)


class _Autori:
    """Autori di revisioni e commenti: un nome, un finto (con le iniziali coerenti), calcolato una volta."""

    def __init__(self, verso):
        self.verso, self.cache = verso, {}

    def nome(self, v: str) -> str:
        if v not in self.cache:
            self.cache[v] = autore(v, self.verso)
        return self.cache[v]

    def tag(self, m) -> str:
        t = m.group(0)
        vero = re.search(r"\s\w+:author=\"([^\"]*)\"", t)
        vecchio = html.unescape(vero.group(1)) if vero else None
        nuovo = self.nome(vecchio) if vero else None

        def attr(a):
            val = html.unescape(a.group(4))
            if not val:
                n = val
            elif a.group(3) == "author":
                n = nuovo
            elif a.group(3) == "initials":
                # le iniziali seguono il nome solo se erano quelle del nome (così il ritorno è esatto)
                n = iniziali(nuovo) if vero and val == iniziali(vecchio) and iniziali(nuovo) else val
            else:  # w15:userId: un nome (come l'autore) o un indirizzo
                nome = val == vecchio or re.fullmatch(r"[^\W\d_]+(?:[ '’.-]+[^\W\d_]+)*", val)
                n = self.nome(val) if nome else self.verso.stringa(val)
            return a.group(1) + _esc_attr(n) + a.group(5)
        return RE_ATTR.sub(attr, t)


def _testo_xml_dati(b: bytes, verso) -> bytes:
    try:
        x = b.decode("utf-8")
    except UnicodeDecodeError:  # customXml in UTF-16: si lascia, con un avviso
        verso.rapporto.avvisi.append("dati XML personalizzati del documento non leggibili: non trasformati")
        return b
    return testi_xml(x, verso).encode("utf-8")


def _incorporato(nome: str, b: bytes, verso) -> bytes:
    """Foglio o documento incorporato (i dati di un grafico): stesso trattamento di un file a sé."""
    from . import elabora_bytes
    try:
        return elabora_bytes(b, "." + nome.rsplit(".", 1)[-1], verso)[0]
    except Exception as e:  # noqa: BLE001
        verso.rapporto.avvisi.append(f"oggetto incorporato non elaborato ({type(e).__name__}): controllarlo a mano")
        return b


def _mailto(testo: str, verso) -> str:
    return RE_MAILTO.sub(lambda m: m.group(1) + verso.stringa(m.group(2)), testo)


def elabora(dati: bytes, verso, est: str):
    zin = zipfile.ZipFile(io.BytesIO(dati))
    out = io.BytesIO()
    immagini = 0
    autori = _Autori(verso)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zout:
        # Il corpo prima dei metadati: così l'autore, se compare nel testo, è già in mappa.
        nomi = sorted(zin.namelist(), key=lambda n: (0 if n == "word/document.xml" else 1, n))
        contenuti = {}
        for n in nomi:
            b = zin.read(n)
            if XML_WORD.fullmatch(n):
                x = b.decode("utf-8")
                if PARTI.fullmatch(n):
                    x = trasforma_xml(x, verso, TESTO, CONFINE)
                x = RE_TAG_AUTORE.sub(autori.tag, x)
                x = RE_ISTR.sub(lambda m: m.group(1) + _esc(_mailto(html.unescape(m.group(2)), verso)) + m.group(3), x)
                x = RE_FLD.sub(lambda m: m.group(1) + _esc_attr(_mailto(html.unescape(m.group(2)), verso)) + m.group(3), x)
                x = testo_alternativo(x, verso)
                b = x.encode("utf-8")
            elif DRAWINGML.fullmatch(n):
                b = trasforma_drawingml(b.decode("utf-8"), verso).encode("utf-8")
            elif CUSTOM_XML.fullmatch(n):
                b = _testo_xml_dati(b, verso)
            elif n == "docProps/custom.xml":
                b = proprieta_personalizzate(b.decode("utf-8"), verso).encode("utf-8")
            elif INCORPORATI.fullmatch(n):
                b = _incorporato(n, b, verso)
            elif RELS.fullmatch(n):
                x = RE_TARGET.sub(lambda m: m.group(1) + m.group(2) + _esc_attr(verso.stringa(html.unescape(m.group(3))))
                                  + m.group(4), b.decode("utf-8"))
                b = x.encode("utf-8")
            elif n in ("docProps/core.xml", "docProps/app.xml"):
                b = trasforma_core(b.decode("utf-8"), verso).encode("utf-8")
            elif n.startswith("word/media/"):
                immagini += 1
            contenuti[n] = b
        for info in zin.infolist():
            zout.writestr(info, contenuti[info.filename])
    if immagini and verso.avanti:
        verso.rapporto.avvisi.append(f"{immagini} immagini nel documento NON sono protette (servirebbe l'OCR): "
                                     "toglierle se contengono dati personali")
    return out.getvalue(), est

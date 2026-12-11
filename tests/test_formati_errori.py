"""Fughe e ritorni nei formati Office: commenti, autori, collegamenti, nomi dei fogli (solo dati inventati)."""
from __future__ import annotations

import io
import re
import zipfile

from sosia import Configurazione, Sessione
from sosia.formati import Verso, elabora_bytes

W = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
     'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"')
NS = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
VIETATI = ("Bianchetti", "bianchetti", "BIANCHETTI", "Giulio", "Ferrandi", "ferrandi", "Marta")


def sessione():
    return Sessione(Configurazione(seme=11))


def _zip(parti: dict) -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for n, t in parti.items():
            z.writestr(n, t)
    return b.getvalue()


def _parti(dati: bytes) -> dict:
    z = zipfile.ZipFile(io.BytesIO(dati))
    return {n: z.read(n).decode("utf-8") for n in z.namelist()}


def _fughe(parti: dict) -> list:
    return [(n, p) for n, t in parti.items() for p in VIETATI if p in t]


def _uguali(a: dict, b: dict):
    pulisci = lambda x: x.replace(' xml:space="preserve"', "")  # noqa: E731
    assert a.keys() == b.keys()
    for n in a:
        assert pulisci(a[n]) == pulisci(b[n]), n


# ------------------------------------------------------------------ DOCX
DOC = f'''<?xml version="1.0" encoding="UTF-8"?><w:document {W}><w:body>
<w:p><w:r><w:t xml:space="preserve">Il sig. Giulio </w:t></w:r><w:r><w:rPr><w:b/></w:rPr><w:t>Bianchetti</w:t></w:r><w:r><w:t xml:space="preserve"> abita a Torino, via Roma 5.</w:t></w:r></w:p>
<w:p><w:ins w:id="1" w:author="Giulio Bianchetti" w:date="2024-01-01T00:00:00Z"><w:r><w:t>Aggiunta.</w:t></w:r></w:ins></w:p>
<w:p><w:del w:id="2" w:author="Giulio Bianchetti" w:date="2024-01-01T00:00:00Z"><w:r><w:delText>Tolta.</w:delText></w:r></w:del></w:p>
<w:p><w:hyperlink r:id="rId9"><w:r><w:t>scrivimi</w:t></w:r></w:hyperlink></w:p>
<w:p><w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> HYPERLINK "mailto:giulio.bianchetti@esempio.it" </w:instrText></w:r><w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>giulio.bianchetti@esempio.it</w:t></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r></w:p>
</w:body></w:document>'''
RELS = ('<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId9" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" '
        'Target="mailto:giulio.bianchetti@esempio.it" TargetMode="External"/>'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
        'Target="styles.xml"/></Relationships>')
COMM = (f'<?xml version="1.0"?><w:comments {W}><w:comment w:id="0" w:author="Giulio Bianchetti" w:initials="GB">'
        '<w:p><w:r><w:t>Chiedere a Giulio Bianchetti.</w:t></w:r></w:p></w:comment></w:comments>')
PEOPLE = ('<?xml version="1.0"?><w15:people xmlns:w15="http://schemas.microsoft.com/office/word/2012/wordml">'
          '<w15:person w15:author="Giulio Bianchetti"><w15:presenceInfo w15:providerId="None" '
          'w15:userId="Giulio Bianchetti"/></w15:person></w15:people>')
CORE = ('<?xml version="1.0"?><cp:coreProperties xmlns:cp="cp" xmlns:dc="dc"><dc:creator>Giulio Bianchetti</dc:creator>'
        '<cp:lastModifiedBy>Giulio Bianchetti</cp:lastModifiedBy></cp:coreProperties>')


def _docx():
    return _zip({"[Content_Types].xml": "<Types/>", "word/document.xml": DOC, "word/_rels/document.xml.rels": RELS,
                 "word/comments.xml": COMM, "word/people.xml": PEOPLE, "docProps/core.xml": CORE})


def test_docx_autori_commenti_e_collegamenti_non_fuggono():
    s = sessione()
    finto = _parti(elabora_bytes(_docx(), ".docx", Verso(s))[0])
    assert _fughe(finto) == []
    # lo stesso nome ha lo stesso finto ovunque
    autori = set(re.findall(r'w(?:15)?:author="([^"]*)"', "".join(finto.values())))
    assert len(autori) == 1
    autore = autori.pop()
    assert f"<dc:creator>{autore}</dc:creator>" in finto["docProps/core.xml"]
    iniziali = re.search(r'w:initials="([^"]*)"', finto["word/comments.xml"]).group(1)
    assert iniziali == "".join(p[0] for p in autore.split()).upper()
    # l'indirizzo nel collegamento è lo stesso finto del testo
    mail_rels = re.search(r'Target="mailto:([^"]*)"', finto["word/_rels/document.xml.rels"]).group(1)
    mail_campo = re.search(r'HYPERLINK "mailto:([^"]*)"', finto["word/document.xml"]).group(1)
    mail_testo = re.findall(r"<w:t>([^<]*@[^<]*)</w:t>", finto["word/document.xml"])[0]
    assert mail_rels == mail_campo == mail_testo
    assert 'Target="styles.xml"' in finto["word/_rels/document.xml.rels"]


def test_docx_autori_e_collegamenti_tornano_identici():
    s = sessione()
    originale = _docx()
    finto = elabora_bytes(originale, ".docx", Verso(s))[0]
    tornato = elabora_bytes(finto, ".docx", Verso(s, "ripristina"))[0]
    _uguali(_parti(tornato), _parti(originale))


# ------------------------------------------------------------------ XLSX
LUNGO = "Pratica della sig.ra Marta Ferrandi"  # come nel caso segnalato (oltre 31 caratteri)


def _xlsx(fogli=("Riepilogo", "Dott. Giulio Bianchetti", LUNGO, "Bianchetti")):
    wb = (f'<?xml version="1.0"?><workbook {NS}><sheets>'
          + "".join(f'<sheet name="{n}" sheetId="{i}"/>' for i, n in enumerate(fogli, 1))
          + "</sheets><definedNames><definedName name=\"Totale\">'Dott. Giulio Bianchetti'!$A$1:$A$3</definedName>"
          "<definedName name=\"Altro\">Bianchetti!$B$2</definedName></definedNames></workbook>")
    f1 = (f'<?xml version="1.0"?><worksheet {NS}><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>Totale</t></is></c>'
          f"<c r=\"B1\"><f>'Dott. Giulio Bianchetti'!A1+'{LUNGO}'!A1+Bianchetti!A1+SUM(Riepilogo!C1:C2)</f><v>3</v></c>"
          '<c r="C1" t="str"><f>"Bianchetti!A1"&amp;Bianchetti!A2</f><v>x</v></c></row></sheetData></worksheet>')
    f2 = f'<?xml version="1.0"?><worksheet {NS}><sheetData><row r="1"><c r="A1"><v>1</v></c></row></sheetData></worksheet>'
    com = (f'<?xml version="1.0"?><comments {NS}><authors><author>Giulio Bianchetti</author><author>tc={{1234-ABCD}}</author>'
           '</authors><commentList><comment ref="A1" authorId="0"><text><r><rPr><b/></rPr><t>Giulio Bianchetti:</t></r>'
           '<r><t xml:space="preserve">\nTelefonare alla sig.ra Marta Ferrandi, 333 1234567</t></r></text></comment>'
           '</commentList></comments>')
    tc = ('<?xml version="1.0"?><ThreadedComments xmlns="http://schemas.microsoft.com/office/spreadsheetml/2018/threadedcomments">'
          '<threadedComment ref="A1" dT="2024-01-01T10:00:00.00" personId="{AAAA-1111}" id="{BBBB-2222}">'
          '<text>Sentire il dott. Giulio Bianchetti entro venerdì</text></threadedComment></ThreadedComments>')
    pers = ('<?xml version="1.0"?><personList xmlns="http://schemas.microsoft.com/office/spreadsheetml/2018/threadedcomments">'
            '<person displayName="Giulio Bianchetti" id="{AAAA-1111}" userId="giulio.bianchetti@esempio.it" '
            'providerId="PeoplePicker"/></personList>')
    parti = {"[Content_Types].xml": "<Types/>", "xl/workbook.xml": wb, "xl/worksheets/sheet1.xml": f1,
             "xl/comments1.xml": com, "xl/threadedComments/threadedComment1.xml": tc, "xl/persons/person.xml": pers}
    for i in range(2, len(fogli) + 1):
        parti[f"xl/worksheets/sheet{i}.xml"] = f2
    return _zip(parti)


def _nomi(wb: str) -> list:
    import html
    return [html.unescape(n) for n in re.findall(r'<sheet\s[^>]*?name="([^"]*)"', wb)]


def _riferimenti(formula: str) -> list:
    senza_testi = re.sub(r'"(?:[^"]|"")*"', '""', formula)
    rif = [x.replace("''", "'") for x in re.findall(r"'((?:[^']|'')+)'!", senza_testi)]
    rif += re.findall(r"(?<![\w.'\]])([^\W\d][\w.]*)!", re.sub(r"'(?:[^']|'')+'!", "", senza_testi))
    return rif


def test_xlsx_commenti_non_fuggono():
    s = sessione()
    finto = _parti(elabora_bytes(_xlsx(), ".xlsx", Verso(s))[0])
    for n in ("xl/comments1.xml", "xl/threadedComments/threadedComment1.xml", "xl/persons/person.xml"):
        assert [p for p in VIETATI if p in finto[n]] == [], n
    assert "333 1234567" not in finto["xl/comments1.xml"]
    assert "tc={1234-ABCD}" in finto["xl/comments1.xml"]  # l'autore tecnico dei commenti a thread resta


def test_xlsx_fogli_rinominati_anche_nelle_formule():
    s = sessione()
    finto = _parti(elabora_bytes(_xlsx(), ".xlsx", Verso(s))[0])
    assert _fughe(finto) == []
    nomi = _nomi(finto["xl/workbook.xml"])
    assert len(nomi) == 4 and len({n.lower() for n in nomi}) == 4
    for n in nomi:
        assert 0 < len(n) <= 31 and not re.search(r"[\[\]:*?/\\]", n) and not n.startswith("'") and not n.endswith("'")
    formule = re.findall(r"<f>([^<]*)</f>", finto["xl/worksheets/sheet1.xml"])
    formule += re.findall(r"<definedName[^>]*>([^<]*)</definedName>", finto["xl/workbook.xml"])
    import html
    for f in formule:
        for r in _riferimenti(html.unescape(f)):
            assert r in nomi, (r, nomi)
    assert '"Bianchetti!A1"' not in finto["xl/worksheets/sheet1.xml"]  # il testo tra virgolette passa dalla mappa


def test_xlsx_tutto_torna_identico():
    s = sessione()
    originale = _xlsx()
    finto = elabora_bytes(originale, ".xlsx", Verso(s))[0]
    tornato = elabora_bytes(finto, ".xlsx", Verso(s, "ripristina"))[0]
    _uguali(_parti(tornato), _parti(originale))
    assert _nomi(_parti(tornato)["xl/workbook.xml"])[2] == LUNGO


def test_xlsx_nome_di_foglio_troppo_lungo_torna_esatto(monkeypatch):
    """Se il finto supera 31 caratteri non si tronca: si usa una forma corta che torna esatta."""
    s = sessione()
    v = Verso(s)
    vera = Verso.stringa
    monkeypatch.setattr(v, "stringa", lambda t: vera(v, t) + " con una coda lunghissima")
    originale = _xlsx(("Riepilogo", "Marta Ferrandi"))
    finto = _parti(elabora_bytes(originale, ".xlsx", v)[0])
    nomi = _nomi(finto["xl/workbook.xml"])
    assert all(len(n) <= 31 for n in nomi) and len(set(nomi)) == 2
    monkeypatch.undo()
    tornato = elabora_bytes(_zip(finto), ".xlsx", Verso(s, "ripristina"))[0]
    assert _nomi(_parti(tornato)["xl/workbook.xml"]) == ["Riepilogo", "Marta Ferrandi"]


def test_xlsx_nomi_finti_uguali_restano_distinti(monkeypatch):
    s = sessione()
    v = Verso(s)
    monkeypatch.setattr(v, "stringa", lambda t: "Uguale")
    originale = _xlsx(("Uno", "Due"))
    finto = _parti(elabora_bytes(originale, ".xlsx", v)[0])
    nomi = _nomi(finto["xl/workbook.xml"])
    assert len({n.lower() for n in nomi}) == 2
    monkeypatch.undo()
    tornato = elabora_bytes(_zip(finto), ".xlsx", Verso(s, "ripristina"))[0]
    assert _nomi(_parti(tornato)["xl/workbook.xml"]) == ["Uno", "Due"]

"""Fughe nei formati: EML annidati, parti nascoste di DOCX e XLSX, segnaposti in PDF e testi cp1252, chiavi JSON,
numeri e durate nei fogli (solo dati inventati)."""
from __future__ import annotations

import email
import email.policy
import io
import json
import re
import zipfile

from sosia import Configurazione, Sessione
from sosia.formati import Verso, elabora_bytes

W = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
     'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"')
NS = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
VIETATI = ("Bianchetti", "bianchetti", "BIANCHETTI", "BNCGLI80A01L219K", "Carla Neri", "carla.neri")


def sessione():
    return Sessione(Configurazione(seme=1))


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


def _andata_ritorno(dati: bytes, est: str):
    s = sessione()
    finto, _ = elabora_bytes(dati, est, Verso(s))
    ritorno, _ = elabora_bytes(finto, est, Verso(s, "ripristina"))
    return s, finto, ritorno


# ------------------------------------------------------------------ EML
EML = b'''From: Ufficio <ufficio@studio-esempio.it>
To: Avv. Carla Neri <carla.neri@esempio.it>
Subject: Inoltro
Organization: Studio Giulio Bianchetti
Resent-To: giulio.bianchetti@esempio.it
MIME-Version: 1.0
Content-Type: multipart/mixed; boundary="XX"

--XX
Content-Type: text/plain; charset=utf-8

Vedi messaggio allegato del sig. Giulio Bianchetti.
--XX
Content-Type: message/rfc822

From: Giulio Bianchetti <giulio.bianchetti@esempio.it>
To: Carla Neri <carla.neri@esempio.it>
Subject: Ricorso di Giulio Bianchetti
Content-Type: text/plain; charset=utf-8

Testo interno.
--XX
Content-Type: text/calendar; method=REQUEST; charset=utf-8

BEGIN:VCALENDAR
BEGIN:VEVENT
ATTENDEE;CN=Giulio Bianchetti:mailto:giulio.bianchetti@esempio.it
SUMMARY:Udienza Giulio Bianchetti
END:VEVENT
END:VCALENDAR
--XX--
'''


def test_eml_inoltrato_calendario_e_intestazioni_resent():
    s, finto, ritorno = _andata_ritorno(EML, ".eml")
    t = finto.decode("utf-8")
    assert not [p for p in VIETATI if p in t], t
    m = email.message_from_bytes(finto, policy=email.policy.default)
    tipi = [p.get_content_type() for p in m.walk()]
    assert "message/rfc822" in tipi and "text/calendar" in tipi
    cal = next(p for p in m.walk() if p.get_content_type() == "text/calendar")
    assert cal.get_param("method") == "REQUEST"
    r = ritorno.decode("utf-8")
    for p in ("Organization: Studio Giulio Bianchetti", "Resent-To: giulio.bianchetti@esempio.it",
              "From: Giulio Bianchetti <giulio.bianchetti@esempio.it>", "Subject: Ricorso di Giulio Bianchetti",
              "ATTENDEE;CN=Giulio Bianchetti:mailto:giulio.bianchetti@esempio.it", "Carla Neri"):
        assert p in r, p


# ------------------------------------------------------------------ DOCX
DOC = (f'<w:document {W}><w:body><w:p><w:r><w:t>Il sig. Giulio Bianchetti, codice fiscale BNCGLI80A01L219K.</w:t></w:r></w:p>'
       '<w:p><w:r><w:drawing><wp:inline><wp:docPr id="1" name="F" descr="Foto di Giulio Bianchetti" title="Giulio Bianchetti"/>'
       '</wp:inline></w:drawing></w:r></w:p>'
       '<w:p><w:fldSimple w:instr=" HYPERLINK &quot;mailto:giulio.bianchetti@esempio.it&quot; "><w:r><w:t>scrivi</w:t></w:r>'
       '</w:fldSimple></w:p></w:body></w:document>')
PARTI_DOCX = {
    "[Content_Types].xml": "<Types/>",
    "word/document.xml": DOC,
    "docProps/custom.xml": '<Properties xmlns:vt="vt"><property name="Cliente"><vt:lpwstr>Giulio Bianchetti</vt:lpwstr>'
                           '</property><property name="CF"><vt:lpwstr>BNCGLI80A01L219K</vt:lpwstr></property></Properties>',
    "docProps/core.xml": '<cp:coreProperties xmlns:cp="cp"><cp:category>Pratica Giulio Bianchetti</cp:category>'
                         '<cp:contentStatus>Bozza Giulio Bianchetti</cp:contentStatus></cp:coreProperties>',
    "word/diagrams/data1.xml": '<dgm:dataModel xmlns:dgm="d" xmlns:a="a"><a:p><a:r><a:t>Giulio </a:t></a:r>'
                               '<a:r><a:t>Bianchetti</a:t></a:r></a:p></dgm:dataModel>',
    "word/charts/chart1.xml": '<c:chartSpace xmlns:c="c" xmlns:a="a"><a:p><a:r><a:t>Spese di Giulio Bianchetti</a:t></a:r></a:p>'
                              '<c:strCache><c:pt idx="0"><c:v>Giulio Bianchetti</c:v></c:pt></c:strCache>'
                              '<c:numCache><c:pt idx="0"><c:v>1250.5</c:v></c:pt></c:numCache></c:chartSpace>',
    "word/glossary/document.xml": f'<w:glossaryDocument {W}><w:p><w:r><w:t>Giulio Bianchetti BNCGLI80A01L219K</w:t></w:r>'
                                  '</w:p></w:glossaryDocument>',
    "customXml/item1.xml": '<CoverPageProperties><CompanyAddress>Giulio Bianchetti, via Roma 5</CompanyAddress>'
                           '</CoverPageProperties>',
}


def test_docx_parti_nascoste():
    _, finto, ritorno = _andata_ritorno(_zip(PARTI_DOCX), ".docx")
    p = _parti(finto)
    assert not _fughe(p), _fughe(p)
    assert "<c:v>1250.5</c:v>" in p["word/charts/chart1.xml"]
    r = _parti(ritorno)
    pulisci = lambda x: x.replace(' xml:space="preserve"', "")  # noqa: E731
    for n, t in PARTI_DOCX.items():
        assert pulisci(r[n]) == t, n


# ------------------------------------------------------------------ XLSX: intestazioni di stampa, disegni, grafici, pivot
SS = f'<sst {NS}><si><t>Nome</t></si><si><t>Cognome</t></si><si><t>Giulio</t></si><si><t>Bianchetti</t></si></sst>'
SH = (f'<worksheet {NS}><sheetData><row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>'
      '<row r="2"><c r="A2" t="s"><v>2</v></c><c r="B2" t="s"><v>3</v></c></row></sheetData>'
      '<hyperlinks><hyperlink ref="B2" r:id="rId1" display="giulio.bianchetti@esempio.it" xmlns:r="r"/></hyperlinks>'
      '<headerFooter><oddHeader>&amp;LPratica Giulio Bianchetti&amp;R&amp;P</oddHeader>'
      '<oddFooter>&amp;C&amp;"Arial,Grassetto"Giulio Bianchetti</oddFooter></headerFooter></worksheet>')
PARTI_XLSX = {
    "xl/workbook.xml": f'<workbook {NS}><sheets><sheet name="Dati" sheetId="1"/></sheets></workbook>',
    "xl/sharedStrings.xml": SS,
    "xl/worksheets/sheet1.xml": SH,
    "xl/drawings/drawing1.xml": '<xdr:wsDr xmlns:xdr="x" xmlns:a="a"><xdr:cNvPr id="2" name="Casella" descr="Giulio Bianchetti"/>'
                                '<a:p><a:r><a:t>Nota: chiamare Giulio Bianchetti</a:t></a:r></a:p></xdr:wsDr>',
    "xl/charts/chart1.xml": '<c:chartSpace xmlns:c="c"><c:strRef><c:f>Dati!$B$2</c:f><c:strCache><c:pt idx="0">'
                            '<c:v>Bianchetti</c:v></c:pt></c:strCache></c:strRef></c:chartSpace>',
    "xl/pivotCache/pivotCacheRecords1.xml": '<pivotCacheRecords><r><s v="Bianchetti"/><n v="3"/></r></pivotCacheRecords>',
    "xl/pivotCache/pivotCacheDefinition1.xml": '<pivotCacheDefinition><cacheSource><worksheetSource ref="A1:B2" sheet="Dati"/>'
                                               '</cacheSource><sharedItems><s v="Bianchetti"/></sharedItems></pivotCacheDefinition>',
    "xl/worksheets/_rels/sheet1.xml.rels": '<Relationships><Relationship Id="rId1" Type="hyperlink" '
                                           'Target="mailto:giulio.bianchetti@esempio.it" TargetMode="External"/></Relationships>',
}


def test_xlsx_parti_nascoste():
    _, finto, ritorno = _andata_ritorno(_zip(PARTI_XLSX), ".xlsx")
    p = _parti(finto)
    assert not _fughe(p), _fughe(p)
    foglio = p["xl/worksheets/sheet1.xml"]
    assert "&amp;LPratica " in foglio and "&amp;R&amp;P</oddHeader>" in foglio and '&amp;C&amp;"Arial,Grassetto"' in foglio
    assert '<n v="3"/>' in p["xl/pivotCache/pivotCacheRecords1.xml"]
    r = _parti(ritorno)
    pulisci = lambda x: x.replace(' xml:space="preserve"', "")  # noqa: E731
    for n, t in PARTI_XLSX.items():
        assert pulisci(r[n]) == t, n


def test_xlsx_openpyxl_intestazione_e_mailto():
    openpyxl = __import__("pytest").importorskip("openpyxl")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Nome", "Cognome", "Email"])
    ws.append(["Giulio", "Bianchetti", "giulio.bianchetti@esempio.it"])
    ws["C2"].hyperlink = "mailto:giulio.bianchetti@esempio.it"
    ws.oddHeader.center.text = "Pratica Giulio Bianchetti"
    b = io.BytesIO()
    wb.save(b)
    _, finto, ritorno = _andata_ritorno(b.getvalue(), ".xlsx")
    assert not _fughe(_parti(finto)), _fughe(_parti(finto))
    openpyxl.load_workbook(io.BytesIO(finto))
    ws2 = openpyxl.load_workbook(io.BytesIO(ritorno)).active
    assert ws2["C2"].hyperlink.target == "mailto:giulio.bianchetti@esempio.it"
    assert ws2.oddHeader.center.text == "Pratica Giulio Bianchetti"


# ------------------------------------------------------------------ segnaposti ⟦Sn⟧ in PDF e testi cp1252
TESTO_SEGNAPOSTO = ("Pagamento già eseguito a Giulio Bianchetti, IBAN IT60 X054 2811 1010 0000 0123\n456 fine.\n"
                    "Secondo pagamento a Giulio Bianchetti, IBAN IT60 X054 2811\n1010 0000 0123 456 fine.")


def test_pdf_segnaposto_torna():
    from sosia.formati.pdf import estrai_testo, scrivi_pdf
    pdf = scrivi_pdf([TESTO_SEGNAPOSTO])
    s, finto, ritorno = _andata_ritorno(pdf, ".pdf")
    assert s.segnaposti, "la prova deve far scattare un segnaposto"
    assert "?S" not in estrai_testo(finto)[0]
    assert estrai_testo(ritorno)[0].strip() == estrai_testo(pdf)[0].strip()


def test_testo_cp1252_con_segnaposto():
    s, finto, ritorno = _andata_ritorno(TESTO_SEGNAPOSTO.encode("cp1252"), ".txt")
    assert s.segnaposti
    assert "⟦S" in finto.decode("utf-8-sig")
    assert ritorno.decode("utf-8-sig") == TESTO_SEGNAPOSTO


# ------------------------------------------------------------------ XLSX: telefoni e partite IVA come numeri
def test_xlsx_telefono_e_partita_iva_numerici():
    sh = (f'<worksheet {NS}><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>Telefono</t></is></c>'
          '<c r="B1" t="inlineStr"><is><t>Partita IVA</t></is></c><c r="C1" t="inlineStr"><is><t>Importo</t></is></c></row>'
          '<row r="2"><c r="A2"><v>3471234567</v></c><c r="B2"><v>12345678903</v></c><c r="C2"><v>1500</v></c></row>'
          '</sheetData></worksheet>')
    parti = {"xl/workbook.xml": f'<workbook {NS}><sheets><sheet name="D" sheetId="1"/></sheets></workbook>',
             "xl/worksheets/sheet1.xml": sh}
    _, finto, ritorno = _andata_ritorno(_zip(parti), ".xlsx")
    t = _parti(finto)["xl/worksheets/sheet1.xml"]
    assert "3471234567" not in t and "12345678903" not in t
    valori = re.findall(r'<c r="[AB]2"><v>(\d+)</v></c>', t)
    assert len(valori) == 2 and all(v[0] != "0" for v in valori)  # restano numeri validi
    assert '<c r="C2"><v>1500</v></c>' in t
    assert _parti(ritorno)["xl/worksheets/sheet1.xml"] == sh


# ------------------------------------------------------------------ JSON: chiavi che sono dati
def test_json_chiavi_dati():
    d = {"clienti": {"BNCGLI80A01L219K": {"nome": "Giulio", "cognome": "Bianchetti"},
                     "giulio.bianchetti@esempio.it": "contatto principale",
                     "IT60X0542811101000000123456": "conto"}}
    dati = json.dumps(d).encode()
    _, finto, ritorno = _andata_ritorno(dati, ".json")
    t = finto.decode("utf-8")
    for p in ("BNCGLI80A01L219K", "bianchetti", "IT60X0542811101000000123456"):
        assert p not in t
    o = json.loads(t)
    assert set(o) == {"clienti"} and len(o["clienti"]) == 3
    assert set(next(v for v in o["clienti"].values() if isinstance(v, dict))) == {"nome", "cognome"}
    assert json.loads(ritorno) == d


# ------------------------------------------------------------------ XLSX: le durate non sono date
def test_xlsx_durate_non_spostate():
    st = (f'<styleSheet {NS}><numFmts count="2"><numFmt numFmtId="164" formatCode="[h]:mm"/>'
          '<numFmt numFmtId="165" formatCode="dd/mm/yyyy"/></numFmts>'
          '<cellXfs count="5"><xf numFmtId="0"/><xf numFmtId="46"/><xf numFmtId="164"/><xf numFmtId="165"/>'
          '<xf numFmtId="20"/></cellXfs></styleSheet>')
    sh = (f'<worksheet {NS}><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>Ore lavorate</t></is></c>'
          '<c r="B1" t="inlineStr"><is><t>Durata udienza</t></is></c><c r="C1" t="inlineStr"><is><t>Data</t></is></c>'
          '<c r="D1" t="inlineStr"><is><t>Ora</t></is></c></row>'
          '<row r="2"><c r="A2" s="1"><v>1.5</v></c><c r="B2" s="2"><v>0.125</v></c><c r="C2" s="3"><v>45361</v></c>'
          '<c r="D2" s="4"><v>0.375</v></c></row></sheetData></worksheet>')
    parti = {"xl/workbook.xml": f'<workbook {NS}><sheets><sheet name="Ore" sheetId="1"/></sheets></workbook>',
             "xl/styles.xml": st, "xl/worksheets/sheet1.xml": sh}
    s = sessione()
    s.pseudonimizza("Atto del 10/03/2024.", usa_ner=False)
    assert s.delta
    finto, _ = elabora_bytes(_zip(parti), ".xlsx", Verso(s))
    t = _parti(finto)["xl/worksheets/sheet1.xml"]
    assert '<c r="A2" s="1"><v>1.5</v></c>' in t
    assert '<c r="B2" s="2"><v>0.125</v></c>' in t
    assert '<c r="D2" s="4"><v>0.375</v></c>' in t
    assert f'<c r="C2" s="3"><v>{45361 + s.delta}</v></c>' in t
    ritorno, _ = elabora_bytes(finto, ".xlsx", Verso(s, "ripristina"))
    assert _parti(ritorno)["xl/worksheets/sheet1.xml"] == sh

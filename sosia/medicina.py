"""Testi sanitari: lessico clinico e zone che non sono mai dati personali.

In un referto, una lettera di dimissione o una cartella clinica letti «a prova di fuga» ogni parola maiuscola
sconosciuta diventa un nome: «morbo di Parkinson», «Sertralina 50 mg», «U.O.C. Reumatologia», «PA 130/80 mmHg»,
«MMSE 18/30» uscivano come «morbo di Guarino», «Stefanelli 50 mg», «U.O.C. Michelini», «PA 629/80», «MMSE 60/10».
Qui:
- LESSICO_MEDICO: specialità, esami di laboratorio, farmaci (principi attivi e nomi commerciali diffusi), eponimi
  che si scrivono anche da soli («affetto da Parkinson»). Come il lessico giuridico: da sole queste parole non sono
  persone; lo diventano solo con un titolo o un nome di battesimo accanto («il sig. Foster»).
- zone(): pezzi di testo da lasciare veri e interi, come le leggi e le citazioni:
  - l'eponimo dopo la sua malattia, il suo segno o la sua tecnica («sindrome di Guillain-Barré», «segno di Giordano»,
    «stadio di Hoehn e Yahr», «ernioplastica sec. Lichtenstein»);
  - il farmaco con la sua dose («Depakin Chrono 500 mg», «Sinemet 100/25 mg», «Seretide 50/250»);
  - valori clinici: pressione («PA 130/80 mmHg»), punteggi delle scale («MMSE 18/30», «Barthel 35/100»), misure con
    l'unità («100/25 mg», «0,4 mL»), codici ICD e DRG, marcatori ed esami con cifre («CA 19-9», «Ki-67», «L4-L5»).
Non vale con sanitari="sostituisci": lì i dati sanitari si cambiano di proposito.
"""
from __future__ import annotations

import re

from . import dati
from .dati import norm
from .lessico_medico import EPONIMI, LESSICO_MEDICO
from . import dati_en as _DE

_UP = dati.LETTERE_MAIUSCOLE if hasattr(dati, "LETTERE_MAIUSCOLE") else "A-ZÀ-ÖØ-Þ"


# Principi attivi con un suffisso tipico: «Vortioxetina», «Empagliflozin», «Ustekinumab».
RE_SUFFISSO_FARMACO = re.compile(
    r"(?i)(?:olol[oa]?|pril|sartan|statina|mab|zepam|zolam|prazol[oa]|azol[oa]|cillina|micina|floxacina|ciclina|"
    r"parina|gliptin[ae]?|gliflozin[ae]?|glutide|dipina|triptan|setron|tinib|platino|rubicina|tidina|profene|coxib|"
    r"lukast|tropio|terolo|metasone|solone|sonide|tiazide|semide|navir|ciclovir|afil|osina|terone|xaban|gatran|grel|"
    r"azepina|trigina|tiapina|peridone|prazolo|fenac|ossetina|alopram|triptilina|barbital|racetam)$")


# i nomi e i cognomi degli elenchi curati («Colonna», «Forte», «Ferro», e i cognomi inglesi comuni «Baker», «McDonald»)
# restano possibili persone: l'eponimo resta vero comunque dopo la sua malattia («cisti di Baker», vedi zone())
LESSICO = frozenset(norm(x) for x in LESSICO_MEDICO) - {norm(x) for x in dati.COGNOMI + dati.NOMI_M + dati.NOMI_F
                                                         + list(_DE.SURNAMES)}
EPONIMI_TUTTI = frozenset(norm(x) for x in EPONIMI)


def parola_medica(w: str) -> bool:
    """Una parola del lessico clinico o un principio attivo dal suffisso tipico (da sola non è una persona)."""
    n = norm(w)
    return n in LESSICO or (len(n) >= 7 and bool(RE_SUFFISSO_FARMACO.search(n)))


# ------------------------------------------------------------------ zone
_TESTE = (r"morb[oi]|malattia|malattie|sindrome|sindromi|segn[oi]|manovr[ae]|test|riflesso|riflessi|fenomeno|"
          r"scala|indice|punteggio|score|classificazione|criteri|criterio|stadio|stadiazione|grado|frattura|fratture|"
          r"frattura-lussazione|lussazione|cisti|neuroma|tendine|tuba|tube|ernia|paralisi|sarcoma|linfoma|"
          r"esofago|contrattura|tiroidite|arterite|nefropatia|corea|distrofia|atassia|diverticolo|tenosinovite|"
          r"encefalopatia|afasia|tetralogia|granulomatosi|vasculite|anemia|organo|ampolla|sfintere|triangolo|punt[oi]|"
          r"catetere|plastica|ernioplastica|gastroresezione|fundoplicatio|tecnica|metodo|cellule|legamento|"
          r"canale|dott[oi]|ghiandol[ae]|valvola|poligono|circolo|cardiomiopatia|piede|angina|tumore|carcinoma|ulcera|"
          r"nodul[oi]|nod[oi]|macchie|strie|formula|equazione|osteocondrosi|osteocondrite|epifisite|"
          r"apofisite|morbo|aneurisma|blocco|onda|sclerosi|demenza|atrofia|neuropatia|polineuropatia|miopatia|"
          r"miocardite|endocardite|pericardite|glomerulonefrite|cirrosi|epatite|colangite|tiroidite|encefalite|"
          r"leucodistrofia|lipodistrofia|neurofibromatosi|amiloidosi|istiocitosi|porpora|anomalia|malformazione|"
          r"deformità|piaga|ansa|tubulo|plesso|fossa|forame|ventricolo|"
          r"resezione|anastomosi|derivazione|shunt|sutura|incisione")
_DI = r"(?:di|del|dello|della|dei|degli|delle|d['’]|de|sec\.?|secondo|alla|tipo|sec\.[ \t]*sec\.)"
_EPON = rf"(?:(?:von|van|de|De|La|Le|Mc|Mac|O['’]|Di)[ \t]?)?[{_UP}][^\W\d_]*(?:['’][{_UP}][^\W\d_]+)?(?:-[{_UP}][^\W\d_]*)*"
_SP = r"(?:[ \t]+|[ \t]*\n[ \t]*)"  # uno spazio o un a capo («sindrome di\nWolff-Parkinson-White»)
RE_EPONIMO = re.compile(rf"(?<![\w])(?i:{_TESTE}){_SP}(?i:{_DI})(?:{_SP})?(?P<e>{_EPON})(?P<altri>(?:[ \t]+(?:e|ed|and|-)[ \t]+{_EPON})*)")
RE_EPON_PEZZO = re.compile(rf"[ \t]+(?:e|ed|and|-)[ \t]+({_EPON})")
# «Sertralina 50 mg», «Depakin Chrono 500 mg x 2», «Sinemet 100/25 mg», «Lantus 18 UI», «Seretide 50/250»
_UNITA = (r"(?:mg/kg/die|mg/kg|mg/die|mcg/h|µg/h|mg/24\s?h|mg/m2|UI/kg|U/kg|mL/h|ml/h|mL/kg|mmHg|mg|mcg|µg|ug|ng|gr|g|"
          r"UI|U\.I\.|ui|IU|U|mL|ml|cc|L|l/min|L/min|gtt|gocce|cp|cpr|compress[ae]|cps|capsul[ae]|fl|fiale|fiala|bust[ae]|"
          r"mEq|mmol|puff|inal\.?|%|mOsm|kcal)")
_C = r"[\dOIl]"  # una cifra, anche letta male dall'OCR («Tachipirina 1O00 mg», «25O/25 mg»)
_NUM = rf"\d{_C}*(?:[.,]{_C}+)*(?:[ \t]?/[ \t]?{_C}+(?:[.,]{_C}+)*)*"
RE_FARMACO_DOSE = re.compile(
    rf"(?<![\w])(?P<f>[{_UP}][^\W\d_]{{2,}}(?:[ \t-][{_UP}]?[^\W\d_]{{3,}})?)[ \t]+(?P<d>{_NUM})[ \t]*(?P<u>{_UNITA})(?![\w])")
RE_FARMACO_NUMERI = re.compile(rf"(?<![\w])(?P<f>[{_UP}][^\W\d_]{{2,}})[ \t]+(?P<d>\d+(?:[.,]\d+)?[ \t]?/[ \t]?\d+(?:[.,]\d+)?)")
RE_MISURA = re.compile(rf"(?<![\w/.,])\d+(?:[.,]\d+)?[ \t]?/[ \t]?\d+(?:[.,]\d+)?[ \t]*(?:mmHg|mg|mcg|µg|UI|mL|ml|g|%|bpm)(?![\w])")
RE_PRESSIONE = re.compile(r"(?<![\w])(?:P\.?A\.?|PAO|PAS|(?i:pressione(?:[ \t]+arteriosa)?|press\.))[ \t:=]*"
                          r"(?i:sist(?:olica)?\.?/diast(?:olica)?\.?[ \t:]*)?"
                          r"(?P<v>(?=[\dOIl]*\d)[\dIl][\dOIl]{1,2}[ \t]?/[ \t]?[\dIl][\dOIl]{1,2})(?![\w/])")
_SCALE = (r"MMSE|MoCA|GCS|Glasgow(?:[ \t]+Coma[ \t]+Scale)?|Barthel|Tinetti|Apgar|VAS|NRS|NIHSS|Braden|Conley|Norton|"
          r"Karnofsky|Rankin(?:[ \t]+modificata)?|mRS|ADL|IADL|Exton[- ]Smith|Morse|CDR|GDS|HAM-?D|HAM-?A|Hamilton|"
          r"Mallampati|EDSS|SOFA|qSOFA|APACHE(?:[ \t]+II)?|CURB-?65|CHA2DS2-?VASc|HAS-?BLED|Wells|Child(?:-Pugh)?|"
          r"MELD|Gleason|Hoehn[ \t]+e[ \t]+Yahr|NYHA|Killip|TIMI|GRACE|Wexner|Harris|WOMAC|Constant|DASH|Oswestry|ODI|"
          r"Berg|FIM|Lequesne|Bristol|Rockall|Blatchford|Forrest|Ranson|Alvarado|Ottawa|PHQ-?9|BPRS|PANSS|YMRS|"
          r"punteggio|score|scala|indice")
# Fra la scala e il punteggio: solo segni («MMSE: 24/30», «GCS 15»), o parole che lo annunciano («indice di Barthel
# pari a 45», «scala di Bristol tipo 4»). Molte scale sono anche città o cognomi: «Bristol BS1 5TH» è un codice postale,
# «Dr Harris, 45 Park Road» un indirizzo; e il punteggio non è mai attaccato a lettere («BS1»).
_FRA_SCALA_E_VALORE = (r"(?:[^\w\n]{0,4}|[^\n\d]{0,20}?(?i:score|punteggio|punti|scala|scale|indice|index|pari\s+a|totale|"
                       r"tipo|grado|stadio|classe|di|=|:)[^\w\n]{0,4})")
RE_SCALA = re.compile(rf"(?<![\w])(?P<s>{_SCALE})(?![\w]){_FRA_SCALA_E_VALORE}(?<![^\W\d_])(?P<v>\d{{1,3}}(?:[.,]\d)?(?:[ \t]?/[ \t]?\d{{1,3}})?(?:[ \t]?\+[ \t]?\d)?(?:[ \t]?\([ \t]?\d[ \t]?\+[ \t]?\d[ \t]?\))?)(?![\d/])", re.I)
RE_ICD = re.compile(r"(?<![\w])(?:ICD[- ]?(?:9|10|IX|X)?(?:[- ]?CM)?|cod(?:ice|\.)?(?=[ \t]*\d{3}\.\d)|cod(?:ice|\.)?[ \t]+(?:nosologico|ICD(?:[- ]?(?:9|10)(?:[- ]?CM)?)?|diagnosi|patologia)|DRG)"
                    r"[ \t:.\-n°]*\(?[ \t]*(?P<v>(?:[A-Z]\d{2}(?:\.\d{1,3})?|V\d{2}(?:\.\d{1,2})?|E\d{3}(?:\.\d)?|\d{3}(?:\.\d{1,2})?)"
                    r"(?:[ \t]*[,;/e][ \t]*(?:[A-Z]\d{2}(?:\.\d{1,3})?|\d{3}(?:\.\d{1,2})?))*)(?![\w.])", re.I)
RE_MARCATORE = re.compile(
    r"(?<![\w-])(?:CA[ \t-]?(?:19[ \t.-]?9|125|15[ \t.-]?3|72[ \t.-]?4|50|242|27[ \t.-]?29)|Ki[ \t-]?67|HbA1c|NT[ \t-]?pro[ \t-]?BNP|"
    r"CD\d{1,3}[a-z]?|HER[ \t-]?2(?:/neu)?|BRCA[ \t-]?[12]|25[ \t-]?OH(?:[ \t-]?D3?)?|IL[ \t-]?\d{1,2}|"
    r"p?[yc]?T[0-4][a-d]?(?:is)?[ \t]?N[0-3x][a-c]?[ \t]?M[01x]|p?T[0-4][a-d]?|[CDTLS]\d{1,2}[ \t]?-[ \t]?[CDTLS]?\d{1,2}|"
    r"\d{2,3}[ \t-]?(?:I|Tc|In|Ga|F|Tl)-[a-zà-ù]+|99m[ \t-]?Tc|18[ \t-]?F[ \t-]?FDG|SARS[ \t-]?CoV[ \t-]?2|COVID[ \t-]?19|"
    r"H1N1|HPV[ \t-]?\d{0,2}|HSV[ \t-]?[12]|EBV|CMV|HIV[ \t-]?[12]?|HCV|HBV|HBsAg|HBcAb|NSTEMI|STEMI|IgA|IgG|IgM|IgE|"
    r"FT[34]|T[34]|B12|PaO2|PaCO2|pO2|pCO2|SpO2|SaO2|FiO2|HCO3-?|EtCO2|FEV1|FVC|DLCO|PEF|LVEF|TAPSE|PAPs|eGFR|"
    r"CKD[ \t-]?EPI|MDRD|IMA|NYHA|ECOG|ASA|ANA|ENA|[cp]?-?ANCA|ASMA|AMA|Child[ \t-]?Pugh[ \t]+[ABC]\d{0,2}|"
    r"\d{2}(?:[.,]\d)?[ \t]?°[ \t]?C|\((?:Ca|Na|K|Cl|Mg|Fe|FE|P|Zn|Cu|Li|Se|I)\))(?![\w])")
RE_ESENZIONE = re.compile(r"(?i)(?<![\w])(?:esenzion[ei]|cod(?:ice|\.)?[ \t]+esenzione|esente)[ \t:.]*(?:cod(?:ice|\.)?[ \t:.]*)?(?:ticket[ \t:.]*)?(?:cod\.?[ \t]*)?"
                          r"(?P<v>[A-Z0-9]{2,6})(?:[ \t]*(?:e|,|/)[ \t]*(?P<w>[A-Z0-9]{2,6}))?(?![\w])")


def _nome_persona(w: str, nomi, cognomi) -> bool:
    n = norm(w)
    return (n in nomi or n in cognomi) and n not in LESSICO and n not in EPONIMI_TUTTI


def zone(testo: str, nomi=frozenset(), cognomi=frozenset()) -> list[tuple[int, int]]:
    """Intervalli clinici da lasciare veri. `nomi` e `cognomi` (normalizzati): un nome di battesimo seguito da un'altra
    parola maiuscola non è un eponimo («intervento di Mario Rossi»), un nome o un cognome non è un farmaco."""
    out = []
    for m in RE_EPONIMO.finditer(testo):
        e = m.group("e")
        if re.match(r"(?i)(?:dott|dr|prof|sig|avv|ing|inf)\b", e):
            continue  # «consulenza del Dott. Rossi»: un titolo, non un eponimo
        primo = re.split(r"[ \t-]", e)[-1] if re.match(r"(?:von|van|de|De|La|Le|Mc|Mac|Di)[ \t]", e) else e.split("-")[0]
        if _nome_persona(primo, nomi, cognomi):
            continue  # «frattura di Rossi», «test di Mario Rossi»: una persona (gli eponimi noti restano)
        fine = m.end("e")
        for p in RE_EPON_PEZZO.finditer(m.group("altri") or ""):
            w = p.group(1)
            if _nome_persona(w, nomi, cognomi):
                break  # «sindrome di Down e Rossi»: dopo la «e» comincia una persona
            fine = m.start("altri") + p.end()
        out.append((m.start("e"), fine))
    for rx in (RE_FARMACO_DOSE, RE_FARMACO_NUMERI):
        for m in rx.finditer(testo):
            f = m.group("f")
            parole = re.split(r"[ \t-]+", f)
            if any(_nome_persona(w, nomi, cognomi) for w in parole) and not any(parola_medica(w) for w in parole):
                continue  # «Esposito 2 cp»: una persona e una quantità
            if rx is RE_FARMACO_NUMERI and not any(parola_medica(w) for w in parole):
                continue  # «Seretide 50/250»: solo con un farmaco noto (il resto può essere un numero d'atto)
            out.append((m.start("f"), m.end()))
    for rx in (RE_MISURA, RE_MARCATORE):
        out += [(m.start(), m.end()) for m in rx.finditer(testo)]
    for rx in (RE_PRESSIONE, RE_ICD):
        out += [(m.start("v"), m.end("v")) for m in rx.finditer(testo)]
    for m in RE_SCALA.finditer(testo):
        s = m.group("s")
        if _nome_persona(s, nomi, cognomi) and testo[m.end("s"):m.start("v")].strip(" \t:=") != "":
            continue  # «Harris, nato il 3 maggio»: un cognome, non la scala di Harris
        out.append((m.start("v"), m.end("v")))
        if re.search(r"[ \t-]", s):  # «Glasgow Coma Scale», «Child-Pugh»: il nome di più parole resta intero
            out.append((m.start("s"), m.end("s")))
    for m in RE_ESENZIONE.finditer(testo):
        for g in ("v", "w"):
            if m.group(g) and re.search(r"\d", m.group(g)):
                out.append((m.start(g), m.end(g)))
    return out

"""Parole latine e giuridiche corte («pro forma», «ad abundantiam», «ex art.», «ut supra», «sub doc.», «Rossi vs
Bianchi») non diventano mai città: in una relazione di c.t.u. «pro» di «pro forma» era uscito come il nome di un comune.
Bastava che «Pro» fosse entrato UNA volta nella mappa come città (da «Pro, 12/03/2021», «Pro (SA)», «residente in Pro
forma»): da lì ogni «Pro forma» e «PRO-FORMA» dei documenti successivi diventava quella città finta.
Tutti i nomi sono inventati."""
import pytest

from sosia import Configurazione, Sessione
from sosia import giuridico as GIU

RELAZIONE = (
    "RELAZIONE DI CONSULENZA TECNICA D'UFFICIO\n[[pagina 12]]\nLa società ha emesso la fattura pro forma n. 12 del "
    "2019; la Pro forma allegata e la PRO-FORMA del fornitore, nonché una fattura pro\nforma e una Pro-\nforma ad "
    "abundantiam, ex art. 1453 c.c., de cuius, ut supra, sub doc. 4, cum grano salis, Rossi vs Bianchi, per relationem.\n"
    "Pro forma.\nPRO FORMA\nAd colorandum. Ex adverso. Sub iudice. Ut infra. Vs.\n")


def _s():
    return Sessione(Configurazione(seme=5, date="nascita", fuga_sensibili=True, atti_pubblici=True, scadenza_ore=24 * 365,
                                   intoccabili=("Villa dei Fiori",),
                                   schemi_intoccabili=(r"\[fonte:[^\]\n]*\]", r"\[\[pagina \d+\]\]")))


def _latine_in_mappa(s):
    return [k for k in s.valori if k.startswith("CITTA|") and GIU.locuzione_latina(k.split("|", 1)[1])]


@pytest.mark.parametrize("primo", [
    "Pro (SA), 12/03/2021\nGentile avvocato, le scrivo per la fattura.",
    "Pro, 12/03/2021\nGentile avvocato",
    "Il Sig. Mario Scognamiglio, residente in Pro forma alla data dell'atto",
    "Ad (NA), 3 marzo 2020",
    "Ex, 12/03/2021\nOggetto: diffida",
    "residente in Sub iudice",
    "PRO FORMA, 12/03/2021",
])
def test_una_locuzione_latina_non_entra_in_mappa_come_citta(primo):
    s = _s()
    e1 = s.pseudonimizza(primo, usa_ner=False)
    assert s.ripristina(e1.testo).testo == primo
    assert _latine_in_mappa(s) == []
    e = s.pseudonimizza(RELAZIONE, usa_ner=False)
    assert e.testo == RELAZIONE


def test_mappa_gia_sporca_non_tocca_piu_pro_forma():
    """Una mappa salvata prima della correzione con «Pro» come città: il finto resta quello (i testi già usciti si
    ripristinano ancora), ma «Pro forma» nei documenti nuovi non si tocca più."""
    s = _s()
    v = s._citta("Pro")        # come faceva la versione precedente da «Pro (SA), 12/03/2021»
    finta = v["f"]
    s = Sessione.da_dizionario(s.a_dizionario())
    assert s.valori["CITTA|pro"]["f"] == finta
    e = s.pseudonimizza(RELAZIONE, usa_ner=False)
    assert e.testo == RELAZIONE
    assert s.ripristina(f"La sede è a {finta}.").testo == "La sede è a Pro."


def test_una_citta_vera_resta_sostituita():
    s = _s()
    testo = "Il sig. Mario Bianchi, residente in Battipaglia, ha emesso la fattura pro forma n. 3 ad abundantiam."
    e = s.pseudonimizza(testo, usa_ner=False)
    assert "Battipaglia" not in e.testo and "pro forma" in e.testo and "ad abundantiam" in e.testo
    assert s.ripristina(e.testo).testo == testo


def test_cognome_pro_con_titolo_resta_una_persona_ma_pro_forma_no():
    """«la dott.ssa Elvira Pro» è una persona (tests/test_lessico_giuridico.py); «Pro forma» resta la locuzione."""
    s = _s()
    e1 = s.pseudonimizza("Il Presidente dott.ssa Elvira Pro rinvia la causa.", usa_ner=False)
    assert "Pro" not in e1.testo.split()
    e = s.pseudonimizza(RELAZIONE, usa_ner=False)
    assert e.testo == RELAZIONE


def test_sessione_grande_con_molte_citta():
    s = _s()
    citta = ["Battipaglia", "Eboli", "Afragola", "Caserta", "Avellino", "Pozzuoli", "Nocera Inferiore", "Salerno",
             "Benevento", "Ariano Irpino", "Sapri", "Agropoli", "Scafati", "Sarno", "Angri", "Pagani"]
    for i in range(160):
        c = citta[i % len(citta)]
        s.pseudonimizza(f"Il sig. Ottavio Vitolo{i}, nato a {c} il 12/03/1971, residente in {citta[(i + 3) % len(citta)]} "
                        f"alla Via Roma {i}. Fattura Pro forma n. {i}. {c}, 12/03/2021", usa_ner=False)
    assert _latine_in_mappa(s) == []
    assert s.pseudonimizza(RELAZIONE, usa_ner=False).testo == RELAZIONE


@pytest.mark.parametrize("parola", ["pro", "Pro", "PRO-FORMA", "Ad abundantiam", "ex", "Sub", "ut", "cum", "vs", "de",
                                    "per", "Pro forma"])
def test_locuzione_latina(parola):
    assert GIU.locuzione_latina(parola)


@pytest.mark.parametrize("citta", ["Re", "Ora", "Prato", "Proceno", "Adro", "Exilles", "Sutri", "Pro Loco Salerno"])
def test_citta_vere_non_sono_locuzioni(citta):
    assert not GIU.locuzione_latina(citta)

"""Atti veri di una causa (testi inventati): la stessa società in più copie e più forme, partite IVA delle società
intoccabili, coordinate bancarie scritte a parte, prefissi dei telefoni fissi.

Configurazione come quella di un archivio che passa migliaia di documenti nella stessa sessione: date="nascita",
fuga_sensibili, aziende=False, intoccabili=("Villa dei Fiori",).
"""
import re

from sosia import Configurazione, Sessione
from sosia import generatori as G
from sosia import validatori as V


def _sessione(**kw):
    cfg = dict(seme=7, date="nascita", fuga_sensibili=True, aziende=False, sanitari="segnala",
               intoccabili=("Villa dei Fiori",), scadenza_ore=24 * 365)
    cfg.update(kw)
    return Sessione(Configurazione(**cfg))


def _giro(s, testo):
    e = s.pseudonimizza(testo)
    assert s.ripristina(e.testo).testo == testo
    return e.testo


# Due copie dello stesso atto (una pulita, una letta dall'OCR con l'intestazione spezzata) e una fattura
ATTO = """Spett.le
EDILTECNICA BRUNORI S.R.L.
Via Roma 12 - 84100 Salerno
P.IVA 04583210655

Oggetto: diffida ad adempiere

La scrivente Ediltecnica Brunori S.r.l., in persona del legale rappresentante sig. Carmine Esposito,
con sede in Salerno, P.IVA 04583210655, comunica che la fornitura alla Casa di Cura Villa dei Fiori S.r.l.
(P.IVA 01234560652) non è stata pagata.
"""
COPIA_OCR = """Copia conforme

EDILTECNICA
BRUNORI s.r.l. - Partita IVA: 04583210655
La Ediltecnica Brunori, rappresentata da Carmine Esposito, ribadisce quanto sopra.
Ediltecnica  Brunori Srl
"""
FATTURA = """Fattura n. 12/2021 emessa da EDILTECNICA BRUNORI SRL (P. IVA 04583210655) - Ediltecnica B. srl
Pagamento richiesto da Ediltecnica Brunori entro trenta giorni.
"""


def test_ragione_sociale_vera_e_intera_in_ogni_copia_con_aziende_false():
    """aziende=False: la società resta vera, intera e uguale in ogni copia e in ogni forma; prima, nella copia OCR,
    «Brunori» e «Ediltecnica» diventavano un nome di persona e poi cambiavano anche negli altri documenti."""
    s = _sessione()
    uscite = [_giro(s, t) for t in (ATTO, COPIA_OCR)]
    s = Sessione.da_dizionario(s.a_dizionario())  # la mappa si salva e si ricarica fra un documento e l'altro
    uscite.append(_giro(s, FATTURA))
    for u in uscite:
        assert "Carmine" not in u and "Esposito" not in u
        assert re.search(r"(?i)ediltecnica\s+brunori", u)
    assert "EDILTECNICA\nBRUNORI s.r.l." in uscite[1] and "La Ediltecnica Brunori," in uscite[1]
    assert "Ediltecnica B. srl" in uscite[2] and "da Ediltecnica Brunori entro" in uscite[2]


def test_ragione_sociale_un_solo_finto_con_aziende_true():
    """aziende=True: le forme della stessa società (maiuscole, senza «S.r.l.», abbreviata, stessa partita IVA) hanno
    lo stesso finto; nessun pezzo del nome vero resta."""
    s = _sessione(aziende=True)
    uscite = [_giro(s, t) for t in (ATTO, COPIA_OCR, FATTURA)]
    for u in uscite:
        assert not re.search(r"(?i)ediltecnica|brunori", u)
    finto = s.valori["AZIENDA|ediltecnica brunori"]["f"]
    assert finto in uscite[0] and finto.upper() in uscite[0]
    assert f"La {finto}," in uscite[1]
    assert finto.upper() in uscite[2] and f"da {finto} entro" in uscite[2]
    abbreviata = s.valori["AZIENDA|ediltecnica b."]["f"]
    assert abbreviata.split()[0] == finto.split()[0] and abbreviata.endswith(".")


def test_socio_della_societa_di_persone_non_resta_vero():
    """«Termoidraulica Russo & C. S.n.c.»: prima il nome della società era solo «C.» e il cognome del socio restava."""
    s = _sessione(aziende=True)
    u = _giro(s, "Fornitore: Termoidraulica Russo & C. S.n.c., P.IVA 03912870650, Esposito e Figli S.n.c.\n")
    assert "Russo" not in u and "Termoidraulica" not in u and "Esposito" not in u


def test_aziende_persone_cambia_solo_le_ragioni_che_nominano_una_persona():
    """aziende="persone": finte le società di persone col cognome del socio e le ragioni fatte di nome e cognome; le
    società di capitali restano vere (marchi noti e fornitori locali con la stessa regola)."""
    s = _sessione(aziende="persone")
    testo = ("Fornitori: Termoidraulica Russo & C. S.n.c., Mario Bianchi S.r.l., Ediltecnica Brunori S.r.l., "
             "Autostrade Meridionali S.p.A.\nLa Termoidraulica Russo ha emesso fattura.\n")
    u = _giro(s, testo)
    assert "Russo" not in u and "Mario Bianchi" not in u
    assert "Ediltecnica Brunori S.r.l." in u and "Autostrade Meridionali S.p.A." in u


def test_persona_nota_dentro_la_ragione_sociale_resta_sostituita():
    """La protezione delle ragioni sociali non lascia in chiaro il cognome di una persona già sostituita."""
    s = _sessione()
    u = _giro(s, "Davanti a me è presente la sig.ra Anna Rossi, amministratore unico della società "
                 "«Rossi Immobiliare S.r.l.». La Rossi Immobiliare è proprietaria dell'immobile.\n")
    assert "Rossi" not in u


def test_partita_iva_della_societa_intoccabile_resta_vera_le_altre_finte_e_valide():
    s = _sessione()
    a = _giro(s, ATTO)
    assert "Villa dei Fiori S.r.l.\n(P.IVA 01234560652)" in a  # la partita IVA della struttura resta vera
    assert "04583210655" not in a
    finta = re.search(r"P\.IVA (\d{11})\n", a).group(1)
    assert V.piva_valida(finta) and a.count(finta) == 2
    # in un altro documento, anche da sola, la partita IVA della struttura resta vera; quella del fornitore ha lo stesso finto
    s = Sessione.da_dizionario(s.a_dizionario())
    b = _giro(s, "Bonifico ricevuto dalla partita IVA 01234560652 per la fornitura della ditta con P.IVA 04583210655.\n")
    assert "01234560652" in b and "04583210655" not in b and finta in b
    # numero del Registro delle imprese uguale alla partita IVA: stesso finto
    c = _giro(s, "Iscrizione al Registro Imprese di Salerno 04583210655, partita IVA 04583210655.\n")
    assert c.count(finta) == 2


def test_partita_iva_vicina_ad_altro_soggetto_non_diventa_intoccabile():
    s = _sessione()
    u = _giro(s, "Villa dei Fiori S.r.l. ha pagato la fattura di Mario Ferri, titolare della ditta omonima, "
                 "P.IVA 02745610655.\n")
    assert "02745610655" not in u


def test_coordinate_bancarie_sempre_sostituite():
    """ABI, CAB e numeri di conto scritti a parte (atto notarile e mastrino in testo tabellare)."""
    s = _sessione()
    atto = ("Il prezzo è stato pagato mediante bonifico sul conto corrente n. 000012345678 presso Banca della "
            "Campania, ABI 05428 CAB 76170, IBAN IT60X0542876170000012345678.\n")
    mastrino = ("[[foglio Mastrino]]\nData\tConto\tDescrizione\tDare\tAvere\n"
                "2021-03-15 00:00:00\t20.05.001\tBonifico a fornitore c/c 000012345678 ABI 05428 CAB 76170\t1234.56\t0\n"
                "2021-03-17 00:00:00\t20.05.002\tBanca c/c n. 12345/67\t12\t0\n"
                "2021-03-18 00:00:00\t20.05.003\tc/c 1000/00012345 cod. ABI 03069\t100\t0\n")
    for t in (atto, mastrino):
        u = _giro(s, t)
        for vero in ("000012345678", "05428", "76170", "0542876170", "12345/67", "/67\t", "1000/00012345", "03069"):
            assert vero not in u, vero
        assert u.count("\t") == t.count("\t") and ("1234.56" in u) == ("1234.56" in t)


def test_prefisso_del_fisso_finto_non_dice_la_zona_vera():
    """«089 231456» (Salerno) usciva «080 …» o «082/…»: la zona del numero vero restava riconoscibile."""
    import random
    rng = random.Random(3)
    for vero in ("089231456", "0892314570", "0828123456", "0612345678", "0212345678"):
        for _ in range(30):
            f = G.finto_telefono(rng, vero)
            assert f[0] == "0" and f[1] != vero[1] and f[1] != "0" and len(f) == len(vero)
    assert G.finto_telefono(rng, "3381234567")[:3] == "338"  # il cellulare conserva l'operatore (non è una zona)
    s = _sessione()
    u = _giro(s, "Avv. Giuseppe Amato\nTel. 089 231456 - Fax 089/2314570 - Cell. 338 1234567\n")
    tel = re.search(r"Tel\. (\d{3}) \d+ - Fax (\d{3})/", u)
    assert tel.group(1)[:2] != "08" and tel.group(2)[:2] != "08"

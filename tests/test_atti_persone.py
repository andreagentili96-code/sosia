"""Atti legali passati da Sosia come fa un archivio di documenti: una sola sessione per molti testi, solo le date di
nascita spostate, testi lunghi a pezzi, scansioni con errori dell'OCR. Tutti i nomi e i codici sono inventati.

- codici fiscali nell'intestazione del difensore, anche spezzati o sporchi (O e 0, I e 1, l e 1);
- la stessa persona con lo stesso alias in tutto il documento, anche quando l'OCR spezza il nome o cambia una lettera;
- mai un nome vero accanto a un segnaposto ⟦S…⟧.
"""
import json
import re

import pytest

from sosia import Configurazione, Sessione
from sosia import validatori as V
from sosia.dati import norm

CF = V.genera_cf("Bellini", "Marco", __import__("datetime").date(1970, 1, 1), "M", "H703")   # BLLMRC70A01H703I


def _s():
    return Sessione(Configurazione(seme=3, date="nascita", fuga_sensibili=True, scadenza_ore=24 * 365,
                                   intoccabili=("Villa dei Fiori",),
                                   schemi_intoccabili=(r"\[fonte:[^\]\n]*\]", r"\[\[pagina \d+\]\]")))


def _giro(s, testo):
    e = s.pseudonimizza(testo, usa_ner=False)
    assert s.ripristina(e.testo).testo == testo
    return e.testo


def _sporco(cf, posizioni, lettera):
    return "".join(lettera if i in posizioni else c for i, c in enumerate(cf))


# ------------------------------------------------------------------ codice fiscale del difensore
@pytest.mark.parametrize("scritto", [
    CF,
    " ".join([CF[:3], CF[3:6], CF[6:11], CF[11:]]),
    ".".join(CF),
    CF[:11] + "\n" + CF[11:],
    _sporco(CF, {7, 13}, "O"),                 # BLLMRC7OA01H7O3I
    _sporco(CF, {7, 9, 13}, "O"),              # BLLMRC7OAO1H7O3I
    _sporco(CF, {10}, "l"),                    # BLLMRC70A0lH703I
    _sporco(CF, {10}, "I"),                    # BLLMRC70A0IH703I
])
@pytest.mark.parametrize("etichetta", ["C.F. ", "C.F.", "C.F.:\n", "cod. fisc. ", "codice fiscale "])
def test_codice_fiscale_del_difensore_sempre_sostituito(scritto, etichetta):
    s = _s()
    testo = f"rappresentato e difeso dall'Avv. Marco Bellini, {etichetta}{scritto}, con studio in Salerno"
    finto = _giro(s, testo)
    assert "Bellini" not in finto
    pezzo = finto.split(etichetta, 1)[1]
    compatto = re.sub(r"[\s.:]", "", pezzo.split(",")[0])
    assert compatto.upper() != CF and scritto not in finto
    assert V.cf_valido(compatto), compatto          # un codice fiscale vero e proprio, con la cifra di controllo giusta
    # coerente con il nome finto del difensore
    alias = re.search(r"Avv\. (\w+) (\w+)", finto)
    assert compatto[:6] == V.codice_cognome(alias.group(2)) + V.codice_nome(alias.group(1))


def test_codice_fiscale_sporco_stessa_persona_sempre_uguale():
    s = _s()
    sporco = _sporco(CF, {7, 13}, "O")
    a = _giro(s, f"Avv. Marco Bellini, C.F. {sporco}")
    b = _giro(s, f"Si costituisce l'Avv. Marco Bellini (C.F. {sporco}) per la ricorrente.")
    c = _giro(s, f"Avv. Marco Bellini, C.F. {CF}")
    fa = re.search(r"C\.F\. (\w{16})", a).group(1)
    fb = re.search(r"C\.F\. (\w{16})", b).group(1)
    fc = re.search(r"C\.F\. (\w{16})", c).group(1)
    assert fa == fb                          # lo stesso codice sporco dà sempre lo stesso finto
    assert fa[:11] == fc[:11]                # stessa persona finta e stessa nascita del codice pulito
    assert V.cf_valido(fa) and V.cf_valido(fc)
    # anche senza etichetta, e dopo salvataggio e ricarica
    s2 = Sessione.da_dizionario(json.loads(json.dumps(s.a_dizionario())))
    d = _giro(s2, f"Il difensore Marco Bellini {sporco} insiste.")
    assert fa in d and sporco not in d


# ------------------------------------------------------------------ la stessa persona in tutto il documento
def _documento_lungo():
    riempi = ("La consulenza ha esaminato la documentazione contabile prodotta dalle parti e le fatture emesse nel "
              "periodo considerato, con particolare riguardo ai pagamenti ricevuti e agli interessi maturati.\n") * 3
    pagine = []
    for p in range(1, 106):
        t = f"[[pagina {p}]]\n" + riempi
        if p == 9:
            t += "Sono comparsi l'avv. Gennaro Esposito per la ricorrente e l'avv.to Carmela Ruggiero per l'ASL.\n"
        if p == 40:
            t += "Letto, confermato e sottoscritto.\nESPOSITO GENNARO\nRUGGIERO CARMELA\n"
        if p == 55:
            t += "Il difensore, Avv. Gennaro Esp osito, ribadisce le conclusioni.\n"     # l'OCR spezza il cognome
            t += "Presente l'Avv. Gennaro Espos1to, e l'Avv.to RUGGlERO.\n"            # e cambia una lettera
        if p == 101:
            t += "Per la ricorrente l'Avv. Gennaro Esposito; per l'ASL l'avv.to Carmela Ruggiero.\n"
            t += "Letto, confermato e sottoscritto.\nESPOSITO GENNARO\nRUGGIERO CARMELA\n"
        pagine.append(t)
    return "".join(pagine)


def _a_pezzi(testo, n=30000):
    pezzi, cur = [], ""
    for riga in testo.splitlines(keepends=True):
        if cur and len(cur) + len(riga) > n:
            pezzi.append(cur)
            cur = ""
        cur += riga
    return pezzi + [cur]


def test_stessa_persona_stesso_alias_in_un_testo_lungo_a_pezzi_con_ocr():
    s = _s()
    testo = _documento_lungo()
    pezzi = _a_pezzi(testo)
    assert len(pezzi) >= 3
    finti = [_giro(s, p) for p in pezzi]
    finto = "".join(finti)
    for vero in ("Esposito", "ESPOSITO", "Esp osito", "Espos1to", "Ruggiero", "RUGGIERO", "RUGGlERO", "Gennaro"):
        assert vero not in finto, vero
    f_esp = s.unita["esposito"]["f"]
    f_rug = s.unita["ruggiero"]["f"]
    assert finto.count(f"Avv. {s.unita['gennaro']['f']} {f_esp}") >= 1
    assert finto.count(f"{f_esp.upper()} {s.unita['gennaro']['f'].upper()}") == 2       # le due firme
    # le varianti dell'OCR prendono lo stesso alias con lo stesso difetto: «Zanardi» → «Zan ardi», «Zanard1»
    p55 = finto[finto.index("[[pagina 55]]"):finto.index("[[pagina 56]]")]
    assert _difetto(s.unita["esp osito"]["f"], f_esp) and s.unita["esp osito"]["f"] in p55
    assert _difetto(s.unita["espos1to"]["f"], f_esp) and s.unita["espos1to"]["f"] in p55
    assert _difetto(s.unita["rugglero"]["f"], f_rug)


def _difetto(variante, alias):
    """Vero se `variante` è `alias` con un solo difetto da scansione: uno spazio in mezzo o un carattere cambiato."""
    if " " in variante:
        return variante.replace(" ", "").lower() == alias.lower()
    return len(variante) == len(alias) and sum(a != b for a, b in zip(variante.lower(), alias.lower())) == 1


@pytest.mark.parametrize("vero, cognome", [
    ("Il sig. Gennaro Esp osito ha firmato.", "Esposito"),
    ("Il sig. Gennaro E sposito ha firmato.", "Esposito"),
    ("Il sig. Gennaro Espos1to ha firmato.", "Esposito"),
    ("Firma: GENNARO ESPOS1TO", "Esposito"),
    ("Firma: GENNARO ESPOSlTO", "Esposito"),
    ("La dott.ssa Carmela Ferr0ni ha firmato.", "Ferroni"),
])
def test_varianti_ocr_di_una_persona_nota(vero, cognome):
    s = _s()
    _giro(s, f"Il sig. Gennaro Esposito e la dott.ssa Carmela Ferroni, nati a Napoli.")
    finto = _giro(s, vero)
    resto = re.sub(r"(?i)gennaro|carmela", "", vero)
    parola = re.search(r"(?i)(e ?s ?p ?o ?s ?[i1l] ?t ?o|ferr0ni)", resto).group(0)
    assert parola not in finto
    alias = s.unita[norm(cognome)]["f"]
    variante = s.unita[re.sub(r"\s+", " ", norm(parola))]
    assert _difetto(variante["f"], alias), (variante, alias)


def test_parole_comuni_non_sono_varianti_ocr():
    s = _s()
    _giro(s, "Il sig. Mario Larosa e il sig. Luca Delmonte hanno firmato.")
    for testo in ("La rosa è rossa.", "Del monte si vede la cima.", "Il modello F24 e il Mod. 730/2020."):
        assert _giro(s, testo) == testo


# ------------------------------------------------------------------ nomi accanto ai segnaposti
def test_mai_un_nome_vero_accanto_a_un_segnaposto():
    """In una sessione lunga quasi ogni nome comune è già l'alias di qualcuno. Un nome vero uguale a un alias, che le
    regole non riconoscono come persona (riga senza contesto, due spazi, a capo), diventa un segnaposto; il resto del
    nome deve andare con lui, mai restare in chiaro accanto («Mario ⟦S9⟧»)."""
    s = _s()
    _giro(s, "Il sig. Paolo Bellini e la sig.ra Anna Ferraro hanno firmato.")
    nome_f = s.unita["paolo"]["f"]
    cogn_f = s.unita["bellini"]["f"]
    for testo in (f"{nome_f}  Fiorentino", f"{nome_f}\nFiorentino", f"Firmato\n{nome_f}  Fe0rante",
                  f"Mario  {cogn_f}", f"Testimone:\nMario\n{cogn_f}\nvia Roma"):
        finto = _giro(s, testo)
        if "⟦S" in finto:
            for parola in ("Fiorentino", "Fe0rante", "Mario"):
                assert not re.search(rf"{parola}\s*⟦S\d+⟧|⟦S\d+⟧\s*{parola}", finto), (testo, finto)


def test_numero_della_cessione_con_spazi_stesso_finto():
    s = _s()
    a = _giro(s, "CAPITOLO I. Cessione del credito n. 1123/2019.")
    b = _giro(s, "CAPITOLO II. Il credito n.1123/2019 e il credito nr. 1123 / 2019 sono ceduti.")
    finto = re.search(r"n\. (\d+/2019)", a).group(1)
    assert "⟦S" not in b and finto in b and finto.replace("/", " / ") in b


# ------------------------------------------------------------------ cognomi che sono città, studi professionali
@pytest.mark.parametrize("testo, veri", [
    ("Ditta individuale Mario Ferrara, con sede in Salerno.", ["Ferrara"]),
    ("Mario Ferrara ha firmato.", ["Ferrara"]),
    ("Anna Messina e Luca Salerno sono presenti.", ["Messina", "Salerno"]),
])
def test_cognome_che_e_anche_una_citta_dopo_un_nome(testo, veri):
    finto = _giro(_s(), testo)
    for v in veri:
        assert v not in finto, finto


def test_cognome_citta_noto_non_cambia_la_citta_dopo_una_preposizione():
    s = _s()
    _giro(s, "Ditta individuale Mario Ferrara.")
    finto = _giro(s, "Il treno per Ferrara parte alle nove. Il sig. Ferrara firma.")
    alias = s.unita["ferrara"]["f"]
    assert f"per {alias}" not in finto and f"sig. {alias}" in finto   # la città resta una città, non il cognome


@pytest.mark.parametrize("testo, veri", [
    ("From: Mario Rossi <mario.rossi@gmail.com>\nTo: Studio Legale Amato <studio@studioamato.it>", ["Rossi", "Amato", "amato"]),
    ("Studio legale Rossi & Bianchi, Studio Associato Verdi e Neri, Studio Notarile Esposito.",
     ["Rossi", "Bianchi", "Verdi", "Neri", "Esposito"]),
    ("STUDIO LEGALE AMATO", ["AMATO"]),
])
def test_nomi_degli_studi_professionali_e_delle_email(testo, veri):
    finto = _giro(_s(), testo)
    for v in veri:
        assert v not in finto, finto


def test_studi_con_parole_comuni_restano():
    s = _s()
    for testo in ("Lo Studio Medico Pediatrico ha risposto.", "Lo Studio Legale Associato ha sede qui."):
        assert _giro(s, testo) == testo

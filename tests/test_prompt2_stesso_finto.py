"""La stessa persona scritta in modi diversi riceve sempre lo stesso nome finto, scritto nello stesso modo: «Mario Rossi»,
«ROSSI Mario», «Rossi M.», «M.Rossi», «Ross i Mario», «Mario Rossi,» → «Fausto Ferrandi», «FERRANDI Fausto»,
«Ferrandi F.», «F.Ferrandi», «Ferrand i Fausto», «Fausto Ferrandi,». Il ripristino ridà a ogni occorrenza la sua
scritta originale. Tutti i dati sono inventati."""
from __future__ import annotations

import pytest

from tests.test_caccia_contabile import giro, parola, sessione


def _finti(s, testi: list[str]) -> list[str]:
    return [giro(s, t) for t in testi]


def test_maiuscole_ordine_iniziali_e_punteggiatura_stesso_finto():
    """Già coperto: maiuscole, ordine cognome/nome, iniziali, virgole, spazi doppi, tabulazioni e a capo."""
    s = sessione()
    f = _finti(s, ["Il sig. Mario Rossi ha firmato.", "ROSSI Mario era presente.", "Rossi M. ha scritto.",
                   "Ha parlato Mario Rossi, poi è uscito.", "Mario ROSSI firma", "M. ROSSI", "Rossi, Mario",
                   "Rossi  Mario", "Rossi\nMario", "ROSSI\tMARIO", "Rossi M.,", "ROSSI MARIO;"])
    nome, cognome = f[0].split()[2:4]
    assert f[1] == f"{cognome.upper()} {nome} era presente."
    assert f[2] == f"{cognome} {nome[0]}. ha scritto."
    assert f[3] == f"Ha parlato {nome} {cognome}, poi è uscito."
    assert f[4] == f"{nome} {cognome.upper()} firma"
    assert f[5] == f"{nome[0]}. {cognome.upper()}"
    assert f[6] == f"{cognome}, {nome}"
    assert f[7] == f"{cognome}  {nome}" and f[8] == f"{cognome}\n{nome}" and f[9] == f"{cognome.upper()}\t{nome.upper()}"
    assert f[10] == f"{cognome} {nome[0]}.," and f[11] == f"{cognome.upper()} {nome.upper()};"
    assert not any(parola("Rossi", x) or parola("Mario", x) for x in f)


def test_varianti_ocr_con_cifre_e_parole_spezzate_stesso_finto():
    """Già coperto: «ROSSl», «Ross1», «Esp osito» prendono il finto della persona nota con lo stesso difetto."""
    s = sessione()
    f = _finti(s, ["L'avv. Giulia Esposito.", "ESPOSITO GIULIA", "Esp osito Giulia", "Sig.ra Giulia Esp0sito"])
    nome, cognome = f[0][len("L'avv. "):-1].split()
    assert f[1] == f"{cognome.upper()} {nome.upper()}"
    assert f[2].replace(" ", "", 1) == f"{cognome} {nome}"
    assert f[3].startswith(f"Sig.ra {nome} ") and "Esp" not in f[3]


@pytest.mark.parametrize("variante,attesa", [
    ("M.Rossi presente", "{i}.{c} presente"),
    ("firma: M.ROSSI", "firma: {i}.{C}"),
    ("Firmato M.Rossi.", "Firmato {i}.{c}."),
    ("allegato M.Rossi.pdf", "allegato {i}.{c}.pdf"),
])
def test_iniziale_attaccata_al_cognome_noto(variante, attesa):
    """«M.Rossi»: l'iniziale diventava finta ma il cognome vero restava in chiaro («F.Rossi»), poi tutto finiva in un
    segnaposto. Ora è «F.Ferrandi», come «M. Rossi» → «F. Ferrandi»."""
    s = sessione()
    nome, cognome = giro(s, "Il sig. Mario Rossi ha firmato.").split()[2:4]
    f = giro(s, variante)
    assert f == attesa.format(i=nome[0], c=cognome, C=cognome.upper())
    assert "Rossi" not in f and "ROSSI" not in f


def test_iniziale_attaccata_non_tocca_indirizzi_ne_citta():
    """Dopo un punto vale solo il cognome noto con l'iniziale maiuscola davanti: gli indirizzi e-mail e le città
    note restano alle loro regole."""
    s = sessione()
    giro(s, "Il sig. Mario Rossi abita a Roma.")
    f = giro(s, "Scrivere a mario.rossi@studio.it entro il 3.")
    assert "rossi" not in f.lower()
    assert giro(s, "Rif. M.Roma") == "Rif. M.Roma"
    assert giro(s, "vedi www.rossi") == "vedi www.rossi"


@pytest.mark.parametrize("variante", ["Il sig. Ross i ha letto.", "Ross i Mario", "Mario Ross i", "ROSS I MARIO"])
def test_ultima_lettera_staccata_dal_cognome_noto(variante):
    """«Ross i Mario» (OCR): la lettera finale staccata. Prima «Ross» diventava un nome nuovo e la «i» restava; ora
    è il cognome noto con lo stesso difetto: «Ferrand i Fausto»."""
    s = sessione()
    nome, cognome = giro(s, "Il sig. Mario Rossi ha firmato.").split()[2:4]
    f = giro(s, variante)
    rotto = cognome[:-1] + " " + cognome[-1]
    attesa = (variante.replace("Ross i", rotto).replace("ROSS I", rotto.upper())
              .replace("Mario", nome).replace("MARIO", nome.upper()))
    assert f == attesa
    assert not parola("Ross", f)


def test_lettera_staccata_senza_persona_nota_resta():
    """Senza una persona nota «Rossi» la regola non tocca nulla: «Casa e Bott e» restano parole."""
    s = sessione()
    for t in ("La casa e la bott e il vino.", "Il Po e il Tevere."):
        assert giro(s, t) == t


def test_accento_diverso_torna_esatto_e_non_resta_in_chiaro():
    """Limite noto: «Niccolò» e «Niccolo», «Bertè» e «BERTE'» hanno la stessa chiave nella mappa (senza accenti) e lo
    stesso finto non saprebbe ridare a ciascuno il suo accento. Quella occorrenza va in un segnaposto: il ripristino
    resta esatto e la scritta vera non esce."""
    s = sessione()
    giro(s, "Il sig. Niccolò Bianchi e il sig. Luca Bertè hanno firmato.")
    for t in ("Il sig. Niccolo Bianchi", "Il sig. Niccolo' Bianchi", "Il sig. Luca Berte'", "BERTÈ LUCA"):
        f = s.pseudonimizza(t).testo
        assert s.ripristina(f).testo == t
        assert "Niccol" not in f and "Bert" not in f.title() and "Bianchi" not in f

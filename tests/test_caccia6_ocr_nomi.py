"""Nomi di persona rovinati dalla scansione o dall'impaginazione (cifre al posto di lettere, parole spezzate da uno
spazio o dal trattino di fine riga, lettere spaziate dei PDF) e campi «Cognome»/«Nome» di un modulo reso testo, con la
configurazione di chi passa molti documenti nella stessa sessione: la persona si sostituisce per intero anche la prima
volta che compare, il difetto di lettura resta nel finto e il ripristino ridà il testo esatto. Tutti i dati sono
inventati."""
from __future__ import annotations

import re

from test_caccia_contabile import giro, parola, sessione


def test_nome_con_cifra_ocr_sostituito_anche_la_prima_volta():
    """«Sig. Mari0 Rossi»: lo zero al posto della «o» lasciava vera tutta la persona; «Sig. Mario R0ssi» cambiava solo
    il nome. Funzionava solo se la persona era già nota con la grafia pulita."""
    f = giro(sessione(), "Sig. Mari0 Rossi")
    assert not parola("Mari0", f) and not parola("Rossi", f) and f.startswith("Sig. ")
    f = giro(sessione(), "Sig. Mario R0ssi")
    assert not parola("Mario", f) and not parola("R0ssi", f)
    f = giro(sessione(), "MEMOLI SlMONA nata a SALERNO")
    assert not parola("MEMOLI", f) and not parola("SlMONA", f)


def test_parole_con_cifre_che_non_sono_nomi_restano():
    """Accanto a un nome riletto, i codici con cifre e le parole comuni restano come sono."""
    f = giro(sessione(), "Sig. Mari0 Rossi, modulo M0D1 consegnato in Sala 1.")
    assert not parola("Mari0", f) and not parola("Rossi", f)
    assert "modulo M0D1 consegnato in Sala 1." in f


def test_nome_spezzato_da_uno_spazio_sostituito_per_intero():
    """«il sig. Gen naro Esposito»: il primo pezzo diventava il nome finto e «naro» ed «Esposito» restavano veri."""
    f = giro(sessione(), "il sig. Gen naro Esposito, nato a Napoli")
    for w in ("Gen", "naro", "Esposito"):
        assert not parola(w, f), w
    assert f.startswith("il sig. ") and ", nato a " in f
    f = giro(sessione(), "dr. Fran cesco Neri")
    for w in ("Fran", "cesco", "Neri"):
        assert not parola(w, f), w


def test_parole_staccate_che_non_formano_un_nome_restano():
    """«Per la», «Ma rio» (parole comuni davanti) non si ricompongono in un nome: la frase resta identica."""
    t = "Per la causa Ma rio non ha deciso nulla."
    assert giro(sessione(), t) == t


def test_nome_sillabato_a_fine_riga_sostituito_per_intero():
    """«la sig.ra Lu-\\ncia Barbieri»: un cognome finto prendeva il posto di «Lu» e il cognome vero restava;
    «Lucia Bar-\\nbieri» restava tutto vero. Il trattino e l'a capo restano nel finto."""
    f = giro(sessione(), "la sig.ra Lu-\ncia Barbieri")
    assert "Barbieri" not in f and not re.search(r"(?<!\w)Lu-\ncia", f)
    assert re.fullmatch(r"la sig\.ra \w+-\n\w+ \w+", f), f
    f = giro(sessione(), "Lucia Bar-\nbieri si è costituita.")
    assert not parola("Lucia", f) and "Bar-\nbieri" not in f
    assert re.fullmatch(r"\w+ \w+-\n\w+ si è costituita\.", f), f


def test_nome_a_lettere_spaziate_sostituito_con_la_stessa_spaziatura():
    """«S I M O N A   M E M O L I» (intestazioni dei PDF) restava identico; «M E M O L I  Simona» cambiava solo il
    nome. Il finto è scritto con la stessa spaziatura."""
    f = giro(sessione(), "S I M O N A   M E M O L I")
    assert "S I M O N A" not in f and "M E M O L I" not in f
    assert re.fullmatch(r"(?:[A-Z] )+[A-Z]   (?:[A-Z] )+[A-Z]", f), f
    f = giro(sessione(), "Ricorrente: M E M O L I  Simona")
    assert "M E M O L I" not in f and "Simona" not in f and f.startswith("Ricorrente: ")
    f = giro(sessione(), "G E N N A R O  E S P O S I T O nato a Napoli")
    assert "G E N N A R O" not in f and "E S P O S I T O" not in f


def test_intestazione_a_lettere_spaziate_senza_persona_resta():
    t = "T R I B U N A L E   D I   S A L E R N O\nS E N T E N Z A"
    assert giro(sessione(), t) == t


def test_campi_cognome_e_nome_di_un_modulo():
    """«Cognome Barbieri Nome Lucia»: il cognome dopo l'etichetta senza i due punti restava vero; anche con le
    etichette in ordine inverso, in maiuscolo o una per riga."""
    for t in ("Cognome Barbieri Nome Lucia", "Nome: Gennaro Cognome: Pappalardo",
              "COGNOME BARBIERI NOME LUCIA RESIDENTE IN VIA ROMA", "Cognome\nBarbieri\nNome\nLucia"):
        f = giro(sessione(), t)
        for w in ("Barbieri", "Lucia", "Gennaro", "Pappalardo"):
            assert not parola(w, f), (t, f)
        assert re.search(r"(?i)cognome", f) and re.search(r"(?i)(?<![\w])nome", f), f


def test_intestazione_cognome_nome_senza_valori_resta():
    t = "Cognome Nome Data di nascita Luogo di nascita"
    assert giro(sessione(), t) == t


def test_campi_cognome_e_nome_con_due_nomi_di_battesimo():
    """«COGNOME: OKAFOR\n  NOME: CHINEDU EMMANUEL»: i due campi letti insieme prendevano solo il primo nome e il
    secondo («EMMANUEL») restava vero accanto al nome finto."""
    for t, veri in (("Lavoratore\n  COGNOME: OKAFOR\n  NOME: CHINEDU EMMANUEL\n", ("OKAFOR", "CHINEDU", "EMMANUEL")),
                    ("Cognome: Barbieri Nome: Lucia Maria\n", ("Barbieri", "Lucia", "Maria"))):
        f = giro(sessione(), t)
        for w in veri:
            assert not parola(w, f), (w, f)
        assert re.search(r"(?i)cognome", f) and re.search(r"(?i)(?<![\w])nome", f), f

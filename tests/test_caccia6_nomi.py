"""Cognomi che sono anche città, mesi o saluti, cognomi scritti davanti al nome, elenchi «Cognome, Nome», parti di una
causa, nomi di quattro parole, apostrofi con lo spazio o curvi e genere negli elenchi dei presenti, con la
configurazione di chi passa molti documenti nella stessa sessione: la persona si sostituisce per intero e con lo stesso
finto in tutte le sue menzioni, il genere del finto segue quello del testo, le etichette e le parole restano e il
ripristino ridà il testo esatto. Tutti i dati sono inventati."""
from __future__ import annotations

from test_caccia_contabile import giro, parola, sessione


def test_cognome_citta_davanti_al_nome_o_dopo_un_titolo():
    """«Ferrara Antonio ha telefonato. Il sig. Ferrara…»: il cognome che è anche un capoluogo restava vero."""
    f = giro(sessione(), "Ferrara Antonio ha telefonato. Il sig. Ferrara ha poi scritto.")
    assert not parola("Ferrara", f) and not parola("Antonio", f)
    assert " ha telefonato. Il sig. " in f and " ha poi scritto." in f
    for t in ("È comparso l'avv. Messina.", "Firma la sig.ra Ferrara.", "Presente l'AVV. FERRARA."):
        f = giro(sessione(), t)
        assert not parola("Messina", f) and not parola("Ferrara", f), f


def test_cognome_citta_resta_citta_senza_persona():
    """Senza titolo né nome accanto la città resta: «nato a Ferrara», «Tribunale di Messina»."""
    f = giro(sessione(), "Il sig. Paolo Neri, nato a Ferrara, ricorre al Tribunale di Messina.")
    assert ", nato a " in f and " ricorre al Tribunale di " in f and not parola("Neri", f)


def test_elenco_cognome_virgola_nome():
    """«Destinatari: Rossi, Mario; Verdi, Anna»: i nomi diventavano finti, i cognomi restavano veri."""
    f = giro(sessione(), "Destinatari: Rossi, Mario; Verdi, Anna")
    for w in ("Rossi", "Mario", "Verdi", "Anna"):
        assert not parola(w, f), w
    assert f.startswith("Destinatari: ") and "; " in f
    f = giro(sessione(), "Rossi, Mario")
    assert not parola("Rossi", f) and not parola("Mario", f)
    f = giro(sessione(), "A: Bianchi Luca; Esposito, Gennaro")
    for w in ("Bianchi", "Luca", "Esposito", "Gennaro"):
        assert not parola(w, f), w


def test_parti_della_causa_con_c_barra():
    """«Nella causa Rossi c/ Bianchi»: le parti restavano vere (o solo una diventava finta)."""
    f = giro(sessione(), "Nella causa Rossi c/ Bianchi il giudice ha deciso.")
    assert not parola("Rossi", f) and not parola("Bianchi", f)
    assert f.startswith("Nella causa ") and " c/ " in f and f.endswith(" il giudice ha deciso.")
    f = giro(sessione(), "Sentenza n. 123/2024 nel procedimento Ferraioli c. Amendola.")
    assert not parola("Ferraioli", f) and not parola("Amendola", f) and "Sentenza n. 123/2024" in f
    f = giro(sessione(), "Nella causa Esposito c/ Ruggiero il giudice ha deciso.")
    assert not parola("Esposito", f) and not parola("Ruggiero", f)


def test_parti_della_causa_non_toccano_enti_e_leggi():
    """Le parole e gli enti attorno a «c/» restano: «conto c/ corrente», «INPS c/ Comune»."""
    f = giro(sessione(), "Versamento sul conto c/ corrente. Giudizio INPS c/ Comune di Roma.")
    assert "conto c/ corrente" in f and "INPS c/ Comune" in f


def test_nome_di_quattro_parole_e_doppio_cognome_davanti():
    """«Maria Grazia Esposito Abate», «Russo Spena Paolo»: una parola della persona restava vera."""
    f = giro(sessione(), "Maria Grazia Esposito Abate ha firmato.")
    for w in ("Maria", "Grazia", "Esposito", "Abate"):
        assert not parola(w, f), w
    assert f.endswith(" ha firmato.")
    f = giro(sessione(), "Russo Spena Paolo ha firmato.")
    for w in ("Russo", "Spena", "Paolo"):
        assert not parola(w, f), w


def test_cognome_a_fine_riga_non_rovina_l_etichetta_dopo():
    """«Mario Rossi↵P. IVA …»: la «P.» della riga dopo era presa per l'iniziale del nome e diventava «A.»."""
    f = giro(sessione(), "Mario Rossi\nP. IVA 02987654320")
    assert f.splitlines()[1].startswith("P. IVA ") and not parola("Rossi", f)
    f = giro(sessione(), "Cliente: Anna Caruso\nN. ordine 4512")
    assert f.splitlines()[1].startswith("N. ordine ")
    f = giro(sessione(), "Luca Colombo\nS. Giorgio a Cremano")
    assert f.splitlines()[1].startswith("S. ")


def test_cognome_gentile_sostituito_accanto_al_nome():
    """«Il sig. Marco Gentile. Gentile ha firmato.», «GENTILE ANNA»: cambiava solo il nome, il cognome restava."""
    f = giro(sessione(), "Il sig. Marco Gentile. Gentile ha firmato.")
    assert not parola("Gentile", f) and not parola("Marco", f)
    f = giro(sessione(), "GENTILE ANNA, nata a Bari.")
    assert not parola("GENTILE", f) and not parola("ANNA", f)
    f = giro(sessione(), "Il sig. Gentile ha firmato.")
    assert not parola("Gentile", f)


def test_gentile_saluto_resta():
    """Il saluto resta: «Gentile Mario,», «Gentile sig. Rossi», «Gentile cliente»."""
    f = giro(sessione(), "Gentile Mario, ti scrivo. Gentile sig. Rossi, la ringrazio. Gentile cliente, grazie.")
    assert f.startswith("Gentile ") and "Gentile sig. " in f and "Gentile cliente" in f


def test_cognome_citta_in_maiuscolo_davanti_al_nome():
    """«FERRARA ROSA, nata a Lecce.», «MESSINA ANNA», «Egr. avv. Ferrara,»: la persona restava vera."""
    f = giro(sessione(), "FERRARA ROSA, nata a Lecce.")
    assert not parola("FERRARA", f) and not parola("ROSA", f) and ", nata a " in f
    f = giro(sessione(), "MESSINA ANNA, nata a Bari")
    assert not parola("MESSINA", f) and not parola("ANNA", f)
    f = giro(sessione(), "Ferrara Marco ha pagato.")
    assert not parola("Ferrara", f) and not parola("Marco", f)
    f = giro(sessione(), "Egr. avv. Ferrara, le scrivo.")
    assert not parola("Ferrara", f)


def test_cognome_che_e_un_mese_o_un_giorno():
    """«Il sig. Antonio Agosto … Agosto ha firmato.», «Il sig. Antonio Maggio. Maggio ha firmato.»: restava vero."""
    f = giro(sessione(), "Il sig. Antonio Agosto, nato a Bari. Agosto ha firmato.")
    assert not parola("Agosto", f) and not parola("Antonio", f)
    f = giro(sessione(), "Il sig. Antonio Maggio. Maggio ha firmato.")
    assert not parola("Maggio", f)
    f = giro(sessione(), "Il sig. Dino Maggio ha pagato.")
    assert not parola("Maggio", f) and not parola("Dino", f)
    f = giro(sessione(), "AGOSTO ANTONIO, nato a Bari.")
    assert not parola("AGOSTO", f) and not parola("ANTONIO", f)


def test_mesi_e_giorni_restano_nelle_date():
    """Il mese di una data resta anche se la stessa parola è il cognome di qualcuno nel testo."""
    s = sessione()
    f = giro(s, "Il sig. Antonio Agosto ha pagato il 3 agosto 2024. Il 12 Agosto 2024 ha firmato. Maggio è caldo.")
    assert "il 3 agosto 2024" in f and "Il 12 Agosto 2024" in f and "Maggio è caldo." in f


def test_cognome_nome_con_cognome_che_e_un_nome_maschile():
    """«Ricci Maria, nata a Roma.»: Ricci diventava un nome maschile e Maria un cognome per tutta la sessione."""
    s = sessione()
    f = giro(s, "Ricci Maria, nata a Roma. La sig.ra Maria Bianchi ha firmato.")
    assert not parola("Ricci", f) and not parola("Maria", f) and not parola("Bianchi", f)
    nome_finto = f.split("La sig.ra ")[1].split()[0]
    assert f.split()[1].rstrip(",") == nome_finto  # Maria è il nome in tutte e due le menzioni
    from sosia.riconoscitori import genere_nome
    assert genere_nome(nome_finto) == "F", f
    assert genere_nome(f.split()[0]) is None, f  # al posto di Ricci c'è un cognome, non un nome di battesimo


def test_genere_del_titolo_subito_prima_negli_elenchi():
    """«La sig.ra Anna Bianchi e il sig. Luigi Verdi»: Luigi diventava un nome femminile."""
    from sosia.riconoscitori import genere_nome
    f = giro(sessione(), "La sig.ra Anna Bianchi e il sig. Luigi Verdi firmano.")
    nome = f.split(" e il sig. ")[1].split()[0]
    assert genere_nome(nome) != "F", f
    assert not parola("Luigi", f) and not parola("Verdi", f)


def test_apostrofo_seguito_da_spazio():
    """«La sig.ra Carmela D' Angelo»: si sostituiva solo il nome."""
    f = giro(sessione(), "La sig.ra Carmela D' Angelo ha firmato.")
    assert not parola("Carmela", f) and "Angelo" not in f and f.endswith(" ha firmato.")
    f = giro(sessione(), "Il sig. Luca D' Amico ha firmato.")
    assert "Amico" not in f and not parola("Luca", f)

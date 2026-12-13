"""Tabelle, file CSV e righe di rubrica (virgola, punto e virgola, barra verticale, tabulazione), indirizzi con il
prefisso abbreviato e riferimenti di documento con l'anno, con la configurazione di chi passa molti documenti nella
stessa sessione: i dati personali nelle celle si sostituiscono, le celle e i separatori restano come nell'originale,
i riferimenti di documento restano identici e il ripristino ridà il testo esatto. Tutti i dati sono inventati."""
from __future__ import annotations

import re

from test_caccia_contabile import giro, parola, sessione


def test_email_in_un_csv_con_la_virgola_non_si_mangia_le_celle_prima():
    """«Esposito,carmela.esposito@pec.it»: la virgola del CSV era presa per un punto sbagliato dentro l'indirizzo, le
    celle prima finivano nell'email e la riga intera diventava un segnaposto ⟦S…⟧."""
    for t, celle in (("Esposito,carmela.esposito@pec.it", 2), ("1,Carmela,Esposito,carmela.esposito@pec.it", 4),
                     ("Vittorio,Landolfi,vlandolfi@hotmail.com,3471239876", 4)):
        f = giro(sessione(), t)
        assert f.count(",") == t.count(",") and len(f.split(",")) == celle, f
        assert "carmela.esposito" not in f and "vlandolfi" not in f and "3471239876" not in f, f
        assert "@" in f, f


def test_indirizzo_e_cap_seguiti_da_una_tabulazione_tengono_le_colonne():
    """«Via Mazzini<TAB>102», «80121<TAB>Napoli»: la tabulazione valeva come uno spazio, l'indirizzo scavalcava la
    cella dopo e diventava un segnaposto ⟦S…⟧, oppure si mangiava la colonna del comune («Via Mazzini<TAB>Eboli» dava
    «Via del Gelso»); nell'intestazione «Via<TAB>Civico» la parola «Civico» era presa per il nome di una strada."""
    f = giro(sessione(), "Via Mazzini\t102")
    assert f.startswith("Via ") and f.endswith("\t102") and "Mazzini" not in f, f
    f = giro(sessione(), "80121\tNapoli")
    assert f.startswith("80121\t") and "Napoli" not in f, f
    f = giro(sessione(), "Via Mazzini\tEboli")
    assert f.count("\t") == 1 and f.startswith("Via ") and "Mazzini" not in f, f
    assert giro(sessione(), "Via\tCivico") == "Via\tCivico"
    f = giro(sessione(), "Indirizzo\tCAP\tComune\nVia Mazzini 12\t80121\tNapoli\n")
    assert f.count("\t") == 4 and "Mazzini" not in f and "Napoli" not in f, f


def test_rubrica_lunga_in_tempo_proporzionale_alle_righe():
    """Una rubrica di qualche centinaio di righe (CSV con le email, tabella a tabulazioni con CAP e città) richiedeva
    minuti: ogni riga finiva in un segnaposto e il controllo del ritorno confrontava tutto il blocco di righe diverse
    carattere per carattere. Margini larghi: deve fallire solo se torna un andamento quadratico."""
    import time
    for riga in (lambda i: f"Rossi,mario.rossi{i}@gmail.com\n", lambda i: f"Via Roma {i}\t{80100 + i}\tNapoli\n"):
        t = "".join(riga(i) for i in range(400))
        a = time.perf_counter()
        f = giro(sessione(), t)
        assert time.perf_counter() - a < 20, time.perf_counter() - a
        assert f.count("\n") == 400 and "mario.rossi1@" not in f


def test_differenze_su_molte_righe_alterate_restano_veloci_e_precise():
    """Il confronto fra il testo vero e quello tornato, quando quasi ogni riga è alterata, guardava tutto il blocco
    carattere per carattere (tempo quadratico): ora riga con riga, con gli stessi punti alterati."""
    import difflib
    import time

    from sosia.sessione import _differenze
    vero = "".join(f"Rossi,mario.rossi{i}@gmail.com,riga {i}\n" for i in range(3000))
    tornato = vero.replace("Rossi,", "Rosso,")
    a = time.perf_counter()
    rotti = _differenze(vero, tornato, difflib)
    assert time.perf_counter() - a < 5, time.perf_counter() - a
    inizi = [m.start() for m in re.finditer("Rossi,", vero)]
    assert len(inizi) == 3000
    for a in inizi:  # ogni «Rossi» alterato è coperto, e niente altro della riga
        assert any(x <= a + 4 < y for x, y in rotti), a
    assert all(y - x <= 3 for x, y in rotti), [vero[x:y] for x, y in rotti if y - x > 3][:5]


def test_tabelle_a_due_colonne_e_con_la_barra_senza_bordo_leggono_nome_e_cognome():
    """«Cognome;Nome» con una colonna sola per parte, «Nome,Cognome» e «Nome | Cognome | Tel» senza la barra iniziale:
    le colonne non erano lette e i nomi restavano veri (con la tabulazione invece funzionava)."""
    for t, veri in (("Cognome;Nome\nStanzione;Roberto\nGaldi;Anna\n", ("Stanzione", "Roberto", "Galdi", "Anna")),
                    ("Nome;Cognome\nMario;Rossi\n", ("Mario", "Rossi")),
                    ("Nome,Cognome\nRoberto,Stanzione\n", ("Roberto", "Stanzione")),
                    ("Nome | Cognome | Tel\nRoberto | Stanzione | 089223344\n", ("Roberto", "Stanzione", "089223344"))):
        f = giro(sessione(), t)
        assert f.split("\n")[0] == t.split("\n")[0], f
        for w in veri:
            assert not parola(w, f), (w, f)
        sep = ";" if ";" in t else "|" if "|" in t else ","
        assert [r.count(sep) for r in f.split("\n")] == [r.count(sep) for r in t.split("\n")], f


def test_prosa_con_una_virgola_dopo_nome_non_diventa_una_tabella():
    """Una riga di prosa con «nome» e una virgola non è l'intestazione di una tabella: le parole delle righe dopo
    restano come sono."""
    t = "Indicare nome, cognome e recapito del delegato.\nPagamento entro marzo, salvo proroga.\n"
    assert giro(sessione(), t) == t


def test_cognome_virgola_nome_cambia_anche_il_cognome():
    """«Rossi, Mario», «Bianchi, Anna»: la forma delle rubriche e di Outlook, con il cognome prima e la virgola. Si
    sostituiva solo il nome di battesimo, il cognome restava vero (e «Esposito, Carmela» restava intero)."""
    f = giro(sessione(), "Partecipanti: Rossi, Mario; Bianchi, Anna; Esposito, Carmela")
    for w in ("Rossi", "Mario", "Bianchi", "Anna", "Esposito", "Carmela"):
        assert not parola(w, f), (w, f)
    assert f.startswith("Partecipanti: ") and f.count(", ") == 3 and f.count("; ") == 2, f
    f = giro(sessione(), "Da: \"Bianchi, Anna\" <a.bianchi@libero.it>\nCiao, a domani.")
    assert not parola("Bianchi", f) and not parola("Anna", f), f
    s = sessione()
    f = giro(s, "Rossi, Mario")
    g = giro(s, "il sig. Mario Rossi")
    assert not parola("Rossi", f) and f.split(", ")[0] == g.split()[-1], (f, g)


def test_citta_o_parola_prima_della_virgola_non_diventa_un_cognome():
    """«Milano, Mario ha firmato», «Grazie, Anna»: davanti alla virgola c'è una città o una parola, non il cognome."""
    for t, resta in (("Grazie, Anna, a presto.", "Grazie, "), ("Sentenza, Marco ha letto.", "Sentenza, ")):
        f = giro(sessione(), t)
        assert f.startswith(resta), f
    s = sessione()
    citta = giro(s, "Residente a Milano.").split()[-1].rstrip(".")
    f = giro(s, "Milano, Mario ha firmato il contratto.")
    assert f.startswith(citta + ", "), (citta, f)


def test_piu_etichette_sulla_stessa_riga_separate_da_uno_spazio():
    """«Cognome: Galdi Nome: Anna Tel: …», «Nominativo: Galdi Anna Qualifica: impiegata»: si leggeva solo la prima
    etichetta, oppure l'etichetta dopo («Qualifica») diventava un pezzo del nome e il cognome vero restava."""
    for t, veri in (("Cognome: Galdi Nome: Anna Tel: 089223344", ("Galdi", "Anna", "089223344")),
                    ("Nome: Roberto Cognome: Stanzione", ("Roberto", "Stanzione")),
                    ("Nominativo: Galdi Anna Qualifica: impiegata", ("Galdi", "Anna"))):
        f = giro(sessione(), t)
        for w in veri:
            assert not parola(w, f), (w, f)
        etichette = re.findall(r"\b\w+:", t)
        assert re.findall(r"\b\w+:", f) == etichette, f


def test_nomi_in_celle_separate_da_punto_e_virgola_virgola_o_barra():
    """«STANZIONE FELICE;8;6», «| STANZIONE FELICE | 8 |», «Esposito,Carmela,089221133»: senza un'intestazione di
    persona i nomi restavano veri, mentre separati da una tabulazione si sostituivano."""
    for t, veri in (("STANZIONE FELICE;8;6", ("STANZIONE", "FELICE")), ("STANZIONE FELICE,8,6", ("STANZIONE", "FELICE")),
                    ("| STANZIONE FELICE | 8 |", ("STANZIONE", "FELICE")),
                    ("Dipendente;Lun\nSTANZIONE FELICE;8\n", ("STANZIONE", "FELICE")),
                    ("Esposito,Carmela,089221133", ("Esposito", "Carmela")),
                    ("1;Esposito;Carmela;089221133", ("Esposito", "Carmela")),
                    ('"Rossi","Mario","333 1234567"', ("Rossi", "Mario"))):
        f = giro(sessione(), t)
        for w in veri:
            assert not parola(w, f), (w, f)
        for sep in ";,|\"\n":
            assert f.count(sep) == t.count(sep), (sep, f)
    for t in ("STANZIONE FELICE;8;6", "| STANZIONE FELICE | 8 |"):
        assert giro(sessione(), t).endswith(t[t.index("FELICE") + 6:])  # i numeri delle altre celle restano


def test_righe_csv_col_punto_e_virgola_come_con_la_virgola():
    """«Bertolini;Giovanni;3331234567»: il punto e virgola dei CSV esportati in italiano non era un separatore di
    cella come la virgola o la tabulazione, e il nome (a volte anche il cognome) restava vero."""
    for t, veri in (("Bertolini;Giovanni;3331234567", ("Bertolini", "Giovanni", "3331234567")),
                    ("Greco;Paolo;3331234567", ("Greco", "Paolo")),
                    ('"Bertolini";"Giovanni";"3331234567"', ("Bertolini", "Giovanni")),
                    ("Greco|Paolo|CF", ("Greco", "Paolo"))):
        f = giro(sessione(), t)
        for w in veri:
            assert not parola(w, f), (w, f)
        assert [f.count(c) for c in ';|"'] == [t.count(c) for c in ';|"'], f


def test_righe_di_prosa_col_punto_e_virgola_restano():
    """Il punto e virgola della prosa e le righe di numeri non diventano celle con persone."""
    for t in ("Totale;12;34\nSaldo;56;78\n", "Si allegano: verbale; ricevuta; contratto.\n",
              "Codice;Descrizione;Prezzo\nA12;Vite zincata;0,30\n"):
        assert giro(sessione(), t) == t


def test_numero_di_fattura_o_pratica_con_l_anno_non_e_un_telefono():
    """«Fattura 0815512/2023», «Pratica n. 3331234/2024», «Rif. 333123/2024»: il numero con l'anno dopo la barra era
    preso per un telefono, e l'anno diventava un numero senza senso («0701815/9083»). Ora è trattato come gli altri
    riferimenti con l'anno («Fattura 815512/2023»): l'anno resta, il numero ha la stessa forma."""
    for t in ("Fattura 0815512/2023", "Pratica n. 3331234/2024", "Ns. rif. 3471234/2022", "Rif. 333123/2024",
              "Saldo fattura n. 0815512/2023 del 12/03/2023"):
        f = giro(sessione(), t)
        prima, _, dopo = t.partition("/")
        num = prima.split()[-1]
        assert f.startswith(prima[:-len(num)]) and f.endswith("/" + dopo), f
        assert re.fullmatch(r"\d{%d}" % len(num), f[len(prima) - len(num):len(prima)]), f


def test_telefono_con_la_barra_dopo_il_prefisso_resta_un_telefono():
    """«081/5512399», «Tel. 333/1234567»: la barra dopo il prefisso è dei telefoni, e il numero cambia."""
    for t, vero in (("Studio: 081/5512399", "5512399"), ("Tel. 333/1234567", "1234567"), ("cell. 3331234567", "1234567")):
        f = giro(sessione(), t)
        assert vero not in f and "/" in f if "/" in t else vero not in f, f


def test_prefissi_stradali_abbreviati():
    """«V.lo San Mandato 4», «Lgo Sbarra 14», «Vle», «Pza», «P.le», «Trav.»: l'indirizzo restava vero, la città dopo la
    virgola restava vera, oppure il prefisso veniva mangiato («Indirizzo: Lgo Sbarra 14» dava «Indirizzo: del Gelso
    42»). Il prefisso resta com'è scritto."""
    for t, pref in (("abita in V.lo San Mandato 4", "V.lo"), ("abita in V.lo Sbarra 14, Salerno", "V.lo"),
                    ("Indirizzo: Lgo Sbarra 14", "Lgo"), ("Indirizzo: Pzza Sbarra 14", "Pzza"),
                    ("Indirizzo: Vle Sbarra 14", "Vle"), ("Indirizzo: Pza Sbarra 14", "Pza"),
                    ("residente in P.le Sbarra 14", "P.le"), ("residente in Trav. Sbarra 14", "Trav."),
                    ("residente in L.go Sbarra 14", "L.go")):
        f = giro(sessione(), t)
        assert (" " + pref + " ") in f, f
        assert "Sbarra" not in f and "Mandato" not in f and "Salerno" not in f, f
    s = sessione()
    f = giro(s, "abita in V.lo Sbarra 14, Salerno")
    g = giro(s, "abita in Via Sbarra 14, Salerno")
    assert f.split(", ")[-1] == g.split(", ")[-1], (f, g)  # la stessa città finta che con «Via»


def test_mittenti_di_una_chat_con_i_due_punti_restano_persone():
    """«[21/10/2026, 07:50] Paolo Treccani: …»: i due punti dopo il mittente erano presi per l'etichetta della cella
    dopo, il cognome restava vero (anche «Hoxha Elira:» e poi «benvenuta Elira!»)."""
    t = ("[21/10/2026, 07:50] Paolo Treccani: l'ascensore e' guasto\n[22/10/2026, 12:10] Hoxha Elira: buongiorno\n"
         "[22/10/2026, 12:11] Franco: benvenuta Elira!\n[23/10/2026, 21:30] Gigi Mombelli: rumori\n")
    f = giro(sessione(), t)
    for w in ("Treccani", "Elira", "Mombelli", "Hoxha"):
        assert not parola(w, f), (w, f)

"""Contatti e codici scritti come escono dai PDF, dai fogli di calcolo e dalla scansione (spazi doppi, tabulazioni,
spazi unificatori, cifre lette male, maiuscole miste), con la configurazione di chi passa molti documenti nella
stessa sessione: il dato vero non resta in chiaro, il finto ha la stessa forma e il ripristino ridà il testo esatto.
Tutti i dati sono inventati."""
from __future__ import annotations

import re

from test_caccia_contabile import giro, sessione


def test_iban_carta_e_partita_iva_con_spazi_doppi_o_tabulazioni():
    """«IBAN: IT80  X030  6909 …», «Carta: 4532\t0151\t…», «P.IVA 029  8765  4320»: il testo estratto dai PDF e dai
    fogli di calcolo ha spazi doppi e tabulazioni tra i gruppi, e il codice restava vero."""
    t = "IBAN: IT80  X030  6909  6061  0000  0123  456"
    f = giro(sessione(), t)
    assert "0123  456" not in f and "6909  6061" not in f
    assert re.fullmatch(r"IBAN: IT\d\d  [A-Z]\d{3}  \d{4}  \d{4}  \d{4}  \d{4}  \d{3}", f), f
    f = giro(sessione(), "IBAN IT80 X030 6909  6061 0000 0123 456")
    assert "X030 6909" not in f and "0123 456" not in f
    f = giro(sessione(), "Carta: 4532\t0151\t1283\t0366")
    assert "1283" not in f and re.fullmatch(r"Carta: \d{4}\t\d{4}\t\d{4}\t\d{4}", f), f
    f = giro(sessione(), "Carta  4532  0151  1283  0366")
    assert "1283  0366" not in f
    f = giro(sessione(), "P.IVA 029  8765  4320")
    assert "8765" not in f and re.fullmatch(r"P\.IVA \d{3}  \d{4}  \d{4}", f), f


def test_numeri_in_colonne_separate_da_tabulazioni_restano():
    """Importi e quantità di un foglio di calcolo in colonne separate da tabulazioni non sono una carta di credito,
    anche quando le cifre messe in fila passerebbero il controllo."""
    for t in ("Totale\t4532\t0151\t1283\t0366", "Pezzi  3000  1500  2000  1200  1000"):
        assert giro(sessione(), t) == t


def test_iban_e_carta_con_spazi_unificatori_hanno_un_finto():
    """Spazi unificatori (testo copiato da Word o da un PDF) tra i gruppi: l'IBAN e la carta diventavano un
    segnaposto ⟦S…⟧ invece di un finto con gli stessi spazi."""
    nb = "\u00a0"
    t = "IBAN IT80" + nb + "X030" + nb + "6909" + nb + "6061" + nb + "0000" + nb + "0123" + nb + "456"
    f = giro(sessione(), t)
    assert "6909" + nb + "6061" not in f and f.count(nb) == 6
    t = "Carta 4532" + nb + "0151" + nb + "1283" + nb + "0366"
    f = giro(sessione(), t)
    assert "1283" not in f and f.count(nb) == 3
    t = "Carta 4532\u202f0151\u202f1283\u202f0366"
    f = giro(sessione(), t)
    assert "1283" not in f and f.count("\u202f") == 3


def test_telefono_con_la_o_nel_prefisso_sostituito_per_intero():
    """«Tel. O89 223344»: la «O» letta dall'OCR al posto dello zero del prefisso lasciava vero il numero;
    «Tel. O89.22.33.44» diventava «Tel. O⟦S1⟧». Il finto ha gli stessi gruppi e il ripristino ridà la «O»."""
    for t, forma in (("Tel. O89 223344", r"Tel\. \d{3} \d{6}"), ("Tel/Fax O89 22 33 44", r"Tel/Fax \d{3} \d\d \d\d \d\d"),
                     ("Tel. O89.223344", r"Tel\. \d{3}\.\d{6}"), ("Tel. O89.22.33.44", r"Tel\. \d{3}\.\d\d\.\d\d\.\d\d")):
        f = giro(sessione(), t)
        assert "223344" not in f and "22 33 44" not in f and "22.33.44" not in f, f
        assert re.fullmatch(forma, f), f


def test_parole_con_la_o_dopo_tel_restano():
    """Dopo «tel.» una parola che comincia con la «O» non è un numero."""
    t = "Tel. Ottimo servizio, Fax OK"
    assert giro(sessione(), t) == t


def test_email_con_maiuscole_miste_ha_un_finto_che_torna():
    """«Mario.Rossi@gmail.com», «mario.rossi@tiscaIi.it» (la «I» dell'OCR al posto della «l»), «marioRossi@…»: le
    email con maiuscole miste diventavano sempre un segnaposto ⟦S…⟧. Ora il finto ha le maiuscole negli stessi pezzi."""
    f = giro(sessione(), "posta: Mario.Rossi@gmail.com")
    assert "Mario" not in f and "Rossi" not in f
    assert re.fullmatch(r"posta: [A-Z][a-z]+\.[A-Z][a-z]+@gmail\.com", f), f
    for t in ("scrivere a mario.rossi@tiscaIi.it", "contatto marioRossi@libero.it", "mail laura.castaIdi@tiscali.it"):
        f = giro(sessione(), t)
        assert t.split()[-1] not in f and "@" in f, f


def test_stessa_email_in_forme_diverse_nello_stesso_testo():
    """La stessa email scritta in minuscolo, in maiuscolo e con le iniziali maiuscole: ciascuna forma torna com'era."""
    t = "Scrivere a Mario.Rossi@gmail.com (anche mario.rossi@gmail.com o MARIO.ROSSI@GMAIL.COM)."
    f = giro(sessione(), t)
    assert "rossi" not in f.lower()


def test_codice_fiscale_spezzato_e_letto_male_dall_ocr_sostituito_per_intero():
    """«Barbieri Lucia BRBLCU90E41 F2O5G»: lo spazio fra i gruppi e la «O» al posto dello zero insieme lasciavano vero
    l'ultimo gruppo (il Comune di nascita) e la prima parte finta non corrispondeva al nome finto."""
    f = giro(sessione(), "Barbieri Lucia BRBLCU90E41 F2O5G")
    assert "F2O5G" not in f and "Barbieri" not in f
    m = re.fullmatch(r"(\w+) (\w+) ([A-Z]{6}\d\d[A-Z]\d\d) ([A-Z]\d{3}[A-Z])", f)
    assert m, f
    pulito = sessione().pseudonimizza("Barbieri Lucia BRBLCU90E41F2O5G").testo  # la stessa lettura senza lo spazio
    assert f.replace(" " + m.group(4), m.group(4)) == pulito


def test_tessera_sanitaria_e_carta_d_identita_a_gruppi_sostituite_per_intero():
    """«Tessera sanitaria 80380 00000 12345 67890»: cambiava solo il primo gruppo (e il prefisso 80380 si perdeva),
    le cifre personali restavano vere; scritta a gruppi più corti restava tutta vera, come «CIE n° CA 12345 AB»."""
    f = giro(sessione(), "Tessera sanitaria 80380 00000 12345 67890")
    assert "12345 67890" not in f and "00000 12345" not in f
    assert re.fullmatch(r"Tessera sanitaria 80380 \d{5} \d{5} \d{5}", f), f
    f = giro(sessione(), "Tessera sanitaria 80 380 000 00 1234 5678 90")
    assert "1234 5678 90" not in f and re.fullmatch(r"Tessera sanitaria 80 380 \d{3} \d\d \d{4} \d{4} \d\d", f), f
    f = giro(sessione(), "CIE n° CA 12345 AB")
    assert "12345" not in f and re.fullmatch(r"CIE n° C[A-Z] \d{5} [A-Z]{2}", f), f


def test_sigle_e_numeri_a_gruppi_senza_etichetta_del_documento_restano():
    """Senza l'etichetta del documento una sigla con un numero a gruppi non è una carta d'identità."""
    t = "Spedizione CA 12345 AB del lotto 80 380 pezzi"
    assert giro(sessione(), t) == t


def test_indirizzo_mac_sostituito_e_l_etichetta_resta():
    """«Indirizzo MAC 00:1A:2B:3C:4D:5E» diventava «Indirizzo DEL GELSO 1:1A:…»: una via finta al posto di «MAC 00»
    e il MAC vero in chiaro. Ora l'etichetta resta e il MAC finto ha la stessa forma."""
    f = giro(sessione(), "Indirizzo MAC 00:1A:2B:3C:4D:5E")
    assert f.startswith("Indirizzo MAC ") and "1A:2B:3C:4D:5E" not in f
    assert re.fullmatch(r"Indirizzo MAC [0-9A-F]{2}(?::[0-9A-F]{2}){5}", f), f
    f = giro(sessione(), "scheda di rete mac 3c-a9-f4-12-7b-e0 collegata")
    assert "3c-a9-f4-12-7b-e0" not in f and re.fullmatch(r"scheda di rete mac [0-9a-f]{2}(?:-[0-9a-f]{2}){5} collegata", f), f


def test_indirizzo_ipv6_sostituito_con_uno_della_stessa_forma():
    """«Accesso da 2001:0db8:0000:0000:0000:ff00:0042:8329» restava vero; nelle forme abbreviate («fe80::…») ne
    veniva rovinato a caso un solo gruppo."""
    for t in ("Accesso da 2001:0db8:0000:0000:0000:ff00:0042:8329", "Accesso da 2001:db8:85a3::8a2e:370:7334 alle 10:22:01",
              "link fe80::1ff:fe23:4567:890a"):
        f = giro(sessione(), t)
        ip = t.split()[2] if t.startswith("Accesso") else t.split()[1]
        assert ip not in f, f
        nuovo = f.split()[2] if t.startswith("Accesso") else f.split()[1]
        assert re.sub(r"[0-9a-f]", "x", nuovo) == re.sub(r"[0-9a-f]", "x", ip), f
    assert giro(sessione(), "ore 10:22:01, std::cout e la classe a::b").endswith("std::cout e la classe a::b")


def test_numeri_esteri_a_gruppi_sostituiti_con_lo_stesso_prefisso():
    """«+41 79 555 12 34» in una cella, «+33 6 12 34 56 78», «+40 721 234 567» restavano veri; «Cell. +41 79 555 12 34»
    diventava un segnaposto ⟦S…⟧. Il finto tiene il prefisso del paese e gli stessi gruppi."""
    f = giro(sessione(), "Nome\tTelefono\nHans Müller\t+41 79 555 12 34\n")
    assert "555 12 34" not in f and re.search(r"\t\+41 \d\d \d{3} \d\d \d\d\n$", f), f
    for t in ("Cell. +41 79 555 12 34", "Tel. +41 91 123 45 67", "chiamare il +33 6 12 34 56 78 o il +40 721 234 567",
              "Ufficio di Parigi +33 1 42 68 53 00"):
        f = giro(sessione(), t)
        for g in re.findall(r"\+\d+(?: \d+)+", t):
            assert g not in f, f
            assert re.search(re.escape(g.split()[0]) + "".join(rf" \d{{{len(x)}}}" for x in g.split()[1:]), f), f


def test_importi_con_il_segno_piu_restano():
    """Una variazione con il segno più e i gruppi delle migliaia non è un numero di telefono estero."""
    t = "Variazione +150 000 000 euro, scostamento +12 345 678 unità"
    assert giro(sessione(), t) == t


def test_codice_fiscale_email_e_ip_dentro_un_url_non_restano_veri():
    """«https://servizi.esempio.it/pratica?cf=BRTGNN75M12F839I»: l'URL restava identico, con il codice fiscale vero;
    così le email nei parametri e gli indirizzi IP al posto del nome del sito. Ora il dato dentro l'URL ha un finto
    e l'URL intero torna identico."""
    for t, vero in (("https://servizi.esempio.it/pratica?cf=BRTGNN75M12F839I", "BRTGNN75M12F839I"),
                    ("https://esempio.it/x?email=lucia.ferrari@gmail.com&lang=it", "lucia.ferrari"),
                    ("Pannello su http://93.41.207.18:8080/admin", "93.41.207.18")):
        f = giro(sessione(), t)
        assert vero not in f, f
        assert re.match(r"(?:Pannello su )?https?://", f), f
    f = giro(sessione(), "https://servizi.esempio.it/pratica?cf=BRTGNN75M12F839I")
    assert re.fullmatch(r"https://servizi\.esempio\.it/pratica\?cf=[A-Z]{6}\d\d[A-Z]\d\d[A-Z]\d{3}[A-Z]", f), f


def test_url_senza_dati_personali_resta_identico():
    t = "Il modulo è su https://www.agenziaentrate.gov.it/portale/modello-f24?lang=it&anno=2024"
    assert giro(sessione(), t) == t


def test_username_e_profili_social_sostituiti():
    """«accede con username gbertolini75 e con l'utenza giovanni.bertolini»: il primo restava vero e nel secondo cambiava
    solo il nome, col cognome vero accanto a quello finto. Restavano veri anche «Username: lferrari82», «Login:
    gbertolini», «Telegram @gbertolini», «Skype: giovanni.bertolini75»."""
    t = "Il sig. Giovanni Bertolini accede con username gbertolini75 e con l'utenza giovanni.bertolini."
    f = giro(sessione(), t)
    assert "bertolini" not in f.lower() and "giovanni" not in f.lower(), f
    assert re.fullmatch(r"Il sig\. \w+ \w+ accede con username \w+75 e con l'utenza [a-z]+\.[a-z]+\.", f), f
    for t, vero in (("Username: lferrari82", "lferrari82"), ("Login: gbertolini", "gbertolini"),
                    ("User ID: gbertolini75", "gbertolini75"), ("SPID: utente gbertolini75", "gbertolini75"),
                    ("Telegram @gbertolini", "gbertolini"), ("account Instagram @giovanni.bertolini75", "bertolini"),
                    ("Skype: giovanni.bertolini75", "bertolini")):
        f = giro(sessione(), t)
        assert vero not in f, f
        assert f.split()[0] == t.split()[0], f


def test_parole_dopo_login_e_utente_restano():
    """Dopo «login», «utente», «account» una parola comune, una data o un numero non sono un nome utente."""
    for t in ("Login: effettuato con successo alle 10:22", "l'utente ha chiesto il rimborso", "account 2024 chiuso",
              "Username: obbligatorio", "il decorator @property e la regola @media", "user agent Mozilla/5.0"):
        assert giro(sessione(), t) == t, t

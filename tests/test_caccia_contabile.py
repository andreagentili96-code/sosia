"""Documenti contabili e bancari (estratti conto, contabili di bonifico, F24, fatture elettroniche, fogli Excel resi
testo) con la configurazione di chi passa migliaia di documenti nella stessa sessione: i dati personali nelle causali e
nelle celle si sostituiscono sempre e in modo coerente; importi, numeri di fattura e parole delle causali restano
identici; il ripristino ridà il testo esatto. Tutti i dati sono inventati."""
from __future__ import annotations

import re

from sosia import Configurazione, Sessione

RIFERIMENTO_DI_LEGGE = (
    r"(?i)\b(?:d\.?\s?lgs\.?|d\.?\s?l\.?|d\.?\s?p\.?\s?r\.?|d\.?\s?p\.?\s?c\.?\s?m\.?|d\.?\s?m\.?|l\.?\s?r\.?|l\.|"
    r"legge(?:\s+regionale)?|decreto(?:\s+legislativo|[- ]legge|\s+ministeriale)?|regolamento\s+\(?UE\)?)"
    r"\s*(?:n\.?\s*)?\d{1,4}\s*(?:/|\s+del\s+(?:\d{1,2}[./]\d{1,2}[./])?)\s*\d{2,4}\b")


def sessione(**kw) -> Sessione:
    cfg = dict(seme=7, date="nascita", fuga_sensibili=True, aziende=False, sanitari="segnala", atti_pubblici=True,
               intoccabili=("Villa dei Fiori",),
               schemi_intoccabili=(r"\[fonte:[^\]\n]*\]", r"\[\[pagina \d+\]\]", RIFERIMENTO_DI_LEGGE))
    cfg.update(kw)
    return Sessione(Configurazione(**cfg))


def giro(s: Sessione, testo: str) -> str:
    finto = s.pseudonimizza(testo).testo
    assert s.ripristina(finto).testo == testo
    assert "⟦S" not in finto
    return finto


def parola(w: str, testo: str) -> bool:
    return re.search(rf"(?<![\w']){re.escape(w)}(?![\w'])", testo, re.I) is not None


def test_sigle_bancarie_dopo_il_nome_non_sono_cognomi():
    """«BONIFICO SEPA DA BARBIERI ANNA CAUS: …», «SOCIO PETRONE MARIA CF …»: la sigla dopo il nome diventava il
    cognome finto e il cognome vero davanti restava in chiaro."""
    s = sessione()
    f = giro(s, "BONIFICO SEPA DA BARBIERI ANNA CAUS: SALDO FATT. 12/2023\n"
                "RIMBORSO FINANZIAMENTO SOCIO PETRONE MARIA CF PTRMRA88D44F912Z\n"
                "BONIFICO SEPA DA CIRILLO CARMINE RIF: ACCONTO\n")
    for w in ("BARBIERI", "ANNA", "PETRONE", "MARIA", "PTRMRA88D44F912Z", "CIRILLO", "CARMINE"):
        assert not parola(w, f), w
    for w in ("CAUS:", "SALDO FATT. 12/2023", " CF ", "RIF: ACCONTO"):
        assert w in f, w


def test_a_favore_di_cognome_nome_stesso_finto():
    """«BONIFICO A FAVORE DI BARBIERI ANNA»: il «DI» è una preposizione, non un pezzo del cognome. Prima diventava
    «DI TOGNON» e la stessa persona aveva due cognomi finti nello stesso estratto conto."""
    s = sessione()
    f = giro(s, "BONIFICO A FAVORE DI BARBIERI ANNA\nBONIFICO SEPA DA BARBIERI ANNA\nBONIFICO A FAVORE DI DI MARTINO ANNA\n")
    righe = f.splitlines()
    assert righe[0].startswith("BONIFICO A FAVORE DI ") and righe[1].startswith("BONIFICO SEPA DA ")
    assert righe[0][len("BONIFICO A FAVORE DI "):] == righe[1][len("BONIFICO SEPA DA "):]
    assert "BARBIERI" not in f and "MARTINO" not in f


def test_cognome_che_e_una_citta_davanti_al_nome():
    """«BONIFICO A FAVORE DI FASANO PATRIZIA», «BON. DA BRUNO CIRO»: un cognome che è anche un comune, davanti a un
    nome di battesimo, è il cognome (prima restava vero o diventava una città finta)."""
    s = sessione()
    f = giro(s, "BONIFICO A FAVORE DI FASANO PATRIZIA FEDERICA\nBONIFICO SEPA DA FASANO PATRIZIA FEDERICA\n"
                "BON. DA BRUNO CIRO PER FATTURA\n")
    assert not parola("FASANO", f) and not parola("BRUNO", f) and not parola("PATRIZIA", f)
    r = f.splitlines()
    assert r[0][len("BONIFICO A FAVORE DI "):] == r[1][len("BONIFICO SEPA DA "):]


def test_abi_cab_in_celle_e_nell_f24():
    """«ABI<TAB>03545<TAB>CAB<TAB>39097»: il CAB nella cella dopo l'etichetta restava vero (cella numerica ferma) e
    l'ABI diventava un segnaposto; «08776 CAB/sportello 34840» dell'F24 era un CAP con la città «CAB»."""
    s = sessione()
    f = giro(s, "Intestatario\tROSSI MARIO\nABI\t03545\tCAB\t39097\tConto\t544206429044\n"
                "Saldo\t39097\t12345\n")
    assert "03545" not in f.splitlines()[1] and "39097" not in f.splitlines()[1]
    assert f.splitlines()[1].startswith("ABI\t") and "\tCAB\t" in f
    assert f.splitlines()[2] == "Saldo\t39097\t12345"  # le altre celle numeriche restano
    f = giro(s, "ESTREMI DEL VERSAMENTO  data 26 02 2020  codice banca/poste/agenzia 08776 CAB/sportello 34840\n")
    assert "CAB/sportello" in f and "34840" not in f and "08776" not in f


def test_codice_fiscale_nel_nome_del_file_sdi():
    """«ITFRRCRI73D27I438L_00012.xml»: il nome del file della fattura elettronica contiene il codice fiscale."""
    s = sessione()
    f = giro(s, "Nome file ITFRRCRI73D27I438L_X9Y8Z.xml\nCodice fiscale: FRRCRI73D27I438L\n")
    assert "FRRCRI73D27I438L" not in f
    cf = re.search(r"Codice fiscale: (\w{16})", f).group(1)
    assert f"IT{cf}_X9Y8Z.xml" in f


def test_cognome_dopo_etichetta_anche_se_e_una_citta():
    s = sessione()
    f = giro(s, "Cedente/prestatore\nCognome: Ferrara\nNome: Ciro\n")
    assert "Ferrara" not in f and "Ciro" not in f and "Cognome: " in f


def test_importi_dopo_documento_e_fattura_restano():
    """«Totale documento 15467.33», «Totale fattura 1.234,56»: un importo, non un numero di documento."""
    s = sessione()
    for t in ("Imponibile 12678.14  Imposta 2789.19  Totale documento 15467.33\n",
              "Totale fattura 1.234,56 pagata il 12/03/2021\n", "Importo documento 1520,00 euro\n"):
        assert giro(s, t) == t


def test_numeri_di_fattura_nelle_causali_delle_tabelle():
    """Nelle righe di un estratto conto (TAB o colonne di spazi) i numeri di fattura con lettere o prefisso restano."""
    s = sessione()
    righe = ["2022-11-25 00:00:00\t2022-11-27 00:00:00\t6737.42\t\tBONIFICO SEPA DA BRUNO CIRO CAUS: SALDO FATT. {}\t13287.02",
             "02.05.23   02.05.23        8.305,59                BON. DA ANTONIO NAPOLITANO PER FATTURA N. {} DEL 02/05/2023"]
    for n in ("FPR 253/22", "315/E", "385/A", "FT 2023/05784", "2022-FE-000448", "1123"):
        for r in righe:
            t = r.format(n) + "\n"
            f = giro(s, t)
            assert n in f, (n, f)


def test_voce_di_bilancio_che_e_un_comune_e_nome_del_foglio():
    """«13.02.002 Soci c/versamenti» (Soci è anche un comune) e «[[foglio Foglio1]]» (il foglio del catasto) restano."""
    s = sessione()
    for t in ("02/03/2018     2936  Storno reg. 653        13.02.002 Soci c/versamenti in conto capitale     12.910,02\n",
              "[[foglio Foglio1]]\nCliente\tImporto\n", "Debiti v/Soci per finanziamenti\n"):
        assert giro(s, t) == t
    assert "Bari" not in giro(s, "Il sig. Mario Rossi, residente a Bari, socio.\n")


def test_partita_iva_spezzata_a_capo():
    s = sessione()
    f = giro(s, "Ditta Alfa\nP.IVA 86260\n940654 - Totale 12,00\n")
    assert "86260" not in f and "940654" not in f and "Totale 12,00" in f


def test_partita_iva_letta_male_dall_ocr():
    """«4720l986O32» nella colonna di uno scadenzario stampato, senza etichetta accanto: la partita IVA 47201986032
    con l'1 letto «l» e lo 0 letto «O» non resta vera."""
    s = sessione()
    t = ("Fornitore                         P.IVA/C.F.        Doc.              Data doc.         Importo\n"
         "Alfa Servizi S.r.l.               4720l986O32       315               19/09/2022      13.384,95\n"
         "Beta Impianti S.n.c.              32073202155       316               10/10/2019      41.196,90\n")
    f = giro(s, t)
    assert "4720l986O32" not in f and "47201986032" not in f and "13.384,95" in f


def test_numero_del_documento_da_solo_nella_colonna():
    """Nella colonna «Doc.» di uno scadenzario stampato «288/P» e «2019-FE-037114» restano identici."""
    s = sessione()
    t = ("Fornitore                         P.IVA/C.F.        Doc.              Data doc.         Importo\n"
         "Alfa Servizi S.r.l.               69070293134       288/P             19/09/2022      13.384,95\n"
         "Beta Impianti S.n.c.              32073202155       2019-FE-037114    10/10/2019      41.196,90\n")
    f = giro(s, t)
    assert "288/P" in f and "2019-FE-037114" in f and "69070293134" not in f


def test_di_e_da_delle_causali_davanti_a_un_nome_di_battesimo():
    """«A FAVORE DI DESIDERIO RAFFAELE» (Desiderio è anche un nome): «DI» è la preposizione, non il cognome «Di
    Desiderio»; e se la sessione conosce il notaio «Da Desiderio», «bonifico da DESIDERIO NICOLA» non è lui."""
    s = sessione()
    f = giro(s, "2020-10-03\t2559.31\t\tBONIFICO A FAVORE DI DESIDERIO RAFFAELE\t23228.72\n"
                "2021-01-06\t\t7008.65\tBONIFICO SEPA DA DESIDERIO RAFFAELE CAUS: SALDO\t62002.77\n")
    assert "DESIDERIO" not in f and "A FAVORE DI " in f and "SEPA DA " in f
    s = sessione()
    giro(s, "Il notaio Raffaele Da Desiderio, nato a Bari.\n")
    f = giro(s, "Nicola Desiderio, bonifico da DESIDERIO NICOLA.\n")
    assert "DESIDERIO" not in f and "bonifico da " in f


def test_cognome_della_corte_non_e_un_indirizzo():
    s = sessione()
    f = giro(s, "Della Corte Giuseppe\t\tFT 2021/03030\t530.01\tacconto\nDELLA CORTE ANNA\t\tFT 2021/03031\t530.01\tsaldo\n")
    assert "Corte" not in f and "CORTE" not in f and "Giuseppe" not in f and "FT 2021/03030" in f


def test_numero_di_fattura_letto_dall_ocr_nel_mastrino():
    """«Fattura n. 6I6/2022» in una riga di mastrino stampato: resta com'è, senza segnaposti."""
    s = sessione()
    t = ("24/03/2022     1792  Fattura n. 6I6/2022 del 24/03/2022        60.10.005 Spese telefoniche      14.143,46\n"
         "25/03/2022     1793  Fattura n. 617/2022 del 25/03/2022        60.10.005 Spese telefoniche       1.143,46\n")
    assert giro(s, t) == t


def test_campi_dei_modelli_cu_e_f24_senza_due_punti():
    """«2 Cognome CAMMARANO  3 Nome GELSOMINA» (CU), «cognome, denominazione o ragione sociale PISAPIA   nome FEDERICA»
    (F24) e «Cap 80100  Indirizzo VIA INDUSTRIALE 12»: il cognome e il nome si cambiano, l'etichetta non è una città."""
    s = sessione()
    f = giro(s, "1 Codice fiscale CMMGSM57L50H501L  2 Cognome CAMMARANO  3 Nome GELSOMINA  4 Sesso F\n"
                "DATI ANAGRAFICI  cognome, denominazione o ragione sociale PISAPIA   nome FEDERICA\n"
                "Comune SALERNO  Prov. SA  Cap 80100  Indirizzo VIA INDUSTRIALE 12  Telefono 089249338\n")
    for w in ("CAMMARANO", "GELSOMINA", "PISAPIA", "FEDERICA"):
        assert w not in f
    assert "Indirizzo VIA" in f
    assert not [d for d in s.pseudonimizza("Cap 80100  Indirizzo VIA INDUSTRIALE 12\n").dettagli if d[0] == "CAP_CITTA"]
    assert "Nome UTENTE" in giro(s, "Indicare il nome DEL FILE. Nome UTENTE  password\n")


def test_nome_fuori_elenco_dopo_la_causale_in_maiuscolo():
    s = sessione()
    f = giro(s, "19.12.19   19.12.19          2.186,27  VS DISPOSIZIONE DI BONIFICO A: VALLE GELSOMINA IBAN "
                "IT37G0851339575863377707623\n19.12.19   19.12.19          1.000,00  SALDO\n")
    assert "VALLE" not in f and "GELSOMINA" not in f and "VS DISPOSIZIONE DI BONIFICO A: " in f


def test_cognome_riva_accanto_al_nome_non_e_un_indirizzo():
    """«BON. DA VINCENZO RIVA PER FATTURA N. 2020-FE-047888»: non è la via «RIVA PER FATTURA N. 2020» con la città
    «FE»; il sig. Riva si cambia, il numero di fattura resta."""
    s = sessione()
    f = giro(s, "2020-11-28 00:00:00\t6034.18\t\tBON. DA VINCENZO RIVA PER FATTURA N. 2020-FE-047888 DEL 28/11/2020\t-19551.44\n"
                "2021-02-19 00:00:00\t\t8766.65\tBONIFICO SEPA DA RIVA VINCENZO CAUS: SALDO FATT. 366\t-38430.47\n")
    assert "RIVA" not in f and "VINCENZO" not in f and "2020-FE-047888" in f and "CAUS: SALDO" in f


def test_estremi_del_versamento_letti_male_non_sono_un_cognome():
    s = sessione()
    f = giro(s, "ESTR EMI DEL VERSAMENTO  data 23 07 2019  codice banca/poste/agenzia 01993 CAB/sportello 78541\n")
    assert "DEL VERSAMENTO" in f
    assert "ESTREMI DEL VERSAMENTO" in giro(s, "ESTREMI DEL VERSAMENTO  data 10 08 2023\n")


def test_via_nota_in_maiuscolo_poi_in_minuscolo_e_dentro_una_ditta():
    """Nota «VIA INDUSTRIALE 12» (modello CU): «via Industriale 12» torna esatta senza segnaposti e
    «Lavanderia Industriale Aurora S.r.l.» resta com'è."""
    s = sessione()
    giro(s, "Comune NAPOLI  Prov. SA  Cap 84121  Indirizzo VIA INDUSTRIALE 12  Telefono 089921648\n")
    f = giro(s, "Sede in via Industriale 12, poi in Via Industriale 12.\n")
    assert "Industriale" not in f
    t = "Lavanderia Industriale Aurora S.r.l.   P.IVA 95044130581\n"
    assert "Lavanderia Industriale Aurora S.r.l." in giro(s, t)


def test_partita_iva_ocr_non_e_un_cap_e_codice_fiscale_nelle_caselle():
    s = sessione()
    t = ("Fornitore                         P.IVA/C.F.        Doc.              Data doc.         Importo\n"
         "Sigma Informatica S.r.l.           39686I80587        2023-FE-06I076    11/10/2023      45.085,96\n"
         "Beta S.r.l.                        32073202155        2023-FE-061077    11/10/2023      45.085,96\n")
    f = giro(s, t)
    assert "39686I80587" not in f and "2023-FE-06I076" in f
    assert not [d for d in s.pseudonimizza(t).dettagli if d[0] == "CAP_CITTA"]
    f = giro(s, "CONTRIBUENTE\nCODICE FI SCALE R V I V C N 4 4 D 1 3 H 7 0 3 Q\nDATI ANAGRAFICI\n")
    assert "R V I V C N 4 4 D 1 3 H 7 0 3 Q" not in f


def test_nomi_in_maiuscolo_nella_prima_colonna_di_uno_scadenzario():
    """«BRUNO NUNZIA», «APICELLA GIANPAOLO ANGELO» in colonna (nomi fuori dall'elenco curato): si cambiano tutte le parole;
    «VIA ROMA» seguita dall'importo in colonna non prende l'importo come civico."""
    s = sessione()
    t = ("Fornitore                         P.IVA/C.F.        Doc.\n"
         "BRUNO NUNZIA                       13577430815        828/2024          28/10/2024\n"
         "APICELLA GIANPAOLO ANGELO          PCLGPL73M11A064G   2021-FE-098197    01/09/2021\n"
         "SALDO FINALE                       12,00\n"
         "VIA ROMA                           12,00\n")
    f = giro(s, t)
    for w in ("BRUNO", "NUNZIA", "APICELLA", "GIANPAOLO", "ANGELO"):
        assert w not in f
    assert "SALDO FINALE                       12,00" in f and f.endswith("12,00\n")


def test_codice_banca_letto_male_dall_ocr_nell_f24():
    s = sessione()
    f = giro(s, "ESTREMI DEL VERSAMENTO  data 25 02 2024  codice banca/p0ste/agenzia 01242 CAB/sportello 48925\n")
    assert "01242" not in f and "48925" not in f


def test_persone_nei_mastrini_nelle_firme_e_nei_libri_soci():
    s = sessione()
    t = ("04/01/2020     4071  Bonifico a Riva Loredana                66.20.003 Spese varie          9.847,81\n"
         "20/11/2018     8521  F24 tributi                               01.02.001 DELLA CORTE ROSA     27.780,32\n")
    f = giro(s, t)
    assert "Riva" not in f and "Loredana" not in f and "CORTE" not in f and "9.847,81" in f and "27.780,32" in f
    f = giro(s, "Salerno, 28/04/2024            L'Amministratore Unico  Crescenzo Ricci\n")
    assert "Ricci" not in f and "Crescenzo" not in f
    f = giro(s, "1 Codice fiscale DLLLGU70R01E054I  2 Cognome DELLA CORTE  3 Nome LUIGI  4 Sesso M\n")
    assert "CORTE" not in f and "LUIGI" not in f and "3 Nome" in f
    f = giro(s, "21.03.22   21.03.22         3.304,96                BONIFICO A FAVORE DI TORTORA GELSOMINA PATRIZIA\n"
                "21.03.22   21.03.22           104,96                SALDO\n")
    assert "TORTORA" not in f and "GELSOMINA" not in f
    f = giro(s, "N.  Socio                              C.F.\n7   RUSSO GENNARO                      RSS GNR60D26D612O   "
                "Via Posidonia 52 - 84530 Giugliano in Campania (NA)   33,33%        3.333,00\n")
    assert "RUSSO" not in f and "GENNARO" not in f and "3.333,00" in f
    f = giro(s, "codice banca/poste/agenzia 07784 CAB/sp0rtello 16207\n")
    assert "16207" not in f


def test_pec_non_e_una_citta_e_riva_nelle_causali():
    """«rif. fatt. 41/A<TAB>PEC mario@alice.it»: «A PEC» non è la città Peć; «BONIFICO SEPA DA RIVA FRANCESCA
    FRANCESCA CAUS:» è la sig.ra Riva, non la via «RIVA FRANCESCA FRANCESCA CAUS»."""
    s = sessione()
    f = giro(s, "PAGANO SIMONA\tPGNSMN01P68B990K\t41/A\t10201.72\trif. fatt. 41/A\tPEC simona.pagano@alice.it\n"
                "ROSSI ANNA\tRSSNNA80A41H703X\t42/A\t1.72\tsaldo\tPEC anna.rossi@alice.it\n")
    assert f.count("\tPEC ") == 2 and "rif. fatt. 41/A" in f
    f = giro(s, "25.11.22   25.11.22          4.265,90  BONIFICO SEPA DA RIVA FRANCESCA FRANCESCA CAUS: SALDO FATT. 1304\n"
                "25.11.22   25.11.22          1.265,90  SALDO\n")
    assert "RIVA" not in f and "FRANCESCA" not in f and "CAUS: SALDO FATT. 1304" in f


def test_numeri_di_fattura_da_soli_nelle_celle_del_foglio():
    s = sessione()
    t = ("Cliente\tN. fattura\tData\tImporto\nMoretti Giuseppe\t102/2019\t2019-07-07 00:00:00\t3747.12\n"
         "ROSSI ILARIA\tFPR 157/19\t2019-02-22 00:00:00\t3467.37\n")
    giro(s, "Si veda la pratica n. 157/19 e la fattura n. 102/2019 del sig. Bianchi.\n")
    f = giro(s, t)
    assert "\t102/2019\t" in f and "\tFPR 157/19\t" in f


def test_riva_dopo_bonifico_anche_in_minuscolo_e_corso_resta_una_via():
    s = sessione()
    f = giro(s, "05/01/2019     3926  Bonifico a Riva Vincenzo Maria       60.30.015 Energia elettrica      21.419,59\n"
                "06/01/2019     3927  Saldo                               60.30.015 Energia elettrica       1.419,59\n")
    assert "Vincenzo" not in f and "21.419,59" in f
    assert not [d for d in s.pseudonimizza("Bonifico a Riva Vincenzo Maria\n").dettagli if d[0] == "INDIRIZZO"]
    assert [d for d in s.pseudonimizza("Abita in CORSO VITTORIO EMANUELE, a Napoli.\n").dettagli if d[0] == "INDIRIZZO"]


def test_bonifico_da_nome_e_cognome_in_maiuscolo():
    s = sessione()
    f = giro(s, "14.02.23   14.02.23         4.074,66                BON. DA LUCIA BARBIERI PER FATTURA N. 1581\n"
                "15.02.23   15.02.23         1.200,00                BONIFICO DA MARIO ROSSI\n")
    assert "BARBIERI" not in f and "ROSSI" not in f and "4.074,66" in f


def test_iniziale_e_cognome_dopo_rimborso_nel_mastrino():
    s = sessione()
    f = giro(s, "07/04/2022     5232  Rimborso a G. Cammarano                 66.20.003 Sopravvenienze passive        4.231,68\n"
                "22/11/2019     7397  Rimborso a S. D'Angelo                  64.10.007 Cancelleria e stampati      25.861,63\n")
    assert "Cammarano" not in f and "D'Angelo" not in f and "4.231,68" in f and "66.20.003" in f
    assert s.pseudonimizza("Bonifico a S. Giovanni Rotondo\n").testo == "Bonifico a S. Giovanni Rotondo\n"


def test_cliente_dello_scadenzario_con_cognome_fuori_elenco_o_secondo_nome():
    s = sessione()
    f = giro(s, "VOLLARO NUNZIA                     76462190810        FT 2023/01889     05/02/2023       18.448,01\n"
                "GRECO CRESCENZO                    79130100724        1419              13/07/2018       42.460,75\n"
                "Memoli Simona Assunta\tMMLSMN47M66A091S\t\t\t275/B\t2024-07-17 00:00:00\t5843.95\n")
    assert "VOLLARO" not in f and "GRECO" not in f and "Memoli" not in f
    assert "FT 2023/01889" in f and "42.460,75" in f and "275/B" in f and "5843.95" in f
    assert "TOTALE CLIENTE" in giro(s, "TOTALE CLIENTE                     76462190810        1419\n")


def test_riva_con_un_nome_fuori_elenco_nella_colonna_del_mastrino():
    s = sessione()
    f = giro(s, "18/04/2021     6764  Giroconto di chiusura                     10.01.000 RIVA NUNZIA                        22.790,05\n"
                "24/10/2021     3250  Fattura n. 303/2021 del 24/10/2021        12.02.003 RIVA NUNZIA          19.425,34\n")
    assert "NUNZIA" not in f and "⟦" not in f and "22.790,05" in f and "12.02.003" in f


def test_codice_banca_con_lo_zero_al_posto_della_o():
    s = sessione()
    f = giro(s, "ESTREMI DEL VERSAMENTO  data 02 12 2019  c0dice banca/p0ste/agenzia 06322 CAB/sportello 90376\n")
    assert "06322" not in f and "90376" not in f


def test_la_sigla_cf_dopo_il_nome_non_entra_nel_nome():
    s = sessione()
    f = giro(s, "2021-09-15 00:00:00\t2021-09-16 00:00:00\t\t3938.34\t"
                "RIMBORSO FINANZIAMENTO SOCIO FERRARA ANTONIETTA CF FRRNNT45C65G834J\t13006.19\n")
    assert "ANTONIETTA" not in f and " CF " in f and "3938.34" in f
    assert "cf" not in s.unita


def test_giorno_e_mese_da_soli_in_una_cella_sono_date_non_numeri_di_fattura():
    s = sessione(date=True)
    t = ("MOVIMENTI\n15/09  Bonifico a favore di SHEVCHENKO Olena        -   250,00\n"
         "22/09  Addebito rata prestito                     -   312,00\n"
         "Prove:\n                     12/10   19/10   26/10   2/11\n")
    f = giro(s, t)
    for data in ("15/09", "22/09", "12/10", "19/10", "26/10", "2/11"):
        assert data not in f
    f = giro(s, "Cliente\tN. fattura\tImporto\nMoretti Giuseppe\tFT 12/10\t3747.12\nROSSI ILARIA\t157/19\t3467.37\n")
    assert "\tFT 12/10\t" in f and "\t157/19\t" in f

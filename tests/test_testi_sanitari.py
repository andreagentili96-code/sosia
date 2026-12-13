"""Documenti sanitari (referti, lettere di dimissione, perizie, esami di laboratorio) letti con la configurazione di un
archivio legale: date="nascita", testi sensibili automatici (fuga_sensibili), sanitari="segnala", atti_pubblici. Malattie,
eponimi, farmaci, sigle e misure non sono persone né luoghi; i nomi dei pazienti non passano mai, nemmeno accanto a un
termine clinico. Testi e nomi inventati; OCR sporco compreso."""
import json

from sosia import Configurazione, Sessione

INTOCCABILI = dict(intoccabili=("Villa dei Fiori",), schemi_intoccabili=(r"\[fonte:[^\]\n]*\]", r"\[\[pagina \d+\]\]"))


def _s(**k):
    return Sessione(Configurazione(seme=5, date="nascita", fuga_sensibili=True, aziende=False, sanitari="segnala",
                                   **INTOCCABILI, **k))


def _giro(s, t):
    e = s.pseudonimizza(t)
    assert s.ripristina(e.testo).testo == t
    assert "⟦S" not in e.testo, e.testo
    s2 = Sessione.da_dizionario(json.loads(json.dumps(s.a_dizionario())))
    assert s2.ripristina(e.testo).testo == t
    return e.testo


CLINICA = (
    "LETTERA DI DIMISSIONE - U.O.C. Reumatologia\n"
    "Paziente: Brafumardu Gennarino, nato il 12/03/1950, ricoverato per accertamenti. Diagnosi di morbo di Parkinson, "
    "malattia di Crohn e demenza di Alzheimer; tiroidite di Hashimoto nota, segno di Lhermitte presente, sindrome di\n"
    "Wolff-Parkinson-White. Terapia con Sertralina 50 mg, Coumadin 5 mg e Folina 5 mg; Sinemet 100/25 mg x 3; "
    "Tachipirina 1O00 mg al bisogno. Consulenza di Ematologia e di Reumatologia. Vitamina B12 340 pg/mL, "
    "Sideremia (FE) 45, Calcio (Ca)\t8,2\tmg/dL. Esame obiettivo: PA 130/80 mmHg, PA 16I/105 mmHg, TC 38,7°C, "
    "MMSE 18/30, Glasgow Coma Scale 15/15, cirrosi epatica Child-Pugh B, CA 19-9 e CA125 nella norma, ANA negativi. "
    "Morbo di Hansen in anamnesi (cod. 332.0). Durante la degenza il paziente migliora.\n")
CLINICI = ("Parkinson", "Crohn", "Alzheimer", "Hashimoto", "Lhermitte", "Wolff-Parkinson-White", "Sertralina 50 mg",
           "Coumadin 5 mg", "Folina 5 mg", "Sinemet 100/25 mg", "Tachipirina 1O00 mg", "Ematologia", "Reumatologia",
           "Vitamina B12", "Sideremia (FE)", "(Ca)", "130/80", "16I/105", "38,7°C", "18/30", "Glasgow Coma Scale 15/15",
           "Child-Pugh B", "CA 19-9", "CA125", "ANA", "Hansen", "332.0", "Durante la degenza")


def test_termini_clinici_restano_e_il_paziente_no():
    s = _s()
    out = _giro(s, CLINICA)
    for x in CLINICI:
        assert x in out, (x, out)
    assert "Brafumardu" not in out and "Gennarino" not in out, out


def test_paziente_accanto_a_un_termine_clinico():
    s = _s()
    t = ("Referto di Neurologia. Il paziente Gennarino Brafumardu, affetto da morbo di Parkinson, assume Sertralina "
         "50 mg. Visita della sig.ra Anna Parkinson, nata il 04/07/1961, e del sig. Carlo Down. Test di Gennarino "
         "Brafumardu negativo. Terapia: Sertralina 50 mg. Esposito Filomena, nata il 3/4/1950, Levodopa 100 mg.\n")
    out = _giro(s, t)
    for x in ("Brafumardu", "Gennarino", "Anna Parkinson", "Carlo", "Down", "Esposito", "Filomena"):
        assert x not in out, (x, out)
    assert "morbo di Parkinson" in out and out.count("Sertralina 50 mg") == 2 and "Levodopa 100 mg" in out, out


STRUTTURE = ("A.O. dei Colli", "P.O. Martiri di Villa Malta", "AORN Antonio Cardarelli", "Fondazione G. Pascale",
             "Ospedale del Mare", "Azienda Ospedaliera \"Sant'Anna e San Sebastiano\"", "Policlinico di Bari",
             "Istituto Nazionale Tumori", "P.O. Santa Maria\ndella Speranza", "Presidio Ospedaliero Umberto I",
             "ULSS 6 Euganea", "Azienda\nOspedaliera Universitaria \"San Giovanni di Dio\"")


def test_strutture_sanitarie_restano_intere():
    s = _s(atti_pubblici=True)
    t = ("Ricovero presso A.O. dei Colli e poi presso P.O. Martiri di Villa Malta; consulenza AORN Antonio Cardarelli "
         "e Fondazione G. Pascale; controllo presso Ospedale del Mare Brafumardu Gennarino, nato il 12/03/1950. "
         "Certificato Azienda Ospedaliera \"Sant'Anna e San Sebastiano\" del 2019; AOU Policlinico di Bari; Istituto "
         "Nazionale Tumori; diagnosi presso P.O. Santa Maria\ndella Speranza nel 2014. Presidio Ospedaliero Umberto I. "
         "ULSS 6 Euganea\nLettera di dimissione Azienda\nOspedaliera Universitaria \"San Giovanni di Dio\" del 2018. "
         "Casa di cura Villa dei Fiori.\n")
    out = _giro(s, t)
    for x in STRUTTURE + ("Villa dei Fiori",):
        assert x in out, (x, out)
    assert "Brafumardu" not in out and "Gennarino" not in out, out


def test_date_di_nascita_in_un_foglio():
    """Un foglio Excel reso testo: la colonna «Data nascita» sposta le date (date="nascita"), le altre no."""
    s = _s()
    t = ("[[foglio Pazienti]]\nCognome\tNome\tData nascita\tData ricovero\tReparto\n"
         "Brafumardu\tGennarino\t1953-04-17 00:00:00\t2021-03-15 00:00:00\tCardiologia\n"
         "Scarpitelli\tFilomena\t1948-11-02 00:00:00\t2021-05-20 00:00:00\tReumatologia\n")
    out = _giro(s, t)
    assert "1953-04-17" not in out and "1948-11-02" not in out, out
    assert "2021-03-15 00:00:00" in out and "2021-05-20 00:00:00" in out, out


def test_nomi_che_sono_giorni_e_iniziale_s():
    s = _s()
    t = ("LETTERA DI DIMISSIONE. Diagnosi: scompenso cardiaco, diabete mellito tipo 2; terapia con Sertralina 50 mg.\n"
         "Firma del medico Prof.ssa S. Sanna. Inf. Domenica Palumbo. Inf. Cinzia Esposito.\n"
         "Paziente: FORMISANO DOMENICA FILOMENA. Dott.ssa Domenica Milani. Sabato Pisapia, nato il 3/4/1950.\n"
         "Il controllo è fissato per sabato; la domenica il reparto è chiuso. Domenica mattina visita.\n"
         "Certifica che Sabato Colombo, nato a Apiro il 10/08/1950.\n")
    out = _giro(s, t)
    for x in ("Sanna", "Palumbo", "Cinzia", "Esposito", "FORMISANO", "DOMENICA", "FILOMENA", "Domenica Milani",
              "Milani", "Sabato", "Pisapia", "Colombo"):
        assert x not in out, (x, out)
    assert "per sabato; la domenica il reparto" in out and "Domenica mattina" in out, out


def test_telefoni_letti_male_e_comuni_di_piu_parole():
    s = _s()
    t = ("Paziente Gennarino Brafumardu, nato a San Giorgio a Cremano il 14/06/1955, residente a Fiorano\nCanavese; "
         "nata a Capriati a Volturno la madre. Tel.: 366 6I23413, cell. 0894l13229; altro recapito tel. 366 6123413.\n")
    out = _giro(s, t)
    for x in ("Giorgio", "Cremano", "Fiorano", "Canavese", "Capriati", "Volturno", "6I23413", "0894l13229",
              "6123413"):
        assert x not in out, (x, out)


def test_riga_di_foglio_senza_intestazioni_e_codice_fiscale():
    """Un pezzo di foglio Excel senza la riga delle intestazioni (testo lungo tagliato): la data di nascita e il nome
    li dice il codice fiscale sulla stessa riga, anche quando cognome e nome sono parole («SCARPA», «Sabato»)."""
    s = _s()
    t = ("Esami di laboratorio - diagnosi: diabete mellito tipo 2\n"
         "SCARPA\tSabato\t1939-09-23 00:00:00\tSCRSBT39P23H703X\t2021-01-15 00:00:00\tCalcio\t8.0\tmg/dL\n"
         "RINALDI\tDomenica\t1966-08-27 00:00:00\tRNLDNC66M67H210W\t2024-02-07 00:00:00\tAlbumina\t2.7\tg/dL\n"
         "COGNOME\tBRAFUMARDU\tNOME\tDOMENICA\n")
    out = _giro(s, t)
    for x in ("SCARPA", "Sabato", "1939-09-23", "RINALDI", "Domenica", "1966-08-27", "BRAFUMARDU", "DOMENICA"):
        assert x not in out, (x, out)
    assert "2021-01-15 00:00:00" in out and "2024-02-07 00:00:00" in out and "Calcio\t8.0\tmg/dL" in out, out


def test_nome_dopo_il_titolo_date_e_comuni_a_capo():
    """«Dott. Sabato Lanzetta» restava vero; la data di nascita dopo «nata a X il↵» e il comune dopo «Nato/a a:»,
    dopo un CAP in maiuscolo («81975 CAPRIATI A VOLTURNO») o con «di Val Fortore» restavano veri in tutto o in parte;
    una data di ricovero dopo un a capo resta com'è."""
    s = _s()
    t = ("Diagnosi: asma bronchiale. Validato da: Dott. Sabato Lanzetta\n"
         "SCARPA ANTONIETTA, nata a Villadose il\n29-03-1994 e residente in Casandrino.\n"
         "Nato/a a: Pietrelcina\n(BN) il 13/09/1988\n"
         "Rosa Bianchi, nata il 23/03/1934 a Montefalcone di Val Fortore, ricoverata.\n"
         "Indirizzo: PIAZZA DEI TIGLI 98 81975 CAPRIATI A VOLTURNO\n"
         "Indirizzo: VIA ROMA 3 81337 CANCELLO ED\nARNONE\n"
         "Richiedente: MMG Dr.ssa Leone\nQuesito diagnostico: dispnea.\n"
         "Sig./Sig.ra Vincenza Moretti n. 18 dicembre 1982 C.F.:mrtvcn82t58h646g, res. a Roma.\n"
         "Cognome e nome: Donato Conti n. 16.01.1995 C.F.:CNT DNT 95A16 H097V\n"
         "Nato/a a: San Mango sul Calore (AV) il 12/10/1949. Comune di nascita: SANTA CROCE DEL SANNIO\n"
         "nata a Santa Maria la Carità (NA) il 3/3/1950, residente a Santa Maria la Fossa in Via Garibaldi 9.\n"
         "Bruni\tCarlo Enzo\t1993-08-21 00:00:00\tBRNCLN93M21F839X\tAlbumina\t4.1\n"
         "nella causa promossa da\nFederica Corti (C.F. CRTFRC95M68F232I), contro ASL. Il sig. Corti migliora.\n"
         "res. a Valle dell’Angelo alla Località Croce. 82532 Fragneto l'Abate (BN), nato a Pisa all'alba.\n"
         "Mario Rossi nato a Roma\nricoverato il 12/03/2020\n")
    out = _giro(s, t)
    for x in ("Sabato", "Lanzetta", "29-03-1994", "Pietrelcina", "13/09/1988", "Montefalcone", "Fortore", "CAPRIATI",
              "VOLTURNO", "Leone", "18 dicembre 1982", "16.01.1995", "Mango", "Calore", "SANNIO", "Carità", "Fossa",
              "Bruni", "Carlo", "Enzo", "Federica", "Corti", "Valle", "Angelo", "Fragneto", "Abate"):
        assert x not in out, (x, out)
    assert "ricoverato il 12/03/2020" in out and "all'alba" in out, out


def test_scale_cliniche_che_sono_citta_o_cognomi_non_fermano_indirizzi():
    """«Bristol», «Glasgow», «Harris» sono anche scale cliniche: un codice postale o un civico che li segue non è un
    punteggio e si sostituisce; «Glasgow Coma Scale 15/15» e «Barthel 45/100» restano."""
    s = _s()
    t = ("Mr John Baker, 12 High Street, Bristol BS1 5TH; Dr Mary Harris, 4 Park Road, Glasgow G11 6NX.\n"
         "Glasgow Coma Scale 15/15, indice di Barthel 45/100, MMSE: 24/30, scala di Bristol tipo 4.\n")
    out = _giro(s, t)
    for x in ("BS1 5TH", "G11 6NX"):
        assert x not in out, x
    for x in ("Glasgow Coma Scale 15/15", "Barthel 45/100", "MMSE: 24/30", "Bristol tipo 4"):
        assert x in out, x


def test_eponimi_che_sono_cognomi_comuni_restano_persone():
    """«Baker» e «McDonald» sono eponimi («cisti di Baker», «criteri di McDonald») ma anche cognomi inglesi comuni:
    accanto a un nome sono persone e si sostituiscono; dopo la loro malattia restano. (Lo stesso cognome come persona e
    come eponimo nello stesso testo dà un segnaposto: è la rete di sicurezza, non si prova qui.)"""
    s = _s()
    t = ("Patient Joy Baker and Dr Ellen McDonald.\n"
         "Ecografia: cisti di Baker. Criteri di McDonald soddisfatti. Classe Child-Pugh B.\n")
    out = _giro(s, t)
    riga1, riga2 = out.split("\n")[:2]
    for x in ("Baker", "McDonald"):
        assert x not in riga1, x
    for x in ("cisti di Baker", "Criteri di McDonald", "Child-Pugh"):
        assert x in riga2, x

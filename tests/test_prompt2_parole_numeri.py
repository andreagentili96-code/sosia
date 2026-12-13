"""Parole comuni o storpiate dall'OCR scambiate per cognomi e numeri che non devono mai cambiare, con la configurazione
del cervellone (date="nascita"). Un cognome degli elenchi resta un cognome anche se somiglia a una parola comune
(«Rossi», «Ferro», «Conte», «Gentile» accanto a un nome); una parola che non è negli elenchi e dista una o due lettere
da una parola italiana o legale non è un cognome. Importi, anni, protocolli e registri restano identici anche con lo
zero davanti o attaccati a una parola. Tutti i dati sono inventati."""
from __future__ import annotations

import pytest

from sosia import Configurazione, Sessione
from tests.test_caccia_contabile import giro, parola, sessione

# --- Punto 5: parole comuni e parole storpiate scambiate per cognomi ---------------------------------------------------

PAROLE_STORPIATE = [
    "visto l'art. 3 e Successlve Modlficazioni e Integrazionl della legge.",
    "Ai sensi dell'art. 5, comrna 2, e successive modlficazioni e integrazioni.",
    "Ai sensi dell'art. 5 cornma 2 e successlve modificazionl.",
    "Ai sensi del Cornma 2 e della Normatlva vigente, la Ricorrcnte chiede.",
    "Ai sensi dell'art. 5, Co,mma 2, e successive modificazioni, Comrna 3.",
    "La notiflca e la sentenzla sono state depositate dalla cancellerla.",
]


@pytest.mark.parametrize("testo", PAROLE_STORPIATE)
def test_parole_storpiate_da_sole_restano(testo):
    assert giro(sessione(), testo) == testo


INTESTAZIONI = [
    "VERBALE DI CONCILlAZIONE\nPREMESSO CHE\nRICORRENTE\tRESISTENTE\tIMPORTO\nRlCORRENTE\tRESISTEnTE\n",
    "DISPOSITIVO\nMOTIVAZIONE\nCONCLUSIONI\nSVOLGIMENTO DEL PROCESSO\nFATTO E DIRITTO\nMOTlVAZIONE\nCONCLUSlONI\n",
    "ESTRATTO CONTO CORRENTE\nDESCRIZIONE\tIMPORTO\tVALUTA\nSALDO INIZIALE\t1.000,00\t01/01/2020\n",
    "RELAZIONE TECNICA\nPREMESSA\nIl sottoscritto ha esaminato gli atti.\n",
]


@pytest.mark.parametrize("testo", INTESTAZIONI)
def test_intestazioni_e_colonne_maiuscole_restano(testo):
    assert giro(sessione(), testo) == testo


def test_colonne_restano_e_la_persona_nella_riga_cambia():
    t = "COGNOME\tNOME\tQUALIFICA\tIMPORTO\nBRACALENTI\tGIUSEPPE\tOPERAIO\t1.000,00\n"
    f = giro(sessione(), t)
    assert f.startswith("COGNOME\tNOME\tQUALIFICA\tIMPORTO\n")
    assert "BRACALENTI" not in f and "GIUSEPPE" not in f
    assert f.endswith("\tOPERAIO\t1.000,00\n")


@pytest.mark.parametrize("storpiata", ["Ricorrcnte", "Sentenxa", "Motivazlone", "Cancellerla", "Ordinanxa"])
def test_parola_storpiata_dopo_un_nome_non_e_un_cognome(storpiata):
    """«Mario Ricorrcnte»: la parola non è negli elenchi e dista una lettera da «ricorrente»: non è un cognome. Il
    nome di battesimo resta sostituito."""
    t = f"Nel ricorso di Mario {storpiata} si legge."
    f = giro(sessione(), t)
    assert parola(storpiata, f), f
    assert not parola("Mario", f)


@pytest.mark.parametrize("persona,cognome", [
    ("Mario Rossi", "Rossi"), ("Anna Ferro", "Ferro"), ("Paolo Conte", "Conte"), ("Luca Gentile", "Gentile"),
    ("Rossi Mario", "Rossi"), ("Ferro Anna", "Ferro"), ("Conte Paolo", "Conte"),
    ("il sig. Gentile", "Gentile"), ("l'avv. Conte", "Conte"), ("la sig.ra Rossi", "Rossi"),
    ("GENTILE LUCA", "GENTILE"), ("Mario Bracalenti", "Bracalenti"), ("Gentile Luca", "Gentile"),
    ("Mario Rossl", "Rossl"), ("Anna Esposlto", "Esposlto"), ("il sig. Marchettl", "Marchettl"),
])
def test_cognomi_degli_elenchi_simili_a_parole_restano_cognomi(persona, cognome):
    """Un cognome degli elenchi accanto a un nome o a un titolo si sostituisce sempre, anche se è una parola comune o
    dista poco da una («Rossi»/«rosso»); un cognome storpiato dall'OCR vicino tanto a una parola quanto a un cognome
    degli elenchi («Rossl») resta un cognome. Prima «Luca Gentile» e «Presente Gentile Luca,» tenevano il cognome
    vero."""
    f = giro(sessione(), f"Presente {persona}, che ha firmato il verbale.")
    assert not parola(cognome, f), f


def test_gentile_saluto_resta_parola():
    for t in ("Gentile Cliente, la contattiamo per il verbale.", "Gentile avvocato, si allega il verbale.",
              "Gentile Mario Rossi, si allega il verbale."):
        f = giro(sessione(), t)
        assert f.startswith("Gentile "), f
    f = giro(sessione(), "Gentile Mario Rossi, si allega il verbale.")
    assert not parola("Rossi", f) and not parola("Mario", f)


# --- Punto 6: importi, anni, protocolli e registri non cambiano --------------------------------------------------------

NUMERI_FERMI = [
    "Importo dovuto € 057.265,04 e saldo EUR 0.265,04; totale 057265,04.",
    "Importo €057.265,04, saldo EUR057.265,04, residuo 057.265,04€, rata 0.500,00 euro.",
    "IMPORTO\t057.265,04\nSALDO\t001.000,00\nTOTALE\t058.265,04\n",
    "Delibera del 12 marzo 2003, verbale del 05/06/2003, anno 2003.",
    "Atto del 12/O3/2OO3 e del l2.03.2003 e del 12marzo 2003.",
    "Assunto il 12/03/2003, scadenza 2023, rinnovo nel 2O23.",
    "Rep. n. 2003, Racc. n. 0203, prot.2023/45, prot. 2003-45, prot.n.2003/45, Prot.2003/45, R.G.2003/45.",
    "R.G. n. 4567/2003, reg.gen.1234/2003, RG2003/45, Mod.730/2003.",
    "Nell'anno2003 e nel2003, anno-2003, ANNO2003, Anno:2003, a.2003.",
    "Esercizio 2003, esercizio2003, Bilancio2003, bilancio_2003, 12 marzo2003, del2003, dal1999 al2003.",
    "Dichiarazione730/2003 e Dichiarazione 730/2003.",
    "Negli anni2003-2004 (Esercizio2003-2004), anno 2003/2004, a.s. 2003-2004, nel 2O03, anno2OO3.",
    "prot2003/45, reg2003/45, registro2003/45, protocollo2003/45, Prot.N.2003/45, RG.2003/45, Rep.2003/45.",
    "Importo € O57.265,O4, totale 057.265,04-, saldo -057.265,04, 057.265,O4 euro.",
    "registro 2003/45, registro n. 45/2003, Registro generale 2003/45, Reg. gen. n. 1234/2003, reg.gen.1234/2003.",
]


@pytest.mark.parametrize("testo", NUMERI_FERMI)
def test_importi_anni_e_registri_non_cambiano(testo):
    assert giro(sessione(), testo) == testo

def test_anno_attaccato_resta_e_il_codice_vero_cambia():
    """La regola non tocca i codici veri: lettere e cifre che non sono una parola seguita da un anno."""
    s = sessione()
    f = giro(s, "Codice pratica XK72003 e utente rossi1985, anno2003.")
    assert "anno2003" in f
    assert "XK72003" not in f


def test_nascita_cambia_anno_degli_atti_no():
    s = sessione()
    f = giro(s, "Mario Rossi nato a Roma il 12/03/1960, atto del 12/03/2003, nell'anno2003, importo 057.265,04.")
    assert "12/03/1960" not in f
    assert "atto del 12/03/2003, nell'anno2003, importo 057.265,04." in f


CODICI_PRATICA = [
    ("Sentenza n. SENT-871/2025", "SENT-871/2025"),
    ("N. accettazione:  RM-2025-018834", "RM-2025-018834"),
    ("Pratica amministrativa interna: CO-2026-0093.", "CO-2026-0093"),
    ("SCHEDA DI ADOZIONE n. AD-2026-114", "AD-2026-114"),
    ("Verbale di pubblicazione n. PUB-2026-044;", "PUB-2026-044"),
    ("codice pratica comunale SUE-2026-0198;", "SUE-2026-0198"),
    ("Ufficio rimborsi, rif. pratica NS-2026-0912", "NS-2026-0912"),
]


@pytest.mark.parametrize("cervellone", [False, True])
@pytest.mark.parametrize("testo,codice", CODICI_PRATICA)
def test_codice_sigla_anno_numero_cambia(testo, codice, cervellone):
    """«SENT-871/2025», «RM-2025-018834»: una sigla con l'anno e un numero è un codice di pratica e si sostituisce;
    resta fermo solo l'anno attaccato a una parola senza altro numero («anno-2003»)."""
    s = sessione() if cervellone else Sessione(Configurazione(seme=1))
    assert codice not in giro(s, testo)


PERSONE_VICINE_A_PAROLE = [
    (" Letto 11 - Nilde Cabona, dimissione prevista", ("Nilde", "Cabona")),
    ("Lascio a mio nipote Randazzo Salvo (detto \"Totò\"), figlio di mia", ("Randazzo", "Salvo")),
    ("aveva gia fatto la visita la dottoressa Vasilica Dumitru. io a giugno", ("Vasilica", "Dumitru")),
    ("[17:10] gigi (luigi): ha firmato il vicesindaco, tale Ezio Chiapale, un signore gentilissimo", ("Ezio", "Chiapale")),
]


@pytest.mark.parametrize("cervellone", [False, True])
@pytest.mark.parametrize("testo,parti", PERSONE_VICINE_A_PAROLE)
def test_persona_simile_a_una_parola_cambia(testo, parti, cervellone):
    """«Nilde Cabona» (cabina), «Ezio Chiapale» (chiamate), «la dottoressa Vasilica» (basilica): una lettera diversa che
    l'OCR non scambia mai non fa di un cognome una parola storpiata; la persona si sostituisce tutta."""
    s = sessione() if cervellone else Sessione(Configurazione(seme=1))
    f = giro(s, testo)
    for w in parti:
        assert not parola(w, f), f

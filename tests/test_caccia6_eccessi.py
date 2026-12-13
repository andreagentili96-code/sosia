"""Eccessi: parole, codici pubblici e denominazioni che non sono dati personali e che Sosia cambiava (uffici
giudiziari spezzati dall'OCR, righe maiuscole degli estratti conto, ECLI delle sentenze, «Riga» dei modelli fiscali,
nomi noti che in minuscolo sono parole comuni, numeri romani dopo un nome storico, luoghi formati da un nome comune e un
nome proprio), con la configurazione di chi passa molti documenti nella stessa sessione. Il testo deve restare identico
e il ripristino ridare il testo esatto. Tutti i dati sono inventati."""
from __future__ import annotations

from test_caccia_contabile import giro, parola, sessione


def test_ufficio_giudiziario_spezzato_dall_ocr_resta_vero():
    """«TRIBUN ALE DI SALERNO»: la parola spezzata dalla scansione faceva cambiare la città dell'ufficio."""
    for t in ("TRIBUN ALE DI SALERNO", "Tribu nale di Salerno", "Corte d'Ap pello di Napoli"):
        assert giro(sessione(), t) == t


def test_righe_maiuscole_degli_estratti_conto_non_sono_iban():
    """«ESTRATTO CONTO AL 31 DICEMBRE 2024 …»: la sigla «AL» con due cifre e parole maiuscole diventava un IBAN."""
    for t in ("ESTRATTO CONTO AL 31 DICEMBRE 2024 SALDO CONTABILE",
              "VERSAMENTO DE 12 MAGGIO 2024 CONTANTI SPORTELLO",
              "IT 2024 DICHIARAZIONE ANNUALE 3456"):
        assert giro(sessione(), t) == t


def test_iban_con_controllo_sbagliato_si_sostituisce_ancora():
    """Un IBAN in maiuscolo con la cifra di controllo sbagliata resta un dato da sostituire."""
    f = giro(sessione(), "Accredito su IBAN IT61 X054 2811 1010 0000 0123 457 entro il mese.")
    assert "0123 457" not in f and f.startswith("Accredito su IBAN ") and f.endswith(" entro il mese.")


def test_ecli_delle_sentenze_resta_identico():
    """«(ECLI:IT:CASS:2021:12345CIV)»: le cinque cifre attaccate alla sigla diventavano un CAP con la città."""
    t = "Si veda Cass. (ECLI:IT:CASS:2021:12345CIV) sul punto."
    assert giro(sessione(), t) == t


def test_riga_dei_modelli_fiscali_non_e_la_citta():
    """«Riga 12 del quadro RW»: «Riga» seguita da un numero diventava una città finta."""
    for t in ("Riga 12 del quadro RW", "RIGA 10 2023 0001"):
        assert giro(sessione(), t) == t


def test_parole_comuni_uguali_a_un_nome_noto_restano():
    """«Rosa Costa ha firmato. Il vino rosa costa poco.»: la frase in minuscolo prendeva il nome finto."""
    f = giro(sessione(), "Rosa Costa ha firmato. Il vino rosa costa poco.")
    assert not parola("Costa", f.split(".")[0]) and f.endswith(" ha firmato. Il vino rosa costa poco.")
    f = giro(sessione(), "Il sig. Aldo Mare. Il mare è calmo.")
    assert not parola("Aldo", f) and f.endswith(". Il mare è calmo.")
    f = giro(sessione(), "Il sig. Luca Vino. Il vino.")
    assert not parola("Luca", f) and f.endswith(". Il vino.")


def test_numeri_romani_dopo_un_nome_storico_restano():
    """«Università Federico II», «Papa Giovanni Paolo II»: il numero romano diventava un cognome in maiuscolo."""
    assert giro(sessione(), "Università Federico II di Napoli.").startswith("Università Federico II di ")
    for t in ("Udienza di Papa Giovanni Paolo II.", "Liceo Classico Vittorio Emanuele II.", "Re Carlo III d'Inghilterra."):
        assert giro(sessione(), t) == t


def test_numero_romano_dopo_nome_e_cognome_lascia_la_persona():
    """«Firma Marco Bellini III.»: con il cognome è una persona e si sostituisce; il numero romano resta."""
    f = giro(sessione(), "Firma Marco Bellini III.")
    assert not parola("Marco", f) and not parola("Bellini", f) and f.startswith("Firma ") and f.endswith(" III.")


def test_nome_comune_davanti_a_un_nome_proprio_non_e_una_persona():
    """«Teatro Massimo», «Ponte Vittorio», «Costa Azzurra», «Aeroporto Leonardo da Vinci»: diventavano persone."""
    for t in ("Teatro Massimo e Ponte Vittorio. Vado in Costa Azzurra.", "Partita allo Stadio Diego."):
        assert giro(sessione(), t) == t
    assert giro(sessione(), "Atterro all'Aeroporto Leonardo da Vinci.").startswith("Atterro all'Aeroporto Leonardo da ")


def test_cognome_che_e_un_luogo_davanti_al_nome_resta_una_persona():
    """«Costa Mario», «Villa Marco»: un cognome diffuso davanti al nome si sostituisce ancora."""
    f = giro(sessione(), "Costa Mario e Villa Marco presenti.")
    assert not parola("Costa", f) and not parola("Mario", f) and not parola("Villa", f) and f.endswith(" presenti.")

"""Casi limite e robustezza: caratteri Unicode insoliti, segnaposti già scritti nel testo, tabelle e JSON passati
come testo, sessioni grandi. Tutti i dati sono inventati."""
import json
import time
import unicodedata

import pytest

from sosia import Configurazione, Sessione
from sosia.cassaforte import Cassaforte


def sessione(**kw):
    return Sessione(Configurazione(seme=1, **kw))


# ------------------------------------------------------------------ caratteri insoliti
def test_surrogato_solitario_non_ferma_la_pseudonimizzazione_ne_il_salvataggio(tmp_path):
    """Un testo letto con errori di codifica (o un JSON con «\\ud83d») può contenere un surrogato solitario: Sosia
    non deve fermarsi, e la sessione che lo contiene deve potersi salvare e ricaricare."""
    s = sessione()
    t = "Il sig. Mario Rossi \ud83d ha firmato. Codice \udcff in coda."
    e = s.pseudonimizza(t)
    assert "Rossi" not in e.testo
    assert s.ripristina(e.testo).testo == t
    s._segnaposto("pezzo con surrogato \ud83d")
    c = Cassaforte(tmp_path, metodo="parola", parola="prova-inventata")
    c.salva(s, "limite")
    s2 = c.carica("limite")
    assert s2.ripristina(e.testo).testo == t
    assert "pezzo con surrogato \ud83d" in s2.segnaposti.values()


# ------------------------------------------------------------------ segnaposti già scritti nel testo
def test_segnaposti_scritti_nel_testo_non_inghiottono_il_documento():
    """Un testo che contiene già dei ⟦Sn⟧ (un testo pseudonimizzato ripassato, o un altro sistema) uguali a quelli
    della sessione: i nuovi segnaposti non devono coincidere con quelli scritti, e il documento non deve diventare un
    unico segnaposto."""
    s = sessione()
    for i in range(30):
        s._segnaposto(f"pezzo vero {i}")
    scritti = " ".join(f"⟦S{i}⟧" for i in range(1, 40))
    t = f"Testo di un altro sistema: {scritti}. Firmato il sig. Mario Rossi."
    e = s.pseudonimizza(t)
    assert s.ripristina(e.testo).testo == t
    assert "Rossi" not in e.testo
    assert "Testo di un altro sistema" in e.testo and "Firmato il sig." in e.testo
    assert e.testo.count("⟦S") <= 40  # uno per segnaposto scritto, non uno per tutto il testo


def test_numeri_dei_segnaposti_scritti_restano_uguali():
    """«⟦S1000⟧» scritto nel testo non è un codice: le cifre non si cambiano."""
    s = sessione()
    t = "Riferimenti: " + " ".join(f"⟦S{i}⟧" for i in range(1000, 1010)) + ". Firmato il sig. Mario Rossi."
    e = s.pseudonimizza(t)
    assert s.ripristina(e.testo).testo == t
    for i in range(1000, 1010):
        assert f"⟦S{i}⟧" in e.testo


def test_segnaposti_numerosi_senza_tempi_quadratici():
    """Con centinaia di migliaia di segnaposti in mappa, un segnaposto nuovo non scorre tutta la mappa."""
    s = sessione()
    t0 = time.perf_counter()
    for i in range(30000):
        s._segnaposto(f"pezzo {i}")
    assert time.perf_counter() - t0 < 3.0
    assert s._segnaposto("pezzo 17") == s._segnaposto("pezzo 17")
    assert len(set(s.segnaposti.values())) == len(s.segnaposti)
    s2 = Sessione.da_dizionario(json.loads(json.dumps(s.a_dizionario())))
    tok = s2._segnaposto("pezzo 29999")
    assert s2.segnaposti[tok] == "pezzo 29999" and len(s2.segnaposti) == 30000


def test_intervalli_rispondono_come_il_confronto_con_tutti():
    """Le zone ferme si interrogano in tempo logaritmico (testi interi da centinaia di migliaia di caratteri erano
    quadratici): le risposte devono restare quelle del confronto con ogni intervallo."""
    import random
    from sosia.sessione import _Intervalli
    rng = random.Random(3)
    for _ in range(300):
        iv = [(a, a + rng.randint(0, 30)) for a in (rng.randint(0, 200) for _ in range(rng.randint(0, 12)))]
        z = _Intervalli(iv)
        for _ in range(30):
            i = rng.randint(0, 230)
            f = i + rng.randint(0, 20)
            assert z.tocca(i, f) == any(a < f and i < b for a, b in iv)
            assert z.contiene(i, f) == any(a <= i and f <= b for a, b in iv)


def test_registrare_persone_con_mappa_grande_non_scorre_la_lista():
    s = sessione()
    s.persone.extend({"nomi": [f"n{i}"], "cognome": f"c{i}"} for i in range(60000))
    s2 = Sessione.da_dizionario(json.loads(json.dumps(s.a_dizionario())))
    for x in (s, s2):
        t0 = time.perf_counter()
        for _ in range(1500):
            x.registra_persona("Mario", "Rossi")
        assert time.perf_counter() - t0 < 2.0  # scorrendo la lista: circa 7 secondi
        assert x.persone.count({"nomi": ["mario"], "cognome": "rossi"}) == 1 and len(x.persone) == 60001


# ------------------------------------------------------------------ spazi, invisibili, legature, accenti scomposti
_STRANI = [
    ("spazio non separabile", "Il sig. Mario Rossi, nato il 12/03/1980, e la sig.ra Anna Bianchi.",
     ["Rossi", "Bianchi"]),
    ("larghezza zero", "Il sig. Ma​rio Ros​si e la sig.ra Giu‍lia Espo⁠sito sono parti.",
     ["Mario", "Rossi", "Giulia", "Esposito"]),
    ("trattino morbido", "Il sig. Ma­rio Ros­si è nato a Napoli il 12/03/1980.", ["Mario", "Rossi"]),
    ("legature", "Il sig. Raﬀaele Coﬁno e la sig.ra Steﬀania Baﬃ sono parti.", ["Raffaele", "Cofino", "Steffania"]),
    ("accenti scomposti", unicodedata.normalize("NFD", "Il sig. Nicolò Cuccù, nato a Forlì il 12/03/1980."),
     ["Nicolò", "Cuccù", "Forlì"]),
    ("larghezza piena", "Il sig. Ｍａｒｉｏ Ｒｏｓｓｉ, C.F. ＲＳＳＭＲＡ８０Ｃ１２Ｈ５０１Ｚ.", ["Mario", "Rossi", "RSSMRA80C12H501Z"]),
]


def _lettura(t: str) -> str:
    """Come lo legge un modello: senza invisibili, con spazi normali e forme composte."""
    t = "".join(c for c in t if c not in "​‌‍⁠﻿­")
    return unicodedata.normalize("NFKC", t).replace(" ", " ")


@pytest.mark.parametrize("caso,testo,veri", _STRANI, ids=[c[0] for c in _STRANI])
def test_caratteri_insoliti_non_nascondono_i_dati(caso, testo, veri):
    s = sessione()
    e = s.pseudonimizza(testo)
    letto = _lettura(e.testo)
    for v in veri:
        assert v not in letto, f"{caso}: «{v}» resta in chiaro in {e.testo!r}"
    assert s.ripristina(e.testo).testo == testo


def test_ufficio_con_spazio_stretto_torna_com_era_anche_se_la_citta_diventa_un_finto():
    """«INPS DI SALERNO» resta all'andata; se dopo «Salerno» diventa il finto di un'altra città, al ritorno la zona
    va riconosciuta come all'andata (sul testo normalizzato), o tornava «INPS DI PERUGIA»."""
    s = _cervellone()
    t = "Firmato: avv. Arianna Ferrari\n\nINPS DI SALERNO\nR.G. n. 6104/2020\n\nIl sig. Massimo Aloisi è comparso."
    e = s.pseudonimizza(t)
    assert "INPS DI SALERNO" in e.testo
    s._valore("CITTA", "Perugia", lambda: "Salerno")
    assert s.ripristina(e.testo).testo == t


def test_spazi_non_separabili_nei_valori_restano():
    """«+39 333 123 4567»: il telefono finto riprende gli spazi dell'originale, niente segnaposto."""
    s = sessione()
    t = "Il sig. Mario Rossi, tel. +39 333 123 4567."
    e = s.pseudonimizza(t)
    assert "⟦S" not in e.testo and "333 123 4567" not in e.testo
    assert s.ripristina(e.testo).testo == t


# ------------------------------------------------------------------ tabelle e JSON scritti come testo
def _cervellone():
    return Sessione(Configurazione(seme=1, date="nascita", fuga_sensibili=True, atti_pubblici=True))


_TABELLE = [
    ("json", '{"nome": "Lucia", "cognome": "Bortolami", "nascita": "1961-11-03", "cf": "BRTLCU61S43F205X"}'),
    ("json chiavi inglesi", '{"name": "Paolo", "surname": "Ferretti", "data_nascita": "03/11/1961", "telefono": "333 1234567"}'),
    ("markdown", "| Nome | Cognome | Data di nascita | Importo |\n|---|---|---|---|\n"
                 "| Lucia | Bortolami | 03/11/1961 | € 50,00 |"),
    ("markdown spezzato", "| Nome | Cognome | CF | Data di nascita | Importo |\n|---|---|---|---|---|\n"
                          "| Lucia | Bortolami | BRTLCU61S43F205X\n| 03/11/1961 | € 50,00 |"),  # a capo della scansione
    ("csv", "nome;cognome;cf;data_nascita;importo\nLucia;Bortolami;BRTLCU61S43F205X;1961-11-03;50"),
    ("foglio", "[[foglio Clienti]]\nNome\tCognome\tNato il\nLucia\tBortolami\t1961-11-03 00:00:00"),
]


@pytest.mark.parametrize("caso,testo", _TABELLE, ids=[c[0] for c in _TABELLE])
def test_persone_e_nascite_nelle_tabelle_scritte_come_testo(caso, testo):
    s = _cervellone()
    e = s.pseudonimizza(testo)
    for v in ("Lucia", "Bortolami", "Paolo", "Ferretti", "1961-11-03", "03/11/1961"):
        assert v not in e.testo, f"{caso}: «{v}» resta in chiaro in {e.testo!r}"
    assert s.ripristina(e.testo).testo == testo


def test_tabelle_senza_persone_restano_uguali():
    """«Nome | Prezzo»: nomi di prodotti e voci, nessun dato personale accanto: non diventano persone."""
    s = _cervellone()
    t = "| Nome | Prezzo |\n|---|---|\n| Affitto | 500 |\n| Bollette | 120 |\n" + '{"nome": "Contratto quadro", "anno": "2021"}'
    assert s.pseudonimizza(t).testo == t
    assert not s.unita


# ------------------------------------------------------------------ sessione grande: vie note che sono parole
def test_via_nota_non_cambia_la_citta_e_le_parole_nei_documenti_successivi():
    s = _cervellone()
    s.pseudonimizza("Il sig. Mario Rossi abita in via Roma 12, Milano, e lavora in Piazza Dante 5.")
    f = s.pseudonimizza("Come scrisse Dante nella Commedia, il cammino è lungo.").testo
    assert "Dante" in f
    f = s.pseudonimizza("Il sig. Paolo Bianchi è nato a Roma il 03/04/1970.").testo
    via_roma = s.valori["VIA|roma"]["f"]
    assert via_roma not in f and "Roma" not in f
    # la via con il suo tipo di strada o con il civico si sostituisce ancora
    f = s.pseudonimizza("Recapito: Piazza Dante 5.").testo
    assert "Dante" not in f


def test_data_di_nascita_con_la_riga_spezzata_dalla_scansione():
    s = _cervellone()
    for t, data in (("La sig.ra Andreea D'Angelo, nata a Ravenna\n(RA) il 26/08/1992, è comparsa.", "26/08/1992"),
                    ("Il sig. Ivo Ferretti, nato a Lucca\nil 03/02/1971, è comparso.", "03/02/1971"),
                    ("La sig.ra Tiziana Pozzi, nata a Pavia (PV) il\n02/02/1962, C.F. …", "02/02/1962"),
                    ("Il sig. Miguel Dell'Orto, nat0 a Ancona (AN) il 27/08/1948, residente", "27/08/1948"),
                    ("Il sig. Giorgio Galimberti, nato a Pistoia (PT) l1 26/12/1964, C.F. …", "26/12/1964"),
                    ("Il sig. Carmine Gargiulo, nato a\r\nMilano (MI) il 25/06/1949, C.F. …", "25/06/1949"),
                    ("Il sig. Giorgio Bevilacqua, nato a R0vig0 (RO) il 06/09/1974, C.F. …", "06/09/1974")):
        e = s.pseudonimizza(t)
        assert data not in e.testo
        assert s.ripristina(e.testo).testo == t
    # un a capo vero stacca ancora: la data del verbale non è una nascita
    for t in ("Il sig. Ivo Ferretti, nato a Lucca\nVerbale del 03/02/2024.", "Ivo Ferretti, nato a Lucca\n\n03/02/2024"):
        assert "03/02/2024" in s.pseudonimizza(t).testo


def test_email_spezzata_dalla_scansione_prima_della_chiocciola():
    s = _cervellone()
    t = "Il sig. Abdel Capasso, e-mail abdel.capass o35@esempio-posta.it;\nvisita www.esempio.it info@esempio.it oggi"
    e = s.pseudonimizza(t)
    assert "abdel" not in e.testo.lower() and "capass" not in e.testo.lower()
    assert "www.esempio.it " in e.testo  # un sito prima di un indirizzo resta un sito
    assert s.ripristina(e.testo).testo == t
    for t in ("e-mail francesca.bertolini15@esempi\no-posta.it;\nfine", "scrivere a asia.cerri58@es empio-posta.it, grazie",
              "mail cesare.palmieri81@esempio-po sta.it.", "tel. 322 7058985, pawel.si lvestri42@esempio-posta.it.",
              "e-mail rosaria.v entura00@esempio-p osta.it.", "e-mail gennaro.frau43@esempio-p osta.lt.",
              "tel. 333 1234567, annunziata.scot\nti43@esempio-posta.it.\n\nLa somma"):
        e = s.pseudonimizza(t)
        assert not any(w in e.testo for w in ("bertolini", "cerri58", "palmieri", "pawel", "rosaria", "frau", "annunziata"))
        assert s.ripristina(e.testo).testo == t
    t = "contatti: info@studio.it oppure\nsegreteria@studio.it per\ninformazioni sulla pratica."
    assert "per\ninformazioni sulla pratica." in s.pseudonimizza(t).testo


def test_colonna_nome_con_il_nominativo_intero():
    """Una colonna «Nome» che contiene «Ferrari Chantal Rina» (senza colonna del cognome) è il nominativo: il cognome
    non deve diventare un nome, o nei documenti dopo «S. Ferrari» resta vero."""
    s = _cervellone()
    s.pseudonimizza("[[foglio Clienti]]\nNome\tCodice fiscale\tImporto\nFerrari Chantal Rina\tFRRCNT66D41F704M\t90417.55")
    assert s.unita["ferrari"]["ruolo"] == "cognome"
    s.pseudonimizza("Il sig. Sandro Ferrari, nato a Pistoia (PT) il 02/07/1990.")
    t = "Il codice fiscale FRRSDR90L02G713L corrisponde a S. Ferrari."
    e = s.pseudonimizza(t)
    assert "Ferrari" not in e.testo and s.ripristina(e.testo).testo == t


def test_cognome_che_e_un_tipo_di_strada_seguito_dal_nome():
    """«CASALE ROSARIA ha depositato»: era un indirizzo di campagna e il finto «CASALE DELLE CAMELIE» teneva il cognome."""
    s = _cervellone()
    t = "La sig.ra Rosaria Casale è comparsa.\nCASALE ROSARIA ha depositato la memoria. Riva Marco ha firmato."
    e = s.pseudonimizza(t)
    assert "casale" not in e.testo.lower() and "Riva" not in e.testo and "Marco" not in e.testo
    assert s.ripristina(e.testo).testo == t
    e = s.pseudonimizza("Abita in Casale dei Pini 4, località Riva Bella.")
    assert "Casale" in e.testo  # un casale resta un indirizzo (cambia il nome, non il tipo)


def test_finto_di_una_pratica_dentro_una_data_non_si_ripristina():
    """La mappa cresce: il finto «11/2024» di un numero di pratica nato dopo non deve cambiare la data vera
    «08/11/2024» di un testo pseudonimizzato prima (né «08.11.2024»)."""
    s = _cervellone()
    s._valore("PRATICA", "15/2024", lambda: "11/2024")
    s._valore("NUMERO", "331", lambda: "08")
    for t in ("Il contratto è del 08/11/2024, come da verbale.", "Data: 08.11.2024", "fattura del 08-11-2024"):
        assert s.ripristina(t).testo == t
    assert s.ripristina("ricorso R.G. n. 11/2024").testo == "ricorso R.G. n. 15/2024"


def test_telefono_in_una_cella_di_csv_con_la_virgola():
    s = _cervellone()
    t = ("nome,cognome,iban,telefono,importo\nCamilla,Olivieri,IT45W0200877763170669074391,361 9960308,76165.29\n"
         "Paolo,Ferretti,,\"333 1234567\",12.50")
    e = s.pseudonimizza(t)
    assert "9960308" not in e.testo and "\"333 1234567\"" not in e.testo
    assert "76165.29" in e.testo and "12.50" in e.testo
    assert s.ripristina(e.testo).testo == t


# ------------------------------------------------------------------ tempi su input fatti apposta
@pytest.mark.parametrize("motivo", ["\t", " ", "O", "RSSMRA", "l'", "aB3+", "A.", "Rossi-",
                                    "Mario Rossi" + " " * 6000 + "12/03/1980\n"],
                         ids=lambda m: repr(m) if len(m) < 10 else "righe di spazi")
def test_file_lunghe_senza_tempi_quadratici(motivo):
    """Righe di foglio con migliaia di celle vuote, blocchi base64, parole lunghissime: prima 10.000 caratteri
    costavano fino a 30 secondi."""
    s = sessione()
    t = "Il sig. Mario Rossi scrive: " + (motivo * (20000 // len(motivo) + 1))[:20000] + " fine."
    t0 = time.perf_counter()
    e = s.pseudonimizza(t)
    assert time.perf_counter() - t0 < 6.0
    assert s.ripristina(e.testo).testo == t


def test_spazi_non_separabili_restano_nel_finto():
    """Fuori dalle sostituzioni il testo resta identico: gli spazi non separabili non diventano spazi normali."""
    s = sessione()
    t = "Il sig. Mario Rossi ha versato € 1.234,00 il 15/06/2021."
    e = s.pseudonimizza(t)
    assert e.testo.count(" ") == 3 and "ha versato € 1.234,00 il " in e.testo
    a, b = s.unita["mario"]["f"], s.unita["rossi"]["f"]
    assert f"{a} {b}" in e.testo
    assert s.ripristina(e.testo).testo == t

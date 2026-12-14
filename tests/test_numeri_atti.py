"""I numeri degli atti non cambiano mai: ruoli (RG, R.G., R.N.G., RGNR), sentenze, decreti, ordinanze, fatture,
protocolli, delibere, determine, numeri dopo «n.» o «N.» e ogni numero nella forma numero/anno, anche storpiati
dall'OCR. Lo stesso numero ha la stessa sorte in tutto il documento. Cambiano solo i codici personali (codice fiscale,
IBAN, telefono, tessera). «sosia verifica» conta i numeri di atti cambiati. Tutti i nomi e i numeri sono inventati."""
import re

import pytest

from sosia import Configurazione, Sessione
from sosia import riconoscitori as R

# almeno 20 numeri di atti in forme diverse, anche come li legge l'OCR; nessun nome, nessun dato personale
ATTI = """Causa iscritta al RG n. 4003/2016 del Tribunale.
Nel procedimento R.G. 4003/2016, poi RG n, 4003 e r. 4003 (OCR), il giudice ha deciso.
Vedi anche r. 449/2019, R.N.G. 449/2019, RNG 449/2019 e N.R.G. n. 449/2019.
La sentenza n. 1287/2020 e la sentenza 1287/2020 sono state depositate; sent. n. 1287/2020.
Decreto ingiuntivo n. 5521/2018 e decr. 5521/2018. Ordinanza n. 77/2021 del giudice. Ord. n° 78/2021.
Fattura n. 345/2019, fattura 346/2019, Fatt. n. 347/2019, ft. 348/2019. Fattura n. 349 del 2019.
Protocollo n. 2018/197348 e prot. 9981/2022; Prot. n. 9982/2022.
Delibera n. 412/2017, deliberazione n. 413/2017. Determina n. 88/2015 e determina dirigenziale n. 89/2015.
Il ruolo 3310/2014 e il ruolo generale n. 3310/2014. N. 6642/2013 e n. 6642/2013 del registro.
Si richiama il numero 7781/2011 e ancora 7781/2011 in calce. RGNR 12345/2019 e R.G.N.R. n. 12345/2019.
Atto n. 553/2016 e n.553/2016 e N.553/2016 e Nr. 553/2016 e nr 554/2016. Ruolo n° 2290/2022.
OCR: R.G. n. 4OO3/2016, RG n. 44l/2019, sentenza n. I287/2020, ruolo n. 33 10/2014.
Numeri con lettera: n. 512/2020-A, R.G. 7001/2021/B. Repertorio n. 1500, Cron. n. 2501.
"""


# forme trovate nei documenti veri, con numeri inventati: registro dei ricorsi del TAR con gli zeri davanti, lo stesso
# numero senza zeri, protocolli, sigle puntate, parole corte davanti, numeri lunghi, date OCR sporche
TAR = """===/N. 00731/2023 REG.RIC.
N. 00731/2023 REG.PROV.COLL.
N.
00731/2023 REG.RIC.
sul ricorso numero di registro generale 731 del 2023, proposto da Ermenegildo Pastorelli
(ricorso n. 731/2023), ric. n. 731/2023, R.G. 731/2023, n. 00731.
Con prot. n. 8162/2023, n. prot. 14975/2023, prot.n.8163/2023 e Prot.N. 8164/2023.
Visto il D.D.G. 452/2023, il R.G.N. 452/2023, il D.D. 453/2023 e la D.G.R.C. n. 454/2023.
(dec. 8/2024), (DCA 9/2024), ord 9113/2022, vd 9114/2022, Ns 9115/2022.
Il sig. Pastorelli, ru 924571/2019, rif 924572/2019.
Notificato il 04/11/2022/2022 e il 31/11/2019 al sig. Pastorelli.
"""


def _s(atti_pubblici=False, seme=5):
    return Sessione(Configurazione(seme=seme, date="nascita", fuga_sensibili=True, aziende=False,
                                   atti_pubblici=atti_pubblici, scadenza_ore=24 * 365))


def _numeri(testo):
    return re.findall(r"\d+", testo)


@pytest.mark.parametrize("atti_pubblici", [False, True])
@pytest.mark.parametrize("seme", [1, 5, 9])
def test_numeri_degli_atti_restano_identici(atti_pubblici, seme):
    s = _s(atti_pubblici, seme)
    assert len(re.findall(r"\d+/\d+", ATTI)) >= 20
    e = s.pseudonimizza(ATTI, usa_ner=False)
    assert e.testo == ATTI
    assert s.ripristina(e.testo).testo == ATTI


def test_stesso_numero_stessa_sorte_accanto_a_un_nome():
    s = _s()
    testo = ("Il sig. Ermenegildo Pastorelli ha proposto ricorso, RG n. 4003/2016.\n"
             "Nel R.G. 4003/2016 il sig. Pastorelli chiede; RG n, 4003 (lettura OCR); r. 4003.\n"
             "La causa 449/2019 e la successiva R.N.G. 449/2019 riguardano il sig. Pastorelli; r. 449.\n")
    e = s.pseudonimizza(testo, usa_ner=False)
    assert "Pastorelli" not in e.testo
    assert _numeri(e.testo) == _numeri(testo)
    assert s.ripristina(e.testo).testo == testo


def test_sessione_che_ha_gia_visto_il_numero_come_codice():
    """Un numero imparato da un documento precedente come codice non cambia in un atto dopo."""
    s = _s()
    s.pseudonimizza("Codice pratica ZX-4003/2016 del cliente.", usa_ner=False)
    testo = "Il ruolo RG n. 4003/2016 e la sentenza n. 1287/2020."
    assert s.pseudonimizza(testo, usa_ner=False).testo == testo


def test_codici_personali_si_sostituiscono_ancora():
    s = _s()
    testo = ("Il sig. Ermenegildo Pastorelli, C.F. PSTRNG70A01H703L, tel. n. 333 1234567, cell. 347 7654321, "
             "tessera sanitaria n. 80380001234567890123, IBAN IT60 X054 2811 1010 0000 0123 456.\n"
             "Sentenza n. 1287/2020, RG n. 4003/2016.\n")
    finto = s.pseudonimizza(testo, usa_ner=False).testo
    for vero in ("PSTRNG70A01H703L", "1234567", "7654321", "80380001234567890123", "0123 456", "Pastorelli"):
        assert vero not in finto, (vero, finto)
    assert "Sentenza n. 1287/2020, RG n. 4003/2016." in finto


def test_data_di_nascita_si_sposta_ancora():
    s = _s()
    testo = "Il sig. Ermenegildo Pastorelli, nato a Napoli il 12/03/1980, RG n. 4003/2016."
    finto = s.pseudonimizza(testo, usa_ner=False).testo
    assert "12/03/1980" not in finto
    assert "RG n. 4003/2016." in finto


def test_civico_non_e_un_numero_di_atto():
    zone = R.numeri_atti("RG n. 449/2019. Abita in Via Garibaldi n. 449, Napoli.")
    testo = "RG n. 449/2019. Abita in Via Garibaldi n. 449, Napoli."
    assert [testo[a:b] for a, b in zone] == ["449/2019"]


def test_verifica_conta_i_numeri_di_atti_cambiati(tmp_path, monkeypatch, capsys):
    from sosia.cassaforte import Cassaforte
    from sosia.cli import principale
    monkeypatch.setenv("SOSIA_PAROLA", "una-parola-lunga-di-prova")
    cassa = Cassaforte(tmp_path / "cassa")
    s = _s()
    # una sessione delle versioni vecchie: il numero di ruolo era entrato in mappa con un finto
    cambiato = s._valore("PRATICA", "4003/2016", lambda: "9247/2016")["f"]
    assert cambiato == "9247/2016"
    cassa.salva(s, "cervellone")
    cartella = tmp_path / "testi"
    cartella.mkdir()
    (cartella / "a.txt").write_text(f"RG n. {cambiato} e sentenza n. 1287/2020.\n", encoding="utf-8")
    (cartella / "b.txt").write_text(ATTI, encoding="utf-8")
    principale(["--cassaforte", str(tmp_path / "cassa"), "verifica", "--sessione", "cervellone", str(cartella)])
    out = capsys.readouterr().out
    assert re.search(r"Numeri di atti cambiati: 1\b", out), out


@pytest.mark.parametrize("atti_pubblici", [False, True])
@pytest.mark.parametrize("seme", [3, 7])
def test_forme_del_tar_protocolli_e_sigle_restano_vere(atti_pubblici, seme):
    s = _s(atti_pubblici, seme)
    e = s.pseudonimizza(TAR, usa_ner=False)
    assert "Pastorelli" not in e.testo
    assert _numeri(e.testo) == _numeri(TAR), e.testo
    assert s.ripristina(e.testo).testo == TAR


def test_zeri_davanti_e_senza_zeri_restano_veri_anche_con_la_mappa_vecchia():
    """Una sessione delle versioni vecchie con questi numeri già in mappa: restano veri lo stesso."""
    s = _s()
    for i, v in enumerate(("00731/2023", "731/2023", "8/2024", "14975/2023", "924571/2019")):
        s._valore("PRATICA", v, lambda i=i: f"{6100 + i}/2001")
    e = s.pseudonimizza(TAR, usa_ner=False)
    assert _numeri(e.testo) == _numeri(TAR), e.testo
    assert "⟦" not in e.testo


def test_mese_e_anno_dopo_una_parola_di_data_restano_date():
    assert R.numeri_atti("Competenza del 7/2025 e del 07/2025.") == []
    t = "Visto il dec. 7/2025 del dirigente."
    assert [t[a:b] for a, b in R.numeri_atti(t)] == ["7/2025"]

"""Difetti di riconoscimento trovati nella caccia agli errori (dicembre 2026). Solo dati inventati."""
import pytest

from sosia import Configurazione, Sessione

MODI = {"bilanciata": {}, "fuga": {"modalita": "fuga", "blocca_fughe": False}, "sensibili": {"fuga_sensibili": True}}


def _giro(s, t):
    e = s.pseudonimizza(t)
    assert s.ripristina(e.testo).testo == t
    return e.testo


def _s(modo="bilanciata"):
    return Sessione(Configurazione(seme=3, **MODI[modo]))


# ------------------------------------------------------------------------------------------- fughe
@pytest.mark.parametrize("modo", list(MODI))
@pytest.mark.parametrize("t,veri", [
    ("Bracalenti Giuseppe ha dichiarato.", ("Bracalenti", "Giuseppe")),
    ("Compaiono Bracalenti Giuseppe e Zampetti Anna.", ("Bracalenti", "Zampetti")),
    ("Il paziente Pelavecchi R. è stato ricoverato.", ("Pelavecchi",)),
    ("Presente Ferrandi M., difeso dall'avv. Bianchi L.", ("Ferrandi", "Bianchi")),
    ("ROSSI M. ha dichiarato.", ("ROSSI",)),
    ("Presente Rossi M. in udienza.", ("Rossi",)),
])
def test_cognome_davanti_al_nome_o_all_iniziale(modo, t, veri):
    u = _giro(_s(modo), t)
    for v in veri:
        assert v not in u, v


@pytest.mark.parametrize("modo", list(MODI))
@pytest.mark.parametrize("t,vero", [
    ("C.F. FRR CRL 85M41 G482X", "FRR CRL"),
    ("codice fiscale frr crl 85m41 g482x", "frr crl"),
    ("IBAN: IT 60 X 05428 11101 000000123456", "05428 11101"),
    ("IBAN it60 x054 2811 1010 0000 0123 456", "x054 2811"),
])
def test_codici_scritti_a_gruppi(modo, t, vero):
    u = _giro(_s(modo), t)
    assert vero not in u


@pytest.mark.parametrize("modo", list(MODI))
def test_nome_noto_nei_nomi_di_file(modo):
    s = _s(modo)
    u = _giro(s, "Il dott. Elvio Zampetti, file Zampetti_Elvio_referto.pdf e zampetti_elvio_cartella.pdf.")
    assert "Zampetti" not in u and "zampetti" not in u


# ------------------------------------------------------------------------- parole alterate per errore
@pytest.mark.parametrize("modo", list(MODI))
@pytest.mark.parametrize("t", [
    "Secondo Cass. SS.UU. n. 11747/2019 il principio è chiaro.",
    "Cass. civ. SS.UU. 11 luglio 2019 n. 18287.",
    "Cass., SS.UU., n. 11747/2019.",
    "Cfr. CGUE, C-311/18, punto 42.",
])
def test_precedenti_sezioni_unite_e_corte_ue(modo, t):
    assert _giro(_s(modo), t) == t


@pytest.mark.parametrize("modo", list(MODI))
@pytest.mark.parametrize("t,frammento", [
    ("Il sig. Elvio Zampetti è ricoverato in Medicina Interna.", "Medicina Interna"),
    ("Il sig. Elvio Zampetti è ricoverato in Medicina d'Urgenza.", "Medicina d'Urgenza"),
    ("Ricoverata all'Ospedale Santissima Annunziata.", "Santissima Annunziata"),
    ("Dimesso dall'Ospedale Maria Vittoria di Torino.", "Ospedale Maria Vittoria"),
    ("Ospite della Clinica Villa Serena.", "Clinica Villa Serena"),
])
def test_reparti_e_ospedali(modo, t, frammento):
    assert frammento in _giro(_s(modo), t)


@pytest.mark.parametrize("modo", list(MODI))
@pytest.mark.parametrize("t,frammento", [
    ("Il sig. Elvio Zampetti abita in Via Roma 3, Fraz. Villanova.", "Fraz."),
    ("Il sig. Elvio Zampetti abita in Via Roma 3, Piano Terra.", "Piano Terra"),
    ("Coordinate: ABI 05428 CAB 11101.", "CAB"),
])
def test_parole_dopo_un_indirizzo(modo, t, frammento):
    assert frammento in _giro(_s(modo), t)


@pytest.mark.parametrize("t", ["IN DATA ODIERNA IL GIUDICE HA DECISO.", "CESSIONE PRO SOLUTO DEL CREDITO."])
def test_frasi_giuridiche_maiuscole_in_fuga(t):
    assert _giro(_s("fuga"), t) == t


# ---------------------------------------------------------------------------- mappa della sessione
def test_esito_in_memoria_non_vale_se_un_alias_nuovo_coincide_col_testo():
    s = Sessione(Configurazione(seme=4))
    a = "Il fiume Ottolini straripa."
    s.pseudonimizza(a, usa_ner=False)
    s.pseudonimizza("Gian Luca Verdi abita qui.", usa_ner=False)
    e = s.pseudonimizza(a, usa_ner=False)
    assert s.ripristina(e.testo).testo == a


def test_esito_in_memoria_e_date_di_nascita_finte():
    s = Sessione(Configurazione(seme=3, date="nascita"))
    b = "Contratto firmato il 19/07/1978 dalle parti."
    s.pseudonimizza(b, usa_ner=False)
    s.pseudonimizza("Mario Rossi, nato il 12/03/1980.", usa_ner=False)
    assert s.ripristina(s.pseudonimizza(b, usa_ner=False).testo).testo == b


# ------------------------------------------------------------------ lo stesso dato scritto in altro modo
@pytest.mark.parametrize("modo", list(MODI))
@pytest.mark.parametrize("t,veri", [
    ("Il sig. Nicolò Bertè. Poi Nicolo Berte.", ("Nicolo", "Berte")),
    ("Il sig. Nicolò Bertè e NICOLO' BERTE'.", ("NICOLO'", "BERTE'")),
    ("Il sig. Luigi D'Amico. Poi Luigi D’Amico.", ("D’Amico",)),
    ("Il sig. Luigi D’Amico. Poi D'AMICO Luigi.", ("D'AMICO", "Luigi")),
    ("Il sig. Mario Rossi. Il sig. mario rossi.", ("mario rossi",)),
    ("Anna Maria Bianchi, Anna Bianchi, A.M. Bianchi", ("A.M.",)),
    ("Paolo Maria Bianchi ha firmato.", ("Paolo",)),
    ("Causa n. 812/2023 R.G., poi 812/23.", ("812/23",)),
])
def test_stesso_dato_in_altra_forma(modo, t, veri):
    u = _giro(_s(modo), t)
    for v in veri:
        assert v not in u, (v, u)


@pytest.mark.parametrize("modo", list(MODI))
@pytest.mark.parametrize("t,veri", [
    ("Profilo: https://www.esempio.it/utenti/elvio.zampetti e il sig. Elvio Zampetti.", ("zampetti",)),
    ("Presenti: Giovanni Rossi, Benedetto Lanzi, Carla Neri.", ("Benedetto", "Lanzi")),
])
def test_indirizzi_web_ed_elenchi(modo, t, veri):
    u = _giro(_s(modo), t)
    for v in veri:
        assert v not in u.lower() if v.islower() else v not in u, (v, u)


@pytest.mark.parametrize("modo", list(MODI))
def test_email_nome_mai_visto_prima(modo):
    s = _s(modo)
    _giro(s, "Avv. Arnaldo De Santorio, studio in Roma.")
    u = _giro(s, "Scrivere a ubaldo.desantorio@esempio.it per la pratica.")
    assert "ubaldo" not in u.lower() and "desantorio" not in u.lower()


def test_stesso_pezzo_stesso_segnaposto_anche_dopo_la_riapertura():
    import json
    s = Sessione(Configurazione(seme=3))
    a = s._segnaposto("il 20/02/2023")
    assert s._segnaposto("il 20/02/2023") == a and s._segnaposto("altro") != a
    s2 = Sessione.da_dizionario(json.loads(json.dumps(s.a_dizionario())))
    assert s2._segnaposto("il 20/02/2023") == a
    assert s2._segnaposto("nuovo") not in (a, s._segnaposto("altro"))


@pytest.mark.parametrize("t", [
    "Carissimo Giuseppe, ti scrivo per la riunione.",
    "L'educatrice Anna ha seguito il bambino.",
    "The policy includes Coverage A. and the dwelling limits stated in the declarations page.",
])
def test_parole_comuni_davanti_a_nome_o_iniziale(t):
    s = _s()
    e = s.pseudonimizza(t, usa_ner=False)
    assert not any(x[3] == "COGNOME" for x in e.sostituzioni), e.sostituzioni

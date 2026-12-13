"""Comunicazioni passate da Sosia come fa un archivio di documenti (una sola sessione, solo le date di nascita
spostate, enti e numeri degli atti veri): catene di email con risposte citate, firme, chat esportate, appunti scritti
in fretta. Tutti i nomi, i numeri e gli indirizzi sono inventati.
"""
import re

import pytest

from sosia import Configurazione, Sessione

LEGGE = (r"(?i)\b(?:d\.?\s?lgs\.?|d\.?\s?l\.?|d\.?\s?p\.?\s?r\.?|l\.|legge)\s*(?:n\.?\s*)?\d{1,4}\s*(?:/|\s+del\s+)\s*\d{2,4}\b")


def _s(**kw):
    cfg = dict(seme=5, date="nascita", fuga_sensibili=True, scadenza_ore=24 * 365, intoccabili=("Villa dei Fiori",),
               atti_pubblici=True, schemi_intoccabili=(r"\[fonte:[^\]\n]*\]", r"\[\[pagina \d+\]\]", LEGGE))
    cfg.update(kw)
    return Sessione(Configurazione(**cfg))


def _giro(s, testo):
    e = s.pseudonimizza(testo, usa_ner=False)
    assert s.ripristina(e.testo).testo == testo
    return e.testo


def _piatto(t):
    return re.sub(r"[\s.\-/()>]", "", t)


# ------------------------------------------------------------------ nomi rumeni con la virgola sotto (ș, ț)
def test_nomi_rumeni_con_virgola_sotto():
    s = _s()
    testo = ("Il sig. Ionuț Popescu e la sig.ra Ștefania Țăranu sono arrivati.\n"
             "Poi IONUȚ POPESCU ha firmato per Ștefania.")
    finto = _giro(s, testo)
    for w in ("Ionuț", "IONUȚ", "Ștefania", "Țăranu", "Popescu", "POPESCU"):
        assert w not in finto, (w, finto)


# ------------------------------------------------------------------ telefoni
def test_telefono_con_prefisso_0039_ha_un_solo_finto():
    s = _s()
    finto = _giro(s, "chiamare Mario Rossi 0039 345-2122955 x documenti\nCell. 0039 347 1234567")
    assert "2122955" not in _piatto(finto) and "1234567" not in _piatto(finto)
    finto2 = _giro(s, "Il mio numero è 345 2122955, salvatelo.")
    f1 = re.search(r"0039 (\d{3}-\d{7})", finto).group(1).replace("-", "")
    f2 = re.search(r"è (\d{3} \d{7})", finto2).group(1).replace(" ", "")
    assert f1 == f2  # lo stesso numero, con o senza 0039, ha lo stesso finto


def test_telefono_con_prefisso_tra_parentesi():
    s = _s()
    finto = _giro(s, "Tel. (081) 7819402 - Fax 081.7819465\nil fisso resta (089) 3355564.\nTel. 081 7819402")
    assert "7819402" not in finto and "3355564" not in finto
    # lo stesso numero con il prefisso tra parentesi o no ha lo stesso finto, prefisso compreso (come «081 …»)
    a = _piatto(re.search(r"Tel\. (\(\d+\) \d+)", finto).group(1))
    b = _piatto(re.search(r"Tel\. (\d+ \d+)$", finto).group(1))
    assert a == b and not a.startswith("081"), finto


# ------------------------------------------------------------------ email
def test_stessa_email_in_maiuscolo_e_minuscolo():
    s = _s()
    finto = _giro(s, "Da: Carmela Vastarella <CARMELA.VASTARELLA64@GMAIL.COM>\n\nmail: carmela.vastarella64@gmail.com\n")
    assert "⟦S" not in finto and "vastarella" not in finto.lower()
    alto = re.search(r"<([^>]+)>", finto).group(1)
    basso = re.search(r"mail: (\S+)", finto).group(1)
    assert alto == basso.upper() and basso == alto.lower()


@pytest.mark.parametrize("scritta", [
    "carmela punto vastarella chiocciola libero punto it",
    "c.vastarella [at] libero [dot] it",
    "c.vastarella(at)libero(dot)it",
    "c.vastarella (at) libero (dot) it",
    "vastarella underscore carmela chiocciola gmail punto com",
    "CARMELA PUNTO VASTARELLA CHIOCCIOLA LIBERO PUNTO IT",
])
def test_email_scritte_a_parole_o_con_le_parentesi(scritta):
    s = _s()
    finto = _giro(s, f"Per i documenti scrivete a {scritta} entro venerdì.")
    assert "vastarella" not in finto.lower(), finto
    assert finto.startswith("Per i documenti scrivete a ") and finto.endswith(" entro venerdì.")


def test_email_spezzata_nella_risposta_citata():
    s = _s()
    testo = ("> Da: Mark Anthony Villanueva <m.villanueva@\n> yahoo.it>\n> Inviato: venerdì 9 gennaio 2026 23:28\n"
             "> > mail: m.villanueva@\n> > > yahoo.it\n")
    finto = _giro(s, testo)
    assert "villanueva" not in finto.lower(), finto


# ------------------------------------------------------------------ numeri degli atti
@pytest.mark.parametrize("numero", ["prot. n. 2018/197348", "protocollo n. 2021/0045678", "Prot. 2023/45597"])
def test_protocollo_con_anno_davanti_resta_vero(numero):
    s = _s()
    finto = _giro(s, f"La nota della Regione Campania, {numero}, è arrivata ieri.")
    assert numero in finto, finto


def test_il_ripristino_non_tocca_le_date_che_contengono_un_numero_finto():
    s = _s(atti_pubblici=False)
    finti = []
    for n in range(1, 31):
        e = s.pseudonimizza(f"Vi mando la fattura n. {n}/2024 del sig. Mario Rossi.", usa_ner=False)
        m = re.search(r"fattura n\. (\d{1,3}/2024)", e.testo)
        if m and m.group(1) != f"{n}/2024":
            finti.append(m.group(1))
    simili = [f for f in finti if 1 <= int(f.split("/")[0]) <= 12]
    assert simili, finti  # qualche numero finto ha la forma «mese/anno»
    for f in simili:
        data = f"il 03/{f} alle 10:15"
        assert s.ripristina(data).testo == data
        t = f"Messaggio del {data}."
        assert "⟦S" not in _giro(s, t)


# ------------------------------------------------------------------ parole delle email che non sono persone
def test_parole_delle_email_citate_non_sono_cognomi():
    s = _s()
    casi = [
        ("Sent from my Samsung Galaxy\nti confermo che il ricovero a Villa dei Fiori è previsto per il 27/10/2018.\n"
         "As discussed with Moussa Traoré, on behalf of: the documents are ready, the hearing at the Tribunale di "
         "Napoli Nord was postponed, ASAP.", ["Samsung Galaxy"]),
        ("> On Wed, 20 Nov 2024 at 17:53, Ciro Napolitano wrote:\n> > Oggetto: Fw: bozza ricorso\n"
         "> > Ricordati che l'udienza davanti al Tribunale di Napoli Nord (R.G. n. 8359/2017) è rinviata al 23/02/2019 "
         "ore 09:37; poi senti AMMENDOLA FABRIZIO per la firma.", ["On Wed, 20 Nov 2024"]),
        ("> ti confermo che the hearing at the Tribunale di Salerno was postponed, Best regards.\n> > Gentile sig. Omar,\n"
         "> > ti confermo che l'udienza davanti al Corte d'Appello di Napoli (R.G. n. 8364/2018) è rinviata al "
         "20/08/2024 ore 10:23.", ["> > Gentile sig. "]),
    ]
    for testo, restano in casi:
        finto = _giro(s, testo)
        for r in restano:
            assert r in finto, (r, finto)


@pytest.mark.parametrize("email", ["ilaria.vastarella12@ali ce.it", "zhouy@ho tm ail.it", "costas@tiscali.i t",
                                   "f.munteanu@outlook.c om", "m.rossi@pec.li bero.it", "sabatinol @ fastw ebnet.it",
                                   "rinaldig @ yaho o.it"])
def test_email_con_il_dominio_spezzato_dall_ocr(email):
    s = _s()
    finto = _giro(s, f"Scrivimi a {email} entro domani.\n")
    assert email.split("@")[0] not in finto, finto


def test_email_normale_seguita_da_parole_resta_intera():
    s = _s()
    finto = _giro(s, "Scrivimi a m.rossi@gmail.com e poi chiama.\n")
    assert "m.rossi" not in finto and finto.endswith(" e poi chiama.\n"), finto


# ------------------------------------------------------------------ parole che non sono persone
def test_gentile_seguito_dall_iniziale_e_un_saluto():
    s = _s()
    finto = _giro(s, "> Oggetto: Fw: bozza ricorso\n>\n> Gentile H. Müller,\n>\n> Ho parlato con il sig. Abbate\n")
    assert "> Gentile " in finto and "Müller" not in finto, finto


def test_regolamento_ue_con_lo_spazio_dell_ocr_resta_vero():
    s = _s()
    t = ("> Messaggio riservato ai sensi del Reg . UE 2016/679.\n"
         "> Valentina dice che the hearing at the Tribunale di Napoli Nord was postponed, FYI, ma non è vero.\n"
         "> l’udienza davanti al Tribunale di Napoli Nord (R.G. n. 2380/2019) è rinviata al 05/08/2023 ore 16:37.")
    assert "Reg . UE 2016/679." in _giro(s, t)


def test_intestazione_spezzata_dall_ocr_non_e_una_persona():
    s = _s()
    t = "[[pagina 1]]\nVERB ALE DI RIUNIONE DEL 14/02/2019\nLuogo: sede di Villa dei Fiori\n"
    assert _giro(s, t) == t


def test_mittente_della_chat_noto_che_e_anche_una_parola_inglese():
    s = _s()
    _giro(s, "Ho parlato con la sig.ra Blessing Okonkwo, nata a Lagos il 03/04/1990.\n")
    finto = _giro(s, "[08/10/24, 13:42] Blessing: ok\n[08/10/24, 13:45] Mario Rossi: va bene\n"
                     "08/10/2024, 13:50 - Blessing: a dopo\n")
    assert "Blessing" not in finto, finto


def test_ricevuta_pec_spezzata_dall_ocr_non_e_una_persona():
    s = _s()
    t = "PEC: mricci@pec.it\n\nRICEV UTA DI AVVENUTA CONSEGNA\n\nIl giorno 05/06/2022 alle ore 11:35:00\n"
    assert "RICEV UTA DI AVVENUTA CONSEGNA" in _giro(s, t)


def test_nome_noto_che_e_anche_un_mese_inglese():
    s = _s()
    finto = _giro(s, "- chiamare Huang Jun 351 2635837 x documenti\n")
    assert "Jun" not in finto, finto
    t = "On Tue, 17 Jun 2025 at 05:15, Gennaro Serra wrote:\n> ok, ci vediamo il 3 Jun 2025\n"
    finto = _giro(s, t)
    assert "17 Jun 2025" in finto and "3 Jun 2025" in finto and "Serra" not in finto, finto


def test_ufficio_immigrazione_spezzato_dall_ocr_non_e_un_cognome():
    s = _s()
    t = ("Ricordati che la pratica presso l’Ufficio Immigrazione de lla Questura di Salerno è ferma; poi senti Domenico "
         "Santoro per la firma.\nti confermo che l’udienza davanti al Tribunale di Salerno (R.G. n. 732/2O17) è rinviata "
         "al 10/03/2025 ore l6:38.\n> Ricordati che il ricovero a Villa dei Fiori è previsto per il 07/09/2021.")
    assert "Ufficio Immigrazione de lla Questura" in _giro(s, t)


def test_cognome_della_corte_non_e_una_via():
    s = _s()
    finto = _giro(s, "As discussed with Della Corte Antonio, FYI: the documents are ready, la Regione Campania "
                     "non ha ancora liquidato.\n")
    assert "Corte" not in finto and "Antonio" not in finto and "FYI:" in finto, finto


def test_media_omessi_della_chat_non_e_una_citta():
    s = _s()
    t = ("18/10/2024, 20:40 - Amadou: <Media omessi>\n"
         "20/10/24, 15:16 - Amadou: the hearing at the Tribunale di Salerno was postponed, on behalf of the client\n")
    assert "<Media omessi>" in _giro(s, t)


# ------------------------------------------------------------------ intestazioni degli studi (forme viste nei testi veri)
@pytest.mark.parametrize("riga, veri", [
    ("Via Garibaldi, 12 - 84100 Salerno - Tel, 089.234567 234568- Fax 089.234569", ["234567", "234568", "234569"]),
    ("Piazza Mazzini, 3 - 84100 089.234567 - 234568 Fax 089.234569", ["234567", "234568"]),
    ("Tel. 089.2345671 089.2345672", ["2345671", "2345672"]),
    ("Studio Legale Bianchi   Via Garibaldi 12   089.2345671 089.2345672   E-MAIL studio@esempio.it",
     ["2345671", "2345672"]),
])
def test_telefoni_nelle_intestazioni_degli_studi(riga, veri):
    s = _s()
    finto = _giro(s, riga + "\n")
    assert not any(v in finto for v in veri), finto


@pytest.mark.parametrize("riga", ["scrivere a m a r i o . r o s s i @ e s e m p i o . i t per info",
                                  "Da: Mario Rossi <m a r i o . r o s s i @ e s e m p i o . i t>",
                                  "Da: Mario Rossi <m  a  r  i  o . r  o  s  s  i @ e  s  e  m  p  i  o . i  t>",
                                  "<mario.rossi@esempio. postacert.it>",
                                  "mario.rossi@esempio. it, per info"])
def test_email_a_lettere_spaziate_o_con_lo_spazio_dopo_il_punto(riga):
    s = _s()
    finto = _giro(s, riga + "\n")
    assert "r o s s i" not in finto and "r  o  s  s  i" not in finto and "mario.rossi" not in finto, finto


def test_email_seguita_da_un_punto_e_da_una_frase_resta_intera():
    s = _s()
    finto = _giro(s, "Scrivimi a m.rossi@gmail.com. Domani ci vediamo\n")
    assert finto.endswith("@gmail.com. Domani ci vediamo\n") and "m.rossi" not in finto, finto


def test_codice_fiscale_numerico_a_gruppi():
    s = _s()
    finto = _giro(s, "Cod.Fisc.0123456789 1 P.IVA 0123456 789 1\n")
    assert "0123456789" not in finto and "0123456 789" not in finto, finto


# ------------------------------------------------------------------ telefoni nei testi inglesi
def test_finiti_i_numeri_555_i_telefoni_inglesi_hanno_ancora_un_finto():
    s = _s()
    righe = [f"Please call Mr. Smith at (617) 2{i // 100:02d}-{i % 100:02d}{i % 7}{i % 3} about the meeting." for i in range(1400)]
    testo = "\n".join(righe)
    e = s.pseudonimizza(testo)
    assert s.ripristina(e.testo).testo == testo
    assert "(617) 200-0000" not in e.testo


def test_cellulare_italiano_in_un_testo_inglese_ha_un_finto_italiano():
    s = _s()
    t = "Dear John, as discussed with the client, please call Mario on 340 177 7355 before the hearing. Best regards"
    finto = _giro(s, t)
    assert "177 7355" not in finto and "555" not in finto and " 340 " in finto, finto
    assert "555" not in _giro(s, "Il cell. di Mario è +39 340 177 7355.")


@pytest.mark.parametrize("numero", ["338.973.97.50", "0039 320-5218489"])
def test_cellulare_italiano_con_punti_o_trattino_in_un_testo_inglese(numero):
    s = _s()
    finto = _giro(s, f"Dear John, as discussed with the client, please call Mario on {numero} before the hearing.")
    assert numero not in finto and "555" not in finto, finto


@pytest.mark.parametrize("reg", ["Reg. U E 2016/679", "R eg. UE 2016/679", "d .lgs. 286/1998"])
def test_regolamento_ue_spezzato_dall_ocr(reg):
    s = _s()
    t = (f"> Messaggio riservato ai sensi del {reg}.\n"
         "> Valentina dice che the hearing at the Tribunale di Napoli Nord was postponed, FYI, ma non è vero.\n"
         "> l’udienza davanti al Tribunale di Napoli Nord (R.G. n. 2380/2019) è rinviata al 05/08/2023 ore 16:37.")
    assert f"{reg}." in _giro(s, t)


def test_indirizzo_nella_firma_con_cap_ha_lo_stesso_finto():
    s = _s()
    a = _giro(s, "residente in Roma (RM), Traversa Scarpetta 29, passaporto n. YA1234567\n")
    b = _giro(s, "--\nMario Rossi\nTraversa Scarpetta 29 - 00100 Roma (RM)\nTel. 06 5551234\n")
    via_a = a.split("(RM), ")[1].split(",")[0] if "(RM), " in a else a.split("), ")[1].split(",")[0]
    assert via_a in b, (a, b)


def test_indirizzo_minuscolo_con_traversa():
    s = _s()
    assert "scarpetta" not in _giro(s, "- indirizzo Amadou: traversa scarpetta 29 Roma\n")


# ------------------------------------------------------------------ indirizzi negli appunti
@pytest.mark.parametrize("via", ["via posillipo 124", "via santa lucia 98", "corso vittorio emanuele 155",
                                 "piazza municipio 167", "via dei mille 82"])
def test_indirizzo_scritto_tutto_in_minuscolo(via):
    s = _s()
    finto = _giro(s, f"- indirizzo del cliente: {via} nocera\n- chiamare domani")
    civico = via.split()[-1]
    assert via not in finto and f" {civico} " not in finto, finto


@pytest.mark.parametrize("frase", ["va via 3 giorni per lavoro", "inviato via pec 2 volte", "ci vediamo in piazza alle 5",
                                   "la merce passa via terra 12 ore", "spedito via mail 3 copie"])
def test_via_che_non_e_un_indirizzo(frase):
    s = _s()
    assert _giro(s, f"- {frase}\n") == f"- {frase}\n"


@pytest.mark.parametrize("via, nome", [("9 Rue Carnot, 10200 Dakar", "Carnot"),
                                       ("ulica Floriańska 104, 31-019 Kraków", "Floriańska"),
                                       ("Rue Mohammed V 17, 20250 Casablanca", "Mohammed")])
def test_indirizzo_estero_di_un_cliente_straniero(via, nome):
    s = _s()
    finto = _giro(s, f"nata a Dakar il 26/08/1975, residente in {via}\n")
    assert nome not in finto, finto


# ------------------------------------------------------------------ nomi stranieri
@pytest.mark.parametrize("nome", ["Kwame Mensah", "Abdoulaye Diallo", "Rowena Santos", "Xiaoming Chen", "Fatou Sow"])
def test_nomi_stranieri_frequenti_in_italia(nome):
    s = _s()
    finto = _giro(s, f"Ho parlato con Ciro Esposito e con {nome} per la firma del contratto.")
    assert nome.split()[0] not in finto, finto


# ------------------------------------------------------------------ nomi scritti in minuscolo
def test_persona_nota_scritta_in_minuscolo_esce_finta_e_torna():
    s = _s()
    _giro(s, "Interviene Domenico Iovine: la Regione Campania non ha ancora liquidato.")
    finto = _giro(s, "- domenico iovine nn ha pagato!! € 393\n- chiamare domenico iovine x i soldi")
    assert "⟦S" not in finto, finto
    assert "domenico" not in finto and "iovine" not in finto
    nome, cognome = s.unita["domenico"]["f"].lower(), s.unita["iovine"]["f"].lower()
    assert f"{nome} {cognome}" in finto


def test_nome_noto_da_solo_in_minuscolo_nella_chat():
    s = _s()
    testo = ("[11/01/24, 07:47] Gaetano De Santis: domani udienza\n"
             "[11/01/24, 07:52] Pasquale Iovine: gaetano ha detto che viene alle 19:30\n"
             "[11/01/24, 07:53] Gaetano De Santis: ok, avvisa pasquale\n")
    finto = _giro(s, testo)
    assert "gaetano" not in finto.lower() and "pasquale" not in finto.lower(), finto
    assert "⟦S" not in finto


def test_parola_maiuscola_in_testa_a_una_riga_citata_non_e_un_cognome():
    s = _s()
    testo = ("> Ho parlato con oleksandr kovalenko, mi ha detto di chiamarlo al 334 2254131.\n"
             "> On Fri, 06 Jul 2018 at 02:11, Mihai Ionescu wrote:\n")
    finto = _giro(s, testo)
    assert "> Ho parlato" in finto, finto
    assert "ho" not in s.unita


def test_preposizione_inglese_in_fondo_alla_riga_non_introduce_un_nome():
    s = _s()
    testo = ("Oggetto: Pratica 112/2024 - solleci to\nGentile Vitale Francesco,\n"
             "As discussed with PELLEGRINI ANNUNZIATA, meeting: the documents are ready.")
    finto = _giro(s, testo)
    assert "\nGentile " in finto, finto
    assert "gentile" not in s.unita


def test_nome_che_e_una_parola_inglese_accanto_al_cognome_nella_chat():
    s = _s()
    testo = ("[26/09/20 06:18:56] Blessing Okonkwo: va bene\n"
             "[26/09/20 06:20:10] Mario Rossi: senti Blessing Okonkwo e digli che domani nn posso\n"
             "[26/09/20 06:21:30] Mario Rossi: il numero di Okonkwo Blessing è 345 6570704\n")
    finto = _giro(s, testo)
    assert "Blessing" not in finto and "Okonkwo" not in finto, finto


def test_nome_con_l_accento_spagnolo_dopo_lo_stesso_nome_senza():
    s = _s()
    _giro(s, "Ho parlato con Maria Rossi ieri.\n")
    finto = _giro(s, "[15/03/20 19:30:13] María Fernanda López: mandami tutto\nsenti María García e Raúl Díaz\n")
    for w in ("María", "García", "Raúl"):
        assert w not in finto, finto

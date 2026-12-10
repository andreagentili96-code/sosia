"""Una parola della lingua o una sigla finita in mappa come cognome non si propaga da sola.

«COM» (una sigla) accanto a un nome, «Cassazione Mario», «Sentenza-Brafumardu» in un collegamento: la parola entra in
mappa e da lì in poi «Com'è finita», «La Cassazione rigetta», «la sentenza» diventavano cognomi finti in ogni testo.
Ora una voce così vale solo dove un titolo o un nome di battesimo dice che è una persona, anche nelle sessioni già
salvate. Le persone vere continuano a propagarsi da sole e in maiuscolo. Tutti i nomi sono inventati.
"""
import json
import random

from sosia import Configurazione, Sessione

ATTO = "Sentenza del Tribunale sul ricorso in appello. "
FONTE = r"\[fonte:[^\]]*\]"


def _s(**k):
    return Sessione(Configurazione(seme=5, fuga_sensibili=True, aziende=False, sanitari="segnala",
                                   intoccabili=("Villa dei Fiori",), **k))


def _giro(s, testo):
    e = s.pseudonimizza(testo)
    assert s.ripristina(e.testo).testo == testo
    return e.testo


def _sporca():
    """Una sessione che ha già in mappa «COM», «sentenza» e «cassazione» come cognomi, salvata e ricaricata, con un
    testo finto prodotto allora e il suo originale."""
    s = _s()
    for parola in ("COM", "Sentenza", "Cassazione"):
        s.registra_persona(None, parola)
    s.pseudonimizza(ATTO + "L'avv. Glauco Brafumardu è comparso.")
    assert {"com", "sentenza", "cassazione", "brafumardu"} <= set(s.unita)
    f = {k: s.unita[k]["f"] for k in ("com", "sentenza", "cassazione", "brafumardu")}
    vecchio = "In base alle COM, la Sentenza della Cassazione dice: BRAFUMARDU ha ragione."
    finto = (f"In base alle {f['com'].upper()}, la {f['sentenza']} della {f['cassazione']} dice: "
             f"{f['brafumardu'].upper()} ha ragione.")
    return Sessione.da_dizionario(json.loads(json.dumps(s.a_dizionario()))), vecchio, finto


def test_sessione_gia_sporca_non_propaga_piu():
    s, vecchio, finto = _sporca()
    for t in ("Com'è finita la sentenza?", "Com’è andata? Dov'è la Sentenza?",
              ATTO + "La Cassazione rigetta. La Sentenza ricostruisce i fatti. CASSAZIONE CIVILE, SENTENZA N. 3.",
              ATTO + "Personale COM 1399. Valore tetto in base a COM 1.163.822 €, in base alle COM deliberate.",
              "# Sentenza\n\n**Sentenza** del Tribunale: la sentenza decorre dalla domanda. Vedi [[Sentenza-Cassazione]]."):
        assert s.pseudonimizza(t).testo == t, t
        assert s.sostituisci_noti(t) == t
    assert s.ripristina(finto).testo == vecchio          # i testi già prodotti tornano veri come prima


def test_con_un_titolo_o_un_nome_accanto_resta_una_persona():
    s, _, _ = _sporca()
    f = {k: s.unita[k]["f"] for k in ("com", "sentenza", "cassazione", "brafumardu")}
    t = (ATTO + "Il dott. Sentenza e Sentenza Mario; Anna COM e la sig.ra COM; l'avv. Cassazione, Cassazione Mario. "
         "BRAFUMARDU ha firmato; Brafumardu conferma.")
    u = _giro(s, t)
    assert f"Il dott. {f['sentenza']} e {f['sentenza']} " in u
    assert f" {f['com'].upper()} e la sig.ra {f['com'].upper()};" in u
    assert f"l'avv. {f['cassazione']}, {f['cassazione']} " in u
    assert f"{f['brafumardu'].upper()} ha firmato; {f['brafumardu']} conferma." in u
    assert "Mario" not in u and "Anna" not in u


def test_cognomi_corti_veri_restano_sostituiti():
    s = _s()
    u = _giro(s, ATTO + "Comparsi Anna LEO e il sig. Paolo BO. Poi l'avv. Mario Zmek.")
    for vero in ("LEO", "BO.", "Zmek"):
        assert vero not in u, vero
    zmek = s.unita["zmek"]["f"]
    u = _giro(s, ATTO + "Zmek conferma; firmato dall'avv. ZMEK; sig. Leo presente.")
    assert f"{zmek} conferma; firmato dall'avv. {zmek.upper()};" in u and "Leo" not in u


def test_composto_col_trattino_in_collegamenti_e_nomi_di_file():
    s = _s()
    t = (ATTO + "L'avv. Glauco Brafumardu.\n\n# Sentenza Brafumardu\n\n- Vedi [[Sentenza-Brafumardu]] e "
         "Sentenza-Brafumardu.md, [[Ricorso-Truvamozme]].\n\nLa sentenza ricostruisce i fatti.")
    u = _giro(s, t)
    b = s.unita["brafumardu"]["f"]
    assert f"# Sentenza {b}" in u and f"[[Sentenza-{b}]] e Sentenza-{b}.md" in u
    assert "Truvamozme" not in u and "[[Ricorso-" in u
    assert not any("sentenza" in k or "ricorso" in k for k in s.unita)


def test_sigle_delle_fonti_protette_da_uno_schema():
    rng = random.Random(1)
    sigle = ["".join(rng.choice("0123456789abcdef") for _ in range(8)) for _ in range(400)]
    testi = [ATTO + f"Come da atto [fonte:{h} p.3] e [fonte:{h}] la sentenza è nota." for h in sigle]
    senza = _s()
    assert sum(h not in senza.pseudonimizza(t).testo for h, t in zip(sigle, testi)) > 20   # senza schema: alterate
    s = _s(schemi_intoccabili=(FONTE,))
    for t in testi:
        u = _giro(s, t)
        assert u == t
        assert s.pseudonimizza(s.ripristina(u).testo).testo == u                             # anche al secondo giro
    s2 = Sessione.da_dizionario(json.loads(json.dumps(s.a_dizionario())))
    assert tuple(s2.config.schemi_intoccabili) == (FONTE,)
    assert s2.pseudonimizza(testi[0] + " Avv. Glauco Brafumardu.").testo.startswith(testi[0])


_COGNOMI = ["Brafumardu", "Truvamozme", "Kleporgu", "Snivatezo", "Plodukave", "Grumizaldo", "Zmerofati", "Vlakisunde"]
_NOMI = ["Glauco", "Drusilla", "Placido", "Ortensia", "Mario", "Anna"]


def _documento(i):
    c, d, n, m = _COGNOMI[i % 8], _COGNOMI[(i + 3) % 8], _NOMI[i % 6], _NOMI[(i + 1) % 6]
    return (f"TRIBUNALE DI SALERNO\nSEZIONE LAVORO\n\nSENTENZA n. {100 + i}/2021\n\nIN NOME DEL POPOLO ITALIANO\n\n"
            f"nella causa promossa da {c.upper()} {n.upper()}, nato a Nocera Inferiore, con l'avv. {m} {d}\n\ncontro\n\n"
            f"VILLA DEI FIORI S.R.L.\n\nSVOLGIMENTO DEL PROCESSO\n\nIl ricorrente {n} {c} ha chiesto il pagamento. "
            f"Personale COM 1399; valore tetto in base a COM 1.163.822 €, in base alle COM deliberate. Presente {m} COM. "
            f"La Cassazione ha chiarito il punto; ricorso per Cassazione {n} {c}. Com'è noto, la sentenza è esecutiva.\n\n"
            f"P.Q.M.\n\nRigetta il ricorso. Così deciso. Il Giudice dott. {m} {d}\n")


def _pagina(i):
    c, n = _COGNOMI[i % 8], _NOMI[i % 6]
    return (f"# Sentenza {c} {100 + i}/2021\n\n**Sentenza** del Tribunale di Salerno [fonte:{i:04x}a1b2 p.{i + 1}].\n\n"
            f"## Cose da sapere\n\n- Sentenza: rigetto del ricorso di **{n} {c}**\n- Cassazione: nessun ricorso\n"
            f"- COM: 1399 ore, vedi [[COM-deliberate]] e [[Sentenza-{c}]]\n- File: Sentenza-{c}.md\n\n"
            f"## Com'è finita\n\nLa sentenza ricostruisce i fatti. La Cassazione rigetta. Com'è finita? "
            f"Per {c} decide il Tribunale; Villa dei Fiori paga le spese.\n")


def test_cento_documenti_e_cinquanta_pagine_senza_i_sintomi():
    s = _s(schemi_intoccabili=(FONTE,))
    testi = [_documento(i) for i in range(100)] + [_pagina(i) for i in range(50)]
    usciti = [_giro(s, t) for t in testi]
    domanda = "Com'è finita la sentenza? La Cassazione rigetta? E le COM? [fonte:00ffa1b2 p.1]"
    assert s.pseudonimizza(domanda).testo == domanda
    for t, u in zip(testi[100:], usciti[100:]):
        for resta in ("# Sentenza ", "**Sentenza** del Tribunale di ", "## Cose da sapere", "- Sentenza: rigetto",
                      "- Cassazione: nessun", "- COM: 1399", "[[COM-deliberate]] e [[Sentenza-", "- File: Sentenza-", "## Com'è finita",
                      "La sentenza ricostruisce i fatti. La Cassazione rigetta. Com'è finita?", "Villa dei Fiori paga"):
            assert resta in u, (resta, u)
        assert t[t.index("[fonte:"):t.index("]") + 1] in u
    for u in usciti:
        assert not any(c in u or c.upper() in u for c in _COGNOMI), u
        assert "Salerno" not in u and "SALERNO" not in u
    for u in usciti[:100]:
        assert "Personale COM 1399; valore tetto in base a COM 1.163.822 €, in base alle COM deliberate." in u
        assert "La Cassazione ha chiarito il punto" in u and "Com'è noto, la sentenza è esecutiva." in u

"""Date rovinate dalla scansione o dall'impaginazione (lettere al posto delle cifre con «/» e «-», «nata a» e il
comune spezzati a fine riga) e date col mese abbreviato in lettere fra le barre, con la configurazione di chi passa
molti documenti nella stessa sessione (solo le date di nascita si spostano): la data di nascita diventa una data finta
valida, le altre date restano come sono e il ripristino ridà il testo esatto. Tutti i dati sono inventati."""
from __future__ import annotations

import datetime as dt
import re

from test_caccia_contabile import giro, parola, sessione


def _data_dopo_il(testo: str) -> tuple[str, dt.date]:
    """La data scritta dopo «il», letta con le cifre corrette (O → 0, l e I → 1)."""
    w = re.search(r"\bil (\S+)", testo).group(1)
    pulita = w.translate(str.maketrans("OolI", "0011"))
    g, m, a = re.split(r"[./\-]", pulita)
    return w, dt.date(int(a), int(m), int(g))


def test_data_di_nascita_ocr_con_barre_o_trattini_diventa_una_data_finta_valida():
    """«nata il 0l/05/1990», «nata il l2-04-1968», «nata il 12-O4-1968»: con i punti la data si spostava, con «/» e «-»
    diventava un numero di pratica cambiato cifra per cifra («1l/81/1990»: mese impossibile e anno vero)."""
    for testo, vera in [("Lucia Barbieri, nata a Milano il 0l/05/1990", dt.date(1990, 5, 1)),
                        ("Lucia Barbieri, nata il l2-04-1968", dt.date(1968, 4, 12)),
                        ("Lucia Barbieri, nata il 12-O4-1968", dt.date(1968, 4, 12))]:
        f = giro(sessione(), testo)
        _, finta = _data_dopo_il(f)  # una data impossibile qui alza un errore
        assert finta != vera, f
        assert str(vera.year) not in f, f


def test_comune_sillabato_a_fine_riga_dopo_nata_a_sostituito_per_intero():
    """«nata a Mi-↵lano il 01/05/1990»: la prima metà del comune diventava una città finta e «lano» restava vera
    («nata a Bologna-↵lano»), e la data di nascita non si spostava."""
    testo = "Lucia Barbieri, nata a Mi-\nlano il 01/05/1990"
    f = giro(sessione(), testo)
    assert "lano" not in f and "Mi-" not in f, f
    assert "01/05/1990" not in f and "1990" not in f, f


def test_nata_spezzata_dalla_scansione_introduce_ancora_la_data_di_nascita():
    """«na-↵ta a Milano il …», «nat a a Milano il …»: la parola «nata» spezzata dal trattino di fine riga o da uno
    spazio non introduceva più la data di nascita, che restava vera."""
    for testo in ["Lucia Barbieri, na-\nta a Milano il 01/05/1990",
                  "Lucia Barbieri, nat a a Milano il 01/05/1990"]:
        f = giro(sessione(), testo)
        assert "01/05/1990" not in f and not parola("Milano", f), f


def test_data_col_mese_abbreviato_fra_barre_resta_com_e():
    """«scadenza 12/mar/2024», «Valuta 15/GIU/2024», «il 12-Gen-2024», «il 3/Apr/24» e le righe dei registri
    «[12/Mar/2024:10:22:01 +0100]»: sono date, non numeri di pratica; diventavano date impossibili («60/mar/2024»)."""
    for testo in ["scadenza 12/mar/2024", "Valuta 15/GIU/2024 importo 100,00", "il 12-Gen-2024", "il 3/Apr/24",
                  "12/MAR/2024", "[12/Mar/2024:10:22:01 +0100] GET /index.html 200"]:
        assert giro(sessione(), testo) == testo


def test_data_di_nascita_col_mese_abbreviato_fra_barre_si_sposta():
    """«nata il 12/mar/1990»: è una data di nascita e si sposta come le altre, col mese ancora in lettere."""
    f = giro(sessione(), "Lucia Barbieri, nata il 12/mar/1990")
    assert "12/mar/1990" not in f and "1990" not in f, f
    assert re.search(r"il \d{1,2}/[a-z]{3}/\d{4}$", f), f


def test_codici_con_lettere_fra_le_barre_restano_codici():
    """Un codice di pratica con lettere che non sono un mese («12/ABC/2024», «PRT/2024/0042») si sostituisce ancora."""
    for testo in ["pratica n. 12/ABC/2024", "rif. PRT-2024-0042"]:
        f = giro(sessione(), testo)
        assert f != testo, f

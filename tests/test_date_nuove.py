"""Le date nuove che il modello crea da sé (scadenze, calendari, nomi di file, codice) tornano vere sul PC; dove la risposta
non è certa c'è un avviso. Le stesse forme, nei documenti, non partono in chiaro. Dati inventati."""
from __future__ import annotations

import datetime as dt

import pytest

from sosia import Configurazione, Sessione
from sosia.date import MESI

D = dt.date
DELTA = (-182, -602, -987, -1057)
NUOVE = (D(2025, 5, 9), D(2025, 10, 13), D(2026, 12, 24), D(2028, 2, 29), D(2031, 6, 3))
FORME = {
    "calendario": lambda d: f"DTSTART;VALUE=DATE:{d:%Y%m%d}\nSUMMARY:Udienza",
    "calendario con ora": lambda d: f"DTEND:{d:%Y%m%d}T093000Z\nSUMMARY:Udienza",
    "nome di file": lambda d: f"Ho creato atto_{d.isoformat()}.docx per te.",
    "nome di file col trattino": lambda d: f"Ho creato atto-{d.isoformat()}.docx per te.",
    "nome di file compatto": lambda d: f"Ho creato {d:%Y%m%d}_atto.docx per te.",
    "cartella": lambda d: f"Salvato in /pratiche/{d.isoformat()}_udienza/nota.txt adesso.",
    "python": lambda d: f"scadenza = date({d.year}, {d.month}, {d.day})",
    "python con ora": lambda d: f"x = datetime({d.year}, {d.month}, {d.day}, 9, 30)",
    "javascript": lambda d: f"const x = new Date({d.year}, {d.month - 1}, {d.day});",
    "foglio di calcolo": lambda d: f"=DATA({d.year};{d.month};{d.day})",
}


def _sessione(delta):
    s = Sessione(Configurazione(seme=1))
    s.delta = delta
    s.pseudonimizza("Contratto del 20 giugno 2021. Sentenza pubblicata il 10 marzo 2025.")
    return s


@pytest.mark.parametrize("nome", FORME)
def test_data_nuova_in_forma_tecnica_torna_vera(nome):
    for delta in DELTA:
        for d in NUOVE:
            s = _sessione(delta)
            finto, vero = FORME[nome](d + dt.timedelta(days=delta)), FORME[nome](d)
            assert s.ripristina(finto).testo == vero
            f = s.flusso()
            assert "".join(f.scrivi(c) for c in finto) + f.chiudi() == vero


@pytest.mark.parametrize("nome", FORME)
def test_forma_tecnica_del_documento_si_sposta_e_torna(nome):
    for delta in DELTA:
        s = _sessione(delta)
        vero = FORME[nome](D(2025, 10, 13))
        finto = s.pseudonimizza(vero).testo
        assert finto == FORME[nome](D(2025, 10, 13) + dt.timedelta(days=delta))
        assert s.ripristina(finto).testo == vero


@pytest.mark.parametrize("testo", ("Pratica n. 20251399", "Codice 20259910_A", "Versione 2025.13.40", "matrice(2025, 3, 10)"))
def test_numeri_che_non_sono_date(testo):
    from sosia.date import trova_date
    assert not [d for d in trova_date(testo, 2026, False) if d.granularita == "giorno"]


def test_mese_di_una_data_nota_torna_al_mese_vero():
    for delta in DELTA:
        for g in (D(2025, 3, 1), D(2025, 3, 31)):
            s = Sessione(Configurazione(seme=1))
            s.delta = delta
            s.pseudonimizza(f"Sentenza pubblicata il {g:%d/%m/%Y}.")
            f = g + dt.timedelta(days=delta)
            r = s.ripristina(f"La sentenza è di {MESI[f.month - 1]} {f.year}.")
            assert r.testo == "La sentenza è di marzo 2025." and not r.incerti


def test_mese_nuovo_torna_con_avviso():
    s = _sessione(-602)
    r = s.ripristina("Il pagamento è previsto per luglio 2024.")
    assert "2026" in r.testo and [x for x in r.incerti if x["testo"] == "luglio 2024"]


def test_giorno_nuovo_senza_anno_torna_con_avviso():
    s = _sessione(-602)
    assert s.ripristina("Ci vediamo il 5 luglio in studio.").incerti


def test_giorno_noto_senza_anno_torna_senza_avviso():
    for delta in DELTA:
        s = _sessione(delta)
        f = D(2025, 3, 10) + dt.timedelta(days=delta)
        r = s.ripristina(f"La sentenza del {f.day} {MESI[f.month - 1]} è definitiva.")
        assert r.testo == "La sentenza del 10 marzo è definitiva." and not r.incerti


def test_istruzioni_chiedono_date_complete():
    assert "giorno, mese e anno" in Sessione(Configurazione(seme=1)).istruzioni_oggi()


def test_anno_di_una_data_nota_torna_all_anno_vero():
    for delta in DELTA:
        for g in (D(2025, 1, 2), D(2025, 12, 30)):
            s = Sessione(Configurazione(seme=1))
            s.delta = delta
            s.pseudonimizza(f"Sentenza pubblicata il {g:%d/%m/%Y}.")
            r = s.ripristina(f"La sentenza fu emessa nel {(g + dt.timedelta(days=delta)).year} dal giudice.")
            assert r.testo == "La sentenza fu emessa nel 2025 dal giudice."


def test_date_note_sopravvivono_al_salvataggio():
    s = _sessione(-1057)
    f = D(2025, 3, 10) + dt.timedelta(days=-1057)
    d = s.a_dizionario()
    d.pop("finte_note")  # sessione salvata da una versione precedente
    for copia in (Sessione.da_dizionario(s.a_dizionario()), Sessione.da_dizionario(d)):
        assert copia.ripristina(f"La sentenza è di {MESI[f.month - 1]} {f.year}.").testo == "La sentenza è di marzo 2025."


def test_calendario_scritto_dal_modello_con_uno_strumento():
    """Il modello crea un file .ics: il programma sul PC riceve nome e contenuto con le date vere."""
    s = _sessione(-602)
    f = D(2025, 10, 13) + dt.timedelta(days=-602)
    nome, testo = (s.ripristina(x).testo for x in (f"appello_{f.isoformat()}.ics", f"BEGIN:VEVENT\nDTSTART;VALUE=DATE:{f:%Y%m%d}\nEND:VEVENT"))
    assert nome == "appello_2025-10-13.ics" and "DATE:20251013\n" in testo


@pytest.mark.parametrize("testo,resto", (("Fedwire message IMAD-20250408-B1QGC05C000117 sent.", "B1QGC05C000117"),
                                         ("Travel insurance policy TI-20250114-8821 effective now.", "8821"),
                                         ("Call reference: 111-WM-20250302-44871 for the patient.", "44871")))
def test_codice_che_contiene_una_data_si_sostituisce_intero(testo, resto):
    s = Sessione(Configurazione(seme=1))
    finto = s.pseudonimizza(testo).testo
    assert resto not in finto and s.ripristina(finto).testo == testo


def test_sigla_con_data_non_e_una_data():
    from sosia.date import trova_date
    assert not trova_date("ticket is INC-20250214 if anyone wants", 2026, False)

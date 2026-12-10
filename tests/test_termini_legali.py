"""Arco temporale negli atti: ogni data si sposta dello stesso Δ, e i termini si calcolano sul calendario vero.
Dati inventati."""
from __future__ import annotations

import datetime as dt

import pytest

from sosia import Configurazione, Sessione
from sosia.date import MESI, numero_in_lettere

D = dt.date
DELTE = (-182, -413, -602, -903, -1057)


def _sessione(delta: int) -> Sessione:
    s = Sessione(Configurazione(seme=1))
    s.delta = delta
    return s


FORME = {
    "lettere fra parentesi": lambda d: f"{d.day} ({numero_in_lettere(d.day)}) {MESI[d.month - 1]} {d.year}",
    "dell'anno": lambda d: f"{d.day} {MESI[d.month - 1]} dell'anno {d.year}",
    "barre con spazi": lambda d: f"{d:%d / %m / %Y}",
    "solo spazi": lambda d: f"{d:%d %m %Y}",
}


@pytest.mark.parametrize("forma", FORME)
@pytest.mark.parametrize("delta", DELTE)
def test_ogni_forma_si_sposta_del_delta_esatto(forma, delta):
    scrivi = FORME[forma]
    for d in (D(1968, 2, 29), D(2009, 8, 31), D(2021, 8, 1), D(2023, 10, 1), D(2025, 12, 25)):
        s = _sessione(delta)
        testo = f"Atto notificato in data {scrivi(d)}, come da relata."
        finto = s.pseudonimizza(testo).testo
        assert finto == f"Atto notificato in data {scrivi(d + dt.timedelta(days=delta))}, come da relata."
        assert s.ripristina(finto).testo == testo


def test_numeri_con_spazi_senza_contesto_non_sono_date():
    testo = "Codici articolo: 10 12 2024 e 11 10 2023."
    assert "DATA" not in [x[3] for x in _sessione(-413).pseudonimizza(testo).sostituzioni if "10 12" in testo[x[0]:x[1]]]


@pytest.mark.parametrize("delta", DELTE)
@pytest.mark.parametrize("anni", (5, 10, 20))
def test_scadenza_lontana_calcolata_dal_modello_torna_vera(delta, anni):
    s = _sessione(delta)
    s.pseudonimizza("Il contratto del 15/03/2024 è stato risolto il 20/06/2025.")
    vera = D(2025 + anni, 6, 20)
    r = s.ripristina(f"La prescrizione matura il {vera + dt.timedelta(days=delta):%d/%m/%Y}.")
    assert r.testo == f"La prescrizione matura il {vera:%d/%m/%Y}."


# (data vera, termine, risultato atteso contato a mano sul calendario)
TERMINI = [
    (D(2025, 3, 3), "+30 giorni", "02/04/2025"),                     # nessuna proroga
    (D(2025, 1, 31), "+1 mese", "28/02/2025"),                       # mese più corto: ultimo giorno
    (D(2020, 2, 29), "+5 anni", "28/02/2025"),
    (D(2015, 6, 20), "+10 anni", "20/06/2025"),
    (D(2025, 3, 26), "+30 giorni; processuale", "28/04/2025"),       # 25/4 festivo, sabato, domenica
    (D(2025, 3, 22), "+30 giorni; processuale", "22/04/2025"),       # 21/4/2025 è il lunedì dell'Angelo
    (D(2025, 7, 15), "+30 giorni; feriale", "15/09/2025"),           # 16 giorni a luglio, 14 a settembre: il 14 è domenica
    (D(2025, 8, 10), "+30 giorni; feriale", "30/09/2025"),           # decorre dal 1° settembre
    (D(2025, 3, 10), "+6 mesi; feriale", "13/10/2025"),              # 10/9 + 31 = 11/10, sabato
    (D(2025, 9, 15), "+6 mesi; feriale", "16/03/2026"),              # agosto non c'entra; 15/3/2026 è domenica
    (D(2014, 7, 15), "+30 giorni; feriale", "29/09/2014"),           # fino al 2014: 1 agosto - 15 settembre
    (D(2026, 9, 4), "+30 giorni; processuale", "05/10/2026"),        # 4 ottobre: domenica e festa nazionale dal 2026
    (D(2025, 10, 6), "-20 giorni; processuale", "16/09/2025"),
    (D(2025, 9, 10), "-20 giorni; feriale", "21/07/2025"),           # 9 giorni a settembre, 11 a luglio
]


@pytest.mark.parametrize("delta", DELTE)
@pytest.mark.parametrize("vera,termine,atteso", TERMINI)
def test_termine_calcolato_sul_calendario_vero(delta, vera, termine, atteso):
    s = _sessione(delta)
    s.pseudonimizza(f"Sentenza notificata il {vera:%d/%m/%Y}.")
    finta = vera + dt.timedelta(days=delta)
    r = s.ripristina(f"Il termine è il ⟦TERMINE:{finta:%d/%m/%Y}; {termine}⟧.")
    assert r.testo == f"Il termine è il {atteso}." and not r.incerti


@pytest.mark.parametrize("arg", ("{}; +6 mesi; feriale", "{}; trenta giorni", "{}; +30 giorni; boh", "{}"))
def test_termine_dubbio_segnalato_e_mai_indovinato(arg):
    """Mesi che decorrono dentro la sospensione (conteggio discusso) o marcatore illeggibile: si segnala."""
    s = _sessione(-413)
    s.pseudonimizza("Sentenza pubblicata il 10/08/2025.")
    r = s.ripristina("Scade il ⟦TERMINE:" + arg.format(f"{D(2025, 8, 10) + dt.timedelta(days=-413):%d/%m/%Y}") + "⟧.")
    assert "⟦TERMINE" in r.testo and r.incerti


def test_termine_in_streaming_a_pezzi():
    s = _sessione(-413)
    s.pseudonimizza("Sentenza notificata il 15/07/2025.")
    f = s.flusso()
    t = f"Il termine scade il ⟦TERMINE:{D(2025, 7, 15) + dt.timedelta(days=-413):%d/%m/%Y}; +30 giorni; feriale⟧, salvo rinvii. " + "Testo che segue. " * 20
    out = "".join(f.scrivi(t[i:i + 3]) for i in range(0, len(t), 3)) + f.chiudi()
    assert out.startswith("Il termine scade il 15/09/2025, salvo rinvii.")


def test_le_istruzioni_chiedono_il_marcatore_dei_termini():
    assert "⟦TERMINE:" in Sessione().istruzioni_oggi()


def test_cli_date_nascita_lascia_vere_le_date_degli_atti(tmp_path, monkeypatch):
    from sosia.cli import principale
    monkeypatch.setenv("SOSIA_PAROLA", "parola-di-prova-lunga")
    f = tmp_path / "atto.txt"
    f.write_text("Mario Rossi, nato il 01/02/1980. Sentenza notificata il 15/07/2025.", encoding="utf-8")
    principale(["--cassaforte", str(tmp_path / "c"), "pseudonimizza", str(f), "--sessione", "x", "--date", "nascita"])
    finto = (tmp_path / "atto.finto.txt").read_text(encoding="utf-8")
    assert "15/07/2025" in finto and "01/02/1980" not in finto and "Rossi" not in finto


def _con(delta=-602):
    s = Sessione(Configurazione(seme=1))
    s.delta = delta
    s.pseudonimizza("Decreto notificato il 15/07/2025. Sentenza pubblicata il 10/03/2025.")
    return s, lambda g: (g + dt.timedelta(days=s.delta)).strftime("%d/%m/%Y")


def test_termine_processuale_che_tocca_agosto_mostra_anche_la_sospensione():
    """Il modello vede date spostate: se il termine finto non tocca agosto può dimenticare «feriale»."""
    s, f = _con()
    r = s.ripristina(f"Opposizione entro ⟦TERMINE:{f(dt.date(2025, 7, 15))}; +40 giorni; processuale⟧.")
    assert "25/08/2025" in r.testo and "con la sospensione feriale: 24/09/2025" in r.testo and r.incerti
    r = s.ripristina(f"Entro ⟦TERMINE:{f(dt.date(2025, 3, 10))}; +30 giorni; processuale⟧.")
    assert r.testo == "Entro 09/04/2025." and not r.incerti


def test_scadenza_e_giorni_di_un_termine_contano_dalla_fine():
    s, f = _con()
    fine = dt.date(2025, 10, 13)
    n = (dt.date.today() - fine).days
    a = f"{f(dt.date(2025, 3, 10))}; +6 mesi; feriale"
    r = s.ripristina(f"Stato: ⟦SCADENZA:{a}⟧, ⟦GIORNI:{a}⟧.")
    assert r.testo == f"Stato: scaduto da {n} giorni, {n} giorni fa."
    r = s.ripristina(f"Stato: ⟦SCADENZA:{f(dt.date(2025, 3, 10))}; qualcosa⟧.")
    assert "SCADENZA" in r.testo and r.incerti


@pytest.mark.parametrize("testo", ("Il termine è sospeso per la sospensione feriale di agosto.", "La sospensione feriale va dal 1° al 31 agosto.",
                                   "Con la sospensione feriale (1-31 agosto) il termine slitta.", "Ad agosto vale la sospensione feriale."))
def test_agosto_della_sospensione_feriale_resta_agosto(testo):
    s, _ = _con()
    assert s.ripristina(testo).testo == testo
    assert s.pseudonimizza(testo).testo == testo


def test_le_istruzioni_spiegano_quando_usare_feriale():
    t = Sessione(Configurazione(seme=1)).istruzioni_oggi()
    assert "anche se il termine non sembra toccare agosto" in t and "⟦SCADENZA:gg/mm/aaaa; +6 mesi; feriale⟧" in t

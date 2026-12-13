"""Generatori di dati finti realistici e coerenti (controlli validi, stesso formato dell'originale)."""
from __future__ import annotations

import datetime as dt
import re

from . import dati, validatori as V

LETTERE_TARGA = "ABCDEFGHJKLMNPRSTVWXYZ"
ABI_NOTI = ["03069", "02008", "05034", "03032", "01030", "05387", "03062", "03015", "07601", "05696", "06230",
            "03104", "05584", "08327", "03111"]


def stampo(originale: str, canonico: str) -> str:
    """Rimette i caratteri di `canonico` nelle posizioni alfanumeriche di `originale` (spazi e trattini restano).
    Conserva maiuscole/minuscole per posizione. Se le lunghezze non tornano restituisce il canonico."""
    n_alnum = sum(c.isalnum() or c == "*" for c in originale)
    if n_alnum != len(canonico):
        return canonico
    out, k = [], 0
    for c in originale:
        if c.isalnum() or c == "*":
            x = canonico[k]
            out.append(x.lower() if c.islower() else x.upper() if c.isupper() else x)
            k += 1
        else:
            out.append(c)
    return "".join(out)


def cifre_casuali(rng, n: int, prima_non_zero: bool = False) -> str:
    s = "".join(rng.choice("0123456789") for _ in range(n))
    if prima_non_zero and n and s[0] == "0":
        s = rng.choice("123456789") + s[1:]
    return s


def come_classi(rng, s: str, conserva: int = 0) -> str:
    """Stessa struttura: lettere→lettere, cifre→cifre; i primi `conserva` caratteri restano."""
    out = []
    for i, c in enumerate(s):
        if i < conserva:
            out.append(c)
        elif c.isdigit():
            out.append(rng.choice("0123456789"))
        elif c.isalpha():
            x = rng.choice("ABCDEFGHJKLMNPRSTUVWXYZ")
            out.append(x if c.isupper() else x.lower())
        else:
            out.append(c)
    return "".join(out)


def finto_iban(rng, reale: str, banca: str = "casuale") -> str:
    s = re.sub(r"[\s-]", "", reale).upper()
    paese, bban = s[:2], s[4:]
    if paese == "IT" and len(bban) == 23:
        abi = bban[1:6] if banca == "mantieni" else rng.choice(ABI_NOTI)
        cab = cifre_casuali(rng, 5, True)
        conto = come_classi(rng, bban[11:])
        cin = V.cin_italiano(abi, cab, conto)
        nuovo = cin + abi + cab + conto
    else:
        nuovo = come_classi(rng, bban, conserva=4 if banca == "mantieni" else 0)
    return paese + V.cifre_iban(paese, nuovo) + nuovo


def finto_piva(rng) -> str:
    primi = cifre_casuali(rng, 7, True) + f"{rng.randint(1, 100):03d}"
    return primi + V.controllo_piva(primi)


def finta_carta(rng, reale: str) -> str:
    c = re.sub(r"\D", "", reale)
    corpo = c[0] + cifre_casuali(rng, len(c) - 2)
    return corpo + V.cifra_luhn(corpo)


def finto_telefono(rng, cifre_naz: str) -> str:
    """Cifre nazionali finte: si conserva il tipo (cellulare 3xx o fisso 0) e la lunghezza. Del fisso resta solo lo 0:
    la seconda cifra del prefisso dice la zona («089», «0828»: Salerno e provincia) e cambia sempre."""
    if cifre_naz.startswith("0") and len(cifre_naz) > 2 and cifre_naz[1] != "0":
        return "0" + rng.choice([c for c in "123456789" if c != cifre_naz[1]]) + cifre_casuali(rng, len(cifre_naz) - 2)
    tieni = 3 if cifre_naz.startswith("3") else 2
    return cifre_naz[:tieni] + cifre_casuali(rng, len(cifre_naz) - tieni)


def finta_targa(rng) -> str:
    L = lambda: rng.choice(LETTERE_TARGA)  # noqa: E731
    return f"{L()}{L()}{cifre_casuali(rng, 3)}{L()}{L()}"


def finto_ip(rng) -> str:
    return ".".join(str(rng.randint(11, 223)) for _ in range(4))


def finto_esadecimale(rng, reale: str) -> str:
    """IPv6 o indirizzo MAC finto con la stessa forma: ogni cifra esadecimale cambia (maiuscole e minuscole restano),
    i separatori restano."""
    out = []
    maiuscolo = any(c.isupper() for c in reale) and not any(c.islower() for c in reale)
    for c in reale:
        if c in "0123456789abcdefABCDEF":
            x = rng.choice("0123456789abcdef")
            out.append(x.upper() if maiuscolo else x)
        else:
            out.append(c)
    return "".join(out)


def finta_pratica(rng, reale: str, delta_anni: int) -> str:
    """Cifre casuali, lettere invariate; un anno (19xx/20xx) delimitato si sposta come le date."""
    # anche l'anno letto male dall'OCR («2O19», «I998»): con delta 0 resta com'è
    pezzi = re.split(r"((?<![\dOIl])(?:19|20|I9|2O)[\dOIl]{2}(?![\dOIl]))", reale)
    out = []
    for i, p in enumerate(pezzi):
        if i % 2 == 1 and re.search(r"[/\-.]", reale):
            out.append(p if not delta_anni else str(int(p.translate(str.maketrans("OIl", "011"))) + delta_anni))
        else:
            out.append("".join(rng.choice("0123456789") if c.isdigit() else c for c in p))
    return "".join(out)


def finto_documento(rng, reale: str) -> str:
    s = reale
    if re.fullmatch(r"80380\d{15}", re.sub(r"\s", "", s)):  # tessera sanitaria, anche a gruppi
        return "80380" + cifre_casuali(rng, 15)
    return come_classi(rng, s, conserva=1 if s[:1].isalpha() else 0)


def finto_numero(rng, reale: str) -> str:
    return cifre_casuali(rng, len(reale), prima_non_zero=reale[0] != "0")


def finto_civico(rng, reale: str) -> str:
    m = re.match(r"(\d+)(.*)", reale)
    if not m:
        return reale
    n = rng.randint(1, max(9, min(200, int(m.group(1)) * 3)))
    return str(n) + m.group(2)


def sillabe_cognome(rng) -> str:
    a = rng.choice(["Bar", "Cor", "Fal", "Gar", "Lan", "Mar", "Nar", "Par", "Ser", "Tor", "Val", "Ber", "Cal", "Dor"])
    b = rng.choice(["ca", "de", "li", "mo", "ro", "si", "ta", "ve", "bel", "gan", "lan", "man"])
    c = rng.choice(["lli", "tti", "ni", "ri", "si", "zzi", "doni", "letti", "rini", "sio"])
    return a + b + c


_SILLABE = ["ca", "de", "li", "mo", "ro", "si", "ta", "ve", "bel", "gan", "lan", "man"]


def sillabe_cognome_lungo(rng, mezzo: int) -> str:
    """Come `sillabe_cognome`, con `mezzo` sillabe centrali (da 2 in su): le forme possibili crescono senza limite."""
    a = rng.choice(["Bar", "Cor", "Fal", "Gar", "Lan", "Mar", "Nar", "Par", "Ser", "Tor", "Val", "Ber", "Cal", "Dor"])
    b = "".join(rng.choice(_SILLABE) for _ in range(mezzo))
    return a + b + rng.choice(["lli", "tti", "ni", "ri", "si", "zzi", "doni", "letti", "rini", "sio"])


def sillabe_nome(rng, genere: str | None, mezzo: int) -> str:
    """Nome di battesimo inventato, con `mezzo` sillabe centrali (da 1 in su) e la finale del genere."""
    a = rng.choice(["Al", "Ber", "Cor", "Da", "El", "Fa", "Gi", "Lo", "Ma", "Ne", "Or", "Ri", "Sa", "Te", "Va", "Ze"])
    b = "".join(rng.choice(["ri", "le", "mi", "no", "da", "ve", "li", "ta", "ro", "si", "ne", "lu"]) for _ in range(mezzo))
    finali = ["a", "ia", "ina", "ella", "ana", "etta"] if genere == "F" else ["o", "io", "ino", "ello", "ano", "etto"]
    return a + b + rng.choice(finali)


def finto_comune(rng, escludi: set) -> tuple:
    scelte = [c for c in dati.COMUNI if c[0] not in escludi and c[0] not in dati.ALIAS_COMUNI_ESCLUSI]
    return rng.choice(scelte or dati.COMUNI)


def nascita_finta(nascita: dt.date, delta: int) -> dt.date:
    return nascita + dt.timedelta(days=delta)


class _Zeri:
    """Finto generatore: ogni scelta dà il primo elemento. Serve a ricavare la «forma» di un valore (quali caratteri
    sono liberi e quali fissi) senza toccare il generatore vero."""

    @staticmethod
    def choice(s):
        return s[0]


ZERI = _Zeri()


def toponimo(rng, mezzo: int) -> str:
    """Nome di via inventato («Corvelate», «Valsirone»): finisce sempre in «-e», così non coincide mai con un nome o
    un cognome a sillabe (che finiscono in «-o», «-a», «-i»)."""
    a = rng.choice(["Bar", "Cor", "Fal", "Gar", "Lan", "Mar", "Nar", "Par", "Ser", "Tor", "Val", "Ber", "Cal", "Dor",
                    "Mon", "Riv", "Sol", "Ver"])
    b = "".join(rng.choice(_SILLABE) for _ in range(mezzo))
    return a + b + rng.choice(["rate", "none", "rale", "nese", "zate", "sile", "lume", "naie"])


def strada_inglese(rng, mezzo: int) -> str:
    """Nome di via inglese inventato («Ashbrookham», «Fernwellbury»)."""
    a = rng.choice(["Ash", "Birch", "Elm", "Fern", "Glen", "Hazel", "Oak", "Wil", "Thorn", "Alder", "Brack", "Clove",
                    "Dun", "Fox", "Hart", "Lark", "Marsh", "Pine", "Rush", "Stone"])
    b = "".join(rng.choice(["wood", "field", "brook", "mere", "dale", "combe", "ridge", "well", "ford", "hurst", "wick",
                            "stead"]) for _ in range(mezzo))
    return a + b + rng.choice(["ley", "bury", "mont", "by", "ham", "ton", "worth", "thorpe"])


def marchio(rng, mezzo: int) -> str:
    """Prima parola di una ragione sociale inventata («Tecnomonia», «Gamverlux»)."""
    a = rng.choice(["Alfa", "Bore", "Castel", "Del", "Edil", "Gam", "Idro", "Luna", "Meri", "Nord", "Oriz", "Pola",
                    "Riva", "Sola", "Tecno", "Uli", "Val", "Zefi"])
    b = "".join(rng.choice(["ver", "mo", "ra", "li", "na", "ta", "so", "be", "ni", "du", "pa", "te"]) for _ in range(mezzo))
    return a + b + rng.choice(["ria", "ris", "dea", "nia", "lux", "tek", "gest", "plan"])


def allunga(rng, finto: str, cifre: int) -> str:
    """Aggiunge `cifre` cifre casuali al primo gruppo di cifre che non è un anno («12/2027» → «123/2027»; se sono tutti
    anni, all'ultimo); senza cifre, in coda (per un indirizzo email: in coda alla parte prima di «@»). Le forme possibili diventano di più."""
    coda = ""
    if "@" in finto:
        finto, coda = finto.split("@", 1)
        coda = "@" + coda
    extra = cifre_casuali(rng, cifre)
    gruppi = list(re.finditer(r"\d+", finto))
    liberi = [m for m in gruppi if not re.fullmatch(r"(?:19|20)\d\d", m.group(0))] or gruppi[-1:]
    if not liberi:
        punto = finto.rfind(".") if "." in finto and not coda else len(finto)  # dominio: prima dell'ultimo «.»
        return finto[:punto] + extra + finto[punto:] + coda
    m = liberi[0]
    return finto[:m.end()] + extra + finto[m.end():] + coda

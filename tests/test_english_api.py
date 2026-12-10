"""English names for the command line and the Python API; the Italian ones keep working. Invented data."""
from __future__ import annotations

import pytest

import sosia
from sosia.cli import principale

TEXT = "Mr. Michael Brown, born on March 4, 1980, email michael.brown@example.com, signed on June 12, 2025."


def test_python_api():
    s = sosia.Session(sosia.Config(seme=1))
    fake = s.pseudonymize(TEXT)
    assert "Brown" not in fake.text and fake.text == fake.testo and fake.warnings == fake.avvisi
    real = s.restore(fake.text)
    assert real.text == TEXT and real.uncertain == real.incerti
    f = s.stream()
    assert "".join(f.write(c) for c in fake.text) + f.close() == TEXT
    assert s.instructions() == s.istruzioni_oggi()


def test_module_functions():
    fake, s = sosia.pseudonymize(TEXT)
    assert "Brown" not in fake and sosia.restore(fake, s) == TEXT


@pytest.mark.parametrize("command", ("pseudonymize", "pseudonymise"))
def test_command_line(tmp_path, capsys, command):
    doc, vault = tmp_path / "letter.txt", str(tmp_path / "vault")
    doc.write_text(TEXT, encoding="utf-8")
    fake, back = tmp_path / "fake.txt", tmp_path / "back.txt"
    principale(["--vault", vault, command, str(doc), "--output", str(fake), "--session", "x", "--leak-proof", "--dates", "birth"])
    t = fake.read_text(encoding="utf-8")
    assert "Brown" not in t and "June 12, 2025" in t and "March 4, 1980" not in t
    principale(["--vault", vault, "restore", str(fake), "--output", str(back), "--session", "x"])
    assert back.read_text(encoding="utf-8") == TEXT
    principale(["--vault", vault, "today", "--session", "x"])
    capsys.readouterr()
    principale(["--vault", vault, "sessions"])
    assert "x" in capsys.readouterr().out
    principale(["--vault", vault, "sessions", "--delete", "x"])
    assert "eliminata" in capsys.readouterr().out

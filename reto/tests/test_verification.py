"""Pruebas del corredor de verificaciones, sin correr el producto."""

import io

import verification.__main__ as runner


def test_unknown_step_shows_usage(capsys):
    assert runner.run("deploy") == 2
    assert "Uso:" in capsys.readouterr().out


def test_missing_product_fails_with_a_clear_message(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(runner, "PRODUCT", tmp_path / "product")
    assert runner.run("unit") == 1
    assert "todavía no existe product/app/" in capsys.readouterr().out


class FakeProcess:
    """Proceso que imprime dos líneas y termina con código 1."""

    calls: list = []

    def __init__(self, command, cwd, env, **_pipes):
        FakeProcess.calls.append((command, cwd, env))
        self.stdout = io.BytesIO("línea 1\nlínea 2\n".encode("utf-8"))
        self.code = 1

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False

    def wait(self):
        return self.code


def fake_product(tmp_path, monkeypatch):
    (tmp_path / "product" / "app").mkdir(parents=True)
    monkeypatch.setattr(runner, "PRODUCT", tmp_path / "product")
    monkeypatch.setattr(runner, "GATES", tmp_path / "output" / "gates")
    FakeProcess.calls = []
    monkeypatch.setattr(runner.subprocess, "Popen", FakeProcess)


def test_step_returns_the_exit_code_and_records_the_gate(
    tmp_path, monkeypatch, capsys
):
    fake_product(tmp_path, monkeypatch)
    assert runner.run("contract") == 1
    command, _cwd, env = FakeProcess.calls[0]
    assert "verification/contract" in command
    assert env["PYTHONIOENCODING"] == "utf-8"
    out = capsys.readouterr().out
    assert "línea 2" in out and "[FAIL] contract" in out
    gate = (tmp_path / "output" / "gates" / "contract.txt").read_text("utf-8")
    assert gate == "línea 1\nlínea 2\n[FAIL] contract\n"


def test_load_is_a_step():
    assert runner.STEPS["load"][0][-1] == "verification.load"


def test_a_partial_unit_run_keeps_the_full_gate(tmp_path, monkeypatch):
    fake_product(tmp_path, monkeypatch)
    runner.run("unit", ["-k", "pii"])
    runner.run("production", ["https://x.onrender.com"])
    gates = sorted(p.name for p in (tmp_path / "output" / "gates").iterdir())
    assert gates == ["production.txt", "unit-partial.txt"]
    assert FakeProcess.calls[0][0][-2:] == ["-k", "pii"]

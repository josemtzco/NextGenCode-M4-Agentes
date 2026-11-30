"""Pruebas de la copia versionada del producto."""

from scripts import snapshot


def make_product(tmp_path):
    product = tmp_path / "product"
    (product / "app").mkdir(parents=True)
    (product / "app" / "main.py").write_text("app = None\n", encoding="utf-8")
    (product / ".env.example").write_text("CF_API_TOKEN=\nAPI_KEYS=\n", encoding="utf-8")
    return product


def test_copies_the_product_without_git_env_or_caches(tmp_path):
    product = make_product(tmp_path)
    (product / ".env").write_text("x=1\n", encoding="utf-8")
    (product / ".coverage").write_text("x", encoding="utf-8")
    (product / ".git").mkdir()
    (product / ".git" / "HEAD").write_text("ref", encoding="utf-8")
    (product / "app" / "__pycache__").mkdir()
    (product / "app" / "__pycache__" / "main.pyc").write_text("x", encoding="utf-8")
    target = tmp_path / "hr-assistant"
    assert snapshot.snapshot(product, target) == 0
    assert (target / "app" / "main.py").exists()
    assert (target / ".env.example").exists()
    assert not (target / ".env").exists()
    assert not (target / ".coverage").exists()
    assert not (target / ".git").exists()
    assert not (target / "app" / "__pycache__").exists()


def test_a_secret_stops_the_copy_and_is_never_printed(tmp_path, capsys):
    product = make_product(tmp_path)
    secret = "lsv2_pt_" + "a1b2c3d4" * 4
    (product / "app" / "config.py").write_text(f"KEY = '{secret}'\n", encoding="utf-8")
    target = tmp_path / "hr-assistant"
    assert snapshot.snapshot(product, target) == 1
    out = capsys.readouterr().out
    assert "app/config.py:1" in out
    assert secret not in out
    assert not target.exists()


def test_a_new_snapshot_removes_deleted_files(tmp_path):
    product = make_product(tmp_path)
    target = tmp_path / "hr-assistant"
    (target / "old.py").parent.mkdir(parents=True)
    (target / "old.py").write_text("x", encoding="utf-8")
    assert snapshot.snapshot(product, target) == 0
    assert not (target / "old.py").exists()


def test_ci_references_and_empty_examples_are_not_secrets(tmp_path):
    product = make_product(tmp_path)
    (product / "ci.yml").write_text(
        "API_KEYS: ci:${{ env.CI_EXAMPLE_KEY }}\n", encoding="utf-8"
    )
    assert snapshot.secret_findings(product, snapshot.files_to_copy(product)) == []


def test_without_product_nothing_is_copied(tmp_path):
    assert snapshot.snapshot(tmp_path / "product", tmp_path / "hr-assistant") == 1


def test_documented_example_values_are_not_secrets(tmp_path):
    product = make_product(tmp_path)
    (product / "README.md").write_text(
        "`API_KEYS=local:mi-clave-local`\n| API_KEYS=alpha:short-key-01 |\n"
        "LANGSMITH_API_KEY=\"lsv2-secret-value\"\n",
        encoding="utf-8",
    )
    assert snapshot.secret_findings(product, snapshot.files_to_copy(product)) == []


def test_a_real_looking_api_key_entry_is_a_secret(tmp_path):
    product = make_product(tmp_path)
    (product / "notes.md").write_text("API_KEYS=web:Zq81kLmP0aXy77\n", encoding="utf-8")
    found = snapshot.secret_findings(product, snapshot.files_to_copy(product))
    assert found == ["notes.md:1"]


def test_the_load_report_stays_out_of_the_copy(tmp_path):
    product = make_product(tmp_path)
    (product / "load-report.json").write_text("{}", encoding="utf-8")
    target = tmp_path / "hr-assistant"
    assert snapshot.snapshot(product, target) == 0
    assert not (target / "load-report.json").exists()

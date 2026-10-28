from types import SimpleNamespace

import pytest

from the_harness import environment
from the_harness.environment import load_dotenv, load_runtime_environment


@pytest.fixture
def clean_environment(monkeypatch):
    # Never load or alter the real process credentials in these tests.
    environ = {}
    monkeypatch.setattr(environment, "os", SimpleNamespace(environ=environ))
    return environ


def test_missing_dotenv_leaves_environment_unchanged(tmp_path, clean_environment):
    assert load_dotenv(tmp_path / ".env") == {}
    assert clean_environment == {}


def test_dotenv_subset_and_precedence(tmp_path, clean_environment):
    clean_environment["EXISTING"] = "process"
    path = tmp_path / ".env"
    path.write_text(
        "# comment\n\nexport FIRST = 'one=two'\nFIRST=ignored\n"
        'SECOND=" spaced "\nEMPTY=\nEXISTING=file\n'
    )
    loaded = {"FIRST": "one=two", "SECOND": " spaced ", "EMPTY": ""}
    assert load_dotenv(path) == loaded
    assert clean_environment == {"EXISTING": "process", **loaded}
    assert load_dotenv(path) == {}


@pytest.mark.parametrize("invalid", ["missing_assignment", "1NAME=value", "BAD-NAME=value"])
def test_invalid_dotenv_does_not_apply_earlier_lines(tmp_path, clean_environment, invalid):
    clean_environment["EXISTING"] = "process"
    path = tmp_path / ".env"
    path.write_text(f"FIRST=value\n{invalid}\n")
    with pytest.raises(ValueError, match="invalid dotenv assignment at .*:2$"):
        load_dotenv(path)
    assert clean_environment == {"EXISTING": "process"}


def test_runtime_environment_prefers_machine_root(tmp_path, clean_environment):
    machine = tmp_path / "machine"
    machine.mkdir()
    (machine / ".env").write_text("SOURCE=machine\n")
    data = tmp_path / "data"
    data.mkdir()
    (data / ".env").write_text("SOURCE=data\n")
    clean_environment["THE_HARNESS_MACHINE_ROOT"] = str(machine)
    assert load_runtime_environment(data) == {"SOURCE": "machine"}


def test_runtime_environment_uses_explicit_data_root(tmp_path, clean_environment):
    (tmp_path / ".env").write_text("SOURCE=data\n")
    assert load_runtime_environment(tmp_path) == {"SOURCE": "data"}


def test_runtime_environment_without_root_does_not_search_cwd(tmp_path, monkeypatch, clean_environment):
    (tmp_path / ".env").write_text("SOURCE=cwd\n")
    monkeypatch.chdir(tmp_path)
    assert load_runtime_environment(None) == {}
    assert clean_environment == {}

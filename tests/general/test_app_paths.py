"""Application storage selection is explicit, including supervised builds."""

from types import SimpleNamespace

import pytest

from the_harness import app


@pytest.mark.parametrize("source", ["session", "data", "supervisor", "all"])
def test_storage_inputs_select_one_consistent_path(tmp_path, monkeypatch, source):
    path = tmp_path / "session.json"
    inputs = {}
    if source in ("session", "all"):
        inputs["session_path"] = path
    if source in ("data", "all"):
        inputs["data_root"] = tmp_path
    if source in ("supervisor", "all"):
        inputs["supervisor"] = SimpleNamespace(session_path=path)
    monkeypatch.setattr(type(app.application), "build", lambda self, reference, context, **kwargs: context)
    context = app.create_app(**inputs)
    assert context.session_path == path
    assert context.data_root == tmp_path


def test_missing_storage_is_actionable():
    with pytest.raises(ValueError, match="session_path or data_root is required"):
        app.create_app()


@pytest.mark.parametrize("source", ["session", "data"])
def test_supervisor_cannot_silently_replace_explicit_storage(tmp_path, source):
    inputs = {"session_path": tmp_path / "other.json"} if source == "session" else {"data_root": tmp_path / "other"}
    with pytest.raises(ValueError, match="must match supervisor.session_path"):
        app.create_app(SimpleNamespace(session_path=tmp_path / "session.json"), **inputs)


def test_explicit_session_must_belong_to_data_root(tmp_path):
    with pytest.raises(ValueError, match="must belong to data_root"):
        app.create_app(session_path=tmp_path / "other.json", data_root=tmp_path)

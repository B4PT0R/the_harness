"""Optional subprocess runtimes respect interpreter selection without a manager."""

import asyncio
from importlib import import_module
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest


@pytest.mark.parametrize("name", ["tts", "documents"])
@pytest.mark.parametrize("selection", ["current", "private", "environment", "config"])
def test_runtime_interpreter_selection(tmp_path, monkeypatch, name, selection):
    module = import_module(f"the_harness.plugins.{name}.agent")
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    monkeypatch.setattr(module, "RUNTIME", runtime)
    current = tmp_path / "current-python"
    current.touch()
    monkeypatch.setattr(module.sys, "executable", str(current))
    private = runtime / ".venv/bin/python"
    if selection != "current":
        private.parent.mkdir(parents=True)
        private.touch()
    external = tmp_path / "external-python"
    external.touch()
    variable = f"THE_HARNESS_{name.upper()}_PYTHON"
    monkeypatch.delenv(variable, raising=False)
    if selection in {"environment", "config"}:
        monkeypatch.setenv(variable, str(external))
    configured = tmp_path / "configured-python"
    configured.touch()
    config = SimpleNamespace(python=str(configured) if selection == "config" else "", timeout_seconds=5)
    process = SimpleNamespace(returncode=0, wait=AsyncMock(), communicate=AsyncMock())
    spawn = AsyncMock(return_value=process)
    monkeypatch.setattr(module.asyncio, "create_subprocess_exec", spawn)
    extension = module.TTSExtension if name == "tts" else module.DocumentsExtension
    instance = SimpleNamespace(config=config)
    if name == "tts":
        asyncio.run(extension._synthesize(instance, "synthetic text", tmp_path / "voice", tmp_path / "output.wav"))
    else:
        asyncio.run(extension._convert(instance, tmp_path / "input.pdf", tmp_path, {}))
    expected = {"current": current, "private": private, "environment": external, "config": configured}[selection]
    assert spawn.await_args.args[0] == str(expected)
    if selection == "current":
        assert not (runtime / ".venv").exists()

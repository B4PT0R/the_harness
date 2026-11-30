"""Optional subprocesses use the server interpreter, ignoring legacy overrides."""

import asyncio
from importlib import import_module
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest


@pytest.mark.parametrize("name", ["tts", "documents"])
@pytest.mark.parametrize("legacy_overrides", [False, True])
def test_subprocess_uses_server_interpreter(tmp_path, monkeypatch, name, legacy_overrides):
    module = import_module(f"the_harness.plugins.{name}.agent")
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    monkeypatch.setattr(module, "RUNTIME", runtime)
    current = tmp_path / "current-python"
    current.touch()
    monkeypatch.setattr(module.sys, "executable", str(current))
    private = runtime / ".venv/bin/python"
    config = SimpleNamespace(timeout_seconds=5)
    if legacy_overrides:
        private.parent.mkdir(parents=True)
        private.touch()
        monkeypatch.setenv(f"THE_HARNESS_{name.upper()}_PYTHON", str(tmp_path / "external"))
        config.python = str(tmp_path / "configured")
    process = SimpleNamespace(returncode=0, wait=AsyncMock(), communicate=AsyncMock())
    spawn = AsyncMock(return_value=process)
    monkeypatch.setattr(module.asyncio, "create_subprocess_exec", spawn)
    extension = module.TTSExtension if name == "tts" else module.DocumentsExtension
    instance = SimpleNamespace(config=config)
    if name == "tts":
        asyncio.run(extension._synthesize(instance, "synthetic text", tmp_path / "voice", tmp_path / "output.wav"))
    else:
        asyncio.run(extension._convert(instance, tmp_path / "input.pdf", tmp_path, {}))
    assert spawn.await_args.args[0] == str(current)
    assert private.exists() is legacy_overrides

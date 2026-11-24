"""The wheel gate must test sibling sources, including the async SDK."""
from pathlib import Path
import runpy
import subprocess

import pytest


def test_wheel_gate_builds_and_installs_local_sdk(tmp_path, monkeypatch):
    script = Path(__file__).resolve().parents[2] / "scripts/check-wheel-integration.py"
    main = runpy.run_path(str(script))["main"]
    candidates = {"codex-backend-sdk", "modict", "pynteract", "the_framework", "the_harness"}
    for name in candidates:
        repo = tmp_path / name
        repo.mkdir()
        (repo / "pyproject.toml").touch()
    monkeypatch.setitem(main.__globals__, "ROOT", tmp_path / "the_harness")
    monkeypatch.setattr("tempfile.mkdtemp", lambda **kwargs: str(tmp_path / "build"))
    built = set()

    class InstallationObserved(Exception):
        pass

    def run(args, **kwargs):
        if "wheel" in args:
            name = Path(args[-1]).name
            built.add(name)
            wheels = Path(args[args.index("--wheel-dir") + 1])
            wheels.mkdir(parents=True, exist_ok=True)
            (wheels / f"{name}.whl").touch()
        elif "install" in args:
            assert built == candidates
            installed = {Path(arg).stem for arg in args if arg.endswith(".whl")}
            assert installed == candidates
            assert not any(arg.startswith("codex-backend-sdk==") for arg in args)
            raise InstallationObserved

    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(InstallationObserved):
        main()

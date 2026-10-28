"""Editable builds and opt-in service setup respect the caller's environment."""
from pathlib import Path
from types import SimpleNamespace
import os
import subprocess

from hatch_build import CustomBuildHook

ROOT = Path(__file__).resolve().parents[2]


def test_editable_build_does_not_compile_or_require_frontend(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Editable installation must not run frontend tools")
    monkeypatch.setattr("hatch_build.subprocess.run", forbidden)
    data = {}
    CustomBuildHook.initialize(SimpleNamespace(root=str(tmp_path), target_name="wheel"), "editable", data)
    assert data == {}
    assert not list(tmp_path.iterdir())


def test_service_installer_uses_selected_python_without_creating_environment(tmp_path):
    tools = tmp_path / "bin"
    tools.mkdir()
    python = tools / "selected-python"
    python.write_text('#!/bin/sh\ncase "$*" in *sys.executable*) printf "%s\\n" "$0";; esac\n')
    python.chmod(0o755)
    for name in ("npm", "node", "systemctl"):
        tool = tools / name
        tool.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$CALL_LOG"\n')
        tool.chmod(0o755)
    env = dict(os.environ, PYTHON=str(python), HOME=str(tmp_path),
               XDG_CONFIG_HOME=str(tmp_path / "config"), XDG_DATA_HOME=str(tmp_path / "share"),
               CALL_LOG=str(tmp_path / "calls"), PATH=f"{tools}:/usr/bin:/bin")
    subprocess.run([str(ROOT / "scripts/install-services.sh"), "--no-start"], env=env, check=True, capture_output=True)
    for unit in (tmp_path / "config/systemd/user").glob("*.service"):
        content = unit.read_text()
        assert "@PYTHON@" not in content
        assert ".venv/bin/python" not in content
        if unit.name != "the-harness-ui.service":
            assert f'ExecStart="{python}" -m ' in content
    desktop = (tmp_path / "share/applications/the-harness.desktop").read_text()
    assert f'Exec="{python}" -m the_harness.control open' in desktop
    assert "restart" not in (tmp_path / "calls").read_text()
    assert not (tmp_path / ".venv").exists()


def test_release_build_from_checkout_still_compiles_frontend(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr("hatch_build.shutil.which", lambda name: "/usr/bin/npm")

    def run(command, **kwargs):
        calls.append((command, kwargs))
        if command[-1] == "build":
            artifact = tmp_path / "desktop/.surface-build"
            artifact.mkdir(parents=True)
            (artifact / "index.html").write_text("built interface")

    monkeypatch.setattr("hatch_build.subprocess.run", run)
    data = {}
    hook = SimpleNamespace(root=str(tmp_path), target_name="wheel")
    CustomBuildHook.initialize(hook, "standard", data)
    assert [command for command, _ in calls] == [
        ["/usr/bin/npm", "ci", "--ignore-scripts"], ["/usr/bin/npm", "run", "build"],
    ]
    assert all(options == {"cwd": tmp_path, "check": True, "timeout": 600} for _, options in calls)
    assert list(data["force_include"].values()) == ["the_harness/_project/desktop/.surface-build"]


def test_release_build_from_sdist_reuses_compiled_frontend(tmp_path, monkeypatch):
    (tmp_path / "PKG-INFO").touch()
    artifact = tmp_path / "desktop/.surface-build"
    artifact.mkdir(parents=True)
    (artifact / "index.html").write_text("release interface")

    def forbidden(*args, **kwargs):
        raise AssertionError("A prepared sdist must not invoke Node/npm")

    monkeypatch.setattr("hatch_build.shutil.which", forbidden)
    monkeypatch.setattr("hatch_build.subprocess.run", forbidden)
    data = {}
    CustomBuildHook.initialize(SimpleNamespace(root=str(tmp_path), target_name="wheel"), "standard", data)
    assert data["force_include"] == {str(artifact): "the_harness/_project/desktop/.surface-build"}

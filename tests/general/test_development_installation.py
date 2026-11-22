"""Editable builds and opt-in service setup respect the caller's environment."""
from pathlib import Path
from types import SimpleNamespace
import os
import subprocess

import pytest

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


@pytest.fixture
def service_installation(tmp_path):
    tools = tmp_path / "bin"
    tools.mkdir()
    for name in ("selected-python", "tray-python"):
        python = tools / name
        python.write_text('''#!/bin/sh
printf '%s %s\\n' "$(basename "$0")" "$*" >> "$CALL_LOG"
case "$*" in
  *sys.executable*) printf '%s\\n' "$0";;
  *expose_system_gi*) test "${FAIL_TRAY:-}" != "1";;
esac
''')
        python.chmod(0o755)
    for name in ("npm", "node", "systemctl"):
        tool = tools / name
        tool.write_text('#!/bin/sh\nprintf "%s %s\\n" "$(basename "$0")" "$*" >> "$CALL_LOG"\n')
        tool.chmod(0o755)
    return dict(os.environ, PYTHON=str(tools / "selected-python"),
                TRAY_PYTHON=str(tools / "selected-python"), HOME=str(tmp_path),
                XDG_CONFIG_HOME=str(tmp_path / "config"), XDG_DATA_HOME=str(tmp_path / "share"),
                CALL_LOG=str(tmp_path / "calls"), PATH=f"{tools}:/usr/bin:/bin")


def install_services(env, *options):
    return subprocess.run([str(ROOT / "scripts/install-services.sh"), *options],
                          env=env, capture_output=True, text=True)


@pytest.mark.parametrize("options", [(), ("--no-start",), ("--no-tray",), ("--no-start", "--no-tray")])
@pytest.mark.parametrize("separate_tray", [False, True])
def test_service_installer_respects_environment_and_options(tmp_path, service_installation, options, separate_tray):
    env = service_installation
    python = env["PYTHON"]
    if separate_tray:
        env["TRAY_PYTHON"] = str(tmp_path / "bin/tray-python")
    tray = "--no-tray" not in options
    if not tray:
        env["FAIL_TRAY"] = "1"  # No GI check even if that environment cannot load it.
    result = install_services(env, *options)
    assert result.returncode == 0, result.stderr
    units = tmp_path / "config/systemd/user"
    assert len(list(units.glob("*.service"))) == (4 if tray else 3)
    for unit in units.glob("*.service"):
        content = unit.read_text()
        assert "@PYTHON@" not in content
        assert ".venv/bin/python" not in content
        if unit.name != "the-harness-ui.service":
            expected = env["TRAY_PYTHON"] if unit.name == "the-harness-tray.service" else python
            assert f'ExecStart="{expected}" -m ' in content
    desktop = (tmp_path / "share/applications/the-harness.desktop").read_text()
    assert f'Exec="{python}" -m the_harness.control open' in desktop
    assert "StartupWMClass=chrome-127.0.0.1__ui_bootstrap-Default" in desktop
    calls = Path(env["CALL_LOG"]).read_text()
    assert ("restart" in calls) == ("--no-start" not in options)
    assert ("expose_system_gi" in calls) == tray
    assert ("the-harness-tray.service" in calls) == tray
    assert not (tmp_path / ".venv").exists()


def test_service_installer_checks_tray_before_changing_installation(tmp_path, service_installation):
    env = dict(service_installation, FAIL_TRAY="1")
    result = install_services(env, "--no-start")
    assert result.returncode == 1
    assert "TRAY_PYTHON" in result.stderr
    assert "--no-tray" in result.stderr
    assert not (tmp_path / "config").exists()
    assert "npm " not in Path(env["CALL_LOG"]).read_text()


def test_service_installer_no_tray_preserves_existing_tray_unit(tmp_path, service_installation):
    unit = tmp_path / "config/systemd/user/the-harness-tray.service"
    unit.parent.mkdir(parents=True)
    unit.write_text("existing custom tray")
    result = install_services(service_installation, "--no-tray", "--no-start")
    assert result.returncode == 0, result.stderr
    assert unit.read_text() == "existing custom tray"
    assert "the-harness-tray.service" not in Path(service_installation["CALL_LOG"]).read_text()


@pytest.mark.parametrize("options", [("--unknown",), ("--no-start", "extra"), ("--no-tray", "extra")])
def test_service_installer_rejects_unknown_arguments_before_work(tmp_path, service_installation, options):
    result = install_services(service_installation, *options)
    assert result.returncode == 2
    assert "usage:" in result.stderr
    assert not Path(service_installation["CALL_LOG"]).exists()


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

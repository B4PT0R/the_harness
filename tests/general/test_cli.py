"""User bootstrap stays resumable, explicit and independent of an env manager."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from the_harness import cli, launcher
from the_harness.runtime_paths import configure_data_root, resolve_data_root


@pytest.fixture
def setup_world(tmp_path, monkeypatch):
    from the_harness import project_paths
    import codex_backend_sdk
    project = tmp_path / "project"
    (project / "desktop/.surface-build").mkdir(parents=True)
    (project / "desktop/.surface-build/index.html").write_text("<html></html>")
    browser = tmp_path / "chromium"
    browser.touch()
    monkeypatch.setattr(project_paths, "PROJECT_ROOT", project)
    monkeypatch.setattr(cli, "chromium_path", lambda: browser)
    confirm = Mock()
    monkeypatch.setattr(cli, "confirm", confirm)
    client = Mock()
    monkeypatch.setattr(codex_backend_sdk, "OpenAI", lambda: client)
    monkeypatch.setattr(cli.subprocess, "run", Mock())
    return SimpleNamespace(machine=tmp_path / "machine", browser=browser, confirm=confirm, client=client)


def test_first_setup_uses_selected_environment_and_no_services(setup_world):
    world = setup_world
    root = cli.prepare(world.machine)
    assert root == world.machine / "data"
    assert resolve_data_root(bootstrap=world.machine) == root
    world.confirm.assert_called_once_with("Prepare The Harness here?")
    world.client.authenticate.assert_called_once_with(interactive=False)
    cli.subprocess.run.assert_not_called()


def test_relaunch_preserves_data_and_configuration(setup_world):
    world = setup_world
    root = configure_data_root(world.machine.parent / "personal data", bootstrap=world.machine)
    session = root / "session.json"
    session.write_text('{"saved": true}')
    config = world.machine / "config.json"
    before = config.read_bytes(), session.read_bytes()
    assert cli.prepare(world.machine) == root
    assert before == (config.read_bytes(), session.read_bytes())
    world.confirm.assert_not_called()


def test_existing_instance_cannot_be_redirected_by_setup(setup_world):
    world = setup_world
    root = configure_data_root(world.machine / "data", bootstrap=world.machine)
    with pytest.raises(RuntimeError, match="will not switch"):
        cli.prepare(world.machine, data_root=world.machine / "elsewhere")
    assert resolve_data_root(bootstrap=world.machine) == root
    world.client.authenticate.assert_not_called()


def test_cancelled_setup_does_not_create_directories(setup_world):
    world = setup_world
    world.confirm.side_effect = cli.SetupCancelled("paused")
    with pytest.raises(cli.SetupCancelled):
        cli.prepare(world.machine)
    assert not world.machine.exists()
    world.client.authenticate.assert_not_called()


def test_missing_browser_download_uses_current_python(setup_world):
    world = setup_world
    world.browser.unlink()
    cli.subprocess.run.side_effect = lambda *a, **k: world.browser.touch()
    cli.prepare(world.machine)
    cli.subprocess.run.assert_called_once_with(
        [cli.sys.executable, "-m", "playwright", "install", "chromium"], check=True,
    )
    assert world.confirm.call_count == 2


def test_browser_download_failure_is_resumable(setup_world):
    world = setup_world
    world.browser.unlink()
    with pytest.raises(RuntimeError, match="still missing"):
        cli.prepare(world.machine)
    assert (world.machine / "config.json").is_file()
    world.client.authenticate.assert_not_called()
    world.browser.touch()
    world.confirm.reset_mock()
    cli.prepare(world.machine)
    world.confirm.assert_not_called()


def test_sign_in_is_only_opened_with_explicit_consent(setup_world):
    world = setup_world
    world.client.authenticate.side_effect = [RuntimeError("login required"), None]
    cli.prepare(world.machine)
    assert world.client.authenticate.call_args_list[-1].kwargs == {}
    world.confirm.assert_any_call("Open account sign-in now?")


def test_declined_sign_in_leaves_setup_resumable(setup_world):
    world = setup_world
    world.client.authenticate.side_effect = RuntimeError("login required")
    world.confirm.side_effect = [None, cli.SetupCancelled("later")]
    with pytest.raises(cli.SetupCancelled):
        cli.prepare(world.machine)
    assert (world.machine / "config.json").is_file()
    world.client.authenticate.assert_called_once_with(interactive=False)


def test_doctor_is_read_only_and_offline(setup_world, capsys):
    world = setup_world
    cli.doctor(world.machine)
    assert "not yet started" in capsys.readouterr().out
    assert not world.machine.exists()
    world.confirm.assert_not_called()
    world.client.authenticate.assert_not_called()
    cli.subprocess.run.assert_not_called()


def test_missing_interface_does_not_write_setup(setup_world, monkeypatch):
    from the_harness import project_paths
    (project_paths.PROJECT_ROOT / "desktop/.surface-build/index.html").unlink()
    with pytest.raises(RuntimeError, match="compiled interface"):
        cli.prepare(setup_world.machine)
    assert not setup_world.machine.exists()


def test_confirm_never_reads_from_a_pipe(monkeypatch):
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: False)
    with pytest.raises(RuntimeError, match="interactive terminal"):
        cli.confirm("Ready?")


@pytest.mark.parametrize("status", ["ok", "degraded"])
def test_running_instance_is_reopened_without_setup(monkeypatch, tmp_path, status):
    from the_harness.control import HarnessControl
    monkeypatch.setattr(HarnessControl, "status", lambda self: {"status": status})
    request = Mock()
    monkeypatch.setattr(HarnessControl, "request", request)
    setup = Mock(side_effect=AssertionError("must not reconfigure existing server"))
    monkeypatch.setattr(cli, "prepare", setup)
    cli.main(["--machine-root", str(tmp_path)])
    request.assert_called_once_with("POST", "/api/v1/ui/open", timeout=30)
    setup.assert_not_called()


def test_remote_mode_is_not_overwritten(tmp_path):
    from the_harness.client_mode import ClientModeStore
    ClientModeStore(tmp_path / "client.json").save("remote", "https://example.test")
    before = (tmp_path / "client.json").read_bytes()
    with pytest.raises(SystemExit) as error:
        cli.main(["--machine-root", str(tmp_path), "setup"])
    assert error.value.code == 1
    assert (tmp_path / "client.json").read_bytes() == before
    assert not (tmp_path / "config.json").exists()


def test_no_display_has_an_actionable_error(monkeypatch):
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    with pytest.raises(RuntimeError, match="graphical desktop"):
        launcher.require_desktop()


def test_child_failure_does_not_wait_for_readiness():
    browser = Mock(poll=lambda: None)
    server = Mock(poll=lambda: 1, returncode=1)
    with pytest.raises(RuntimeError, match="server stopped"):
        launcher.wait_ready(Mock(), server, browser)


def test_stopped_children_are_not_signalled(monkeypatch):
    kill = Mock()
    monkeypatch.setattr(launcher.os, "killpg", kill)
    launcher.stop_child(Mock(poll=lambda: 0))
    kill.assert_not_called()


def test_stopping_terminates_owned_process_group(monkeypatch):
    child = Mock(poll=lambda: None, pid=1234)
    kill = Mock()
    monkeypatch.setattr(launcher.os, "killpg", kill)
    launcher.stop_child(child)
    kill.assert_called_once_with(child.pid, launcher.signal.SIGTERM)
    child.wait.assert_called_once_with(timeout=20)


@pytest.mark.parametrize("status", ["ok", "degraded"])
def test_launcher_never_stops_an_existing_instance(tmp_path, monkeypatch, status):
    control = Mock(machine_root=tmp_path, status=lambda: {"status": status})
    spawn = Mock(side_effect=AssertionError("no process should be started"))
    monkeypatch.setattr(launcher.subprocess, "Popen", spawn)
    from the_framework.server.runtime.discovery import ServerLease
    # A running foreground owner retains its launcher lease. Reopening must
    # not try to acquire that lease or interfere with its process ownership.
    with ServerLease(tmp_path / "runtime/launcher.lock"):
        launcher.launch(control)
    spawn.assert_not_called()
    control.request.assert_called_once_with("POST", "/api/v1/ui/open", timeout=30)

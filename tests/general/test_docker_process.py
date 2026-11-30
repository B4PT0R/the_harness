"""Host composition keeps browser ownership outside the backend container."""
import asyncio
from pathlib import Path

from the_harness.docker_process import BrowserRelay, image_recipe


def test_browser_relay_uses_existing_client():
    calls = []

    class Client:
        def call(self, method, *args, **kwargs):
            calls.append((method, args, kwargs))
            return 'service'

        def session_call(self, target, method, *args, **kwargs):
            calls.append((target, method, args, kwargs))
            return 'session'

    relay = BrowserRelay(Client())
    assert asyncio.run(relay.observe('web', '/tmp/snapshot')) == 'service'
    assert asyncio.run(relay.session('harness_ui').status()) == 'session'
    assert calls == [('observe', ('web', '/tmp/snapshot'), {}), ('harness_ui', 'status', (), {})]


def test_image_recipe_includes_explicit_projects_and_ui_tools(tmp_path):
    (tmp_path / 'pyproject.toml').write_text('')
    recipe = image_recipe([tmp_path])
    assert recipe.projects == (Path(tmp_path),)
    assert recipe.base.startswith("python:3.14-slim-trixie@sha256:")
    assert {'nodejs', 'npm', 'git', 'bash', 'fonts-dejavu-core'} <= set(recipe.packages)


def test_execution_host_registers_only_installed_workers():
    import sys
    import pytest
    from the_harness.docker_process import execution_host

    host = execution_host()
    assert set(host.recipes) == {'bash', 'pynteract'}
    assert host.recipes['bash'](123) == [sys.executable, '-m', 'the_framework.plugins.bash.worker', '123']
    assert host.recipes['pynteract'](123) == [sys.executable, '-m', 'the_harness.plugins.pynteract.session', '123']
    with pytest.raises(ValueError, match='unknown host process recipe'):
        host.open('arbitrary.module')
    assert not host.processes


def test_host_execution_is_explicitly_enabled_by_runtime(tmp_path, monkeypatch):
    import pytest
    from types import SimpleNamespace
    from the_framework.deployment.host import HostEndpoint
    from the_harness import docker_process

    class Captured(Exception):
        pass

    def capture(*args, **kwargs):
        nonlocal captured
        captured = kwargs
        raise Captured

    monkeypatch.setattr(docker_process, 'HostServices', capture)
    for credential in (None, 'execution-secret'):
        captured = None
        runtime = SimpleNamespace(
            host=HostEndpoint(('127.0.0.1', 48901), 'control', 'browser', credential), options={})
        with pytest.raises(Captured):
            asyncio.run(docker_process.serve(
                tmp_path / 'backend', runtime, machine_root=tmp_path / 'machine', host_bind='127.0.0.1'))
        assert captured['execution_token'] == credential
        if credential is None:
            assert captured['execution'] is None
        else:
            assert set(captured['execution'].recipes) == {'bash', 'pynteract'}


def test_deployment_cli_registers_the_same_explicit_execution_factory(monkeypatch):
    from the_harness import deployment
    from the_harness.docker_process import execution_host

    calls = []
    monkeypatch.setattr(deployment, "deployment_main", lambda *args, **kwargs: calls.append((args, kwargs)))
    deployment.main()
    assert calls[0][0] == ("the_harness.app:create_app",)
    assert calls[0][1]["execution_factory"] is execution_host

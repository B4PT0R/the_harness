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
    assert {'nodejs', 'npm', 'git', 'bash'} <= set(recipe.packages)

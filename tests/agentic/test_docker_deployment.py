"""Explicit disposable image startup; no production data, host service or prompt."""

import os
from pathlib import Path
import subprocess

import pytest

from the_framework.deployment import BackendImage, Deployment

pytestmark = pytest.mark.skipif(os.environ.get("HARNESS_DOCKER_TEST") != "1",
                                reason="explicit Docker opt-in required")


def test_harness_image_validation(tmp_path):
    import the_framework

    harness = Path(__file__).resolve().parents[2]
    framework = Path(the_framework.__file__).resolve().parents[1]
    if not (framework / "pyproject.toml").is_file():
        pytest.skip("this source integration test requires the Framework checkout")
    existing = set(subprocess.check_output(["docker", "image", "ls", "--quiet", "--no-trunc"], text=True).split())
    image = BackendImage("the_harness.app:create_app", projects=(framework, harness)).build()
    try:
        deployment = Deployment(tmp_path / "releases")
        assert deployment.test(image)["status"] == "ok"
        assert deployment.status()["selected"] is None
        assert deployment.status()["current"] is None
    finally:
        if image not in existing:
            subprocess.run(["docker", "image", "rm", image], capture_output=True, timeout=30)

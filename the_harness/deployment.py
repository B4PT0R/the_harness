"""Explicit Docker path, independent of the existing local development service."""

from pathlib import Path

from the_framework.deployment.cli import main as deployment_main
from the_framework.server.clients.browser import BrowserService

from .docker_process import execution_host


def main():
    deployment_main(
        "the_harness.app:create_app",
        projects=(Path(__file__).resolve().parents[1],)
        if (Path(__file__).resolve().parents[1] / "pyproject.toml").is_file() else (),
        execution_factory=execution_host,
        browser_factory=lambda root: BrowserService(root, web_headless=True, ui_headless=True),
    )


if __name__ == "__main__":
    main()

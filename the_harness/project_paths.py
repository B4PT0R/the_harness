"""Application resources in a checkout, installed wheel or explicit workspace."""
import os
from pathlib import Path


def project_root():
    if source := os.environ.get("THE_HARNESS_PROJECT_ROOT"):
        root = Path(source).expanduser().resolve()
        if not (root / "package.json").is_file() or not (root / "desktop/src/main.jsx").is_file():
            raise ValueError("THE_HARNESS_PROJECT_ROOT must name a Harness source workspace")
        return root
    package = Path(__file__).resolve().parent
    bundled = package / "_project"
    return bundled if bundled.is_dir() else package.parent


PROJECT_ROOT = project_root()

"""Build-time frontend compilation; installed wheels never need Node."""
from pathlib import Path
import shutil
import subprocess

from hatchling.builders.hooks.plugin.interface import BuildHookInterface


class CustomBuildHook(BuildHookInterface):
    def initialize(self, version, build_data):
        # Editable installs use the checkout; only release artifacts compile UI.
        if version == "editable":
            return
        root = Path(self.root)
        artifact = root / "desktop/.surface-build"
        # An sdist carries the exact compiled interface of its release. A source
        # checkout always rebuilds, so stale local output cannot enter a wheel.
        if not (root / "PKG-INFO").is_file():
            npm = shutil.which("npm")
            if not npm:
                raise RuntimeError("Building The Harness from source requires Node/npm; install a wheel to avoid build tools.")
            subprocess.run([npm, "ci", "--ignore-scripts"], cwd=root, check=True, timeout=600)
            subprocess.run([npm, "run", "build"], cwd=root, check=True, timeout=600)
        if not (artifact / "index.html").is_file():
            raise RuntimeError("The Harness distribution is missing its compiled interface.")
        target = "desktop/.surface-build" if self.target_name == "sdist" else "the_harness/_project/desktop/.surface-build"
        build_data.setdefault("force_include", {})[str(artifact)] = target

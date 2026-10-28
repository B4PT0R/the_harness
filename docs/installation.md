# Install and return to your assistant

## Release status

The pip-first launcher is implemented in this checkout and validated using local
candidate wheels. It needs **b4pt0r-the-framework >=0.3.1,<0.4**: Framework 0.3.0
lacks runtime modules needed by the current Harness. Framework 0.3.1 was published
and verified from PyPI on 28 October 2026. This Harness launcher is still unreleased:
the previously published Harness does not include it. Publish a compatible Harness
artifact before advertising this installation path as available from the public index.

## Ordinary use

Use a **Linux graphical desktop with Python 3.12 or newer**, in the Python
environment you choose. A virtual environment is sensible but no particular
environment manager is required. For compatible published releases:

```sh
pip install b4pt0r-the-harness
the_harness
```

The wheel contains the compiled interface; Node.js, a source checkout and systemd
are not needed. The command keeps your current interpreter. It does not create or
switch environments, install system packages, enable services, configure a tray,
or expose a remote endpoint. macOS and Windows are not supported by this release.

At first launch, the terminal explains the data location and asks before writing
its bootstrap configuration. It checks Chromium, asks before downloading it with
Playwright, then checks the backend account and offers sign-in if needed. You
need a usable ChatGPT account and network access for model requests. Setup itself
is not proof that your account has access to every selectable model.

If your distribution lacks Chromium's OS libraries, have an administrator install
them using the distribution's supported procedure. A browser download does not
supply those libraries. Start the app from a terminal inside your graphical
session, with working display/session variables.

The terminal owns the browser and server it starts. Keep it open while using the
assistant; Ctrl+C closes those processes, not your saved conversation. Closing
the browser window alone is not a server stop command. Running `the_harness`
again reopens an already healthy instance without taking over its lifecycle.

## Resume and diagnose

```sh
the_harness setup      # prepare or resume without launching
the_harness doctor     # read-only, local checks; no login or download
the_harness advanced   # show deliberately separate instance/service controls
```

Declining a prompt pauses setup. Re-run the same command to continue. A failed
browser download or sign-in does not reset configured data. Doctor reports the
interpreter, configuration, data path, compiled interface and Chromium executable;
it does not prove account access or browser launchability. Foreground startup logs
are private files under the machine root's `logs/` directory. Never publish logs
or configuration without reviewing them for private content.

## Data and isolation

By default the machine configuration is `~/.the_harness_assistant/config.json`
and conversation/files are under `~/TheHarness`. An existing configured data
root remains authoritative. Neither ordinary launch nor setup migrates or deletes
an existing conversation. Account credentials are managed separately by the backend
SDK; browser profiles and runtime discovery live under the machine root. Back up
both the data and machine directories while the app is stopped if you need a
recoverable copy; protect backups and credentials as private account data.

For a **new** instance with another data directory:

```sh
the_harness setup --data-root /your/chosen/directory
```

For independent machine state (keep the option before the subcommand):

```sh
the_harness --machine-root /your/test-machine setup --data-root /your/test-data
the_harness --machine-root /your/test-machine doctor
the_harness --machine-root /your/test-machine
```

Do not point two instances at the same data directory. A separate machine root
alone does not isolate your OS account, SDK credentials or tool permissions.
Tools have the account's real privileges; this is not a sandbox. Optional document
conversion, speech synthesis and other runtimes have their own installation
instructions; they are not implicitly downloaded by the basic launcher.

The historical `the-harness` command (hyphen) controls explicitly installed
services. It is not an alias for `the_harness` (underscore). See
[operations](operations.md) and [advanced deployment](deployment.md) when you
actually want a service or Docker deployment.

## Building and validating a release candidate

Maintainers build from source with Python build tooling and Node/npm installed.
For release builds, the build hook runs `npm ci --ignore-scripts` and `npm run build`
in a checkout. Editable installs use source directly and do not rebuild the UI.
The source distribution includes the resulting interface: building a wheel from
that sdist does not need npm. An end-user wheel install never builds the frontend.

Build the compatible Framework and Harness wheels into a temporary directory,
create a disposable Python environment, and install both wheels using that
environment's pip. For example, after building the wheels:

```sh
python -m venv /tmp/harness-check
/tmp/harness-check/bin/python -m pip install /path/to/wheels/*.whl
/tmp/harness-check/bin/python -m pip check
cd /tmp
# Remove workspace overrides so imports cannot silently use the source tree.
env -u PYTHONPATH -u THE_HARNESS_PROJECT_ROOT -u THE_HARNESS_MACHINE_ROOT \
  /tmp/harness-check/bin/the_harness --machine-root /tmp/harness-check-state doctor
```

Confirm imports resolve under the disposable environment's `site-packages`, and
that `the_harness/_project/desktop/.surface-build/index.html` is present. Also
check `the_harness --help` and `python -m the_harness --help`. Run the CLI regression
tests, then exercise first setup, cancellation/retry, relaunch and Ctrl+C with
disposable HOME/account state. Do not use personal credentials for automated
release tests. Real sign-in and a model response require a separately authorized
interactive check; offline tests do not establish either.

`scripts/check-wheel-integration.py` is a maintainer integration check for local
sibling candidates, not an end-user installation requirement. Public-index
resolution must be checked separately after the dependencies have actually been
released. None of these commands publishes a package or activates a service.

# Pip bootstrap validation — 2026-10-28

## Delivered

- `the_harness` and `python -m the_harness`: interactive setup, foreground launch,
  resumable consent checkpoints, read-only doctor and progressively exposed
  advanced instance/service controls. The historical `the-harness` service
  controller remains separate.
- Compiled interface bundled in the wheel by the Hatch build hook. A checkout
  builds with npm; the sdist carries compiled output for wheel rebuilding.
- Existing configured data roots are retained. Setup refuses to redirect them.
  Foreground ownership is limited to child process groups started by the launcher;
  an existing server, including a reachable degraded server, is reopened.
- Framework dependency minimum raised to the local 0.3.1 candidate, which includes
  runtime modules absent from 0.3.0. No package was published by this work.

## Verification actually performed

- Harness general suite: **486 passed**, before the last small launcher fixes.
  Final CLI regressions: **20 passed**, both in the checkout and copied outside it
  against the final installed wheel. This includes reopening with the foreground
  lease held and with degraded health. No claim that the full suite was rerun
  after those final fixes.
- Framework atomic persistence, persistence commits and session tests:
  **42 passed**.
- Framework/Harness candidate wheels installed with pip in a disposable environment;
  dependencies checked with `pip check`; imports resolved within site-packages.
  Compiled HTML was present, and installed application imports succeeded.
- Source distribution built and rebuilt into a wheel. Rebuild log contains no npm
  invocation; the packaged compiled interface is reused.
- Real installed worker, browser daemon and Chromium UI launched under a private
  Xvfb with temporary HOME, machine/data roots and account configuration. The server
  used the application's validation mode, preventing live account/quota operations.
  A disposable conversation was created before launch.
- The UI opened; a second launch reused the same processes; a requested server
  restart kept its port and the browser process; final termination cleaned all
  owned processes and discovery; reopening the saved session retained its ID/history.
- Installed `doctor` created no machine directory. `git diff --check` passed.
  No personal deployment, system services or existing conversation was changed.

Local evidence retained under `/tmp/harness-install-AdQ91Q/`: candidate wheels,
installed environment, `smoke_launch.py`, `validation_server.py`, `smoke.log`,
`installed-ui.png` and browser observation JSON. Other logs:
`/tmp/harness-bootstrap-general.log`, `/tmp/harness-sdist-build.log`,
`/tmp/harness-sdist-wheel.log`, `/tmp/harness-final-wheel.log`,
`/tmp/framework-bootstrap-tests.log`. Temporary files are not durable release
artifacts and can disappear on reboot.

## Limits and remaining release gates

Real account sign-in, model access and an actual model response were not exercised.
Their consent/error paths were tested using doubles. Optional voice/OCR runtimes,
other operating systems, public-index installation and distribution publication
were not verified. Linux graphical desktops are the explicitly supported target.
No new release is live in the user's current application.

The test environment inherited Wayland variables and a checkout PYTHONPATH.
Removing workspace overrides and selecting `XDG_SESSION_TYPE=x11` for the private
Xvfb was necessary; this is a test harness correction, not an OS-wide workaround.
Missing quota access makes application health degraded, not absent: the launcher
now keeps that server available for repair rather than trying to replace its owner.

The repositories already contained unrelated uncommitted work. Those changes were
preserved; no broad commit or staging operation was performed. See
[installation](installation.md) for the user journey and release prerequisites.

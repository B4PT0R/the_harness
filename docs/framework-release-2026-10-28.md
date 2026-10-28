# Framework 0.3.1 release verification — 28 October 2026

## Published scope

Only `b4pt0r-the-framework==0.3.1` was published to PyPI. The source archive and
wheel were built with `uv build` (wheel rebuilt from the sdist) and passed
`twine check`. Framework source commits: `bdfd8b6`, `2ae9d55`.
The public PyPI SHA-256 digests match the local upload files:

- Wheel: `ac4a10372a20997a51b7fec159dca3e34efcdd8c4a9dd65981d2c467fdb8dcd1`
- Sdist: `46c3a3d2c4339ef6edb1b0e5d8cb1238f016bcc6a0f2ba7c7d15dd33c9078b7a`

A fresh environment installed Framework 0.3.1 and all dependencies from the public
index without editable checkouts. Dependency checking passed; imports resolved
inside that environment, Playwright resolved to 1.63.0, and the installed deployment
CLI exposed `execution_factory`. Evidence: `/tmp/framework-pypi-031-grfba8hh/`.

## Verification before publication

- Complete Framework Python suite: **1,294 passed, 6 skipped**, one upstream
  Starlette/AnyIO deprecation warning.
- Complete Harness Python suite in a disposable environment: **523 passed,
  3 skipped**. Its active `.venv` was not synchronized.
- JavaScript suite: **103 passed**. Candidate packaging rebuilt the interface.
- Installed-wheel integration gate: **45 Framework + 70 Harness tests passed**,
  dependency compatibility and wheel-only import checks passed. This gate used
  local Framework/Harness/Modict/Pynteract candidates and released SDK 0.5.9;
  it is not a claim that the new Harness is published.
- Browser checks now select the matching driver runtime, ignore an inherited
  application cache and expose `--browser-cache PATH` for an explicit alternative.
  Both projects lock Playwright 1.63.0; tests neither download browsers nor select
  an arbitrary executable. Regression tests cover cache selection. The native
  close-key fixture waits for actual page focus before sending input.

Logs: `/tmp/framework-release-20261028-final.log`,
`/tmp/harness-release-20261028-final.log`,
`/tmp/harness-release-20261028-npm.log`,
`/tmp/wheel-integration-release-20261028.log`. Integration workspace:
`/tmp/hw-3hl29mdp/`; upload artifacts: `/tmp/framework-031-kMHBDH/`.

## Boundaries

No Harness package publication, Git push, active deployment update, installed
service restart, cache deletion or browser download was performed by this release
batch. Isolated tests do not establish live login, voice, mobile or deep-sleep
behavior. The pip-first Harness launcher still requires its own compatible release.

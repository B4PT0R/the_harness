# The Harness tests

Classify tests by the guarantee they protect and its intended lifetime:

- `general/`: deliberately durable behavior and stable API/application contracts.
  Assert observable guarantees rather than incidental implementation details.
- `agentic/`: empirical feedback for ongoing agent-driven work, experiments and
  evolving implementation choices. These checks may be revised or removed.
- `fixtures/`: shared doubles, browser setup and subprocess helpers, without
  collected tests. Test modules must not import other test modules.

Conversation recovery, artifacts and their replay, provider ephemerality,
security, desktop readiness, client modes and UI interactions belong in `general`.
Current prompt wording, the product plugin catalogue, systemd wiring and
React render-count measurements belong in `agentic`.

A unit, integration, browser or live test can belong to either layer. Authorship
is irrelevant. Keeping a contract here does not forbid an intentional redesign:
update the relevant consumers and contract together when that design changes.

During each related batch, review agentic checks for obsolete assumptions,
redundancy and coupling to implementation details. Remove those that no longer
provide useful feedback. Promote a check to `general/` when its guarantee is
intentionally adopted; never delete a durable guarantee just to hide a regression.

Run the complete Python suite from the repository root:

```sh
python -m pytest -q
```

To select a layer, append `tests/general` or `tests/agentic`. Both are collected
by the default command; no special pytest marker is needed.

## Execution requirements (independent of general/agentic)

| Check | Requirements and boundary |
| --- | --- |
| Offline Python contracts | Python dependencies; some spawn isolated workers and loopback servers. No real backend inference or account-credit redemption. The autouse quota fixture rejects live SDK creation. |
| Browser contracts | Node dependencies plus the Chromium revision matching the environment's Playwright. Fixtures skip when unavailable. `--browser-cache PATH` explicitly selects an existing cache; inherited application cache settings are ignored. |
| Native desktop lifecycle | Matching Chromium; relevant Framework window-close/download checks also require Xvfb/xdotool. These start disposable processes, not installed user services. |
| Piper/Docling integration | Explicit `HARNESS_TTS_LIVE=1` / `HARNESS_DOCUMENTS_LIVE=1` and already installed runtime/models. Normal test runs do not install or download them. |
| Framework backend/voice live | Explicit `STARTER_LIVE_TESTS=1`; real credentials, network and account quota. Not part of offline verification. |
| Installed services and devices | Separate authorized manual acceptance: supervised restart, reconnect, remote/mobile delivery and sound. Passing isolated tests does not establish activation or human receipt. |

JavaScript tests use the same split under `ui/tests/`.
Run `npm test` from the repository root.
Node discovers both layers, including newly added agentic tests.

## Installed-wheel integration gate

From a workspace containing sibling `codex-backend-sdk`, `modict`, `pynteract`, `the_framework` and
`the_harness` checkouts:

```sh
python3 scripts/check-wheel-integration.py
```

This local/CI entry point requires Python 3.12 with pip and venv and package-index access for
build/runtime/test dependencies. It builds all five candidates, creates a fresh
virtualenv, installs those wheels including the local SDK candidate,
runs `python -m pip check` and asserts package imports resolve inside that virtualenv.
It bootstraps the packaged starter outside the checkouts, then copies and runs
selected durable tests outside their source trees:

- atomic persistence and session commit/recovery;
- authenticated worker startup, configuration and history across server recreation;
- primary/private worker composition;
- Python plugin RPC, execution, bounded output, cancellation and recovery;
- persistent remote prompt receipts and selective-reset rollback.

No editable dependency, live backend request, installed-service restart, browser,
mobile action or publication is involved. The short `/tmp/hw-*` workspace avoids
Unix socket path-length artifacts. Wheels, virtualenv, temporary data and JUnit
reports are retained there on success or failure; the caller can archive the
reports in CI and remove the workspace afterwards. Builds/installations may use
the network, so this gate tests offline *behavior*, not an air-gapped installer.
It complements, rather than replaces, the complete source and browser suites.

A passing gate validates the current checkout combination, **not** availability
of those exact changes on PyPI or a hosted CI run. A checkout can share a version
number with a published package while containing additional changes. Verify a
public stack from published artifacts separately; do not infer byte identity from
version strings or advertise it based only on this candidate gate. See the
[27 October release verification](../docs/dependency-release-2026-10-27.md)
for that release's scope and evidence, not proof of later checkout changes.

## Reproducible browser runtime

The Framework pins the Playwright driver; applications resolve the same version.
Tests ignore inherited `PLAYWRIGHT_BROWSERS_PATH` so a running application cannot
silently select another driver revision. By default they use Playwright's standard
user cache. To select another prepared cache, run `python -m pytest --browser-cache PATH`.
The test header reports the driver and cache. Missing default Chromium skips real
browser checks; a missing explicitly requested cache fails with its expected path.
Tests never download browsers, remove caches or select an arbitrary executable.
Prepare Chromium explicitly using `python -m playwright install chromium`
(or the same command with `PLAYWRIGHT_BROWSERS_PATH=PATH` for a custom cache).
A launch failure, including a missing headless shell or OS dependency, remains a
failure rather than being hidden as a skip.

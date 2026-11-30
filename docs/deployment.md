# Optional Docker backend

This is an explicit alternative to the current local development service, not
an installer or migration. Nothing below switches the running Harness, imports
its live data, publishes an interface or exposes a remote service automatically.
Use a new private root and an existing Docker daemon running Linux containers.
The unreleased Framework deployment API must be available in the host environment.

The reusable implementation and detailed contract live in the Framework's
`docs/deployment.md`. Harness only supplies its application factory, image recipe
and optional host browser factory:

```sh
# From this development checkout. Include the new Framework explicitly in images;
# the previously published 0.3.0 distribution does not contain this runner.
python -m the_harness.deployment --root /private/harness-backend --project ../the_framework build
# Use the returned immutable sha256 ID, not a tag:
python -m the_harness.deployment --root /private/harness-backend test sha256:FULL_64_HEX
python -m the_harness.deployment --root /private/harness-backend select sha256:FULL_64_HEX
python -m the_harness.deployment --root /private/harness-backend --runtime /private/runtime.json serve
```

`serve` is a foreground **host** process. Its runtime JSON minimally supplies
stable distinct `token` and `browser_token` strings and a `port`; protect the file
with private permissions and never commit it. It publishes HTTP on host loopback
only. `select` records the next image but never interrupts a turn. The existing
turn-boundary restart callback then drains the backend and hands off to the host
supervisor, which activates that exact validated image. Failed startup restores
the previously healthy image/options, **not old data**. Backups and schema
compatibility remain necessary.

The recipe builds a wheel from this checkout; installed wheel usage needs an
explicit `--wheel` or `--project` input. Additional dependency inputs are explicit
and repeatable. Only wheels/generated metadata enter Docker's build context,
not a recursive checkout or dotenv. Audit application packaging for secrets.
Images contain Python dependencies, not all local operating-system executables
or isolated document/TTS runtimes. Supply a deliberate `BackendImage` base and
`packages` for the capabilities you actually need; the thin default wrapper does
not pretend to provision the complete desktop environment.

## Validation and production are different

Testing starts a real worker with disposable data, no network, new HTTP tokens
and no model generation. An optional `--session /explicit/session.json` copies
only that canonical JSON file; no task/goal/restart journals or production secrets
are imported. Health/status/config/session and authentication are checked.
Harness passes validation into the Framework and disables host access, desktop
UI/restart wiring and quota account polling. Direct quota refresh/consumption is
also refused. This tests startup, not tool functionality, inference or remote
account access.

Production model credentials must be explicitly provisioned through runtime
settings/environment according to the SDK's authentication contract. The image
build and isolated test do not import a logged-in host account. UI source/builds
and candidate publication remain separate: this path does not build/publish the
React surface or migrate existing desktop clients. A production-specific
`options.ui_root` must name a deliberate in-container path; never assume the
host checkout path exists in the image.

## Editing code and optional host services

Runtime `workspaces` explicitly maps host checkout directories to
`/workspaces/<name>`. With `target="local"`, shell/Python tools execute inside the
container and can edit only its explicit mounts. They never acquire the Docker
socket. Optional `target="host"` execution is a separately authorized capability
as described below. Installed Python code remains unchanged until a new host wheel
build, isolated test, selection and restart.

The host can optionally run a private authenticated control/browser service.
`host` in runtime settings is a Framework `HostEndpoint` JSON object with explicit
container-reachable `address: [host, port]`, a control token and a distinct browser
RPC token; both must also differ from the backend HTTP/browser tokens. `serve`
requires `--host-bind <explicit-private-host-IP>` and uses the endpoint port. Add
`--project ../the_framework` to serve too when its registered future-build recipe
needs the unreleased Framework. The host fixes build inputs and validation
options/session. RPC offers build/test/select/status and existing browser methods.
No host listener exists unless explicitly enabled.

Both `the_harness.deployment` (standalone browser) and
`the_harness.docker_process` (existing desktop browser) register the same fixed
Bash/Pynteract recipe factory with the Framework. To enable this, provision a separate private
`host.execution_token` in runtime JSON and restart the **host supervisor**; restarting
only the backend does not reload runtime settings. Without that credential no
execution workers are registered. The token must differ from all control/browser
and backend credentials. The host Python environment must contain the updated
Framework, Harness and Pynteract dependencies; host workers use that interpreter,
not the container interpreter.

All Bash and Pynteract tools require `target="host"` or `target="local"`. Each target
has independent environment, processes/jobs and Python namespace; a job ID must
be used with its original target. Unavailable host execution fails, never falls
back. Pynteract reverse RPC still passes through the canonical worker tool pipeline:
a Python target does not select a target or grant permission for nested tools.
Host-only files cannot be published as artifacts by backend path alone; explicitly
transfer authorized bytes first when necessary.

Enabling these general-purpose workers intentionally restores code execution with
the host account's permissions. It is not a sandbox or command-policy system and
does not grant root. EOF and normal shutdown clean tracked workers/jobs; SIGKILL,
machine failure or deliberately detached children are outside that guarantee.
Linux is the tested platform. Unit/loopback tests and isolated image validation
are not evidence that a particular live host deployment has been activated.

This is private TCP **without TLS**, not a public endpoint. Linux engine and
Docker Desktop routing differ; choose an authorized private interface rather
than wildcard binding. The host retains its browser across backend replacement.
Container-to-host browser RPC and desktop reconnection were verified during
the real Linux cutover on 27 October 2026, including the rendered canonical
conversation and connected indicator. Voice reconnection was not tested.
Do not interpret isolated image validation as proof of these integrations.

## Verification

The disposable Harness image has been built and validated with its real factory
and worker. To repeat explicitly (may download public build dependencies):

```sh
HARNESS_DOCKER_TEST=1 python -m pytest -q tests/agentic/test_docker_deployment.py
```

The Framework's opt-in Docker suite separately exercises real replacement,
runner exit75 handoff, unchanged canonical session identity and startup rollback.
A real Harness service cutover completed on 27 October 2026 through the supervised
restart path. The canonical session resumed inside Docker with its identity and
data unchanged; the desktop browser reconnected. HTTPS through the existing
private Tailscale route returned the expected unauthenticated rejection from the
host browser. Paired authentication and revocation were tested directly against
the container with the private Host header; this is not a full authenticated TLS
or phone reconnection test. Docker could query MagicDNS explicitly, but its default
DNS did not resolve the private hostname, and direct container-to-tailnet HTTPS
was refused. These container-originated paths are distinct from remote clients.

Set the runtime `environment.TZ` explicitly when local wall time must match the
host (for example `Europe/Paris`). Minimal images otherwise default to UTC. The
runner applies the timezone before constructing the application. Runtime changes
require restarting the host supervisor, which owns the runtime snapshot; restarting
only the backend does not reload the host runtime JSON.

Linux Docker is empirically tested; Windows/macOS portability remains unverified,
especially the application's desktop/plugin dependencies and engine
filesystem/routing behavior.

## Existing desktop deployment

`python -m the_harness.docker_process` is the host composition that reuses the
already-running desktop browser daemon. Pass explicit `--root`, `--runtime`,
`--machine-root`, `--host-bind` and repeatable `--project` inputs. It holds the
normal machine server lease, maintains discovery and drains Docker on SIGTERM;
it does not own or stop the browser. Its image recipe pins the Python 3.14
Debian trixie base by digest and includes Node/npm for surface candidate builds
as well as basic local execution tools. Changes to this host build recipe take
effect when the host supervisor is restarted; a container restart alone does
not reload it.

For an editable mounted source tree, set `THE_HARNESS_PROJECT_ROOT` in the
runtime environment. This selects source assets, default tool working directory
and isolated surface builds, **not** Python import code: backend activation still
requires a wheel/image rebuild. The directory must contain Harness source assets.
The optional `THE_HARNESS_TTS_PYTHON` and `THE_HARNESS_DOCUMENTS_PYTHON` select
provisioned plugin virtual environments when the corresponding saved plugin
setting is empty. Build these environments with the backend image’s own Python
3.14, not a mounted host interpreter. The environments and model files must
be available inside the container.

`BackendRuntime.mounts` preserves specific absolute paths when necessary (for
example existing saved document paths or voice models). Each target maps to
`{"source": "/explicit/host/path", "readonly": true}`; readonly is the default.
Avoid overlapping mounts and never bind the whole home or Docker socket merely
for convenience. A host-configured `options.managed_remote_endpoint` can retain
an existing private HTTPS Tailscale Serve origin without a Tailscale daemon in
the container; the host remains responsible for its actual route and availability.
Changing that route through the container UI is intentionally refused.

The production-like clone has verified real noninteractive model authentication,
local authenticated HTTP, the existing host browser bridge, TTS/Docling imports
and an isolated surface build. No new surface was published. These are separate
from the network-free validation proof and from actual production cutover.

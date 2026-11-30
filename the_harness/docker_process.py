"""Host composition for the installed Docker backend and existing desktop daemon."""

import argparse
import asyncio
import json
import threading
from pathlib import Path

from the_framework.deployment import BackendImage, BackendRuntime, Deployment, HostEndpoint, HostServices
from the_framework.server.clients.browser_rpc import BrowserRPCClient, browser_socket_path
from the_framework.server.runtime.discovery import ServerDescriptorStore, ServerLease
from the_framework.server.runtime.local import shutdown_event

from .runtime_paths import bootstrap_root


def image_recipe(projects):
    return BackendImage(
        "the_harness.app:create_app", projects=tuple(Path(p) for p in projects),
        extras=(("b4pt0r-the-harness", ("tts", "documents")),),
        pip_preinstall=("--index-url", "https://download.pytorch.org/whl/cpu", "torch", "torchvision"),
        base="python:3.14-slim-trixie@sha256:f57c4c23b985d95deea5bc5249e2f9c8a512b4cc9d5d3fd31900cbd2f5f0a604",
        packages=("bash", "git", "curl", "ca-certificates", "nodejs", "npm", "libgomp1", "libglib2.0-0t64", "libgl1", "fonts-dejavu-core"),
    )


def execution_host():
    """Only these installed workers may be launched through the private bridge."""
    from the_framework.execution import ProcessHost
    from the_framework.plugins.bash.worker import recipe as bash_recipe
    from .plugins.pynteract.process import recipe as python_recipe

    return ProcessHost({"bash": bash_recipe, "pynteract": python_recipe})


class BrowserRelay:
    """Adapt asynchronous host dispatch to the already-running Unix browser RPC.

    Ownership stays with the desktop daemon: stopping this relay never closes it.
    The Framework dispatch allowlist validates operations before invoking these.
    """

    def __init__(self, client, target=None):
        self.client, self.target = client, target

    def session(self, target):
        return BrowserRelay(self.client, target)

    def __getattr__(self, method):
        async def call(*args, **kwargs):
            if self.target is None:
                return await asyncio.to_thread(self.client.call, method, *args, **kwargs)
            return await asyncio.to_thread(self.client.session_call, self.target, method, *args, **kwargs)
        return call


async def serve(root, runtime, *, machine_root, host_bind, projects=()):
    deployment = Deployment(root)
    store = ServerDescriptorStore(machine_root / "runtime/server.json")
    stop = threading.Event()
    services = None
    task = None
    descriptor = None
    with ServerLease(store.path.with_name("server.lock")), shutdown_event() as stopped:
        try:
            if runtime.host is not None:
                services = HostServices(
                    deployment, token=runtime.host.token, browser_token=runtime.host.browser_token,
                    build=image_recipe(projects).build if projects else None,
                    browser=BrowserRelay(BrowserRPCClient(browser_socket_path(machine_root))),
                    session=deployment.root / "data/session.json", options=runtime.options,
                    execution=execution_host() if runtime.host.execution_token is not None else None,
                    execution_token=runtime.host.execution_token,
                )
                await services.start((host_bind, runtime.host.address[1]))
            descriptor = store.write(store.payload(host="127.0.0.1", port=runtime.port, token=runtime.token))
            task = asyncio.create_task(asyncio.to_thread(deployment.serve, runtime, stop=stop))
            waiter = asyncio.create_task(stopped.wait())
            try:
                await asyncio.wait((task, waiter), return_when=asyncio.FIRST_COMPLETED)
            finally:
                waiter.cancel()
                await asyncio.gather(waiter, return_exceptions=True)
        finally:
            stop.set()
            try:
                if task is not None:
                    await task
            finally:
                if descriptor is not None:
                    store.remove_if_owned(descriptor)
                if services is not None:
                    await services.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--machine-root", type=Path)
    parser.add_argument("--host-bind")
    parser.add_argument("--project", type=Path, action="append", default=[])
    args = parser.parse_args()
    settings = json.loads(args.runtime.read_text())
    if settings.get("host") is not None:
        settings["host"] = HostEndpoint(**settings["host"])
        if not args.host_bind:
            parser.error("host services require an explicit private --host-bind")
    asyncio.run(serve(
        args.root, BackendRuntime(**settings), machine_root=bootstrap_root(args.machine_root),
        host_bind=args.host_bind, projects=args.project,
    ))


if __name__ == "__main__":
    main()

"""Foreground ownership of packaged local processes, without system services."""
from __future__ import annotations

from contextlib import ExitStack
import os
import signal
import subprocess
import sys
import time

import httpx

from the_framework.server.runtime.discovery import ServerLease
from the_framework.server.runtime.local import RESTART_EXIT_CODE


def require_desktop():
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        raise RuntimeError("No graphical desktop was detected. Run this command in your desktop terminal; setup and doctor also work without a display.")


def stop_child(child):
    if child.poll() is not None:
        return
    try:
        os.killpg(child.pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    try:
        child.wait(timeout=20)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        child.wait()


def wait_ready(control, server, browser, *, timeout=60):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        for label, child in (("server", server), ("browser", browser)):
            if child.poll() is not None:
                raise RuntimeError(f"The {label} stopped during startup (exit {child.returncode}). See the private launcher logs.")
        if control.status().get("status") in {"ok", "degraded"}:
            return control.descriptor.read()["port"]
        time.sleep(0.2)
    raise RuntimeError("The server did not become ready within 60 seconds. See the private launcher logs.")


def open_ui(control, browser, *, timeout=30):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if browser.poll() is not None:
            raise RuntimeError("The browser stopped before the interface opened. See the browser log.")
        try:
            return control.request("POST", "/api/v1/ui/open", timeout=5)
        except httpx.HTTPStatusError as error:
            if error.response.status_code != 503:
                raise
        time.sleep(0.2)
    raise RuntimeError("The interface could not open. Check the browser log; Chromium may need OS libraries or a working display.")


def launch(control):
    """Only terminate children we started; never stop an existing user service."""
    # A reachable degraded server must remain available for conversation/repair;
    # missing account quota, for example, is not permission to replace its owner.
    root = control.machine_root
    if control.status().get("status") in {"ok", "degraded"}:
        control.request("POST", "/api/v1/ui/open", timeout=30)
        return
    with ServerLease(root / "runtime/launcher.lock"), ExitStack() as resources:
        if control.status().get("status") in {"ok", "degraded"}:
            control.request("POST", "/api/v1/ui/open", timeout=30)
            return
        logs = root / "logs"
        logs.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(logs, 0o700)
        env = dict(os.environ, THE_HARNESS_MACHINE_ROOT=str(root))

        def spawn(module, *options):
            log = resources.enter_context((logs / f"{module}.log").open("a", encoding="utf-8"))
            os.chmod(log.name, 0o600)
            child = subprocess.Popen(
                [sys.executable, "-m", f"the_harness.{module}", "--machine-root", str(root), *options],
                stdin=subprocess.DEVNULL, stdout=log, stderr=log, env=env,
                start_new_session=True,
            )
            resources.callback(stop_child, child)
            return child

        browser = spawn("browser_process")
        server = spawn("server_process")
        print(f"Starting your assistant… (private logs: {logs})", flush=True)
        port = wait_ready(control, server, browser)
        open_ui(control, browser)
        print("The Harness is open. Keep this terminal running; Ctrl+C stops it safely.", flush=True)
        restarts = 0
        while True:
            if browser.poll() is not None:
                raise RuntimeError("The browser service stopped. Run the_harness again to resume.")
            code = server.poll()
            if code is None:
                time.sleep(0.3)
                continue
            if code != RESTART_EXIT_CODE:
                if code:
                    raise RuntimeError(f"The server stopped (exit {code}). See {logs / 'server_process.log'}.")
                return
            restarts += 1
            if restarts > 5:
                raise RuntimeError("Repeated server restart requests; stopping instead of looping. Run the_harness again after checking its log.")
            # The browser and its UI remain alive; the same endpoint reconnects.
            server = spawn("server_process", "--port", str(port))
            wait_ready(control, server, browser)

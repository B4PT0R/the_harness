"""The installed application's welcome, setup and recovery entry point."""
from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys

import httpx


class SetupCancelled(RuntimeError):
    pass


def confirm(message):
    if not sys.stdin.isatty():
        raise RuntimeError("Setup needs an interactive terminal. Run the_harness in a terminal to continue.")
    try:
        answer = input(f"{message} [Y/n] ").strip().lower()
    except EOFError as error:
        raise SetupCancelled("Setup paused. Run the_harness again whenever you are ready.") from error
    if answer not in {"", "y", "yes"}:
        raise SetupCancelled("Nothing else will be changed. Run the_harness again to resume.")


def chromium_path():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as playwright:
        return Path(playwright.chromium.executable_path)


def prepare(machine_root, *, data_root=None):
    from .environment import load_runtime_environment
    from .project_paths import PROJECT_ROOT
    from .runtime_paths import (
        bootstrap_config_path, configure_data_root, default_data_root,
        ensure_data_root_config, resolve_data_root,
    )

    if not (PROJECT_ROOT / "desktop/.surface-build/index.html").is_file():
        raise RuntimeError("The compiled interface is missing. Reinstall a Harness wheel, or build the frontend in this source checkout.")
    existing = bootstrap_config_path(machine_root).exists()
    if existing and data_root is not None:
        current = resolve_data_root(bootstrap=machine_root)
        if Path(data_root).expanduser().resolve() != current:
            raise RuntimeError("This instance already has a data directory. Setup will not switch or move it; use the advanced data-root control deliberately.")
    if not existing:
        destination = Path(data_root).expanduser().resolve() if data_root else default_data_root(bootstrap=machine_root)
        print("\nWelcome to The Harness — your local, persistent assistant.\n")
        print(f"Your conversation and files will live in: {destination}")
        print("We will check your browser and ChatGPT sign-in, then open the chat.")
        print("Model requests use your account online. No system service or remote access is installed.")
        print("You keep your current Python environment. Optional voice/OCR tools can be configured later.\n")
        confirm("Prepare The Harness here?")
        configure_data_root(destination, bootstrap=machine_root)
    root = ensure_data_root_config(bootstrap=machine_root)
    load_runtime_environment(root)
    if not chromium_path().is_file():
        print("\nThe interface uses a dedicated Chromium browser, separate from your everyday browser.")
        confirm("Download Chromium using Playwright now?")
        subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"], check=True)
        if not chromium_path().is_file():
            raise RuntimeError("Chromium is still missing after download. Run the_harness doctor for details.")
    from codex_backend_sdk import OpenAI
    client = OpenAI()
    try:
        client.authenticate(interactive=False)
    except RuntimeError:
        print("\nSign in to the ChatGPT account you want the assistant to use.")
        print("The sign-in is handled by the backend SDK; no password is requested by this CLI.")
        confirm("Open account sign-in now?")
        client.authenticate()
    print(f"\nReady. Your conversation is kept in {root}.")
    return root


def doctor(machine_root):
    """Local-only diagnostics: no sign-in, download, startup or state writes."""
    from .project_paths import PROJECT_ROOT
    from .runtime_paths import bootstrap_config_path, resolve_data_root
    print(f"Python: {sys.executable}")
    print(f"Machine state: {machine_root}")
    print(f"Setup: {'configured' if bootstrap_config_path(machine_root).exists() else 'not yet started'}")
    print(f"Data: {resolve_data_root(bootstrap=machine_root)}")
    print(f"Interface: {'ready' if (PROJECT_ROOT / 'desktop/.surface-build/index.html').is_file() else 'missing'}")
    browser = chromium_path()
    print(f"Chromium: {'installed' if browser.is_file() else 'missing'} ({browser})")
    print("Account: checked at launch, not contacted by doctor.")
    print("Resume with the_harness. Linux desktop required; missing Chromium OS libraries must be installed by your system administrator.")


def main(argv=None):
    parser = argparse.ArgumentParser(description="The Harness — a local assistant with one lasting conversation.")
    parser.add_argument("--machine-root", help=argparse.SUPPRESS)
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("setup", help="prepare or resume setup without launching").add_argument("--data-root", help="data directory for a new instance only")
    commands.add_parser("doctor", help="check local prerequisites without changing anything")
    commands.add_parser("advanced", help="show instance and service controls")
    args = parser.parse_args(argv)
    if args.command == "advanced":
        print("Isolated instance: the_harness --machine-root PATH [setup | doctor]\nNew data location: the_harness setup --data-root PATH\nExisting service installations: the-harness {open,start,stop,restart,status,data-root,mode}\nThe normal launcher installs no service; it stays in your terminal until Ctrl+C.")
        return
    if sys.platform != "linux":
        parser.exit(1, "This release currently supports Linux desktops. No setup changes were made.\n")
    try:
        from .runtime_paths import bootstrap_root
        machine = bootstrap_root(args.machine_root)
        if args.command == "doctor":
            doctor(machine)
            return
        from .control import HarnessControl
        control = HarnessControl(machine)
        control._require_local_ui()
        if args.command is None and control.status().get("status") in {"ok", "degraded"}:
            control.request("POST", "/api/v1/ui/open", timeout=30)
            print("Opened your running Harness. Its existing owner keeps it running.")
            return
        from .launcher import launch, require_desktop
        if args.command is None:
            require_desktop()
        prepare(machine, data_root=getattr(args, "data_root", None))
        if args.command is None:
            launch(control)
    except SetupCancelled as error:
        parser.exit(0, f"{error}\n")
    except KeyboardInterrupt:
        parser.exit(130, "\nStopped. Your saved conversation is kept; run the_harness to return.\n")
    except (RuntimeError, OSError, ValueError, subprocess.CalledProcessError, httpx.HTTPError) as error:
        parser.exit(1, f"The Harness could not finish: {error}\nYour existing data has not been reset. Run the_harness doctor, or retry to resume.\n")

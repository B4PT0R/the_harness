"""One explicitly targeted Python namespace and its process channel."""

import asyncio
from contextlib import suppress
import signal
import sys
from uuid import uuid4

from the_framework.execution import launch_process

from .protocol import MAX_FRAME, receive


def recipe(fd):
    return [sys.executable, "-m", "the_harness.plugins.pynteract.session", str(fd)]


class PythonState:
    def __init__(self, target):
        self.target = target
        self.lock = asyncio.Lock()
        self.process = self.reader = self.writer = None
        self.session_id = None
        self.loop = None
        self.jobs = {}
        self.active_job = None

    def shutdown(self, *, cancel_job=True):
        job = self.active_job
        if cancel_job and job is not None and not job["task"].done():
            job["task"].get_loop().call_soon_threadsafe(job["task"].cancel)
        process, self.process = self.process, None
        try:
            if process is not None:
                # Explicit reset/timeout/kill must stop running user code, not
                # wait for cooperative EOF while that code blocks its loop.
                try:
                    process.send_signal(signal.SIGKILL, group=True)
                finally:
                    process.close()
        finally:
            if self.writer is not None:
                with suppress(RuntimeError):
                    self.loop.call_soon_threadsafe(self.writer.close)
            self.reader = self.writer = None
            self.session_id = None

    async def start(self):
        if self.process is not None and await asyncio.to_thread(self.process.poll) is None:
            return
        await asyncio.to_thread(self.shutdown, cancel_job=False)
        launching = asyncio.create_task(asyncio.to_thread(launch_process, self.target, "pynteract", recipe))
        try:
            self.process = await asyncio.shield(launching)
        except asyncio.CancelledError:
            # A cancelled to_thread cannot stop Popen/the host request. Reap its
            # eventual result instead of losing ownership during startup.
            with suppress(Exception):
                process = await launching
                await asyncio.to_thread(process.close)
            raise
        self.loop = asyncio.get_running_loop()
        self.process.socket.setblocking(False)
        self.reader, self.writer = await asyncio.open_connection(sock=self.process.socket, limit=MAX_FRAME)
        ready = await receive(self.reader)
        if ready.get("type") != "ready":
            raise ValueError("Python session failed to initialize.")
        self.session_id = uuid4().hex

    async def signal_interrupt(self):
        if self.process is not None:
            await asyncio.to_thread(self.process.send_signal, signal.SIGUSR1)

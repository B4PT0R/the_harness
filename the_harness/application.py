"""Canonical declarative identity of The Harness application."""

from importlib.metadata import version as package_version

from the_framework import (
    Application,
    ClientSurface,
    Plugin,
    ServerExtension,
)
from the_framework.plugins.agentic import AGENTIC
from the_framework.plugins.bash import BASH
from the_framework.plugins.registry import REGISTRY
from the_framework.plugins.web_search import WEB_SEARCH

from .agent_definition import ASSISTANT_AGENT
from .http_boundary import access_boundary
from .plugins.browser import PLUGIN as CHROMIUM
from .plugins.artifacts import PLUGIN as ARTIFACTS
from .plugins.client_remote import PLUGIN as CLIENT_REMOTE
from .plugins.desktop_notifications import PLUGIN as DESKTOP_NOTIFICATIONS
from .plugins.gmail import PLUGIN as GMAIL
from .plugins.hosted_ui import PLUGIN as HOSTED_UI
from .plugins.local_files import PLUGIN as LOCAL_FILES
from .plugins.images import PLUGIN as IMAGES
from .plugins.documents import PLUGIN as DOCUMENTS
from .plugins.pynteract import PLUGIN as PYNTERACT
from .plugins.dictation import PLUGIN as DICTATION
from .plugins.tts import PLUGIN as TTS
from .plugins.memory import PLUGIN as MEMORY
from the_framework.plugins.realtime import REALTIME as GENERIC_REALTIME
from .plugins.realtime.agent import RealtimeExtension
from the_framework.plugins.scheduler import SCHEDULER
from .plugins.system import PLUGIN as SYSTEM

from .project_paths import PROJECT_ROOT


application = Application(
    name="The Harness",
    version=package_version("b4pt0r-the-harness"),
    agents=(ASSISTANT_AGENT,),
    server_extensions=(
        access_boundary(),
        ServerExtension(name="quota", service_factory="the_harness.quota:build_service"),
        ServerExtension(name="quota_bridge", scope="session",
                        service_factory="the_harness.quota:build_bridge",
                        requires_services=("runtime", "quota"), endpoints=(), websockets=()),
    ),
    plugins=(
        MEMORY,
        Plugin({**GENERIC_REALTIME, "agent_extension": RealtimeExtension}),
        DESKTOP_NOTIFICATIONS,
        LOCAL_FILES,
        CLIENT_REMOTE,
        HOSTED_UI,
        GMAIL,
        ARTIFACTS,
        IMAGES,
        DOCUMENTS,
        PYNTERACT,
        DICTATION,
        TTS,
        BASH,
        WEB_SEARCH,
        AGENTIC,
        SCHEDULER,
        CHROMIUM,
        SYSTEM,
        REGISTRY,
    ),
    surfaces=(ClientSurface(
        source=PROJECT_ROOT,
        build=("npm", "run", "build:surface"),
        artifact="desktop/.surface-build",
        server_routes=("/ui/bootstrap",),
        timeout_seconds=600,
    ),),
    docs_url=None,
)


__all__ = ["application"]

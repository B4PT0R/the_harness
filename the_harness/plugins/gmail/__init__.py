"""Optional Gmail access and human-reviewed outbound mail."""
from the_framework import CapabilityRequirement, Plugin, ServerExtension
from .agent import GmailExtension

PLUGIN = Plugin(
    name="gmail", agent_extension=GmailExtension,
    server_extensions=ServerExtension(name="gmail", scope="session", optional_services=("client_remote",),
        service_factory="the_harness.plugins.gmail.server:build_service"),
    configure="the_harness.plugins.gmail.server:configure",
    optional_capabilities=(CapabilityRequirement(name="clients.remote", min_version=1),),
)

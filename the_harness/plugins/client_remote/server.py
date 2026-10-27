"""Compose private-client transport, product policy and HTTP/WebSocket API."""

from pathlib import Path

from the_framework.server.clients.remote import RemoteClientPolicy

from ...runtime_composition import (
    REMOTE_APPLICATION_SUBPROTOCOL,
    REMOTE_EVENT_SUBPROTOCOL,
)
from .api import ClientRemoteApi
from .network import PrivateNetwork
from .contributions import DESKTOP_ACCESS, POLICY
from .policy import BASE_REMOTE_POLICY, RemoteDesktopAccess, RemoteProjection
from .service import ClientRemoteService


def build_service(context, runtime):
    options = context.plugin("client_remote")
    path = Path(options.get("storage_root") or Path(context.require("session_path")).parent) / "remote-clients.json"

    policy = RemoteClientPolicy.compose(BASE_REMOTE_POLICY, *context.contributions(POLICY))
    desktop_access = RemoteDesktopAccess()
    for configure in context.contributions(DESKTOP_ACCESS):
        configure(desktop_access)
    service = ClientRemoteService(
        runtime, path, pairing_scheme="theharness",
        application_subprotocol=REMOTE_APPLICATION_SUBPROTOCOL,
        event_subprotocol=REMOTE_EVENT_SUBPROTOCOL,
        policy=policy, desktop_access=desktop_access,
    )
    endpoint = options.get("managed_endpoint")
    if endpoint is not None:
        endpoint = ClientRemoteService._validate_endpoint(endpoint)
    service.network = PrivateNetwork(path.parent, context.get("origin"), managed_endpoint=endpoint)
    service.event_payload_adapter = RemoteProjection().event
    runtime.bridge.register_router(service)
    return service


def build_api(context, client_remote, chat, canonical_transport, scheduler=None):
    advertised_endpoint = context.plugin("client_remote").get("advertised_endpoint")
    if advertised_endpoint is not None:
        advertised_endpoint = ClientRemoteService._validate_endpoint(advertised_endpoint)
    return ClientRemoteApi(client_remote, chat.ingress, scheduler=scheduler, advertised_endpoint=advertised_endpoint, clients=canonical_transport.clients)

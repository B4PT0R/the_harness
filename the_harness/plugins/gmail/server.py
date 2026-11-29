"""Server-side approval queue. The agent bridge has no send method."""
import asyncio
import base64
import hmac
import re
import secrets
import time
from dataclasses import dataclass
from email import policy
from email.headerregistry import Address
from email.message import EmailMessage

from starlette.responses import JSONResponse
from the_framework.server.api.declarations import endpoint
from the_framework.server.api.endpoints import HttpError, endpoint_declarations

from ..client_remote.contributions import DESKTOP_ACCESS
from .client import GmailClient, GmailError, credentials, fingerprint, message_id, read_credentials
from .oauth import GmailOAuth, SETTINGS

ROOT = "/api/v1/gmail/approvals"
ROUTE = ROOT + "/{id}"
RESPONSE = {"type": "object"}
DRAFT_ID = {"type": "string", "pattern": "^[a-f0-9]{32}$"}
CONFIRMATION = {"type": "string", "pattern": "^[a-f0-9]{64}$"}
TTL = 15 * 60


@dataclass
class Review:
    preview: dict
    raw: str | dict
    configuration: bytes
    expires: float
    state: str = "pending"
    message_id: str | None = None


def mail(to, subject, body, sender):
    if not isinstance(to, list) or not 1 <= len(to) <= 10:
        raise GmailError("Provide 1–10 individual recipient addresses.")
    if not isinstance(subject, str) or not 1 <= len(subject.strip()) <= 250 or not subject.isprintable():
        raise GmailError("Provide a subject of 1–250 printable characters.")
    if not isinstance(body, str) or not 1 <= len(body.strip()) <= 20_000:
        raise GmailError("Provide a message of 1–20,000 characters.")
    body = body.replace("\r\n", "\n").replace("\r", "\n")
    if any(not (char.isprintable() or char in "\n\t" or char in "\u200c\u200d") for char in body):
        raise GmailError("Remove non-printing control characters from the message.")
    try:
        if any(not isinstance(value, str) or not re.fullmatch(r"[^\s<>(),:;]+@[^\s<>(),:;]+", value, re.ASCII)
               or len(value) > 254 or not value.isascii() for value in to):
            raise ValueError
        addresses = tuple(Address(addr_spec=value) for value in to)
        sender = Address(addr_spec=sender)
        preview = {"from": sender.addr_spec, "to": [address.addr_spec for address in addresses],
                   "subject": subject, "body": body}
        msg = EmailMessage(policy=policy.SMTP)
        msg["From"] = sender
        msg["To"] = addresses
        msg["Subject"] = subject
        msg.set_content(body)
    except ValueError:
        raise GmailError("Use individual email addresses without names, groups or header fields.") from None
    return preview, base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")


class GmailService:
    def __init__(self, client=None, load_credentials=credentials, clock=time.monotonic, oauth=None, can_modify=lambda: False):
        self.client = client if client is not None else GmailClient()
        self.load_credentials = load_credentials
        self.clock = clock
        self.oauth = oauth
        self.can_modify = can_modify
        self.reviews = {}
        self._review_key = secrets.token_bytes(32)

    def endpoint_declarations(self):
        from the_framework.server.api.declarations import Endpoint
        approvals = (Endpoint.from_function(self.review), Endpoint.from_function(self.decide))
        return (*approvals, *endpoint_declarations(self.oauth)) if self.oauth else approvals

    async def _run(self, keys, method, **payload):
        try:
            async with asyncio.timeout(40):
                return await self.client.run(keys, method, **payload)
        except TimeoutError:
            text = ("Send outcome unknown. Check Sent before preparing another message."
                    if method == "send" else "Gmail request timed out.")
            raise GmailError(text) from None

    async def handle(self, method, payload):
        if method not in {"status", "search", "read", "prepare", "approval_status", "labels", "prepare_sort"}:
            raise GmailError("Unsupported Gmail tool operation.")
        if method == "status":
            try:
                self.load_credentials()
            except GmailError:
                return {"configured": False}
            return {"configured": True, "connection_verified": False}
        if method == "approval_status":
            draft = self.reviews.get(payload.get("id"))
            if draft is None or draft.expires <= self.clock():
                return {"status": "unavailable"}
            return {"status": draft.state, "message_id": draft.message_id}
        keys = self.load_credentials()
        if method == "prepare":
            sender = (await self._run(keys, "profile"))["email"]
            preview, raw = mail(payload.get("to"), payload.get("subject"), payload.get("body"), sender)
            return self._queue(keys, preview, raw)
        if method == "labels":
            return await self._run(keys, "labels")
        if method == "prepare_sort":
            return await self._prepare_sort(keys, payload)
        if method == "read":
            return await self._run(keys, method, message_id=message_id(payload.get("message_id")))
        q, n, page = (payload.get(k) for k in ("query", "limit", "page_token"))
        if not isinstance(q, str) or len(q) > 2000 or type(n) is not int or not 1 <= n <= 20 or not isinstance(page, str) or len(page) > 2048:
            raise GmailError("Invalid Gmail search (limit 1–20).")
        return await self._run(keys, method, query=q, limit=n, page_token=page)

    def _queue(self, keys, preview, raw):
        now = self.clock()
        self.reviews = {id: draft for id, draft in self.reviews.items() if draft.expires > now}
        if len(self.reviews) >= 32:
            raise GmailError("Too many recent approvals. Try again after they expire.")
        id = secrets.token_hex(16)
        self.reviews[id] = Review(preview, raw, fingerprint(keys), now + TTL)
        return {"id": id, "status": "awaiting_human_approval", "expires_in_seconds": TTL}

    async def _prepare_sort(self, keys, payload):
        if not self.can_modify():
            raise GmailError("Enable sorting in Gmail settings and approve the new Google permission first.")
        action, ids, label = (payload.get(k) for k in ("action", "ids", "label"))
        if action not in ("create_label", "label", "move", "archive", "trash"):
            raise GmailError("Invalid sorting action.")
        if not isinstance(ids, list) or (bool(ids) == (action == "create_label")) or len(ids) > 20:
            raise GmailError("Provide 1–20 message IDs, or none when creating a label.")
        ids = [message_id(id) for id in ids]
        if len(set(ids)) != len(ids):
            raise GmailError("Duplicate message IDs.")
        if not isinstance(label, str) or (label and not label.isprintable()) or len(label) > 225:
            raise GmailError("Invalid label.")
        name = ""
        if action in {"label", "move"}:
            labels = await self._run(keys, "labels")
            name = next((entry["name"] for entry in labels if entry["id"] == label), "")
            if not name:
                raise GmailError("Choose an existing user label ID from the labels tool.")
        elif action == "create_label":
            label = name = label.strip()
            if not name:
                raise GmailError("Provide the new label name.")
        elif label:
            raise GmailError("This action does not take a label.")
        sender = (await self._run(keys, "profile"))["email"]
        messages = await self._run(keys, "metadata", ids=ids) if ids else []
        return self._queue(keys, {"kind": "sort", "from": sender, "operation": action,
                                  "label": name, "messages": messages},
                           {"action": action, "ids": ids, "label": label})

    def _review(self, id, call):
        principal = call.principal
        scopes = principal.scopes
        if principal.id not in {"local-browser", "local-bearer"} and not ({"mobile", "desktop", "full_ui"} & scopes):
            raise HttpError(403, "gmail_confirmation_forbidden", "Use an authenticated chat client.")
        draft = self.reviews.get(id)
        if draft is None or draft.expires <= self.clock():
            raise HttpError(404, "gmail_approval_expired", "This review is no longer available. Ask for a new preview if needed.")
        return draft

    def _challenge(self, id, call):
        return hmac.digest(self._review_key, f"{id}:{call.principal.id}".encode(), "sha256").hex()

    @endpoint("get", ROUTE, request={"type": "object", "properties": {"id": DRAFT_ID},
              "required": ["id"], "additionalProperties": False}, response=RESPONSE, context="call")
    async def review(self, id, call):
        draft = self._review(id, call)
        result = {**draft.preview, "status": draft.state, "message_id": draft.message_id}
        if draft.state == "pending":
            # The capability is only exposed to the authenticated review UI, not to agent tools/history.
            result["confirmation"] = self._challenge(id, call)
        return JSONResponse(result, headers={"Cache-Control": "no-store"})

    @endpoint("post", ROUTE, request={"type": "object", "properties": {"id": DRAFT_ID,
              "confirmation": CONFIRMATION, "action": {"enum": ["send", "apply", "cancel"]}},
              "required": ["id", "confirmation", "action"], "additionalProperties": False},
              response=RESPONSE, context="call")
    async def decide(self, id, confirmation, action, call):
        draft = self._review(id, call)
        if draft.state != "pending" or not secrets.compare_digest(confirmation, self._challenge(id, call)):
            raise HttpError(409, "gmail_approval_invalid", "Review again before deciding, or check whether it was already processed.")
        sorting = draft.preview.get("kind") == "sort"
        if action not in {"cancel", "apply" if sorting else "send"}:
            raise HttpError(422, "gmail_invalid_action", "Invalid Gmail approval action.")
        if action == "cancel":
            draft.state, draft.raw = "cancelled", ""
            return {"status": draft.state}
        try:
            keys = self.load_credentials()
        except GmailError as error:
            raise HttpError(409, "gmail_not_connected", str(error)) from None
        if fingerprint(keys) != draft.configuration:
            raise HttpError(409, "gmail_account_changed", "The Gmail configuration changed. Prepare a new review.")
        if sorting and not self.can_modify():
            raise HttpError(409, "gmail_sort_disabled", "Sorting is no longer authorized.")
        # No await before consuming the capability: parallel clicks cannot send twice.
        raw = draft.raw
        draft.state, draft.raw = "applying" if sorting else "sending", ""
        try:
            receipt = await self._run(keys, "organize", **raw) if sorting else await self._run(keys, "send", raw=raw)
        except GmailError as error:
            draft.state = "uncertain"
            raise HttpError(502, "gmail_sort_failed" if sorting else "gmail_send_failed", str(error)) from None
        finally:
            if draft.state in {"sending", "applying"}:
                draft.state = "uncertain"
        if sorting:
            draft.state = "applied"
            return {"status": draft.state}
        draft.state, draft.message_id = "sent", receipt["id"]
        return {"status": "sent", "message_id": draft.message_id}


def configure(context):
    def configure_access(access):
        access.add_subtree(ROOT, {"GET", "POST"}, include_base=False)
        access.add_exact(*((method, SETTINGS) for method in ("GET", "POST", "DELETE")))
    context.contribute(DESKTOP_ACCESS, configure_access)


def build_service(context, runtime, client_remote=None):
    client = GmailClient()
    oauth = GmailOAuth(context.require("session_path").parent, context.get("origin"), client,
                      network=getattr(client_remote, "network", None), validation=context.get("validation", False))

    def load():
        return credentials() if oauth.managed else read_credentials(oauth.path)[0]

    service = GmailService(client, load_credentials=load, oauth=oauth,
                           can_modify=lambda: not oauth.managed and read_credentials(oauth.path, capability=True))
    runtime.bridge.register("gmail", service.handle)
    return service

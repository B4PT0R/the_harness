"""Local OAuth enrollment; the callback needs no Harness cookie."""
import asyncio
import base64
import json
import os
import re
import secrets
import tempfile
import time
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode, urlsplit

from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse
from the_framework.server import endpoint
from the_framework.server.api.endpoints import HttpError

from ..client_remote.policy import GMAIL_SETTINGS as SETTINGS
from .client import MODIFY_SCOPE, GmailError, read_credentials

CALLBACK = "/api/v1/gmail/oauth/callback"
SCOPES = tuple(f"https://www.googleapis.com/auth/gmail.{name}" for name in ("readonly", "send"))
TTL = 600
NO_CACHE = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}


def fields(**properties):
    return {"type": "object", "properties": properties, "additionalProperties": False}


@dataclass
class Attempt:
    state: str
    verifier: str
    keys: dict
    expires: float
    redirect: str
    stage: str = "pending"
    modify: bool = False
    email: str | None = None


class GmailOAuth:
    def __init__(self, root, origin, client, *, network=None, validation=False, clock=time.monotonic):
        self.path = Path(root) / "gmail-oauth.json"
        self.client = client
        self.clock = clock
        self.attempt = None
        self.failure = False
        url = urlsplit(origin or "")
        self.network = network
        self.validation = validation
        self.local_redirect = (f"http://127.0.0.1:{url.port}{CALLBACK}"
                         if not validation and url.hostname in {"127.0.0.1", "localhost", "::1"}
                         and url.scheme == "http" and url.port else None)

    @property
    def managed(self):
        return bool(os.environ.get("THE_HARNESS_GMAIL_CREDENTIALS_FILE"))

    def _redirect(self, call):
        principal = call.principal
        if principal.id in {"local-browser", "local-bearer"}:
            return self.local_redirect
        if not principal.id.startswith("remote:") or not ({"mobile", "desktop", "full_ui"} & principal.scopes):
            raise HttpError(403, "gmail_settings_forbidden", "Use an authenticated desktop or paired device.")
        origin = getattr(self.network, "endpoint", None)
        return origin.rstrip("/") + CALLBACK if origin and not self.validation else None

    def _available(self, call):
        redirect = self._redirect(call)
        if self.managed or not redirect:
            raise HttpError(409, "gmail_settings_unavailable", "Gmail connection is unavailable from these settings.")
        return redirect

    def _status(self, redirect):
        attempt = self.attempt
        if attempt and attempt.expires <= self.clock():
            self.attempt, attempt, self.failure = None, None, True
        try:
            _, email = read_credentials(self.path)
        except GmailError:
            email = None
        result = {"mode": "managed" if self.managed else "settings" if redirect else "unavailable",
                "redirect_uri": redirect, "email": email if not self.managed else None,
                "flow": attempt.stage if attempt else "failed" if self.failure else "idle"}

        if email and not self.managed:
            try:
                result["modify"] = read_credentials(self.path, capability=True)
            except GmailError:
                result["modify"] = False
        return result

    @endpoint("get", SETTINGS, context="call")
    def settings(self, call):
        return JSONResponse(self._status(self._redirect(call)), headers=NO_CACHE)

    @endpoint("post", SETTINGS, context="call",
              request=fields(client_id={}, client_secret={}, enable_sorting={"type": "boolean"}))
    def connect(self, call, client_id=None, client_secret=None, enable_sorting=False):
        redirect = self._available(call)
        email = None
        if enable_sorting:
            try:
                keys, email = read_credentials(self.path)
            except GmailError:
                raise HttpError(409, "gmail_not_connected", "Connect Gmail before enabling sorting.") from None
            if not email or client_id is not None or client_secret is not None:
                raise HttpError(422, "gmail_invalid_upgrade", "Upgrade the currently connected account.")
            client_id, client_secret = keys["client_id"], keys["client_secret"]
        if not all(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,512}", value)
                   for value in (client_id, client_secret)) or not client_id.endswith(".apps.googleusercontent.com"):
            raise HttpError(422, "gmail_invalid_client", "Import a valid Google OAuth web client JSON file.")
        self._status(redirect)
        if self.attempt and self.attempt.stage == "exchanging":
            raise HttpError(409, "gmail_oauth_in_progress", "Wait for the current connection to finish.")
        self.failure = False
        attempt = self.attempt = Attempt(secrets.token_urlsafe(32), secrets.token_urlsafe(48),
                                         {"client_id": client_id, "client_secret": client_secret}, self.clock() + TTL, redirect,
                                         modify=enable_sorting, email=email)
        challenge = base64.urlsafe_b64encode(sha256(attempt.verifier.encode()).digest()).decode().rstrip("=")
        url = "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode({
            "client_id": client_id, "redirect_uri": redirect, "response_type": "code",
            "scope": MODIFY_SCOPE if attempt.modify else " ".join(SCOPES), "access_type": "offline", "prompt": "consent select_account",
            "state": attempt.state, "code_challenge": challenge, "code_challenge_method": "S256",
        })
        return JSONResponse({"authorization_url": url}, headers=NO_CACHE)

    @endpoint("delete", SETTINGS, context="call")
    def disconnect(self, call):
        redirect = self._available(call)
        # Invalidates pending/in-flight callbacks before any later write.
        self.attempt, self.failure = None, False
        try:
            self.path.unlink(missing_ok=True)
        except OSError:
            raise HttpError(500, "gmail_disconnect_failed", "Could not remove the local Gmail connection.") from None
        return JSONResponse(self._status(redirect), headers=NO_CACHE)

    def _save(self, keys, email, modify=False):
        # NamedTemporaryFile creates a private (0600) regular file. Rename atomically.
        path = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.path.parent,
                                             prefix=".gmail-oauth-", delete=False) as file:
                path = Path(file.name)
                json.dump({**keys, "email": email, **({"modify": True} if modify else {})}, file)
                file.flush()
                os.fsync(file.fileno())
            path.replace(self.path)
        finally:
            if path is not None:
                path.unlink(missing_ok=True)

    @endpoint("get", CALLBACK, authenticated=False, context="call",
              request={"type": "object", "additionalProperties": True})
    async def oauth_callback(self, call, **query):
        # Google may include extra parameters such as authuser and scope. Ignore them.
        params = call.request.query_params
        attempt = self.attempt
        states, codes = params.getlist("state"), params.getlist("code")
        state = states[0] if len(states) == 1 else ""
        if (self.managed or not attempt
                or call.request.headers.get("host") != urlsplit(attempt.redirect).netloc
                or attempt.expires <= self.clock() or attempt.stage != "pending"
                or not re.fullmatch(r"[A-Za-z0-9_-]{43}", state)
                or not secrets.compare_digest(state, attempt.state)):
            return RedirectResponse(f"{CALLBACK}/result?outcome=failed", status_code=303, headers=NO_CACHE)
        code = codes[0] if len(codes) == 1 else ""
        attempt.stage = "exchanging"  # Consume the state before awaiting anything.
        ok = False
        try:
            if "error" in params or not 1 <= len(code) <= 4096:
                raise GmailError("Google authorization was not granted.")
            async with asyncio.timeout(30):
                keys, account = await self.client.exchange(attempt.keys, attempt.redirect, code, attempt.verifier,
                                                           (MODIFY_SCOPE,) if attempt.modify else SCOPES)
            if attempt.email and attempt.email.casefold() != account.casefold():
                raise GmailError("Gmail account changed during upgrade.")
            if self.attempt is attempt and not self.managed:
                self._save(keys, account, attempt.modify)
                ok = True
        except (GmailError, TimeoutError, OSError):
            pass  # Never echo codes, secrets, token responses or provider error details.
        finally:
            if self.attempt is attempt:
                self.attempt, self.failure = None, not ok
        return RedirectResponse(f"{CALLBACK}/result?outcome={'ok' if ok else 'failed'}", status_code=303, headers=NO_CACHE)

    @endpoint("get", CALLBACK + "/result", authenticated=False, request=fields(outcome={"enum": ["ok", "failed"]}))
    def oauth_result(self, outcome="failed"):
        title = "Gmail connecté" if outcome == "ok" else "Connexion Gmail interrompue"
        return HTMLResponse(f'<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{title}</title><h1>{title}</h1><p>Tu peux fermer cet onglet et revenir aux réglages du Harness.</p></html>',
                            headers={**NO_CACHE, "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'"})

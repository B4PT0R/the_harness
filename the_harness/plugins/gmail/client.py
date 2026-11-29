"""Small Gmail API client; no account discovery, mutation or implicit send retries."""
import asyncio
import base64
import json
import os
import re
import stat
from email import policy
from email.parser import BytesParser
from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path

import httpx

API = "https://gmail.googleapis.com/gmail/v1/users/me/messages"
TOKEN_URL = "https://oauth2.googleapis.com/token"
SECRET_KEYS = ("client_id", "client_secret", "refresh_token")
METADATA = {"from", "to", "cc", "subject", "date"}


class GmailError(ValueError):
    pass


def credentials():
    path = os.environ.get("THE_HARNESS_GMAIL_CREDENTIALS_FILE")
    if not path:
        raise GmailError("Gmail is not connected. See docs/gmail.md when ready.")
    return read_credentials(path)[0]


MODIFY_SCOPE = "https://www.googleapis.com/auth/gmail.modify"


def read_credentials(path, *, capability=False):
    try:
        with os.fdopen(os.open(Path(path), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as file:
            info = os.fstat(file.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077 or info.st_size > 16_384:
                raise ValueError
            values = json.loads(file.read(16_385))
        keys = {key: values[key] for key in SECRET_KEYS}
        if any(not isinstance(value, str) or not value.strip() for value in keys.values()):
            raise ValueError
        email = values.get("email")
        if capability:
            return values.get("modify") is True
        return keys, email if isinstance(email, str) and email else None
    except (OSError, ValueError, TypeError, KeyError):
        raise GmailError("Gmail credential file is unavailable, invalid, or not private (mode 0600).") from None


def fingerprint(keys):
    return sha256(json.dumps(keys, sort_keys=True).encode()).digest()


class GmailClient:
    def __init__(self, transport=None):
        self.transport = transport

    async def _json(self, client, method, url, *, sending=False, **kwargs):
        try:
            response = await client.request(method, url, **kwargs)
            response.raise_for_status()
            result = response.json()
            if not isinstance(result, dict):
                raise ValueError
            return result
        except (httpx.HTTPError, ValueError) as error:
            if sending and (not isinstance(error, httpx.HTTPStatusError) or response.status_code >= 500):
                raise GmailError("Send outcome unknown. Check Sent before preparing another message.") from None
            status = f" (HTTP {response.status_code})" if isinstance(error, httpx.HTTPStatusError) else ""
            raise GmailError(f"Gmail request failed{status}.") from None

    def _session(self):
        return httpx.AsyncClient(transport=self.transport, trust_env=False, timeout=12, follow_redirects=False)

    async def _profile(self, client, token):
        if not isinstance(token, str) or not re.fullmatch(r"[!-~]+", token):
            raise GmailError("Invalid Google OAuth response.")
        result = await self._json(client, "GET", API.removesuffix("/messages") + "/profile",
                                  headers={"Authorization": "Bearer " + token})
        email = result.get("emailAddress")
        if not isinstance(email, str) or not email or len(email) > 320 or not email.isprintable():
            raise GmailError("Cannot determine the Gmail account.")
        return email

    async def exchange(self, keys, redirect_uri, code, verifier, scopes):
        async with self._session() as client:
            result = await self._json(client, "POST", TOKEN_URL, data={
                **keys, "code": code, "code_verifier": verifier, "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            })
            refresh, access, scope = (result.get(key) for key in ("refresh_token", "access_token", "scope"))
            if (not isinstance(refresh, str) or not re.fullmatch(r"[!-~]{1,4096}", refresh)
                    or not isinstance(scope, str) or set(scope.split()) != set(scopes)):
                raise GmailError("Google did not grant the requested Gmail permissions or offline access.")
            return {**keys, "refresh_token": refresh}, await self._profile(client, access)

    async def run(self, keys, operation, **payload):
        async with self._session() as client:
            token = (await self._json(client, "POST", TOKEN_URL,
                                      data={**keys, "grant_type": "refresh_token"})).get("access_token")
            if not isinstance(token, str) or not re.fullmatch(r"[!-~]+", token):
                raise GmailError("Invalid Google OAuth response.")
            headers = {"Authorization": "Bearer " + token}

            async def post(path, body=None):
                response = await client.post(path, json=body, headers=headers)
                response.raise_for_status()
                return response

            async def get(suffix="", **params):
                return await self._json(client, "GET", API + suffix, params=params, headers=headers)

            if operation == "profile":
                return {"email": await self._profile(client, token)}
            if operation == "labels":
                result = await self._json(client, "GET", API.removesuffix("/messages") + "/labels", headers=headers)
                return [{"id": item["id"], "name": item["name"]} for item in result.get("labels", [])
                        if item.get("type") == "user"]
            if operation == "metadata":
                async def entry(id):
                    value = await get("/" + message_id(id), format="metadata", metadataHeaders=sorted(METADATA))
                    return {"id": id, **{item["name"].lower(): item["value"][:500]
                            for item in value.get("payload", {}).get("headers", [])
                            if item["name"].lower() in METADATA}}
                try:
                    async with asyncio.TaskGroup() as group:
                        tasks = [group.create_task(entry(id)) for id in payload["ids"]]
                except* GmailError as errors:
                    raise GmailError(str(errors.exceptions[0])) from None
                return [task.result() for task in tasks]
            if operation == "organize":
                action, ids, label = payload["action"], payload["ids"], payload["label"]
                try:
                    if action == "create_label":
                        await post(API.removesuffix("/messages") + "/labels", {"name": label})
                    elif action == "trash":
                        for id in ids:
                            await post(API + "/" + message_id(id) + "/trash")
                    elif action in {"label", "move", "archive"}:
                        await post(API + "/batchModify", {"ids": ids,
                            "addLabelIds": [label] if action != "archive" else [],
                            "removeLabelIds": ["INBOX"] if action != "label" else []})
                    else:
                        raise GmailError("Unsupported mailbox change.")
                except httpx.HTTPError:
                    raise GmailError("Mailbox change not fully confirmed. Check Gmail before retrying.") from None
                return {"status": "applied"}
            if operation == "search":
                params = {"q": payload["query"], "maxResults": payload["limit"]}
                if payload["page_token"]:
                    params["pageToken"] = payload["page_token"]
                page = await get(**params)
                # Bounded concurrency, one metadata fetch per message, never fetch bodies here.
                async def summarize(entry):
                    value = await get("/" + message_id(entry["id"]), format="metadata",
                                      metadataHeaders=sorted(METADATA))
                    return {"id": entry["id"], "thread_id": value.get("threadId"),
                            "headers": {item["name"].lower(): item["value"][:500]
                                        for item in value.get("payload", {}).get("headers", [])
                                        if item["name"].lower() in METADATA},
                            "snippet": value.get("snippet", "")[:500]}
                try:
                    async with asyncio.TaskGroup() as group:
                        tasks = [group.create_task(summarize(entry)) for entry in page.get("messages", [])[:payload["limit"]]]
                except* GmailError as errors:
                    raise GmailError(str(errors.exceptions[0])) from None
                results = [task.result() for task in tasks]
                return {"messages": results, "next_page_token": page.get("nextPageToken")}
            if operation == "read":
                data = await get("/" + message_id(payload["message_id"]), format="raw")
                return read_mime(data)
            if operation != "send":
                raise GmailError("Unsupported Gmail operation.")
            result = await self._json(client, "POST", API + "/send", headers=headers,
                                      json={"raw": payload["raw"]}, sending=True)
            if not result.get("id"):
                raise GmailError("Send outcome unknown. Check Sent before preparing another message.")
            return {"status": "sent", "id": result["id"]}


def message_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value):
        raise GmailError("Invalid Gmail message ID.")
    return value



class _MailText(HTMLParser):
    """Extract readable text only; never render markup or fetch remote content."""
    hidden = {"head", "script", "style", "template"}
    block = {"br", "p", "div", "li", "tr", "blockquote", "h1", "h2", "h3"}

    def __init__(self):
        super().__init__()
        self.skipped = []
        self.text = []

    def handle_starttag(self, tag, attrs):
        if tag in self.hidden:
            self.skipped.append(tag)
        elif not self.skipped and tag in self.block:
            self.text.append("\n")

    def handle_endtag(self, tag):
        if self.skipped and tag == self.skipped[-1]:
            self.skipped.pop()
        elif not self.skipped and tag in self.block:
            self.text.append("\n")

    def handle_data(self, value):
        if not self.skipped:
            self.text.append(re.sub(r"\s+", " ", value))

def read_mime(data):
    raw = data.get("raw", "")
    if not raw or len(raw) > 35_000_000:
        raise GmailError("Message is missing or too large to decode.")
    message = BytesParser(policy=policy.default).parsebytes(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))
    # Prefer real plain text; extract visible text from HTML-only mail.
    part = message.get_body(preferencelist=("plain", "html"))
    body_format = "missing"
    text = ""
    if part is not None:
        try:
            text = part.get_content(errors="replace")
        except LookupError:
            text = part.get_payload(decode=True).decode("utf-8", "replace")
        if part.get_content_subtype() == "html":
            parser = _MailText()
            parser.feed(text)
            parser.close()
            text = re.sub(r" *\n(?: *\n){2,}", "\n\n", "".join(parser.text)).strip()
            body_format = "html_as_text"
        else:
            body_format = "plain"
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return {"id": data.get("id"), "thread_id": data.get("threadId"),
            "headers": {key: str(message[key])[:1000] for key in sorted(METADATA) if key in message},
            "body": text[:12_000], "truncated": len(text) > 12_000,
            "body_format": body_format,
            "attachments": [str(part.get_filename())[:250] for part in message.walk() if part.get_filename()][:50]}

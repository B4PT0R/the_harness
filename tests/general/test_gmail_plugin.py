import asyncio
import base64
import json
from email import policy
from email.parser import BytesParser
from email.message import EmailMessage
from types import SimpleNamespace

import httpx
import pytest
from starlette.testclient import TestClient
from the_framework.server.api.endpoints import HttpError, Principal

from the_harness.app import create_app
from the_harness.plugins.gmail.client import GmailClient, GmailError, credentials, read_mime
from the_harness.plugins.gmail.server import GmailService, TTL, mail

KEYS = {"client_id": "fake-id", "client_secret": "fake-secret", "refresh_token": "fake-refresh"}
DRAFT = {"to": ["dest@example.com"], "subject": "Sujet été", "body": "Bonjour\nDeuxième ligne"}


def test_gmail_api_search_read_and_no_redirect_or_send_retry():
    calls = []
    _, raw = mail(**DRAFT, sender="sender@example.com")

    def google(request):
        calls.append(request)
        path = request.url.path
        if path == "/token":
            assert request.url.host == "oauth2.googleapis.com"
            assert b"refresh_token=fake-refresh" in request.content
            return httpx.Response(200, json={"access_token": "test-token"})
        assert request.url.host == "gmail.googleapis.com"
        assert request.headers["Authorization"] == "Bearer test-token"
        if path.endswith("/messages"):
            assert dict(request.url.params) == {"q": 'after:2026/11/01 "facture"', "maxResults": "4", "pageToken": "page"}
            return httpx.Response(200, json={"messages": [{"id": "example"}], "nextPageToken": "next"})
        if request.url.params.get("format") == "metadata":
            return httpx.Response(200, json={"snippet": "Texte", "payload": {"headers": [{"name": "Subject", "value": "Facture"}]}})
        if request.url.params.get("format") == "raw":
            return httpx.Response(200, json={"id": "example", "raw": raw})
        assert path.endswith("/send") and json.loads(request.content) == {"raw": raw}
        return httpx.Response(503, text="Sensitive upstream detail")

    async def run():
        client = GmailClient(httpx.MockTransport(google))
        page = await client.run(KEYS, "search", query='after:2026/11/01 "facture"', limit=4, page_token="page")
        assert page["next_page_token"] == "next" and page["messages"][0]["headers"]["subject"] == "Facture"
        msg = await client.run(KEYS, "read", message_id="example")
        assert msg["body"].strip() == DRAFT["body"] and msg["headers"]["from"] == "sender@example.com"
        with pytest.raises(GmailError, match="outcome unknown"):
            await client.run(KEYS, "send", raw=raw)
        assert sum(request.url.path.endswith("/send") for request in calls) == 1
    asyncio.run(run())



def test_html_only_mail_returns_text_without_images_scripts_or_attachments():
    message = EmailMessage()
    message.set_content('<p>Bonjour &amp; merci</p><script>hidden()</script>'
                        '<img src="https://example.test/pixel"><div>Au revoir</div>', subtype="html")
    message.add_attachment(b"private", maintype="application", subtype="octet-stream", filename="file.bin")
    result = read_mime({"id": "example", "raw": base64.urlsafe_b64encode(message.as_bytes()).decode()})
    assert result["body_format"] == "html_as_text"
    assert result["body"] == "Bonjour & merci\n\nAu revoir"
    assert result["attachments"] == ["file.bin"]

def test_credentials_are_opt_in_and_private(tmp_path, monkeypatch):
    monkeypatch.delenv("THE_HARNESS_GMAIL_CREDENTIALS_FILE", raising=False)
    assert asyncio.run(GmailService().handle("status", {})) == {"configured": False}
    path = tmp_path / "secret.json"
    path.write_text(json.dumps(KEYS))
    monkeypatch.setenv("THE_HARNESS_GMAIL_CREDENTIALS_FILE", str(path))
    path.chmod(0o644)
    with pytest.raises(GmailError, match="not private"):
        credentials()
    path.chmod(0o600)
    assert credentials() == KEYS


def test_approval_is_not_a_tool_and_is_single_use_even_concurrently():
    now = [0.0]
    release = asyncio.Event()
    operations = []
    keys = KEYS.copy()

    async def provider(keys, method, **payload):
        operations.append(method)
        if method == "profile":
            return {"email": "sender@example.com"}
        message = BytesParser(policy=policy.default).parsebytes(base64.urlsafe_b64decode(payload["raw"]))
        assert message["To"] == DRAFT["to"][0] and message["Subject"] == DRAFT["subject"]
        assert message.get_content().replace("\r\n", "\n").strip() == DRAFT["body"]
        await release.wait()
        return {"id": "sent-ref"}

    async def run():
        service = GmailService(SimpleNamespace(run=provider), lambda: keys, lambda: now[0])
        local = SimpleNamespace(principal=Principal(id="local-browser"))
        other = SimpleNamespace(principal=Principal(id="remote:mobile", scopes=frozenset({"mobile"})))
        preview = SimpleNamespace(principal=Principal(id="read-only-preview"))
        draft = (await service.handle("prepare", DRAFT))["id"]
        assert operations == ["profile"]
        with pytest.raises(GmailError):
            await service.handle("send", {"id": draft})
        with pytest.raises(HttpError, match="authenticated chat"):
            await service.review(draft, preview)
        reviewed = json.loads((await service.review(draft, local)).body)
        assert all(reviewed[key] == val for key, val in DRAFT.items())
        code = reviewed["confirmation"]
        with pytest.raises(HttpError, match="Review again"):
            await service.decide(draft, code, "send", other)
        keys["refresh_token"] = "different"
        with pytest.raises(HttpError, match="configuration changed"):
            await service.decide(draft, code, "send", local)
        keys.update(KEYS)
        send = asyncio.create_task(service.decide(draft, code, "send", local))
        await asyncio.sleep(0)
        with pytest.raises(HttpError):
            await service.decide(draft, code, "send", local)
        release.set()
        assert await send == {"status": "sent", "message_id": "sent-ref"}
        assert operations.count("send") == 1
        assert await service.handle("approval_status", {"id": draft}) == {"status": "sent", "message_id": "sent-ref"}
        expired = (await service.handle("prepare", DRAFT))["id"]
        now[0] += TTL
        with pytest.raises(HttpError, match="no longer available"):
            await service.review(expired, local)
        cancelled = (await service.handle("prepare", DRAFT))["id"]
        cancel_code = json.loads((await service.review(cancelled, local)).body)["confirmation"]
        assert await service.decide(cancelled, cancel_code, "cancel", local) == {"status": "cancelled"}
        assert operations.count("send") == 1
    asyncio.run(run())


def test_gmail_route_is_registered_and_authenticated(tmp_path):
    app = create_app(session_path=tmp_path / "session.json", token="test", browser_token="web",
                     browser_runtime_root=tmp_path, client_remote_root=tmp_path)
    with TestClient(app, base_url="http://127.0.0.1:48887") as client:
        url = "/api/v1/gmail/approvals/" + "a" * 32
        assert client.get(url).status_code == 401
        headers = {"Authorization": "Bearer test"}
        response = client.get(url, headers=headers)
        assert response.status_code == 404 and response.json()["error"]["code"] == "gmail_approval_expired"
        assert client.post(url, headers=headers, json={"action": "send"}).status_code == 422

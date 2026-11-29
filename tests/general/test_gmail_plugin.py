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
from the_harness.plugins.gmail.client import TOKEN_URL, GmailClient, GmailError, credentials, read_mime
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


@pytest.mark.parametrize("platform", ["local", "android"])
def test_oauth_settings_store_only_this_installation(tmp_path, monkeypatch, platform):
    import base64
    from hashlib import sha256
    from urllib.parse import parse_qs, urlsplit

    from the_harness.plugins.gmail.oauth import CALLBACK, SCOPES, SETTINGS

    monkeypatch.delenv("THE_HARNESS_GMAIL_CREDENTIALS_FILE", raising=False)
    local, private = "http://127.0.0.1:48887", "https://computer.example.ts.net"
    calls = []
    account = "fixture@example.org"
    async def exchange(self, keys, redirect, code, verifier, scopes):
        assert code == "fake-code" and scopes == SCOPES
        calls.append((redirect, base64.urlsafe_b64encode(sha256(verifier.encode()).digest()).decode().rstrip("=")))
        return {**keys, "refresh_token": "test-refresh"}, account
    monkeypatch.setattr(GmailClient, "exchange", exchange)
    data = tmp_path / "install-a"
    data.mkdir()
    app = create_app(data_root=data, token="local", browser_token="browser", origin=local,
                     managed_remote_endpoint=private, browser_runtime_root=data, client_remote_root=data)
    with TestClient(app, base_url=local) as client:
        remote = app.state.application.default_session.services["client_remote"]
        if platform == "android":
            _, token = remote.clients.issue("phone", platform="android")
            origin, credentials = private, {"Cookie": "harness_mobile=" + token, "Origin": private}
            other = local
        else:
            origin, credentials = local, {"Authorization": "Bearer local"}
            other = private
        settings, callback = origin + SETTINGS, origin + CALLBACK
        assert client.get(settings).status_code == 401
        status = client.get(settings, headers=credentials).json()
        assert status == {"mode": "settings", "redirect_uri": callback, "email": None, "flow": "idle"}
        keys = {"client_id": "test.apps.googleusercontent.com", "client_secret": "fixture-secret"}
        invalid = client.post(settings, headers=credentials, json={**keys, "client_secret": "bad secret"})
        assert invalid.status_code == 422 and "bad secret" not in invalid.text
        assert client.post(settings, headers=credentials, json={}).status_code == 409
        result = client.post(settings, headers=credentials, json=keys)
        assert result.status_code == 200 and "fixture-secret" not in result.text
        auth = parse_qs(urlsplit(result.json()["authorization_url"]).query)
        assert auth["redirect_uri"] == [callback] and set(auth["scope"][0].split()) == set(SCOPES)
        params = {"state": auth["state"][0], "code": "fake-code", "scope": "provider-extra", "authuser": "0"}
        stored = data / "gmail-oauth.json"
        assert not stored.exists()
        assert client.get(other + CALLBACK, params=params, follow_redirects=False).headers["location"].endswith("failed")
        assert client.get(callback, params={**params, "state": "wrong"}, follow_redirects=False).headers["location"].endswith("failed")
        assert not calls
        assert client.get(callback, params=params, follow_redirects=False).headers["location"].endswith("ok")
        assert client.get(callback, params=params, follow_redirects=False).headers["location"].endswith("failed")
        assert calls == [(callback, auth["code_challenge"][0])]
        assert stored.stat().st_mode & 0o777 == 0o600
        legacy = {**keys, "refresh_token": "test-refresh", "email": "fixture@example.org"}
        assert json.loads(stored.read_text()) == {**legacy, "modify": True}
        status = client.get(settings, headers=credentials)
        assert status.json()["email"] == "fixture@example.org" and "test-refresh" not in status.text
        # A connection made before sorting can renew without importing the client again.
        stored.write_text(json.dumps(legacy))
        for candidate in ("other@example.org", "fixture@example.org"):
            account = candidate
            renewal = client.post(settings, headers=credentials, json={})
            assert renewal.status_code == 200 and "fixture-secret" not in renewal.text
            renewed_auth = parse_qs(urlsplit(renewal.json()["authorization_url"]).query)
            assert renewed_auth["scope"] == auth["scope"]
            result = client.get(callback, params={"state": renewed_auth["state"][0], "code": "fake-code"}, follow_redirects=False)
            correct_account = candidate == "fixture@example.org"
            assert result.headers["location"].endswith("ok" if correct_account else "failed")
            assert json.loads(stored.read_text()) == ({**legacy, "modify": True} if correct_account else legacy)
        assert client.delete(settings, headers=credentials).json()["email"] is None
        assert not stored.exists()


def test_oauth_token_exchange_checks_permissions_and_google_account():
    from urllib.parse import parse_qs
    from the_harness.plugins.gmail.oauth import SCOPES

    scopes = [" ".join(SCOPES)]
    def transport(req):
        if str(req.url) == TOKEN_URL:
            body = parse_qs(req.content.decode())
            assert body["code_verifier"] == ["fake-verifier"]
            assert body["grant_type"] == ["authorization_code"]
            return httpx.Response(200, json={"scope": scopes[0], "refresh_token": "fake-refresh", "access_token": "fake-access"})
        assert str(req.url).endswith("/profile") and req.headers["Authorization"] == "Bearer fake-access"
        return httpx.Response(200, json={"emailAddress": "fixture@example.org"})
    client = GmailClient(httpx.MockTransport(transport))
    keys = {"client_id": "fixture", "client_secret": "fake-secret"}
    def exchange():
        return asyncio.run(client.exchange(keys, "https://test.example/callback", "fake-code", "fake-verifier", SCOPES))
    assert exchange() == ({**keys, "refresh_token": "fake-refresh"}, "fixture@example.org")
    scopes[0] = "https://www.googleapis.com/auth/gmail.readonly https://www.googleapis.com/auth/gmail.send"
    with pytest.raises(GmailError, match="permissions"):
        exchange()


def test_sort_review_is_exact_and_requires_single_human_decision():
    calls = []

    async def provider(keys, method, **payload):
        calls.append((method, payload))
        return {"labels": [{"id": "Label_1", "name": "Cours"}],
                "profile": {"email": "fixture@example.org"},
                "metadata": [{"id": "m1", "subject": "Leçon"}]}.get(method, {})

    async def run():
        supported = False
        service = GmailService(SimpleNamespace(run=provider), lambda: KEYS, can_modify=lambda: supported)
        local = SimpleNamespace(principal=Principal(id="local-browser"))
        args = {"action": "move", "ids": ["m1"], "label": "Label_1"}
        with pytest.raises(GmailError, match="Authorize Gmail again"):
            await service.handle("prepare_sort", args)
        supported = True
        with pytest.raises(GmailError, match="Duplicate"):
            await service.handle("prepare_sort", {**args, "ids": ["m1", "m1"]})
        with pytest.raises(GmailError, match="Invalid sorting"):
            await service.handle("prepare_sort", {**args, "action": "delete"})
        draft = (await service.handle("prepare_sort", args))["id"]
        review = json.loads((await service.review(draft, local)).body)
        assert review["operation"] == "move" and review["label"] == "Cours"
        assert review["messages"] == [{"id": "m1", "subject": "Leçon"}]
        assert [method for method, _ in calls] == ["labels", "profile", "metadata"]
        with pytest.raises(GmailError, match="Unsupported"):
            await service.handle("organize", args)
        code = review["confirmation"]
        with pytest.raises(HttpError, match="Invalid Gmail approval"):
            await service.decide(draft, code, "send", local)
        assert await service.decide(draft, code, "apply", local) == {"status": "applied"}
        assert calls[-1] == ("organize", args)
        with pytest.raises(HttpError, match="Review again"):
            await service.decide(draft, code, "apply", local)

    asyncio.run(run())


@pytest.mark.parametrize("action,suffix,expected", [
    ("move", "/messages/batchModify", {"ids": ["m1"], "addLabelIds": ["Label_1"], "removeLabelIds": ["INBOX"]}),
    ("archive", "/messages/batchModify", {"ids": ["m1"], "addLabelIds": [], "removeLabelIds": ["INBOX"]}),
    ("label", "/messages/batchModify", {"ids": ["m1"], "addLabelIds": ["Label_1"], "removeLabelIds": []}),
    ("trash", "/messages/m1/trash", None),
    ("create_label", "/labels", {"name": "Cours"}),
])
def test_sort_wire_requests_never_permanently_delete(action, suffix, expected):
    requests = []

    def transport(req):
        if str(req.url) == TOKEN_URL:
            return httpx.Response(200, json={"access_token": "fake-access"})
        requests.append((req.method, req.url.path, json.loads(req.content) if req.content else None))
        return httpx.Response(204)

    client = GmailClient(httpx.MockTransport(transport))
    assert asyncio.run(client.run(KEYS, "organize", action=action, ids=["m1"],
                                  label="Cours" if action == "create_label" else "Label_1")) == {"status": "applied"}
    assert len(requests) == 1 and requests[0][0] == "POST"
    assert requests[0][1].endswith(suffix) and requests[0][2] == expected

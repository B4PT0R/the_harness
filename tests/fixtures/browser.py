"""Isolated browser fixtures shared by durable UI contracts and performance feedback."""
from pathlib import Path
import json
import shutil
import subprocess

import pytest
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def bundle(tmp_path_factory):
    if not shutil.which("node") or not (ROOT / "node_modules/esbuild").exists():
        pytest.skip("Install frontend dependencies to run browser tests")
    output = tmp_path_factory.mktemp("composer")
    entry = """
import React from 'react';
import { createRoot } from 'react-dom/client';
import { AssistantApp } from './ui/src/AssistantApp.jsx';
window.markdownRenders = 0;
window.assistantRenders = 0;
window.requests = [];
class Socket {
  static OPEN = 1;
  readyState = 1;
  constructor() { window.socket = this; queueMicrotask(() => this.onopen?.()); }
  close() { this.readyState = 3; }
}
window.WebSocket = Socket;
window.emit = (event) => window.socket.onmessage({ data: JSON.stringify(event) });
window.publishArtifact = (item) => {
  const saved = JSON.parse(localStorage.getItem('test-artifacts') || '[]');
  localStorage.setItem('test-artifacts', JSON.stringify([...saved.filter(value => value.id !== item.id), item]));
  window.emit({type: 'command_event', event: {type: 'agent.response_item.added', item}});
};
const text = '# Message\\n\\nSome **rich text**, a [link](https://example.org), and $x^2$.\\n\\n- First\\n- Second\\n\\n```python\\nprint(42)\\n```';
const items = Array.from({ length: 80 }, (_, id) => ({
  type: 'message', id: String(id), role: id % 2 ? 'assistant' : 'user', content: [{ text }],
}));
async function request(path, options = {}) {
  const body = options.body instanceof FormData
    ? Object.fromEntries(['id', 'prompt', ...(options.body.has('language') ? ['language'] : [])].map(key => [key, options.body.get(key)]).concat([
      ['files', options.body.getAll('files').map(file => file.name)],
    ])) : options.body;
  window.requests.push({ path, body, method: options.method || 'GET' });
  if (path === 'gmail/settings') {
    if (options.method === 'POST') {
      window.gmailSettings.flow = 'pending';
      return { authorization_url: 'https://accounts.google.com/o/oauth2/v2/auth?state=fixture' };
    }
    if (options.method === 'DELETE') Object.assign(window.gmailSettings, { email: null, flow: 'idle' });
    return structuredClone(window.gmailSettings);
  }
  if (path.startsWith('gmail/approvals/')) {
    if (options.method === 'POST') return body.action === 'apply' ? { status: 'applied' } : { status: 'sent', message_id: 'fixture' };
    return window.gmailReview;
  }
  if (path === 'browser/open' && window.holdBrowserOpen)
    await new Promise(resolve => { window.releaseBrowserOpen = resolve; });
  if (path.startsWith('agent/') && window.holdSend)
    await new Promise(resolve => { window.releaseSend = resolve; });
  if (path === 'config' && options.method === 'PATCH' && window.failConfigSave) throw new Error('Config save failed');
  if (path === 'local-files/settings') {
    if (options.method === 'PUT' && window.failEditorSave) throw new Error('Editor save failed');
    if (options.method === 'PUT') window.fileEditor = body.editor;
    return { editor: window.fileEditor || 'system' };
  }
  if (path === 'local-files/open' && window.failFileOpen) throw new Error('File no longer exists');
  if (['browser/open', 'browser/open-external'].includes(path) && window.failBrowserOpen) throw new Error('Integrated browser unavailable');
  if (path === 'client-remote/network') {
    if (options.method === 'PUT') window.remoteEnabled = body.enabled;
    return { enabled: Boolean(window.remoteEnabled), available: true, endpoint: window.remoteEnabled ? 'https://computer.example.ts.net' : null };
  }
  if (path === 'client-remote/context') return { local_ui: !location.hostname.endsWith('.ts.net') && !window.remoteClient };
  if (path === 'client-remote') return { clients: [] };
  if (path === 'client-remote/pairings') return { pairing_uri: 'theharness://pair?v=1&endpoint=https%3A%2F%2Fcomputer.example.ts.net&pairing_id=test&secret=test', expires_at: new Date(Date.now() + 300000).toISOString() };
  if (path.startsWith('quota')) {
    window.quotaState ||= { quota_7d: { used_percent: 84, reset_at: 1800000000 },
      credits: [{ id: 'fake-reset', reset_type: 'codex_rate_limits', status: 'available', expires_at: '2099-10-22T20:27:34Z' }],
      operations: {}, exhausted_policy: 'block', exhausted: false };
    if (path === 'quota/policy') window.quotaState.exhausted_policy = body.exhausted_policy;
    if (path === 'quota/consume') {
      if (window.failQuotaConsume) throw new Error('Reset unavailable');
      window.quotaState.credits = [];
      window.quotaState.quota_7d.used_percent = 0;
      return { ...window.quotaState, operation: { status: 'confirmed' } };
    }
    return structuredClone(window.quotaState);
  }
  if (path === 'config') return { config: { model: 'test-model', realtime: { model: 'gpt-live-1-codex', voice: 'maple', delegation_ack_filler: true, max_initial_items: 50 } } };
  if (path === 'dictation/transcribe') {
    if (window.holdDictation) await new Promise(resolve => { window.releaseDictation = resolve; });
    if (window.failDictation) throw new Error('Transcription unavailable');
    return { text: 'Bonjour depuis la dictée.' };
  }
  if (path === 'plugins') return { plugins: [{ name: 'hosted_ui', running: true },
    ...(window.gmailSettings ? [{ name: 'gmail', running: true }] : []),
    { name: 'dictation', running: Boolean(window.dictationEnabled) },
    { name: 'realtime', running: true, binding_available: true, binding_enabled: Boolean(window.voiceEnabled) }] };
  if (path === 'status' && window.holdStatus) await new Promise(resolve => { window.releaseStatus = resolve; });
  if (path === 'status' && window.failStatus) throw new Error('agent status temporarily unavailable');
  if (path === 'status') return { foreground_active: false, foreground_pending: 0, server: { instance_id: localStorage.getItem('test-server-instance') || 'server-one', phase: window.serverPhase || 'ready' } };
  if (path.startsWith('session')) return { turns: [{ items: [...items, ...JSON.parse(localStorage.getItem('test-artifacts') || '[]')] }], has_more: true, next_before: 'older' };
  if (path.startsWith('agent/') && window.failSend) throw new Error('Send failed');
  return {};
}
const renderers = { weather: ({payload}) => <p>{payload.city} · {payload.temperature} °C</p>,
  broken: () => { throw new Error('Widget failed'); } };
createRoot(document.getElementById('root'), {onCaughtError: () => {}}).render(<AssistantApp request={request} artifactRenderers={renderers} />);
"""
    build = """
import { build } from 'esbuild';
import { readFile } from 'node:fs/promises';
await build({
  stdin: { contents: ENTRY, resolveDir: process.cwd(), loader: 'jsx' },
  bundle: true, outfile: OUTPUT, loader: { '.woff': 'dataurl', '.woff2': 'dataurl', '.ttf': 'dataurl' },
  plugins: [{ name: 'count-markdown', setup(build) {
    build.onLoad({ filter: /realtime-audio\\.js$/ }, () => ({
      contents: `export async function connectRealtimeAudio(transport, audio, disconnected) {
        await transport.startRealtime('test-offer');
        await transport.readyRealtime();
        window.disconnectVoice = disconnected;
        return { close() { window.closedVoicePeers = (window.closedVoicePeers || 0) + 1; } };
      }`,
    }));
    build.onLoad({ filter: /(Markdown|AssistantApp)\\.jsx$/ }, async ({ path }) => ({
      contents: (await readFile(path, 'utf8'))
        .replace('export function Markdown({ children }) {',
          'export function Markdown({ children }) { window.markdownRenders++;')
        .replace('  const [settingsOpen, setSettingsOpen] = useState(false);',
          '  window.assistantRenders++; const [settingsOpen, setSettingsOpen] = useState(false);'),
      loader: 'jsx',
    }));
  }}],
});
""".replace("ENTRY", json.dumps(entry)).replace("OUTPUT", json.dumps(str(output / "app.js")))
    subprocess.run(["node", "--input-type=module", "-e", build], cwd=ROOT, check=True, capture_output=True)
    from PIL import Image, ImageDraw
    image = Image.new("RGB", (640, 200), "#153b39")
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((30, 30, 610, 170), radius=16, fill="#23544f")
    draw.line([(55, 145), (150, 115), (250, 130), (365, 65), (480, 85), (585, 45)], fill="#a7e4d2", width=4)
    image.save(output / "artifact-fixture.png")
    return output


@pytest.fixture
def page(bundle, request, browser_runtime):
    errors = []
    preview_client = request.getfixturevalue("preview_client") if "preview_client" in request.fixturenames else False
    image_delay = request.getfixturevalue("image_delay") if "image_delay" in request.fixturenames else 0
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(locale="fr-FR")
        page.on("pageerror", lambda error: errors.append(str(error)))

        def respond(route):
            name = route.request.url.rsplit("/", 1)[-1]
            if name in {"app.js", "app.css"}:
                route.fulfill(path=str(bundle / name), content_type="text/javascript" if name.endswith("js") else "text/css")
            elif name == "artifact-fixture.png":
                if image_delay:
                    page.wait_for_timeout(image_delay)
                route.fulfill(path=str(bundle / name), content_type="image/png")
            elif name == "assistant.svg":
                route.fulfill(path=str(ROOT / "desktop/public/assistant.svg"), content_type="image/svg+xml")
            else:
                route.fulfill(body=('<meta name="framework-client-role" content="preview">' if preview_client else '') + '<div id="root"></div><link rel="stylesheet" href="/app.css"><script src="/app.js"></script>', content_type="text/html")

        page.route("**/*", respond)
        page.goto("https://harness.test/")
        page.wait_for_function("document.querySelectorAll('.message').length === 80 && !document.querySelector('textarea').disabled")
        # Font layout must settle before a test establishes its scroll position.
        page.evaluate("document.fonts.ready")
        try:
            yield page
        finally:
            browser.close()
    assert not errors

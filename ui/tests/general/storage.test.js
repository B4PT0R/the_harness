import test from "node:test";
import assert from "node:assert/strict";
import { getSessionStorage } from "../../src/storage.js";
import { initialServer, restoreServer } from "../../src/server-lifecycle.js";
import { voiceSession } from "../../src/voice.js";

for (const mode of ["available", "absent", "blocked"]) {
  test(`restart restoration and voice tolerate ${mode} sessionStorage`, async (t) => {
    const previous = Object.getOwnPropertyDescriptor(globalThis, "sessionStorage");
    t.after(() => {
      if (previous) Object.defineProperty(globalThis, "sessionStorage", previous);
      else delete globalThis.sessionStorage;
    });
    const pending = { phase: "restarting", instanceId: "old" };
    const values = new Map([["restart", JSON.stringify(pending)]]);
    const storage = {
      getItem: key => values.get(key),
      setItem: (key, value) => values.set(key, value),
      removeItem: key => values.delete(key),
    };
    if (mode === "absent") delete globalThis.sessionStorage;
    else Object.defineProperty(globalThis, "sessionStorage", { configurable: true, get() {
      if (mode === "blocked") throw new DOMException("Storage is disabled", "SecurityError");
      return storage;
    } });
    assert.equal(getSessionStorage(), mode === "available" ? storage : undefined);
    assert.deepEqual(restoreServer(getSessionStorage(), "restart"), mode === "available" ? pending : initialServer);
    const states = [];
    let closed = 0;
    const voice = voiceSession(async () => ({}), {}, state => states.push(state), assert.fail,
      async () => ({ close() { closed++; } }), { storage: getSessionStorage() });
    await voice.resume();
    assert.deepEqual(states, []); // Missing storage never implicitly starts voice.
    await voice.start();
    await voice.stop();
    await voice.dispose();
    assert.deepEqual(states, ["connecting", "live", "stopping", "idle"]);
    assert.equal(closed, 1);
    assert.equal(values.has("voice-session"), false);
  });
}

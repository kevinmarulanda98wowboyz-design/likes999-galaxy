import test from "node:test";
import assert from "node:assert/strict";

const store = new Map();
const events = [];
let listener = null;
const pending = { code: "garena-code-123", url: "gop100067://auth/?code=garena-code-123" };

globalThis.window = {
  Capacitor: {
    isNativePlatform: () => true,
    Plugins: {
      GriidLink: {
        getPending: async () => pending,
        addListener: async (event, callback) => {
          assert.equal(event, "ssoCode");
          listener = callback;
          return { remove: async () => undefined };
        }
      }
    }
  },
  localStorage: {
    getItem: (key) => (store.has(key) ? store.get(key) : null),
    setItem: (key, value) => store.set(key, String(value)),
    removeItem: (key) => store.delete(key)
  },
  setTimeout,
  dispatchEvent: (event) => {
    events.push(event);
    return true;
  }
};
globalThis.localStorage = globalThis.window.localStorage;
globalThis.CustomEvent = class CustomEvent {
  constructor(type, init = {}) {
    this.type = type;
    this.detail = init.detail;
  }
};

const { startNativeLinkListener, SSO_CODE_EVENT } = await import("../src/lib/nativeLink.ts");

test("el code nativo se guarda y se anuncia a Potenciar cuenta", async () => {
  startNativeLinkListener();
  await new Promise((resolve) => setTimeout(resolve, 20));
  assert.deepEqual(JSON.parse(store.get("sso:pending")).code, "garena-code-123");
  assert.equal(events[0].type, SSO_CODE_EVENT);
  assert.equal(events[0].detail.code, "garena-code-123");
  assert.equal(typeof listener, "function");
});

test("un code que llega con la app abierta también se aplica", () => {
  listener({ code: "second-code", url: "gop100067://auth/?code=second-code" });
  assert.deepEqual(JSON.parse(store.get("sso:pending")).code, "second-code");
  assert.equal(events.at(-1).detail.code, "second-code");
});

import test from "node:test";
import assert from "node:assert/strict";

const store = new Map();
const calls = [];
const nativeCalls = [];
const nativePlugin = {
  request: async (options) => {
    nativeCalls.push(options);
    if (nativeCalls.length === 1) {
      return {
        status: 200,
        headers: { "Content-Type": "application/json", "Set-Cookie": "sid=xyz; Path=/; HttpOnly; SameSite=Lax" },
        data: { ok: true, csrf: "abc", user: { media_url: "/static/uploads/a.jpg", avatar: "/v2/assets/stitch/oficial.png" } }
      };
    }
    return { status: 200, headers: { "Content-Type": "application/json" }, data: { ok: true } };
  }
};
globalThis.window = {
  Capacitor: { isNativePlatform: () => true, Plugins: { CapacitorHttp: nativePlugin } },
  localStorage: {
    getItem: (key) => (store.has(key) ? store.get(key) : null),
    setItem: (key, value) => store.set(key, String(value)),
    removeItem: (key) => store.delete(key)
  }
};
globalThis.fetch = async (url, options = {}) => {
  calls.push({ url, headers: Object.fromEntries((options.headers?.entries?.() ?? [])) });
  const body = calls.length === 1
    ? { ok: true, csrf: "abc", user: { media_url: "/static/uploads/a.jpg", avatar: "/v2/assets/stitch/oficial.png" } }
    : { ok: true };
  const headers = new Map([["content-type", "application/json"]]);
  if (calls.length === 1) headers.set("set-cookie", "sid=xyz; Path=/; HttpOnly; SameSite=Lax");
  return {
    ok: true,
    status: 200,
    headers: { get: (name) => headers.get(name.toLowerCase()) ?? null },
    json: async () => body
  };
};

const { apiRequest, NATIVE_APP, mergeCookie, publicUrl, resolveMedia, toBackendUrl, uploadAsset } = await import("../src/lib/api.ts");

test("API nativa: URL absoluta, cookies y media", async () => {
  const first = await apiRequest("/session");
  assert.equal(NATIVE_APP, true);
  assert.equal(nativeCalls[0].url, "https://griid.online/api/v1/v2/session");
  assert.equal(nativeCalls[0].method, "GET");
  assert.equal(first.user.media_url, "https://griid.online/static/uploads/a.jpg");
  assert.equal(first.user.avatar, "/assets/stitch/oficial.png");
  assert.equal(store.get("griid.native.cookies"), "sid=xyz");
  assert.equal(calls.length, 0, "en nativo no debe usarse fetch del WebView");
  await apiRequest("/session");
  assert.equal(nativeCalls[1].headers.Cookie, "sid=xyz");
  assert.equal(toBackendUrl("/static/x.mp4"), "https://griid.online/static/x.mp4");
  assert.equal(uploadAsset("/static/x.jpg"), "https://griid.online/static/x.jpg");
  assert.equal(toBackendUrl("https://cdn/x.jpg"), "https://cdn/x.jpg");
  assert.equal(resolveMedia("/v2/assets/stitch/oficial.png"), "/assets/stitch/oficial.png");
  assert.equal(uploadAsset("/v2/assets/stitch/oficial.png"), "/assets/stitch/oficial.png");
  assert.equal(resolveMedia("/assets/stitch/avatar-1-sm.jpg"), "/assets/stitch/avatar-1-sm.jpg");
  assert.equal(publicUrl("/r/ABC123"), "https://griid.online/v2/r/ABC123");
  assert.equal(publicUrl("/p/7"), "https://griid.online/v2/p/7");
});

test("JSON viaja como texto y la cookie se acumula", async () => {
  await apiRequest("/auth/login", { method: "POST", body: JSON.stringify({ email: "a@b.c", password: "x" }) });
  const last = nativeCalls[nativeCalls.length - 1];
  assert.equal(last.method, "POST");
  assert.equal(last.data, JSON.stringify({ email: "a@b.c", password: "x" }));
  assert.equal(last.headers["content-type"] ?? last.headers["Content-Type"], "application/json");
  assert.equal(mergeCookie("sid=1; theme=dark", "sid=2; Path=/"), "sid=2; theme=dark");
  assert.equal(mergeCookie("", null), "");
});

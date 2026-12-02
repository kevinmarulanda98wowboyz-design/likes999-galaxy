import test from "node:test";
import assert from "node:assert/strict";
import {
  formatDuration,
  mergePages,
  PAGE_SIZE,
  permissionFromPlatform,
  selectionOrder,
  sortRecent,
  toggleSelection
} from "../src/features/stories/media/paging.ts";
import { nativeBridgeAvailable, createNativeProvider } from "../src/features/stories/media/nativeProvider.ts";

const item = (id, modified, kind = "image") => ({
  id, kind, uri: `content://m/${id}`, thumbUri: `content://m/${id}/thumb`,
  name: `${id}.jpg`, modified, seconds: kind === "video" ? 12 : null, album: "Camera", width: 1080, height: 1920
});

test("sortRecent deja lo más nuevo primero y es estable", () => {
  const sorted = sortRecent([item("a", 10), item("b", 30), item("c", 30)]);
  assert.deepEqual(sorted.map((entry) => entry.id), ["b", "c", "a"]);
});

test("mergePages no duplica al paginar", () => {
  const merged = mergePages([item("a", 3), item("b", 2)], [item("b", 2), item("c", 1)]);
  assert.deepEqual(merged.map((entry) => entry.id), ["a", "b", "c"]);
});

test("formatDuration solo con segundos reales", () => {
  assert.equal(formatDuration(75), "1:15");
  assert.equal(formatDuration(6), "0:06");
  assert.equal(formatDuration(null), "");
  assert.equal(formatDuration(-3), "");
});

test("toggleSelection conserva el orden y respeta el tope", () => {
  let selected = [];
  selected = toggleSelection(selected, "x", 2);
  selected = toggleSelection(selected, "y", 2);
  selected = toggleSelection(selected, "z", 2);
  assert.deepEqual(selected, ["x", "y"]);
  assert.equal(selectionOrder(selected, "y"), 2);
  assert.equal(selectionOrder(selected, "z"), 0);
  assert.deepEqual(toggleSelection(selected, "x", 2), ["y"]);
});

test("permissionFromPlatform distingue total, parcial y denegado", () => {
  assert.equal(permissionFromPlatform("granted"), "granted");
  assert.equal(permissionFromPlatform("limited"), "partial");
  assert.equal(permissionFromPlatform("partial_access"), "partial");
  assert.equal(permissionFromPlatform("denied"), "denied");
  assert.equal(permissionFromPlatform("restricted"), "denied");
  assert.equal(permissionFromPlatform(undefined), "unsupported");
});

test("sin app nativa no se declara galería disponible", () => {
  globalThis.window = { Capacitor: {} };
  assert.equal(nativeBridgeAvailable(), false);
  assert.equal(createNativeProvider().capabilities().browse, false);
  delete globalThis.window;
});

test("con el plugin presente el proveedor nativo pagina y ordena", async () => {
  const calls = [];
  const pages = {
    "": { items: [item("a", 5), item("b", 9, "video")], cursor: "id:2", hasMore: true },
    "id:2": { items: [item("c", 7)], cursor: null, hasMore: false }
  };
  globalThis.window = {
    Capacitor: {
      isNativePlatform: () => true,
      Plugins: {
        GriidMedia: {
          permission: async () => ({ state: "limited" }),
          requestPermission: async () => ({ state: "granted" }),
          albums: async () => ({ albums: [{ id: "Camera", name: "Camera", count: 3 }] }),
          list: async (options) => { calls.push(options); return pages[options.cursor ?? ""]; },
          getFile: async ({ id }) => ({ base64: Buffer.from("hola").toString("base64"), mime: "image/jpeg", name: `${id}.jpg` }),
          release: async () => {}
        }
      }
    }
  };
  const provider = createNativeProvider();
  assert.deepEqual(provider.capabilities(), { browse: true, albums: true, thumbnails: true, liveUpdates: true });
  assert.equal(await provider.permission(), "partial");
  assert.equal(await provider.requestPermission(), "granted");
  assert.deepEqual(await provider.albums(), [{ id: "Camera", name: "Camera", count: 3 }]);
  const first = await provider.list({ limit: PAGE_SIZE });
  assert.deepEqual(first.items.map((entry) => entry.id), ["b", "a"]);
  assert.equal(first.hasMore, true);
  assert.equal(first.items[0].seconds, 12);
  const second = await provider.list({ cursor: first.cursor, albumId: "Camera" });
  assert.deepEqual(second.items.map((entry) => entry.id), ["c"]);
  assert.equal(second.hasMore, false);
  assert.deepEqual(calls[1], { albumId: "Camera", cursor: "id:2", limit: undefined });
  const file = await provider.toFile(first.items[0]);
  assert.equal(await file.text(), "hola");
  delete globalThis.window;
});

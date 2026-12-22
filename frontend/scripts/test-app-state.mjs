import test from "node:test";
import assert from "node:assert/strict";

import {
  consumeScrollRestore,
  isRestorableRoute,
  readLastRoute,
  readRouteScroll,
  rememberLastRoute,
  rememberRouteScroll,
  requestScrollRestore,
  routePath
} from "../src/lib/routeMemory.ts";
import { forgetOpenStory, readOpenStory, rememberOpenStory } from "../src/lib/storySession.ts";

function fakeLocalStorage() {
  const values = new Map();
  return {
    getItem(key) {
      return values.has(key) ? values.get(key) : null;
    },
    setItem(key, value) {
      values.set(key, String(value));
    },
    removeItem(key) {
      values.delete(key);
    }
  };
}

function withWindowStorage(run) {
  const previousWindow = globalThis.window;
  globalThis.window = { localStorage: fakeLocalStorage() };
  try {
    run();
  } finally {
    if (previousWindow === undefined) delete globalThis.window;
    else globalThis.window = previousWindow;
  }
}

test("routePath normaliza y rechaza rutas no locales", () => {
  assert.equal(routePath("/u/1", "?tab=posts", "#top"), "/u/1?tab=posts#top");
  assert.equal(routePath("https://evil.test"), "");
  assert.equal(routePath("//evil.test"), "");
  assert.equal(routePath(""), "");
});

test("no se restauran pantallas de autenticación ni enlaces temporales", () => {
  assert.equal(isRestorableRoute("/u/1"), true);
  assert.equal(isRestorableRoute("/u/1?tab=posts"), true);
  assert.equal(isRestorableRoute("/entrar"), false);
  assert.equal(isRestorableRoute("/entrar?next=%2Fu%2F1"), false);
  assert.equal(isRestorableRoute("/recuperar/nueva"), false);
  assert.equal(isRestorableRoute("/r/abc"), false);
  assert.equal(isRestorableRoute("/login-tactico"), false);
});

test("recuerda la última ruta y expira después de 30 días", () => withWindowStorage(() => {
  rememberLastRoute("/u/7?tab=posts");
  assert.equal(readLastRoute(), "/u/7?tab=posts");
  assert.equal(readLastRoute(Date.now() + 31 * 24 * 60 * 60 * 1000), null);
}));

test("recuerda el scroll por ruta y lo normaliza", () => withWindowStorage(() => {
  rememberRouteScroll("/", 640);
  assert.equal(readRouteScroll("/"), 640);
  rememberRouteScroll("/", -20);
  assert.equal(readRouteScroll("/"), 0);
  rememberRouteScroll("/u/2", 120);
  assert.equal(readRouteScroll("/u/2"), 120);
  assert.equal(readRouteScroll("/u/3"), 0);
}));

test("el scroll pendiente se consume una sola vez", () => {
  requestScrollRestore("/u/9");
  assert.equal(consumeScrollRestore("/u/8"), false);
  assert.equal(consumeScrollRestore("/u/9"), true);
  assert.equal(consumeScrollRestore("/u/9"), false);
});

test("recuerda la historia abierta y la olvida al cerrar", () => withWindowStorage(() => {
  rememberOpenStory(12, 34);
  assert.deepEqual(readOpenStory(), { authorId: 12, storyId: 34 });
  forgetOpenStory();
  assert.equal(readOpenStory(), null);
}));

test("la historia abierta caduca a los 10 minutos", () => withWindowStorage(() => {
  rememberOpenStory(12, 34);
  assert.equal(readOpenStory(Date.now() + 11 * 60 * 1000), null);
}));

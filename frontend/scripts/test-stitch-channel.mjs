import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import {
  isAllowedFrameEvent,
  isFrameSrcdoc,
  isMessageRecord,
} from "../src/components/stitchChannel.ts";

const PAGE_ORIGIN = "https://griid.online";

function frameWith(href, extra = {}) {
  return {
    contentWindow: { location: { href }, ...extra },
  };
}

function eventWith(source, origin) {
  return { source, origin };
}

test("acepta solo el iframe y el origen autorizados", () => {
  const frame = frameWith("about:srcdoc");
  assert.equal(isAllowedFrameEvent(eventWith(frame.contentWindow, "null"), frame, PAGE_ORIGIN), true);
  assert.equal(isAllowedFrameEvent(eventWith(frame.contentWindow, PAGE_ORIGIN), frame, PAGE_ORIGIN), true);
});

test("rechaza mensajes de una ventana externa", () => {
  const frame = frameWith("about:srcdoc");
  assert.equal(isAllowedFrameEvent(eventWith({}, "null"), frame, PAGE_ORIGIN), false);
  assert.equal(isAllowedFrameEvent(eventWith({}, PAGE_ORIGIN), frame, PAGE_ORIGIN), false);
});

test("rechaza un origen externo aunque la ventana sea el iframe", () => {
  const frame = frameWith("about:srcdoc");
  assert.equal(isAllowedFrameEvent(eventWith(frame.contentWindow, "https://evil.example"), frame, PAGE_ORIGIN), false);
  assert.equal(isAllowedFrameEvent(eventWith(frame.contentWindow, ""), frame, PAGE_ORIGIN), false);
});

test("rechaza el iframe después de navegar fuera de about:srcdoc", () => {
  const frame = frameWith("https://evil.example/");
  assert.equal(isFrameSrcdoc(frame), false);
  assert.equal(isAllowedFrameEvent(eventWith(frame.contentWindow, PAGE_ORIGIN), frame, PAGE_ORIGIN), false);
});

test("rechaza payloads que no son objetos de mensaje", () => {
  assert.equal(isMessageRecord(null), false);
  assert.equal(isMessageRecord("stitch:user"), false);
  assert.equal(isMessageRecord([]), false);
  assert.equal(isMessageRecord({ type: "stitch:user" }), true);
});

test("el bridge usa MessageChannel, no un listener global de mensajes", () => {
  const bridge = readFileSync(new URL("../public/assets/stitch/bridge.js", import.meta.url), "utf8");
  const frame = readFileSync(new URL("../src/components/StitchFrame.tsx", import.meta.url), "utf8");
  assert.match(bridge, /new MessageChannel\(\)/);
  assert.match(bridge, /parentPort/);
  assert.match(bridge, /pendingMessages/);
  assert.match(bridge, /setupParentPort\(\)/);
  assert.match(bridge, /channel-error/);
  assert.doesNotMatch(bridge, /window\.addEventListener\("message"/);
  assert.match(frame, /framePortRef/);
  assert.match(frame, /stitch:channel/);
  assert.match(frame, /port\.onmessage/);
  assert.doesNotMatch(bridge, /postMessage\([^)]*,\s*"\*"/);
  assert.doesNotMatch(frame, /postMessage\([^)]*,\s*"\*"/);
});

test("el canal se cierra al desmontar o reemplazar el iframe", () => {
  const bridge = readFileSync(new URL("../public/assets/stitch/bridge.js", import.meta.url), "utf8");
  const frame = readFileSync(new URL("../src/components/StitchFrame.tsx", import.meta.url), "utf8");
  assert.match(bridge, /beforeunload/);
  assert.match(bridge, /parentPort\.close\(\)/);
  assert.match(frame, /framePortRef\.current\?\.close\(\)/);
  assert.match(frame, /framePortRef\.current = null/);
});

test("un error de inicialización se informa sin usar comodín", () => {
  const bridge = readFileSync(new URL("../public/assets/stitch/bridge.js", import.meta.url), "utf8");
  const frame = readFileSync(new URL("../src/components/StitchFrame.tsx", import.meta.url), "utf8");
  assert.match(bridge, /stitch:channel-error/);
  assert.match(frame, /stitch:channel-error/);
  assert.doesNotMatch(bridge, /return "\*"/);
});

test("notificaciones carga su HTML desde el bundle, sin fetch en runtime", () => {
  const frame = readFileSync(new URL("../src/components/StitchFrame.tsx", import.meta.url), "utf8");
  assert.match(frame, /import notificacionesHtml from "\.\.\/stitch\/notificaciones\.html\?raw"/);
  assert.match(frame, /notificaciones: notificacionesHtml/);
  assert.match(frame, /EAGER_STITCH\[page\]/);
  assert.doesNotMatch(frame, /fetch\([^)]*\.html/);
});

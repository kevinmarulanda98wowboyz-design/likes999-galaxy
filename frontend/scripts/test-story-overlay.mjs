import test from "node:test";
import assert from "node:assert/strict";
import {
  addSticker,
  addText,
  MAX_OVERLAYS,
  MIN_SIZE,
  MAX_SIZE,
  moveOverlay,
  normalizeLink,
  normalizeMention,
  paintOrder,
  raiseOverlay,
  removeOverlay,
  updateOverlay,
  wrapLines
} from "../src/features/stories/storyOverlay.ts";

test("addText crea un elemento centrado y editable", () => {
  const items = addText([], "  Booyah   hoy  ");
  assert.equal(items.length, 1);
  assert.equal(items[0].text, "Booyah hoy");
  assert.equal(items[0].kind, "text");
  assert.equal(items[0].x, 0.5);
  assert.equal(items[0].z, 1);
});

test("addText ignora vacíos y respeta el tope", () => {
  assert.deepEqual(addText([], "   "), []);
  let items = [];
  for (let i = 0; i < MAX_OVERLAYS + 3; i += 1) items = addText(items, `t${i}`);
  assert.equal(items.length, MAX_OVERLAYS);
});

test("moveOverlay mantiene el elemento dentro del lienzo", () => {
  const [item] = addText([], "hola");
  const moved = moveOverlay([item], item.id, 1.4, -0.3);
  assert.equal(moved[0].x, 0.95);
  assert.equal(moved[0].y, 0.05);
  assert.equal(moved[0].size, item.size);
});

test("updateOverlay acota el tamaño al rango del editor", () => {
  const [item] = addSticker([], "🔥");
  const tiny = updateOverlay([item], item.id, { size: -1 });
  const huge = updateOverlay([item], item.id, { size: 9 });
  assert.equal(tiny[0].size, MIN_SIZE);
  assert.equal(huge[0].size, MAX_SIZE);
});

test("raiseOverlay reordena el pintado sin perder elementos", () => {
  let items = addText([], "uno");
  items = addText(items, "dos");
  const [first, second] = items;
  const front = raiseOverlay(items, first.id, "front");
  assert.equal(front[front.length - 1].id, first.id);
  const back = raiseOverlay(front, second.id, "back");
  assert.equal(paintOrder(back)[0].id, second.id);
  assert.equal(back.length, 2);
});

test("removeOverlay elimina solo el elemento pedido", () => {
  let items = addText([], "uno");
  items = addText(items, "dos");
  const remaining = removeOverlay(items, items[0].id);
  assert.equal(remaining.length, 1);
  assert.equal(remaining[0].text, "dos");
});

test("normalizeLink solo acepta http(s)", () => {
  assert.equal(normalizeLink("https://griid.online/torneo"), "https://griid.online/torneo");
  assert.equal(normalizeLink("http://example.com"), "http://example.com");
  assert.equal(normalizeLink("javascript:alert(1)"), null);
  assert.equal(normalizeLink("griid.online"), null);
  assert.equal(normalizeLink("   "), null);
});

test("normalizeMention valida el formato de usuario", () => {
  assert.equal(normalizeMention("@kevin_999"), "@kevin_999");
  assert.equal(normalizeMention("kevin999"), "@kevin999");
  assert.equal(normalizeMention("@a"), null);
  assert.equal(normalizeMention("@con espacio"), null);
});

test("wrapLines corta por palabras sin perder texto", () => {
  const lines = wrapLines("una historia con varias palabras", 12);
  assert.ok(lines.length >= 2);
  assert.equal(lines.join(" "), "una historia con varias palabras");
});

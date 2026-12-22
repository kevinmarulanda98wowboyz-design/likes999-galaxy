import test from "node:test";
import assert from "node:assert/strict";
import {
  SWIPE_DISMISS_THRESHOLD,
  swipeDismissDrag,
  swipeDismissOut
} from "../src/lib/swipeDismissMath.ts";

test("el umbral de descarte es horizontal y corto", () => {
  assert.equal(SWIPE_DISMISS_THRESHOLD, 90);
});

test("el arrastre desvanece, encoge y difumina como las historias", () => {
  const idle = swipeDismissDrag(0, 400);
  assert.equal(idle.opacity, 1);
  assert.equal(idle.scale, 1);
  assert.equal(idle.blur, 0);

  const half = swipeDismissDrag(90, 400);
  assert.ok(half.opacity < 0.55 && half.opacity > 0.4);
  assert.ok(half.scale < 0.95 && half.scale > 0.88);
  assert.ok(half.blur > 5 && half.blur < 7);

  const far = swipeDismissDrag(2000, 400);
  assert.ok(Math.abs(far.opacity - 0.18) < 1e-9);
  assert.equal(far.scale, 0.86);
  assert.equal(far.blur, 10);
});

test("el descarte sale hacia el lado del gesto y termina transparente", () => {
  const left = swipeDismissOut(-1, 390);
  const right = swipeDismissOut(1, 390);
  assert.equal(left.opacity, 0);
  assert.equal(right.opacity, 0);
  assert.ok(left.x <= -390);
  assert.ok(right.x >= 390);
});

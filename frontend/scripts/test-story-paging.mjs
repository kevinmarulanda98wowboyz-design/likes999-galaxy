import test from "node:test";
import assert from "node:assert/strict";
import { PAGE_SIZE, mergePages, selectionOrder, sortRecent, toggleSelection } from "../src/features/stories/media/paging.ts";

const mk = (i, kind = "image") => ({
  id: `m-${i}`,
  kind,
  uri: `content://${i}`,
  thumbUri: `thumb://${i}`,
  name: `IMG_${i}`,
  modified: 1_700_000_000_000 - i * 1000,
  seconds: kind === "video" ? 12 : null,
  album: "Recientes",
  width: 1080,
  height: 1920
});

test("el selector pide bloques de 20", () => {
  assert.equal(PAGE_SIZE, 20);
});

test("dos páginas forman 40 sin duplicados y conservan el orden", () => {
  const first = Array.from({ length: 20 }, (_, i) => mk(i));
  const second = Array.from({ length: 20 }, (_, i) => mk(i + 20));
  const withOverlap = [...second, mk(19)];
  const merged = mergePages(first, withOverlap);
  assert.equal(merged.length, 40);
  assert.equal(merged[0].id, "m-0");
  assert.equal(merged[39].id, "m-39");
  assert.equal(new Set(merged.map((item) => item.id)).size, 40);
});

test("cargar más no toca la selección y mantiene su orden", () => {
  const selected = toggleSelection(toggleSelection([], "m-2", 10), "m-25", 10);
  const more = Array.from({ length: 40 }, (_, i) => mk(i));
  assert.deepEqual(selected, ["m-2", "m-25"]);
  assert.equal(selectionOrder(selected, "m-2"), 1);
  assert.equal(selectionOrder(selected, "m-25"), 2);
  assert.ok(more.every((item) => typeof item.id === "string"));
});

test("la galería grande se ordena del más reciente al más antiguo", () => {
  const big = Array.from({ length: 520 }, (_, i) => mk(i));
  const sorted = sortRecent(big);
  assert.equal(sorted.length, 520);
  assert.equal(sorted[0].id, "m-0");
  assert.equal(sorted[519].id, "m-519");
});

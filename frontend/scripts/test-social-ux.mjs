import test from "node:test";
import assert from "node:assert/strict";

import {
  applyServerReaction,
  normalizeBreakdown,
  optimisticReaction,
  reactionViewFromPost,
  summaryBreakdown
} from "../src/components/social/reactionState.ts";
import { FACEBOOK_REACTIONS, reactionFor } from "../src/components/social/reactions.ts";
import { uniqueById } from "../src/lib/collections.ts";
import { nextNavVisibility } from "../src/design-system/components/navigation/smartNav.ts";
import { buildThreads, commentPage } from "../src/features/social/commentThreads.ts";

const like = { key: "like", label: "Me gusta", emoji: "old", tone: "#2D8CFF", count: 1 };
const love = { key: "love", label: "Me encanta", emoji: "old", tone: "#F2536D", count: 2 };

test("reaction breakdown keeps one row per key", () => {
  const normalized = normalizeBreakdown([like, { ...like, count: 3 }, love, { ...love, count: 2 }]);
  assert.deepEqual(normalized.map((item) => [item.key, item.count]), [["like", 3], ["love", 2]]);
});

test("reaction view starts from the server post and normalizes duplicates", () => {
  const view = reactionViewFromPost({ my_reaction: "love", likes: 4, reactions: [like, like, love] });
  assert.equal(view.reaction, "love");
  assert.equal(view.likes, 4);
  assert.deepEqual(view.breakdown.map((item) => item.key), ["like", "love"]);
});

test("optimistic reaction adds, changes and removes without changing the total on change", () => {
  const initial = { reaction: "", likes: 2, breakdown: [like, love] };
  const added = optimisticReaction(initial, "love", { label: "Me encanta", tone: "#F2536D" });
  assert.equal(added.reaction, "love");
  assert.equal(added.likes, 3);
  assert.deepEqual(added.breakdown.map((item) => [item.key, item.count]), [["like", 1], ["love", 3]]);

  const changed = optimisticReaction(added, "like", { label: "Me gusta", tone: "#2D8CFF" });
  assert.equal(changed.reaction, "like");
  assert.equal(changed.likes, 3);
  assert.deepEqual(changed.breakdown.map((item) => [item.key, item.count]), [["like", 2], ["love", 2]]);

  const removed = optimisticReaction(changed, "");
  assert.equal(removed.reaction, "");
  assert.equal(removed.likes, 2);
  assert.deepEqual(removed.breakdown.map((item) => [item.key, item.count]), [["like", 1], ["love", 2]]);
});

test("server reconciliation replaces the optimistic view and deduplicates the breakdown", () => {
  const view = { reaction: "like", likes: 1, breakdown: [like] };
  const next = applyServerReaction(view, {
    reaction: "care",
    likes: 2,
    breakdown: [love, love, { ...like, count: 2 }]
  });
  assert.equal(next.reaction, "care");
  assert.equal(next.likes, 2);
  assert.deepEqual(next.breakdown.map((item) => [item.key, item.count]), [["love", 2], ["like", 2]]);
});

test("the action bar owns the selected reaction; summary does not repeat it", () => {
  const view = { reaction: "like", likes: 3, breakdown: [like, love] };
  assert.deepEqual(summaryBreakdown(view).map((item) => item.key), ["love"]);
});

test("catalog exposes the requested reactions and keeps legacy keys resolvable", () => {
  assert.deepEqual(FACEBOOK_REACTIONS.map((item) => item.label), [
    "Me gusta",
    "Me encanta",
    "Me importa",
    "Me divierte",
    "Me asombra",
    "Me entristece",
    "Me enfada"
  ]);
  assert.equal(reactionFor("care")?.tone, "#F7B267");
  assert.equal(reactionFor("fire")?.legacy, true);
});

test("feed/comment collections drop duplicate server ids", () => {
  const rows = [{ id: 1, body: "a" }, { id: 2, body: "b" }, { id: 1, body: "stale" }];
  assert.deepEqual(uniqueById(rows).map((item) => item.body), ["a", "b"]);
});

test("smart nav hides on downward scroll and returns on upward scroll", () => {
  assert.equal(nextNavVisibility(false, 100, 140), true);
  assert.equal(nextNavVisibility(true, 140, 100), false);
  assert.equal(nextNavVisibility(true, 100, 40), false);
});

test("smart nav ignores noise and always returns at the top", () => {
  assert.equal(nextNavVisibility(true, 100, 104), true);
  assert.equal(nextNavVisibility(false, 100, 96), false);
  assert.equal(nextNavVisibility(true, 30, 5), false);
});

test("comment threads attach replies and paginate progressively", () => {
  const comment = (id, name, body) => ({
    id,
    body,
    created_at: "2026-11-22T00:00:00Z",
    author: { id, display_name: name, handle: name.toLowerCase() }
  });
  const items = [
    comment(1, "Ana", "Hola"),
    comment(2, "Luis", "@Ana respuesta"),
    comment(3, "Ana", "Otra raíz"),
    comment(4, "Luis", "@Ana segunda")
  ];
  const built = buildThreads(items);
  assert.equal(built.threads.length, 2);
  assert.deepEqual(built.threads[0].replies.map((item) => item.id), [2]);
  assert.deepEqual(built.threads[1].replies.map((item) => item.id), [4]);
  assert.deepEqual(built.orphanReplies, []);
  assert.equal(renderedCommentCount(built), items.length);
  assert.equal(new Set(renderedCommentIds(built)).size, items.length);

  const first = commentPage(built.threads, built.orphanReplies, 1);
  assert.equal(first.threads.length, 1);
  assert.equal(first.remaining, 1);
  const second = commentPage(built.threads, built.orphanReplies, 2);
  assert.equal(second.threads.length, 2);
  assert.equal(second.remaining, 0);
});

test("same-author roots never share a reply", () => {
  const comment = (id, name, body) => ({
    id,
    body,
    created_at: "2026-11-22T00:00:00Z",
    author: { id, display_name: name, handle: name.toLowerCase() }
  });
  const items = [
    comment(1, "Ana", "Primera raíz"),
    comment(2, "Luis", "@Ana respuesta única"),
    comment(3, "Ana", "Segunda raíz")
  ];
  const built = buildThreads(items);
  assert.equal(built.threads.length, 2);
  assert.deepEqual(built.threads[0].replies.map((item) => item.id), [2]);
  assert.deepEqual(built.threads[1].replies, []);
  assert.deepEqual(built.orphanReplies, []);
  assert.equal(renderedCommentCount(built), items.length);
});

test("multiple roots, replies and orphan replies keep unique counts", () => {
  const comment = (id, name, body) => ({
    id,
    body,
    created_at: "2026-11-22T00:00:00Z",
    author: { id, display_name: name, handle: name.toLowerCase() }
  });
  const items = [
    comment(1, "Ana", "Raíz uno"),
    comment(2, "Luis", "@Ana respuesta uno"),
    comment(3, "Ana", "Raíz dos"),
    comment(4, "Luis", "@Ana respuesta dos"),
    comment(5, "Ana", "Raíz tres"),
    comment(6, "Luis", "@Ana respuesta tres"),
    comment(7, "Luis", "@Nadie respuesta huérfana")
  ];
  const built = buildThreads(items);
  assert.deepEqual(built.threads.map(({ replies }) => replies.map((item) => item.id)), [[2], [4], [6]]);
  assert.deepEqual(built.orphanReplies.map((item) => item.id), [7]);
  assert.equal(renderedCommentCount(built), items.length);
  assert.equal(new Set(renderedCommentIds(built)).size, items.length);
  const page = commentPage(built.threads, built.orphanReplies, 2);
  assert.equal(page.remaining, 2);
});

function renderedCommentCount({ threads, orphanReplies }) {
  return threads.reduce((total, thread) => total + 1 + thread.replies.length, 0) + orphanReplies.length;
}

function renderedCommentIds({ threads, orphanReplies }) {
  return [
    ...threads.flatMap((thread) => [thread.root.id, ...thread.replies.map((item) => item.id)]),
    ...orphanReplies.map((item) => item.id)
  ];
}

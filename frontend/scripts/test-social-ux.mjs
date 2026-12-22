import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import {
  applyServerReaction,
  normalizeBreakdown,
  optimisticReaction,
  reactionViewFromPost
} from "../src/components/social/reactionState.ts";
import { uniqueById } from "../src/lib/collections.ts";
import { nextNavVisibility } from "../src/design-system/components/navigation/smartNav.ts";
import { buildThreads, commentPage } from "../src/features/social/commentThreads.ts";
import { groupStories } from "../src/components/social/storyGroups.ts";
import { onlineOnlyPeople } from "../src/components/social/storyOnline.ts";
import { feedTimeLabel } from "../src/components/social/postTime.ts";
import { followLabel, followingIdsAfter } from "../src/components/social/followButtonState.ts";
import { isStoryViewerInteractiveTarget, storyViewerDrag, storyViewerSwipe } from "../src/components/social/storyViewerKeys.ts";
import {
  addFiles,
  canAddMore,
  MAX_PHOTOS,
  moveTo,
  orderedIds,
  removeAt,
  setCover
} from "../src/features/create/gallery.ts";

const like = { key: "like", label: "Me gusta", emoji: "old", tone: "#2D8CFF", count: 1 };
const love = { key: "love", label: "Me encanta", emoji: "old", tone: "#F2536D", count: 2 };

test("feed time is compact like Facebook", () => {
  const now = new Date(2026, 11, 13, 12, 0, 0).getTime();
  assert.equal(feedTimeLabel("2026-12-13T11:40:00", now), "20m");
  assert.equal(feedTimeLabel("2026-12-13T02:00:00", now), "10h");
  assert.equal(feedTimeLabel("2026-12-12T11:00:00", now), "1d");
  assert.equal(feedTimeLabel("2026-12-07T12:00:00", now), "6d");
  assert.equal(feedTimeLabel("2026-12-06T12:00:00", now), "6 dic");
  assert.equal(feedTimeLabel("2026-11-16T12:00:00", now), "16 nov");
  assert.equal(feedTimeLabel("2025-11-16T12:00:00", now), "16 nov 2025");
  assert.equal(feedTimeLabel("2026-12-13T12:00:01", now), "Ahora");
});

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

test("legacy reactions remain compatible and count as a liked post", () => {
  const view = reactionViewFromPost({ my_reaction: "love", likes: 4, reactions: [love] });
  assert.equal(Boolean(view.reaction), true);
  assert.equal(view.likes, 4);
  const removed = optimisticReaction(view, "");
  assert.equal(Boolean(removed.reaction), false);
  assert.equal(removed.likes, 3);
  assert.deepEqual(removed.breakdown.map((item) => [item.key, item.count]), [["love", 1]]);
});

test("follow button labels match Facebook and update the shared id list", () => {
  assert.equal(followLabel(false), "Seguir");
  assert.equal(followLabel(true), "Dejar de seguir");
  const initial = { items: [2, 4] };
  assert.deepEqual(followingIdsAfter(initial, 7, true).items, [2, 4, 7]);
  assert.deepEqual(followingIdsAfter(initial, 2, false).items, [4]);
  assert.deepEqual(followingIdsAfter(undefined, 9, true).items, [9]);
});

test("feed/comment collections drop duplicate server ids", () => {
  const rows = [{ id: 1, body: "a" }, { id: 2, body: "b" }, { id: 1, body: "stale" }];
  assert.deepEqual(uniqueById(rows).map((item) => item.body), ["a", "b"]);
});

test("top header stays in normal flow and never hides on scroll", () => {
  const css = readFileSync(new URL("../src/design-system/components/navigation/navigation.module.css", import.meta.url), "utf8");
  assert.match(css, /\.header\s*\{[^}]*position:\s*relative/s);
  assert.doesNotMatch(css, /\.header\[data-hidden\]/);
  assert.doesNotMatch(css, /\.headerFixed/);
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

function storyAuthor(id, name) {
  return {
    id,
    display_name: name,
    handle: name.toLowerCase(),
    avatar: "",
    is_verified: false,
    followers_count: 0,
    following_count: 0,
    likes_received_count: 0
  };
}

function story(id, author, createdAt, viewed = false, mediaUrl = "") {
  return {
    id,
    body: `Historia ${id}`,
    media_url: mediaUrl,
    created_at: createdAt,
    expires_at: "2026-11-30T00:00:00Z",
    viewed,
    author
  };
}

test("stories group by author with newest first and real media preview", () => {
  const ana = storyAuthor(1, "Ana");
  const luis = storyAuthor(2, "Luis");
  const groups = groupStories([
    story(1, ana, "2026-11-29T10:00:00Z", false, "/static/uploads/a.jpg"),
    story(2, luis, "2026-11-29T12:00:00Z", true, "/static/uploads/l.jpg"),
    story(3, ana, "2026-11-29T14:00:00Z", true, "/static/uploads/a2.jpg")
  ]);

  assert.deepEqual(groups.map((group) => group.author.id), [1, 2]);
  assert.deepEqual(groups[0].stories.map((item) => item.id), [3, 1]);
  assert.equal(groups[0].preview, "/static/uploads/a2.jpg");
  assert.equal(groups[0].viewed, false);
  assert.equal(groups[0].unviewed, 1);
  assert.equal(groups[1].viewed, true);
  assert.equal(groups[1].unviewed, 0);
});

test("stories grouping keeps one bubble per author and handles empty input", () => {
  const ana = storyAuthor(7, "Nova");
  const groups = groupStories([
    story(10, ana, "2026-11-29T09:00:00Z"),
    story(11, ana, "2026-11-29T09:30:00Z")
  ]);
  assert.equal(groups.length, 1);
  assert.equal(groups[0].stories.length, 2);
  assert.equal(groups[0].preview, "");
  assert.deepEqual(groupStories([]), []);
});

test("online people fill the story rail without duplicating story authors", () => {
  const ana = storyAuthor(1, "Ana");
  const luis = storyAuthor(2, "Luis");
  const nova = storyAuthor(3, "Nova");
  const online = onlineOnlyPeople(
    [story(1, ana, "2026-11-29T10:00:00Z")],
    [ana, luis, nova],
    99
  );
  assert.deepEqual(online.map((person) => person.id), [2, 3]);
  assert.deepEqual(onlineOnlyPeople([], [ana, luis], 2).map((person) => person.id), [1]);
});

test("story viewer leaves Space to focused controls", () => {
  assert.equal(isStoryViewerInteractiveTarget({ closest: () => ({}) }), true);
  assert.equal(isStoryViewerInteractiveTarget({ closest: () => null }), false);
  assert.equal(isStoryViewerInteractiveTarget(null), false);
});

test("story viewer dismisses with a vertical swipe in either direction", () => {
  assert.equal(storyViewerSwipe(0, 120), "close");
  assert.equal(storyViewerSwipe(0, -120), "close");
  assert.equal(storyViewerSwipe(-90, 10), "next");
  assert.equal(storyViewerSwipe(90, 10), "previous");
  assert.equal(storyViewerSwipe(20, 40), null);
});

test("la caja de respuesta no tiene borde ni fondo claro", () => {
  const css = readFileSync(new URL("../src/components/social/StoryViewer.module.css", import.meta.url), "utf8");
  const reply = css.match(/\.replyDock\s*\{([^}]*)\}/)?.[1] ?? "";
  assert.match(reply, /border:\s*0;/);
  assert.doesNotMatch(reply, /border:\s*1px/);
  assert.match(reply, /background:\s*rgba\(8, 9, 11/);

  const viewer = css.match(/\.viewer\s*\{([^}]*)\}/)?.[1] ?? "";
  assert.match(viewer, /background:\s*#08090b/);
  assert.match(viewer, /touch-action:\s*none/);
});

test("el arrastre vertical encoge, desvanece y difumina la historia", () => {
  const rest = storyViewerDrag(0, 800);
  assert.equal(rest.opacity, 1);
  assert.equal(rest.scale, 1);
  assert.equal(rest.blur, 0);

  const down = storyViewerDrag(180, 800);
  assert.equal(down.y, 180);
  assert.ok(down.scale < 1);
  assert.ok(down.opacity < 1);
  assert.ok(down.blur > 0);

  const up = storyViewerDrag(-180, 800);
  assert.equal(up.y, -180);
  assert.ok(up.scale < 1);
  assert.ok(up.opacity < 1);
});

function photo(name) {
  return new File(["x"], name, { type: "image/jpeg" });
}

function gallery(names) {
  let items = [];
  for (const name of names) items = addFiles(items, [photo(name)]);
  return items;
}

test("gallery accumulates photos in the chosen order", () => {
  const items = gallery(["a.jpg", "b.jpg", "c.jpg"]);
  assert.deepEqual(items.map((item) => item.file.name), ["a.jpg", "b.jpg", "c.jpg"]);
  assert.equal(orderedIds(items).length, 3);
});

test("gallery drops non-image files and respects the limit", () => {
  const items = gallery(["a.jpg"]);
  const withVideo = addFiles(items, [new File(["x"], "clip.mp4", { type: "video/mp4" })]);
  assert.equal(withVideo.length, 1);
  assert.equal(canAddMore(withVideo), true);

  const full = gallery(Array.from({ length: MAX_PHOTOS }, (_, index) => `${index}.jpg`));
  assert.equal(full.length, MAX_PHOTOS);
  assert.equal(canAddMore(full), false);
  assert.equal(addFiles(full, [photo("extra.jpg")]).length, MAX_PHOTOS);
});

test("gallery reorder keeps every photo and moves the cover to the front", () => {
  const items = gallery(["a.jpg", "b.jpg", "c.jpg"]);
  const moved = moveTo(items, items[2].id, 0);
  assert.deepEqual(moved.map((item) => item.file.name), ["c.jpg", "a.jpg", "b.jpg"]);

  const cover = setCover(items, items[1].id);
  assert.equal(cover[0].file.name, "b.jpg");
  assert.equal(cover.length, 3);
});

test("gallery removal keeps the rest of the order", () => {
  const items = gallery(["a.jpg", "b.jpg", "c.jpg"]);
  const next = removeAt(items, items[1].id);
  assert.deepEqual(next.map((item) => item.file.name), ["a.jpg", "c.jpg"]);
});

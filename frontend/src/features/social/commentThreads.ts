import type { Comment } from "../../lib/api";

export type CommentThread = {
  root: Comment;
  replies: Comment[];
};

export function isReplyTo(comment: Comment, name: string): boolean {
  return comment.body.toLowerCase().startsWith(`@${name.toLowerCase()} `);
}

function replyNames(author: Comment["author"]): string[] {
  return [author.handle, author.display_name, author.display_name.replace(/\s+/g, "")].filter(
    (name): name is string => Boolean(name)
  );
}

export function buildThreads(items: Comment[]): { threads: CommentThread[]; orphanReplies: Comment[] } {
  const threads: CommentThread[] = [];
  const orphanReplies: Comment[] = [];

  for (const item of items) {
    if (!/^@[^\s]+\s/.test(item.body)) {
      threads.push({ root: item, replies: [] });
      continue;
    }

    // A reply has no parent id in the backend contract. Attach it only to the
    // nearest preceding root from the mentioned author, so one reply can never
    // be painted in several threads when that author has multiple posts.
    let target: CommentThread | undefined;
    for (let index = threads.length - 1; index >= 0; index -= 1) {
      if (replyNames(threads[index].root.author).some((name) => isReplyTo(item, name))) {
        target = threads[index];
        break;
      }
    }

    if (target) target.replies.push(item);
    else orphanReplies.push(item);
  }

  return { threads, orphanReplies };
}

export function commentPage(
  threads: CommentThread[],
  orphanReplies: Comment[],
  visibleCount: number
): { threads: CommentThread[]; orphanReplies: Comment[]; remaining: number } {
  const visibleThreads = threads.slice(0, visibleCount);
  const orphanSlots = Math.max(0, visibleCount - visibleThreads.length);
  const visibleOrphans = orphanReplies.slice(0, orphanSlots);
  return {
    threads: visibleThreads,
    orphanReplies: visibleOrphans,
    remaining: threads.length - visibleThreads.length + orphanReplies.length - visibleOrphans.length
  };
}

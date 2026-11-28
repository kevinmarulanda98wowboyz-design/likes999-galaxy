import type { Comment } from "../../lib/api";

export type CommentThread = {
  root: Comment;
  replies: Comment[];
};

export function isReplyTo(comment: Comment, name: string): boolean {
  return comment.body.toLowerCase().startsWith(`@${name.toLowerCase()} `);
}

export function buildThreads(items: Comment[]): { threads: CommentThread[]; orphanReplies: Comment[] } {
  const roots = items.filter((item) => !/^@[^\s]+\s/.test(item.body));
  const threads = roots.map((root) => ({
    root,
    replies: items.filter((item) => item.id !== root.id && isReplyTo(item, root.author.display_name))
  }));
  const attached = new Set(threads.flatMap((thread) => thread.replies.map((item) => item.id)));
  const orphanReplies = items.filter((item) => !roots.includes(item) && !attached.has(item.id));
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

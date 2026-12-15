import type { Story, User } from "../../lib/api";

export type StoryGroup = {
  key: string;
  author: User;
  stories: Story[];
  latest: Story;
  preview: string;
  viewed: boolean;
  unviewed: number;
};

function timestamp(value: string): number {
  const parsed = Date.parse(value);
  return Number.isFinite(parsed) ? parsed : 0;
}

export function groupStories(stories: Story[]): StoryGroup[] {
  const byAuthor = new Map<number, Story[]>();

  for (const story of stories) {
    const current = byAuthor.get(story.author.id);
    if (current) current.push(story);
    else byAuthor.set(story.author.id, [story]);
  }

  return Array.from(byAuthor.entries())
    .map(([authorId, authorStories]) => {
      const ordered = [...authorStories].sort(
        (left, right) => timestamp(right.created_at) - timestamp(left.created_at)
      );
      const latest = ordered[0];
      // El poster siempre es una imagen; sin poster, un video nunca va a <img>.
      const poster = ordered.find((story) => story.poster_url);
      const still = ordered.find((story) => story.media_url && story.media_kind !== "video");
      return {
        key: String(authorId),
        author: latest.author,
        stories: ordered,
        latest,
        preview: poster?.poster_url || still?.media_url || "",
        viewed: ordered.every((story) => story.viewed),
        unviewed: ordered.filter((story) => !story.viewed).length
      };
    })
    .sort((left, right) => {
      const byDate = timestamp(right.latest.created_at) - timestamp(left.latest.created_at);
      return byDate || left.author.id - right.author.id;
    });
}

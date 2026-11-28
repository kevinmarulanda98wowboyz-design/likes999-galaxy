import { api, type Post, type Story } from "../../lib/api";
import { uniqueById } from "../../lib/collections";

export type HomeData = Awaited<ReturnType<typeof api.home>>;
export type HomeQueryKey = readonly ["home", number | "guest"];

export const homeKeys = {
  all: ["home"] as const,
  viewer: (viewerId?: number): HomeQueryKey => ["home", viewerId ?? "guest"] as const
};

export async function fetchHome(): Promise<HomeData> {
  return api.home();
}

export function replaceHomePost(data: HomeData | undefined, post: Post): HomeData | undefined {
  if (!data) return data;
  return { ...data, feed: uniqueById(data.feed.map((item) => (item.id === post.id ? post : item))) };
}

export function removeHomePost(data: HomeData | undefined, postId: number): HomeData | undefined {
  if (!data) return data;
  return { ...data, feed: uniqueById(data.feed.filter((item) => item.id !== postId)) };
}

export function replaceHomeStory(data: HomeData | undefined, story: Story): HomeData | undefined {
  if (!data) return data;
  return { ...data, stories: data.stories.map((item) => (item.id === story.id ? story : item)) };
}

import type { Story, User } from "../../lib/api";
import { groupStories } from "./storyGroups.ts";

export function onlineOnlyPeople(
  stories: Story[],
  people: User[],
  viewerId?: number
): User[] {
  const storyAuthorIds = new Set(groupStories(stories).map((group) => group.author.id));
  return people
    .filter((person) => person.id !== viewerId && !storyAuthorIds.has(person.id))
    .slice(0, 8);
}

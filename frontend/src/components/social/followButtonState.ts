export type FollowingIds = { items: number[] };

export function followingIdsAfter(current: FollowingIds | undefined, userId: number, follow: boolean): FollowingIds {
  const ids = new Set(current?.items ?? []);
  if (follow) ids.add(userId);
  else ids.delete(userId);
  return { items: [...ids] };
}

export function followLabel(following: boolean): string {
  return following ? "Dejar de seguir" : "Seguir";
}

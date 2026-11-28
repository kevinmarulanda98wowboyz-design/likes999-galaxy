/**
 * Keep the first occurrence of each server id. Feed/comment responses are
 * appended by several views (home, community, profile); one stale response
 * must never paint the same row twice.
 */
export function uniqueById<T extends { id: number | string }>(items: T[] | undefined): T[] {
  const seen = new Set<string>();
  const result: T[] = [];
  for (const item of items ?? []) {
    const key = String(item.id);
    if (seen.has(key)) continue;
    seen.add(key);
    result.push(item);
  }
  return result;
}

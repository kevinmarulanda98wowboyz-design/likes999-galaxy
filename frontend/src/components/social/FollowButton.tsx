import { useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../../lib/api";
import { useSession } from "../../lib/session";
import { useToast } from "../../lib/toast";
import { followLabel, followingIdsAfter, type FollowingIds } from "./followButtonState";
import styles from "./FollowButton.module.css";

const KEY = ["me", "following-ids"] as const;

export function FollowButton({
  userId,
  displayName,
  size = "md"
}: {
  userId: number;
  displayName?: string;
  size?: "sm" | "md" | "xs";
}) {
  const { user, loading } = useSession();
  const { push } = useToast();
  const navigate = useNavigate();
  const location = useLocation();
  const queryClient = useQueryClient();
  const [busy, setBusy] = useState(false);

  const followingQuery = useQuery({
    queryKey: KEY,
    queryFn: api.followingIds,
    enabled: Boolean(user),
    staleTime: 120_000,
    retry: 1
  });

  if (loading) return null;
  if (user?.id === userId) return null;
  if (user && !followingQuery.isSuccess) return null;

  const following = new Set(followingQuery.data?.items ?? []).has(userId);
  const label = followLabel(following);

  const toggle = async () => {
    if (!user) {
      const next = `${location.pathname}${location.search}`;
      navigate(`/entrar?next=${encodeURIComponent(next)}`);
      return;
    }
    if (busy) return;
    setBusy(true);
    const previous = queryClient.getQueryData<FollowingIds>(KEY);
    queryClient.setQueryData<FollowingIds>(KEY, (current) => followingIdsAfter(current, userId, !following));
    try {
      if (following) await api.unfollow(userId);
      else await api.follow(userId);
      void queryClient.invalidateQueries({ queryKey: ["profile"] });
      void queryClient.invalidateQueries({ queryKey: ["directory"] });
      void queryClient.invalidateQueries({ queryKey: ["search"] });
      void queryClient.invalidateQueries({ queryKey: ["explore"] });
    } catch (reason) {
      if (previous) queryClient.setQueryData(KEY, previous);
      else void queryClient.invalidateQueries({ queryKey: KEY });
      push(reason instanceof Error ? reason.message : "No se pudo actualizar el seguimiento.", "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <button
      type="button"
      className={`${styles.button} ${styles[size]} ${following ? styles.following : ""}`.trim()}
      onClick={() => void toggle()}
      disabled={busy}
      aria-pressed={following}
      aria-label={`${label}${displayName ? ` a ${displayName}` : ""}`}
    >
      {busy ? "…" : label}
    </button>
  );
}

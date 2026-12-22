import { useLocation } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { useRemoteConfig } from "../../lib/remoteConfig";
import { useSession } from "../../lib/session";
import { pullRefreshEnabled } from "../../lib/pullToRefreshPolicy";
import { usePullToRefresh } from "../../lib/usePullToRefresh";
import { PullToRefreshIndicator } from "../../components/feedback/PullToRefreshIndicator";

export function GlobalPullToRefresh() {
  const location = useLocation();
  const queryClient = useQueryClient();
  const { user, refresh } = useSession();
  const { refresh: refreshConfig } = useRemoteConfig();
  const { pull, refreshing } = usePullToRefresh({
    enabled: pullRefreshEnabled(location.pathname),
    onRefresh: async () => {
      await Promise.allSettled([
        queryClient.invalidateQueries({ refetchType: "active" }),
        user ? refresh() : Promise.resolve(),
        refreshConfig()
      ]);
    }
  });

  return <PullToRefreshIndicator pull={pull} refreshing={refreshing} />;
}

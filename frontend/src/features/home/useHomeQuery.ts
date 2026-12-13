import { useQuery } from "@tanstack/react-query";
import { useSession } from "../../lib/session";
import { fetchHome, homeKeys, type HomeData } from "../../services/api/home";

export function useHomeQuery() {
  const { user, loading: sessionLoading } = useSession();

  return useQuery<HomeData>({
    queryKey: homeKeys.viewer(user?.id),
    queryFn: fetchHome,
    enabled: !sessionLoading,
    staleTime: 30_000,
    refetchInterval: 60_000,
    refetchOnWindowFocus: true,
    retry: 1
  });
}

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { SessionProvider } from "../../lib/session";
import { RemoteConfigProvider } from "../../lib/remoteConfig";
import { ThemeProvider } from "../../lib/theme";
import { ToastProvider } from "../../lib/toast";
import { SocialProvider } from "../../features/social/SocialProvider";
import { NativeBackHandler } from "../native/NativeBackHandler";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 60_000,
      gcTime: 300_000,
      retry: 1,
      refetchOnWindowFocus: false
    },
    mutations: {
      retry: 0
    }
  }
});

export function AppProviders({ children }: { children: ReactNode }) {
  return (
    <QueryClientProvider client={queryClient}>
      <RemoteConfigProvider>
        <ThemeProvider>
          <SessionProvider>
            <ToastProvider>
              <SocialProvider>
                <NativeBackHandler />
                {children}
              </SocialProvider>
            </ToastProvider>
          </SessionProvider>
        </ThemeProvider>
      </RemoteConfigProvider>
    </QueryClientProvider>
  );
}

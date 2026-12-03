import * as React from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { Decorator } from "@storybook/nextjs-vite";

/**
 * Shared Storybook decorator for components that call useQuery/useMutation.
 *
 * Storybook has no live sane-core backend, so every query's real fetch will
 * fail — retry/refetch are disabled so a story shows its seeded/initial state
 * cleanly instead of cycling through retries. Wrap any data-fetching story with
 * `withQueryClient` in its meta `decorators`.
 */
export function createStorybookQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
        refetchOnMount: false,
        refetchOnWindowFocus: false,
        refetchOnReconnect: false,
        staleTime: Infinity,
      },
      mutations: { retry: false },
    },
  });
}

export const withQueryClient: Decorator = (Story) => {
  // Storybook decorators are render functions, not named components/hooks;
  // the rules-of-hooks heuristic misfires on the lowercase name.
  // eslint-disable-next-line react-hooks/rules-of-hooks
  const [client] = React.useState(() => createStorybookQueryClient());
  return (
    <QueryClientProvider client={client}>
      <Story />
    </QueryClientProvider>
  );
};

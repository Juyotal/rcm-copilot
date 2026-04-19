"use client";

import * as React from "react";
import { ClerkProvider } from "@clerk/nextjs";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Toaster } from "sonner";

export function Providers({ children }: { children: React.ReactNode }) {
  // Single client per browser tab — created lazily so SSR doesn't share it.
  const [client] = React.useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            // Denial explanations are deterministic per input; let users
            // refetch explicitly rather than on focus.
            refetchOnWindowFocus: false,
            retry: 1,
          },
        },
      }),
  );

  return (
    <ClerkProvider
      // Match the rest of the app's chrome rather than Clerk's default blue.
      appearance={{ variables: { colorPrimary: "hsl(221 83% 53%)" } }}
    >
      <QueryClientProvider client={client}>
        {children}
        <Toaster richColors position="top-right" closeButton />
      </QueryClientProvider>
    </ClerkProvider>
  );
}

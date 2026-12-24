import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, RouterProvider } from "@tanstack/react-router";
import { render } from "@testing-library/react";
import { AuthProvider, STORAGE_KEY, type BackOfficeRole } from "@/auth/AuthContext";
import { buildRouter } from "@/router";

/** A fake, unsigned id token - good enough for `decodeIdTokenClaims` to read, never sent
 * anywhere real. Lets page tests render as a signed-in user without a Keycloak server. */
function fakeIdToken(roles: BackOfficeRole[]): string {
  const claims = {
    tenant_id: "test-tenant",
    roles,
    email: "test@example.com",
    preferred_username: "test-user",
  };
  return `header.${btoa(JSON.stringify(claims))}.signature`;
}

/** Renders the whole app at a URL, signed in with `roles` (default: every role), with a
 * fresh query cache. */
export function renderApp(url: string, roles: BackOfficeRole[] = ["ADMIN"]) {
  const idToken = fakeIdToken(roles);
  sessionStorage.setItem(
    STORAGE_KEY,
    JSON.stringify({
      idToken,
      accessToken: idToken,
      refreshToken: "test-refresh",
      expiresAt: Date.now() + 3_600_000,
    }),
  );
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const router = buildRouter(queryClient, createMemoryHistory({ initialEntries: [url] }));
  const result = render(
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <RouterProvider router={router} />
      </AuthProvider>
    </QueryClientProvider>,
  );
  return { ...result, router };
}

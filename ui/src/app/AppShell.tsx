import { Navigate, Outlet, useRouterState } from "@tanstack/react-router";
import { useAuth } from "@/auth/AuthContext";
import { TopBar } from "./TopBar";

export function AppShell() {
  const { isAuthenticated } = useAuth();
  const pathname = useRouterState({ select: (s) => s.location.pathname });
  const inSetup = pathname.startsWith("/setup");

  // /login renders through this same root route (there's only one), so it needs to be
  // exempted on both sides: skip the chrome here while signed out, and bounce back once
  // signed in, rather than show the sign-in form again over the app shell.
  if (pathname === "/login") {
    if (isAuthenticated) return <Navigate to="/" />;
    return <Outlet />;
  }
  if (!isAuthenticated) return <Navigate to="/login" />;

  return (
    <>
      <a href="#content" className="visually-hidden">
        Skip to content
      </a>
      <TopBar inSetup={inSetup} />
      <div id="content">
        <Outlet />
      </div>
    </>
  );
}

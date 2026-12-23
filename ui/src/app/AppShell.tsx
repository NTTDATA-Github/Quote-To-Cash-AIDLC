import { Outlet, useRouterState } from "@tanstack/react-router";
import { TopBar } from "./TopBar";

export function AppShell() {
  const inSetup = useRouterState({ select: (s) => s.location.pathname.startsWith("/setup") });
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

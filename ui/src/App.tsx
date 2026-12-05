import { useEffect, useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import {
  AlertTriangle,
  ArrowRightLeft,
  Bell,
  Building2,
  LayoutDashboard,
  MailWarning,
  Plug,
  Users,
  UserCog,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";

import { ProductTour, TOUR_DISMISSED_KEY } from "./components/ProductTour";
import { UserMenu } from "./components/UserMenu";
import { useAuth } from "./auth/AuthContext";
import type { HeaderSlot } from "./components/PageHeader";

export type BackOfficeRole = "ADMIN" | "INTEGRATION" | "ORDER_OPS";
export const ROLE_LABEL: Record<BackOfficeRole, string> = { ADMIN: "Admin", INTEGRATION: "Integration", ORDER_OPS: "Order Ops" };

export interface NavItem {
  to: string;
  label: string;
  icon: LucideIcon;
  // Which role(s) can see this tab. Omitted = every signed-in back-office role can (Admin
  // can always see everything regardless of what's listed here).
  roles?: BackOfficeRole[];
}

// Single source of truth for both the sidebar (which links show) and the router (which
// pages a direct URL visit is actually allowed to render) - see RequireRole in routes.tsx.
export const ADMIN_NAV: { label: string; items: NavItem[] }[] = [
  {
    label: "Settings",
    items: [
      { to: "/admin/connections", label: "ERP connections", icon: Plug, roles: ["INTEGRATION"] },
      { to: "/admin/subsidiaries", label: "Subsidiaries", icon: Building2, roles: ["INTEGRATION"] },
      { to: "/admin/tenants", label: "Resellers", icon: Users, roles: ["INTEGRATION"] },
    ],
  },
  {
    label: "Operations",
    items: [
      { to: "/admin/notifications", label: "Notifications", icon: Bell, roles: ["ORDER_OPS"] },
      { to: "/admin/conflict-resolution", label: "Conflict resolution", icon: AlertTriangle, roles: ["ORDER_OPS"] },
      { to: "/admin/dead-letters", label: "Dead letters", icon: MailWarning, roles: ["INTEGRATION"] },
    ],
  },
  {
    label: "Overview",
    items: [{ to: "/admin/overview", label: "Dashboard", icon: LayoutDashboard }],
  },
  {
    label: "Admin",
    items: [{ to: "/admin/users", label: "User Settings", icon: UserCog, roles: ["ADMIN"] }],
  },
];

export function canSee(userRoles: string[], item: NavItem): boolean {
  if (userRoles.includes("ADMIN")) return true;
  if (!item.roles || item.roles.length === 0) return true;
  return item.roles.some((r) => userRoles.includes(r));
}

export function AppShell() {
  const [headerSlot, setHeaderSlot] = useState<HeaderSlot>(null);
  const { roles } = useAuth();
  // Shown once per browser, right after login (ask-once, see TOUR_DISMISSED_KEY) — the
  // operator can bring it back later from the user menu.
  const [tourOpen, setTourOpen] = useState(false);
  useEffect(() => {
    try {
      if (localStorage.getItem(TOUR_DISMISSED_KEY) !== "1") setTourOpen(true);
    } catch {
      setTourOpen(true);
    }
  }, []);

  return (
    <div className="app">
      <aside className="side">
        <div className="brand">
          <div className="brand__mark">
            <ArrowRightLeft size={18} strokeWidth={2.25} />
          </div>
          <div className="brand__text">
            <span className="brand__name">Order-to-Cash</span>
            <span className="brand__sub">Admin Console</span>
          </div>
        </div>
        <nav className="nav" aria-label="Main">
          {ADMIN_NAV.map((group) => {
            const visible = group.items.filter((n) => canSee(roles, n));
            if (visible.length === 0) return null;
            return (
              <div key={group.label} className="nav-group">
                <div className="nav-label">{group.label}</div>
                {visible.map((n) => (
                  <NavLink key={n.to} to={n.to} className={({ isActive }) => `nav-item ${isActive ? "is-active" : ""}`}>
                    <n.icon size={16} strokeWidth={2} />
                    <span className="nav-item__label">{n.label}</span>
                    {n.roles && n.roles.length > 0 && (
                      <span className="muted nav-item__role" style={{ marginLeft: "auto", fontSize: 11 }}>
                        ({n.roles.map((r) => ROLE_LABEL[r]).join(", ")})
                      </span>
                    )}
                  </NavLink>
                ))}
              </div>
            );
          })}
        </nav>
        <div className="side-foot">
          <span className="side-foot__label">Powered by</span>
          <img className="side-foot__logo" src="/ntt-logo.png" alt="NTT" />
        </div>
      </aside>
      <div className="main">
        <header className="top">
          <div className="top-title" ref={setHeaderSlot} />
          <div className="top-tools">
            <UserMenu onStartTour={() => setTourOpen(true)} />
          </div>
        </header>
        <main className="content">
          <Outlet context={headerSlot} />
        </main>
      </div>
      <ProductTour open={tourOpen} onClose={() => setTourOpen(false)} />
    </div>
  );
}

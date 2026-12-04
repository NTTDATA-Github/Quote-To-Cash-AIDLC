import { useState, type FormEvent } from "react";
import { Plus } from "lucide-react";

import { DataTable, type Column } from "../../components/DataTable";
import { Drawer } from "../../components/Drawer";
import { PageHeader } from "../../components/PageHeader";
import { useToast } from "../../components/Toast";
import { useCreateUser, useRemoveUser, useSetUserRole, useUsers } from "../../hooks/useAdmin";
import type { AdminUser, BackOfficeRole } from "../../api/queries/admin";
import { safeErrorMessage } from "../../lib/errorMessage";

const ROLE_LABEL: Record<BackOfficeRole, string> = {
  ADMIN: "Admin",
  INTEGRATION: "Integration",
  ORDER_OPS: "Order Ops",
};
const ROLE_ORDER: BackOfficeRole[] = ["ADMIN", "INTEGRATION", "ORDER_OPS"];

function RoleCell({ user }: { user: AdminUser }) {
  const setRole = useSetUserRole();
  return (
    <select
      className="input"
      aria-label={`Role for ${user.username}`}
      value={user.role ?? ""}
      disabled={setRole.isPending}
      onChange={(e) => setRole.mutate({ userId: user.userId, role: e.target.value as BackOfficeRole })}
    >
      {ROLE_ORDER.map((r) => (
        <option key={r} value={r}>
          {ROLE_LABEL[r]}
        </option>
      ))}
    </select>
  );
}

const EMPTY_FORM = { username: "", email: "", firstName: "", lastName: "", password: "", role: "ORDER_OPS" as BackOfficeRole };

/** Add/remove back-office accounts and set their role. Admin only — calls Keycloak's own
 * Admin API under the hood, so nobody needs a second login to manage the team. */
export function UserSettingsPage() {
  const { data: users, isLoading, error } = useUsers();
  const createUser = useCreateUser();
  const removeUser = useRemoveUser();
  const { notify } = useToast();
  const [form, setForm] = useState(EMPTY_FORM);
  const [showForm, setShowForm] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    await createUser.mutateAsync(form);
    setForm(EMPTY_FORM);
    setShowForm(false);
  }

  const columns: Column<AdminUser>[] = [
    { key: "username", header: "Username", render: (u) => <span className="id">{u.username}</span>, sortValue: (u) => u.username },
    { key: "name", header: "Name", render: (u) => `${u.firstName} ${u.lastName}`.trim(), sortValue: (u) => u.lastName },
    { key: "email", header: "Email", render: (u) => u.email, sortValue: (u) => u.email },
    { key: "role", header: "Role", render: (u) => <RoleCell user={u} /> },
    {
      key: "actions",
      header: "Actions",
      render: (u) => (
        <div className="actions" onClick={(e) => e.stopPropagation()}>
          <button
            className="erp-btn erp-btn--secondary erp-btn--sm"
            type="button"
            disabled={removeUser.isPending}
            onClick={() => {
              if (!window.confirm(`Remove ${u.username}? They will no longer be able to sign in.`)) return;
              removeUser.mutate(
                { userId: u.userId },
                { onError: (e) => notify((e as Error).message, "danger") },
              );
            }}
          >
            Remove
          </button>
        </div>
      ),
    },
  ];

  return (
    <>
      <PageHeader
        title="User Settings"
        subtitle="Who can sign in, and which of the three roles (Admin, Integration, Order Ops) they hold."
      />
      <Drawer open={showForm} onClose={() => setShowForm(false)} title="Add account">
        <form className="stack" onSubmit={handleSubmit}>
          <div className="grid2">
            <div className="field">
              <label htmlFor="user-username">Username</label>
              <input className="input" id="user-username" value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} required />
            </div>
            <div className="field">
              <label htmlFor="user-email">Email</label>
              <input className="input" id="user-email" type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} required />
            </div>
            <div className="field">
              <label htmlFor="user-first">First name</label>
              <input className="input" id="user-first" value={form.firstName} onChange={(e) => setForm({ ...form, firstName: e.target.value })} required />
            </div>
            <div className="field">
              <label htmlFor="user-last">Last name</label>
              <input className="input" id="user-last" value={form.lastName} onChange={(e) => setForm({ ...form, lastName: e.target.value })} required />
            </div>
            <div className="field">
              <label htmlFor="user-password">Temporary password</label>
              <input className="input" id="user-password" type="password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} required />
            </div>
            <div className="field">
              <label htmlFor="user-role">Role</label>
              <select
                className="input"
                id="user-role"
                value={form.role}
                onChange={(e) => setForm({ ...form, role: e.target.value as BackOfficeRole })}
              >
                {ROLE_ORDER.map((r) => (
                  <option key={r} value={r}>
                    {ROLE_LABEL[r]}
                  </option>
                ))}
              </select>
            </div>
          </div>
          {createUser.error && <div className="callout callout--danger">{(createUser.error as Error).message}</div>}
          <div className="actions">
            <button className="erp-btn erp-btn--primary" type="submit" disabled={createUser.isPending}>
              {createUser.isPending ? "Creating…" : "Create account"}
            </button>
          </div>
        </form>
      </Drawer>
      <div className="toolbar">
        <button className="erp-btn erp-btn--primary" type="button" style={{ marginLeft: "auto" }} onClick={() => setShowForm(true)}>
          <Plus size={14} aria-hidden="true" /> Add account
        </button>
      </div>
      {error && (
        <div className="callout callout--danger">
          {safeErrorMessage(error, "Could not load accounts right now. Please try again.")}
        </div>
      )}
      <DataTable columns={columns} rows={users ?? []} rowKey={(u) => u.userId} isLoading={isLoading} emptyMessage="No accounts yet." pageSize={20} />
    </>
  );
}

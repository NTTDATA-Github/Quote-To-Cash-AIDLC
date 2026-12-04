import { useState, type FormEvent } from "react";
import { Copy, Pause, Play, Plus, Receipt, Search, ShieldCheck, Trash2, Webhook } from "lucide-react";

import { DataTable, type Column } from "../../components/DataTable";
import { Drawer } from "../../components/Drawer";
import { IconButton } from "../../components/IconButton";
import { FilterMenu } from "../../components/FilterMenu";
import { InfoTag } from "../../components/InfoTag";
import { PageHeader } from "../../components/PageHeader";
import { StatusBadge } from "../../components/StatusBadge";
import {
  useBindings,
  useConnections,
  useCreateBinding,
  useIssueQuote,
  usePauseWebhookEndpoint,
  useQuotes,
  useRegisterResellerWebhook,
  useRemoveBinding,
  useResellers,
  useResumeWebhookEndpoint,
  useSubmitOrder,
  useSubsidiaries,
  useVerifyBinding,
  useWebhookEndpoints,
} from "../../hooks/useAdmin";
import type { Binding, Quote, WebhookEndpoint } from "../../api/queries/admin";
import { safeErrorMessage } from "../../lib/errorMessage";
import { statusLabel } from "../../lib/statusLabel";

const STATUS_FILTERS = ["all", "TO_VERIFY", "VERIFIED", "REMOVED"] as const;
const STATUS_OPTIONS = STATUS_FILTERS.map((s) => ({ value: s, label: s === "all" ? "All" : statusLabel(s) }));
const EMPTY_RESELLER = { tenantId: "", connectionId: "", erpCustomerId: "", name: "" };
// How we authenticate to a reseller's webhook URL. The secret is sent as the header value
// (API key), the bearer token, or the password (basic). NONE sends no credential at all.
const WEBHOOK_AUTH_OPTIONS = [
  { value: "NONE", label: "None (signature only)" },
  { value: "API_KEY_HEADER", label: "API key in a header" },
  { value: "BEARER_TOKEN", label: "Bearer token" },
  { value: "BASIC", label: "Basic (username + password)" },
] as const;
type WebhookAuthType = (typeof WEBHOOK_AUTH_OPTIONS)[number]["value"];
const EMPTY_WEBHOOK = { name: "", url: "", authType: "NONE" as WebhookAuthType, headerName: "X-API-Key", username: "", secret: "" };

// What the drawer is showing. `secret` is shown once, straight after a webhook is added.
type Panel =
  | { kind: "register" }
  | { kind: "webhooks"; tenantId: string; resellerName: string }
  | { kind: "webhook"; tenantId: string; resellerName: string }
  | { kind: "secret"; resellerName: string; url: string; signingSecret: string }
  | { kind: "quotes"; tenantId: string; resellerName: string }
  | { kind: "issueQuote"; tenantId: string; resellerName: string }
  | { kind: "submitOrder"; quote: Quote }
  | null;

const EMPTY_QUOTE_LINE = { productKey: "", name: "", unitPrice: "", unitOfMeasure: "EA" };
function today(offsetDays = 0): string {
  const d = new Date();
  d.setDate(d.getDate() + offsetDays);
  return d.toISOString().slice(0, 10);
}
const EMPTY_QUOTE = {
  subsidiaryId: "",
  endCustomerName: "",
  shipTo: "",
  currency: "USD",
  validFrom: today(),
  validUntil: today(90),
  lines: [EMPTY_QUOTE_LINE],
};

export function TenantsPage() {
  const { data: bindings, isLoading, error } = useBindings();
  const { data: connections } = useConnections();
  const { data: resellers } = useResellers();
  const { data: subsidiaries } = useSubsidiaries();
  const { data: quotes } = useQuotes();
  const createBinding = useCreateBinding();
  const registerWebhook = useRegisterResellerWebhook();
  const pauseWebhook = usePauseWebhookEndpoint();
  const resumeWebhook = useResumeWebhookEndpoint();
  const verifyBinding = useVerifyBinding();
  const removeBinding = useRemoveBinding();
  const issueQuote = useIssueQuote();
  const submitOrder = useSubmitOrder();
  const [form, setForm] = useState(EMPTY_RESELLER);
  const [webhookForm, setWebhookForm] = useState(EMPTY_WEBHOOK);
  const [quoteForm, setQuoteForm] = useState(EMPTY_QUOTE);
  const [clientReference, setClientReference] = useState("");
  const [quantities, setQuantities] = useState<Record<string, string>>({});
  const [drawer, setDrawer] = useState<Panel>(null);
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState<(typeof STATUS_FILTERS)[number]>("all");

  const resellerNameById = new Map((resellers ?? []).map((r) => [r.tenantId, r.name]));
  const webhookUrlsById = new Map((resellers ?? []).map((r) => [r.tenantId, r.webhookUrls.join(", ")]));
  const connectionLabelById = new Map((connections ?? []).map((c) => [c.connectionId, c.instanceLabel]));

  const rows = (bindings ?? [])
    .filter((b) => status === "all" || b.status === status)
    .filter((b) =>
      [b.tenantId, resellerNameById.get(b.tenantId) ?? "", b.connectionId, b.erpCustomerId].join(" ").toLowerCase().includes(search.toLowerCase()),
    );

  const columns: Column<Binding>[] = [
    {
      key: "tenant",
      header: "Reseller",
      render: (b) => resellerNameById.get(b.tenantId) ?? b.tenantId,
      sortValue: (b) => resellerNameById.get(b.tenantId) ?? b.tenantId,
    },
    { key: "tenantId", header: "Reseller ID", render: (b) => <span className="id">{b.tenantId}</span>, sortValue: (b) => b.tenantId },
    {
      key: "connection",
      header: "Connection",
      render: (b) => connectionLabelById.get(b.connectionId) ?? b.connectionId,
      sortValue: (b) => connectionLabelById.get(b.connectionId) ?? b.connectionId,
    },
    {
      key: "webhook",
      header: "Webhook URL",
      render: (b) => <span className="mono">{webhookUrlsById.get(b.tenantId) || "—"}</span>,
      sortValue: (b) => webhookUrlsById.get(b.tenantId) ?? "",
    },
    { key: "customer", header: "ERP customer ID", render: (b) => <span className="mono">{b.erpCustomerId}</span>, sortValue: (b) => b.erpCustomerId },
    { key: "status", header: "Status", render: (b) => <StatusBadge status={statusLabel(b.status)} />, sortValue: (b) => b.status },
    {
      key: "actions",
      header: "",
      render: (b) =>
        b.status === "REMOVED" ? null : (
          <span className="actions">
            {b.status !== "VERIFIED" && (
              <IconButton icon={ShieldCheck} label="Verify reseller link" onClick={() => verifyBinding.mutate({ bindingId: b.bindingId })} />
            )}
            <IconButton icon={Webhook} label="Webhook addresses" onClick={() => setDrawer({ kind: "webhooks", tenantId: b.tenantId, resellerName: resellerNameById.get(b.tenantId) ?? b.tenantId })} />
            <button
              className="erp-btn erp-btn--secondary erp-btn--sm"
              type="button"
              onClick={() => setDrawer({ kind: "quotes", tenantId: b.tenantId, resellerName: resellerNameById.get(b.tenantId) ?? b.tenantId })}
            >
              <Receipt size={14} strokeWidth={1.75} aria-hidden="true" />
              Quotes &amp; orders
            </button>
            <IconButton icon={Trash2} label="Remove reseller link" tone="danger" onClick={() => removeBinding.mutate({ bindingId: b.bindingId })} />
          </span>
        ),
    },
  ];

  async function handleRegister(e: FormEvent) {
    e.preventDefault();
    await createBinding.mutateAsync(form);
    setForm(EMPTY_RESELLER);
    setDrawer(null);
  }

  async function handleWebhook(e: FormEvent) {
    e.preventDefault();
    if (drawer?.kind !== "webhook") return;
    const authParams: Record<string, string> =
      webhookForm.authType === "API_KEY_HEADER" ? { header_name: webhookForm.headerName.trim() || "X-API-Key" }
      : webhookForm.authType === "BASIC" ? { username: webhookForm.username.trim() }
      : {};
    const { endpoint, signingSecret } = await registerWebhook.mutateAsync({
      tenantId: drawer.tenantId,
      name: webhookForm.name,
      url: webhookForm.url,
      authType: webhookForm.authType,
      authParams,
      authSecret: webhookForm.authType === "NONE" ? null : webhookForm.secret,
    });
    setWebhookForm(EMPTY_WEBHOOK);
    setDrawer({ kind: "secret", resellerName: drawer.resellerName, url: endpoint.url, signingSecret });
  }

  // The reseller whose webhooks/quotes the drawer is showing, if any (every mode but
  // register/secret/submitOrder, which already carry what they need directly).
  const drawerTenantId =
    drawer && !["register", "secret", "submitOrder"].includes(drawer.kind) ? (drawer as { tenantId: string }).tenantId : "";
  const { data: endpoints, isLoading: endpointsLoading } = useWebhookEndpoints(drawer?.kind === "webhooks" ? drawerTenantId : null);
  const tenantQuotes = (quotes ?? []).filter((q) => q.tenantId === drawerTenantId);

  function closeDrawer() {
    setDrawer(null);
    setForm(EMPTY_RESELLER);
    setWebhookForm(EMPTY_WEBHOOK);
    setQuoteForm(EMPTY_QUOTE);
    setClientReference("");
    setQuantities({});
  }

  function updateQuoteLine(index: number, patch: Partial<typeof EMPTY_QUOTE_LINE>) {
    setQuoteForm((f) => ({ ...f, lines: f.lines.map((l, i) => (i === index ? { ...l, ...patch } : l)) }));
  }

  async function handleIssueQuote(e: FormEvent) {
    e.preventDefault();
    if (drawer?.kind !== "issueQuote") return;
    await issueQuote.mutateAsync({
      tenantId: drawer.tenantId,
      subsidiaryId: quoteForm.subsidiaryId,
      endCustomerName: quoteForm.endCustomerName,
      shipTo: quoteForm.shipTo,
      currency: quoteForm.currency,
      validFrom: quoteForm.validFrom,
      validUntil: quoteForm.validUntil,
      lines: quoteForm.lines.map((l) => ({
        productKey: l.productKey,
        name: l.name,
        unitPrice: Number(l.unitPrice) || 0,
        unitOfMeasure: l.unitOfMeasure,
      })),
    });
    setQuoteForm(EMPTY_QUOTE);
    setDrawer({ kind: "quotes", tenantId: drawer.tenantId, resellerName: drawer.resellerName });
  }

  async function handleSubmitOrder(e: FormEvent) {
    e.preventDefault();
    if (drawer?.kind !== "submitOrder") return;
    await submitOrder.mutateAsync({
      quoteId: drawer.quote.quoteId,
      clientReference,
      lines: drawer.quote.lines.map((l) => ({ productKey: l.productKey, quantity: Number(quantities[l.productKey]) || 0 })),
    });
    setClientReference("");
    setQuantities({});
    setDrawer(null);
  }

  const drawerTitle =
    drawer?.kind === "register"
      ? "Register reseller"
      : drawer?.kind === "webhooks"
        ? `Webhooks for ${drawer.resellerName}`
        : drawer?.kind === "webhook"
          ? `Add webhook for ${drawer.resellerName}`
          : drawer?.kind === "secret"
            ? `Webhook added for ${drawer.resellerName}`
            : drawer?.kind === "quotes"
              ? `Quotes for ${drawer.resellerName}`
              : drawer?.kind === "issueQuote"
                ? `Issue a quote to ${drawer.resellerName}`
                : drawer?.kind === "submitOrder"
                  ? `Submit order against ${drawer.quote.quoteId}`
                  : "";

  const endpointColumns: Column<WebhookEndpoint>[] = [
    { key: "name", header: "Name", render: (e) => e.name, sortValue: (e) => e.name },
    { key: "url", header: "Web address", render: (e) => <span className="mono">{e.url}</span>, sortValue: (e) => e.url },
    { key: "auth", header: "Authentication", render: (e) => e.authType, sortValue: (e) => e.authType },
    {
      key: "status",
      header: "Status",
      render: (e) => <StatusBadge status={e.isActive ? "Active" : "Paused"} />,
      sortValue: (e) => (e.isActive ? "Active" : "Paused"),
    },
    {
      key: "actions",
      header: "",
      render: (e) =>
        e.isActive ? (
          <IconButton icon={Pause} label="Pause webhook" onClick={() => pauseWebhook.mutate({ tenantId: drawerTenantId, endpointId: e.endpointId })} />
        ) : (
          <IconButton icon={Play} label="Resume webhook" onClick={() => resumeWebhook.mutate({ tenantId: drawerTenantId, endpointId: e.endpointId })} />
        ),
    },
  ];

  const quoteColumns: Column<Quote>[] = [
    { key: "quoteId", header: "Quote", render: (q) => <span className="id">{q.quoteId}</span>, sortValue: (q) => q.quoteId },
    {
      key: "lines",
      header: "Lines",
      render: (q) => q.lines.map((l) => `${l.productKey} @ ${l.unitPrice.amount} ${l.unitPrice.currency}`).join(", "),
    },
    { key: "validUntil", header: "Valid until", render: (q) => q.validUntil, sortValue: (q) => q.validUntil },
    { key: "status", header: "Status", render: (q) => <StatusBadge status={statusLabel(q.status)} />, sortValue: (q) => q.status },
    {
      key: "actions",
      header: "",
      render: (q) =>
        q.status === "ISSUED" ? (
          <button
            className="erp-btn erp-btn--secondary erp-btn--sm"
            type="button"
            onClick={() => {
              setQuantities(Object.fromEntries(q.lines.map((l) => [l.productKey, "1"])));
              setDrawer({ kind: "submitOrder", quote: q });
            }}
          >
            Submit order
          </button>
        ) : null,
    },
  ];

  return (
    <>
      <PageHeader
        title="Resellers"
        subtitle="Each reseller has a customer link into every ERP connection it buys from."
      />

      <div className="toolbar">
        <div className="search-input">
          <Search size={15} strokeWidth={2} className="search-input__icon" />
          <input
            className="input"
            type="search"
            placeholder="Search by reseller, connection, or ERP customer id"
            style={{ width: 300 }}
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <FilterMenu groups={[{ label: "Status", options: STATUS_OPTIONS, value: status, onChange: (v) => setStatus(v as (typeof STATUS_FILTERS)[number]) }]} />
        <button
          className="erp-btn erp-btn--primary"
          type="button"
          style={{ marginLeft: "auto" }}
          onClick={() => setDrawer({ kind: "register" })}
        >
          <Plus size={14} aria-hidden="true" /> Register reseller
        </button>
      </div>
      {error && (
        <div className="callout callout--danger">
          Could not load resellers: {safeErrorMessage(error, "something went wrong. Please try again.")}
        </div>
      )}
      <DataTable columns={columns} rows={rows} rowKey={(b) => b.bindingId} isLoading={isLoading} emptyMessage="No resellers match this filter" pageSize={10} />

      <Drawer open={drawer !== null} onClose={closeDrawer} title={drawerTitle}>
        {drawer?.kind === "register" && (
          <form className="stack" onSubmit={handleRegister}>
            <div className="grid2">
              <div className="field">
                <label htmlFor="name">Reseller name</label>
                <input className="input" id="name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
              </div>
              <div className="field">
                <label htmlFor="tenantId">
                  Reseller ID <InfoTag text="The stable internal id for this reseller — never shown as the primary label, only the name is." />
                </label>
                <input className="input" id="tenantId" value={form.tenantId} onChange={(e) => setForm({ ...form, tenantId: e.target.value })} required />
              </div>
              <div className="field">
                <label htmlFor="connectionId">Connection</label>
                <select className="input" id="connectionId" value={form.connectionId} onChange={(e) => setForm({ ...form, connectionId: e.target.value })} required>
                  <option value="">Select a connection</option>
                  {(connections ?? []).map((c) => (
                    <option key={c.connectionId} value={c.connectionId}>
                      {c.instanceLabel} ({c.connectionId})
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label htmlFor="erpCustomerId">
                  ERP customer ID <InfoTag text="The reseller's customer record ID inside this ERP connection — operator-only, never shown to the reseller." />
                </label>
                <input
                  className="input"
                  id="erpCustomerId"
                  value={form.erpCustomerId}
                  onChange={(e) => setForm({ ...form, erpCustomerId: e.target.value })}
                  required
                />
              </div>
            </div>
            {createBinding.error && <div className="callout callout--danger">{(createBinding.error as Error).message}</div>}
            <div className="actions">
              <button className="erp-btn erp-btn--primary" type="submit" disabled={createBinding.isPending}>
                {createBinding.isPending ? "Saving…" : "Create link"}
              </button>
            </div>
          </form>
        )}

        {drawer?.kind === "webhooks" && (
          <div className="stack">
            <div className="actions">
              <button
                className="erp-btn erp-btn--primary"
                type="button"
                onClick={() => setDrawer({ kind: "webhook", tenantId: drawer.tenantId, resellerName: drawer.resellerName })}
              >
                <Plus size={14} aria-hidden="true" /> Add webhook
              </button>
            </div>
            <DataTable
              columns={endpointColumns}
              rows={endpoints ?? []}
              rowKey={(e) => e.endpointId}
              isLoading={endpointsLoading}
              emptyMessage="No webhook addresses yet for this reseller."
              pageSize={10}
            />
          </div>
        )}

        {drawer?.kind === "webhook" && (
          <form className="stack" onSubmit={handleWebhook}>
            <div className="field">
              <label htmlFor="webhookName">
                Name <InfoTag text="What this endpoint is for, such as Order updates." />
              </label>
              <input className="input" id="webhookName" value={webhookForm.name} onChange={(e) => setWebhookForm({ ...webhookForm, name: e.target.value })} required />
            </div>
            <div className="field">
              <label htmlFor="webhookUrl">Web address</label>
              <input
                className="input"
                id="webhookUrl"
                type="url"
                placeholder="https://reseller.example.com/hooks/orders"
                value={webhookForm.url}
                onChange={(e) => setWebhookForm({ ...webhookForm, url: e.target.value })}
                required
              />
            </div>
            <div className="field">
              <label htmlFor="webhookAuth">
                Authentication <InfoTag text="How we prove ourselves to this address. Every request is also signed, so this is in addition to the signature." />
              </label>
              <select
                className="input"
                id="webhookAuth"
                value={webhookForm.authType}
                onChange={(e) => setWebhookForm({ ...webhookForm, authType: e.target.value as WebhookAuthType, secret: "" })}
              >
                {WEBHOOK_AUTH_OPTIONS.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
            </div>
            {webhookForm.authType === "API_KEY_HEADER" && (
              <div className="field">
                <label htmlFor="webhookHeader">Header name</label>
                <input className="input" id="webhookHeader" placeholder="X-API-Key" value={webhookForm.headerName} onChange={(e) => setWebhookForm({ ...webhookForm, headerName: e.target.value })} />
              </div>
            )}
            {webhookForm.authType === "BASIC" && (
              <div className="field">
                <label htmlFor="webhookUsername">Username</label>
                <input className="input" id="webhookUsername" value={webhookForm.username} onChange={(e) => setWebhookForm({ ...webhookForm, username: e.target.value })} required />
              </div>
            )}
            {webhookForm.authType !== "NONE" && (
              <div className="field">
                <label htmlFor="webhookSecret">
                  {webhookForm.authType === "API_KEY_HEADER" ? "API key" : webhookForm.authType === "BASIC" ? "Password" : "Token"}
                </label>
                <input className="input" id="webhookSecret" type="password" value={webhookForm.secret} onChange={(e) => setWebhookForm({ ...webhookForm, secret: e.target.value })} required />
              </div>
            )}
            {registerWebhook.error && <div className="callout callout--danger">{(registerWebhook.error as Error).message}</div>}
            <div className="actions">
              <button className="erp-btn erp-btn--primary" type="submit" disabled={registerWebhook.isPending}>
                {registerWebhook.isPending ? "Saving…" : "Add webhook"}
              </button>
            </div>
          </form>
        )}

        {drawer?.kind === "secret" && (
          <div className="stack">
            <p>
              Send this signing secret to <b>{drawer.resellerName}</b> for <span className="mono">{drawer.url}</span>.
              It is shown only once. Each request is signed with it so the reseller can check it came from us.
            </p>
            <pre className="mono" style={{ whiteSpace: "pre-wrap", wordBreak: "break-all" }}>{drawer.signingSecret}</pre>
            <div className="actions">
              <button className="erp-btn erp-btn--ghost" type="button" onClick={() => void navigator.clipboard?.writeText(drawer.signingSecret)}>
                <Copy size={14} aria-hidden="true" /> Copy secret
              </button>
              <button className="erp-btn erp-btn--primary" type="button" onClick={closeDrawer}>
                Done
              </button>
            </div>
          </div>
        )}

        {drawer?.kind === "quotes" && (
          <div className="stack">
            <p className="muted">
              Quotes an operator has issued to this reseller. An ISSUED quote is open for an order; once one is
              placed the quote becomes ACCEPTED and can't be used again.
            </p>
            <div className="actions">
              <button
                className="erp-btn erp-btn--primary"
                type="button"
                onClick={() => setDrawer({ kind: "issueQuote", tenantId: drawer.tenantId, resellerName: drawer.resellerName })}
              >
                <Plus size={14} aria-hidden="true" /> Issue quote
              </button>
            </div>
            <DataTable
              columns={quoteColumns}
              rows={tenantQuotes}
              rowKey={(q) => q.quoteId}
              emptyMessage="No quotes yet for this reseller."
              pageSize={10}
            />
          </div>
        )}

        {drawer?.kind === "issueQuote" && (
          <form className="stack" onSubmit={handleIssueQuote}>
            <div className="field">
              <label htmlFor="quoteSubsidiary">Subsidiary</label>
              <select
                className="input"
                id="quoteSubsidiary"
                value={quoteForm.subsidiaryId}
                onChange={(e) => setQuoteForm({ ...quoteForm, subsidiaryId: e.target.value })}
                required
              >
                <option value="">Select a subsidiary</option>
                {(subsidiaries ?? []).map((s) => (
                  <option key={s.subsidiaryId} value={s.subsidiaryId}>
                    {s.name}
                  </option>
                ))}
              </select>
            </div>
            <div className="grid2">
              <div className="field">
                <label htmlFor="quoteEndCustomer">End customer</label>
                <input
                  className="input"
                  id="quoteEndCustomer"
                  value={quoteForm.endCustomerName}
                  onChange={(e) => setQuoteForm({ ...quoteForm, endCustomerName: e.target.value })}
                  required
                />
              </div>
              <div className="field">
                <label htmlFor="quoteShipTo">Ship to</label>
                <input
                  className="input"
                  id="quoteShipTo"
                  value={quoteForm.shipTo}
                  onChange={(e) => setQuoteForm({ ...quoteForm, shipTo: e.target.value })}
                  required
                />
              </div>
              <div className="field">
                <label htmlFor="quoteCurrency">Currency</label>
                <input
                  className="input"
                  id="quoteCurrency"
                  value={quoteForm.currency}
                  onChange={(e) => setQuoteForm({ ...quoteForm, currency: e.target.value.toUpperCase() })}
                  maxLength={3}
                  required
                />
              </div>
              <div className="field">
                <label htmlFor="quoteValidFrom">Valid from</label>
                <input
                  className="input"
                  id="quoteValidFrom"
                  type="date"
                  value={quoteForm.validFrom}
                  onChange={(e) => setQuoteForm({ ...quoteForm, validFrom: e.target.value })}
                  required
                />
              </div>
              <div className="field">
                <label htmlFor="quoteValidUntil">Valid until</label>
                <input
                  className="input"
                  id="quoteValidUntil"
                  type="date"
                  value={quoteForm.validUntil}
                  onChange={(e) => setQuoteForm({ ...quoteForm, validUntil: e.target.value })}
                  required
                />
              </div>
            </div>
            <div className="stack">
              <label>Lines</label>
              {quoteForm.lines.map((line, i) => (
                <div key={i} className="grid2">
                  <div className="field">
                    <label htmlFor={`lineProduct${i}`}>Product key</label>
                    <input
                      className="input"
                      id={`lineProduct${i}`}
                      value={line.productKey}
                      onChange={(e) => updateQuoteLine(i, { productKey: e.target.value })}
                      required
                    />
                  </div>
                  <div className="field">
                    <label htmlFor={`lineName${i}`}>Name</label>
                    <input
                      className="input"
                      id={`lineName${i}`}
                      value={line.name}
                      onChange={(e) => updateQuoteLine(i, { name: e.target.value })}
                      required
                    />
                  </div>
                  <div className="field">
                    <label htmlFor={`linePrice${i}`}>Unit price</label>
                    <input
                      className="input"
                      id={`linePrice${i}`}
                      type="number"
                      step="0.01"
                      value={line.unitPrice}
                      onChange={(e) => updateQuoteLine(i, { unitPrice: e.target.value })}
                      required
                    />
                  </div>
                  <div className="field">
                    <label htmlFor={`lineUom${i}`}>Unit</label>
                    <input
                      className="input"
                      id={`lineUom${i}`}
                      value={line.unitOfMeasure}
                      onChange={(e) => updateQuoteLine(i, { unitOfMeasure: e.target.value })}
                    />
                  </div>
                </div>
              ))}
              <div className="actions">
                <button
                  className="erp-btn erp-btn--ghost erp-btn--sm"
                  type="button"
                  onClick={() => setQuoteForm((f) => ({ ...f, lines: [...f.lines, EMPTY_QUOTE_LINE] }))}
                >
                  <Plus size={14} aria-hidden="true" /> Add line
                </button>
                {quoteForm.lines.length > 1 && (
                  <button
                    className="erp-btn erp-btn--ghost erp-btn--sm"
                    type="button"
                    onClick={() => setQuoteForm((f) => ({ ...f, lines: f.lines.slice(0, -1) }))}
                  >
                    Remove last line
                  </button>
                )}
              </div>
            </div>
            {issueQuote.error && <div className="callout callout--danger">{(issueQuote.error as Error).message}</div>}
            <div className="actions">
              <button className="erp-btn erp-btn--primary" type="submit" disabled={issueQuote.isPending}>
                {issueQuote.isPending ? "Issuing…" : "Issue quote"}
              </button>
            </div>
          </form>
        )}

        {drawer?.kind === "submitOrder" && (
          <form className="stack" onSubmit={handleSubmitOrder}>
            <p className="muted">
              Simulates the reseller placing an order against this quote — there is no separate reseller portal
              yet, so an operator does it here. Each line is priced from the quote, not from this form.
            </p>
            <div className="field">
              <label htmlFor="clientRef">Reseller's reference (PO number)</label>
              <input className="input" id="clientRef" value={clientReference} onChange={(e) => setClientReference(e.target.value)} required />
            </div>
            {drawer.quote.lines.map((line) => (
              <div key={line.productKey} className="field">
                <label htmlFor={`qty-${line.productKey}`}>
                  {line.name} ({line.productKey}) — {line.unitPrice.amount} {line.unitPrice.currency} / {line.unitOfMeasure}
                </label>
                <input
                  className="input"
                  id={`qty-${line.productKey}`}
                  type="number"
                  min="1"
                  step="1"
                  value={quantities[line.productKey] ?? "1"}
                  onChange={(e) => setQuantities({ ...quantities, [line.productKey]: e.target.value })}
                  required
                />
              </div>
            ))}
            {submitOrder.error && <div className="callout callout--danger">{(submitOrder.error as Error).message}</div>}
            <div className="actions">
              <button className="erp-btn erp-btn--primary" type="submit" disabled={submitOrder.isPending}>
                {submitOrder.isPending ? "Submitting…" : "Submit order"}
              </button>
            </div>
          </form>
        )}
      </Drawer>
    </>
  );
}

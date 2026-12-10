import { useEffect, useState } from "react";
import { api, describeError, type DryRunResult, type Instance, type InstanceSummary, type Json } from "./api";
import { Badge, Issues, JsonEditor, Pre } from "./components";

function show(values: unknown[]): string {
  if (values.length === 0) return "—";
  return values.map((v) => (typeof v === "string" ? v : JSON.stringify(v))).join(", ");
}

export function DryRunPage({ initialInstance }: { initialInstance: string | null }) {
  const [list, setList] = useState<InstanceSummary[]>([]);
  const [instanceId, setInstanceId] = useState<string>(initialInstance ?? "");
  const [order, setOrder] = useState<unknown>(null);
  const [orderLoaded, setOrderLoaded] = useState<Json | null>(null);
  const [result, setResult] = useState<DryRunResult | null>(null);
  const [issues, setIssues] = useState<string[]>([]);

  useEffect(() => {
    api
      .instances()
      .then((items) => {
        setList(items);
        if (!initialInstance && items.length > 0) setInstanceId(items[0].instance_id);
      })
      .catch((e) => setIssues(describeError(e)));
    api
      .sampleOrder()
      .then((sample) => {
        setOrderLoaded(sample);
        setOrder(sample);
      })
      .catch((e) => setIssues(describeError(e)));
  }, [initialInstance]);

  const run = async () => {
    setIssues([]);
    setResult(null);
    try {
      const { instance } = await api.instance(instanceId);
      setResult(await api.dryRun(instance as Instance, order));
    } catch (e) {
      setIssues(describeError(e));
    }
  };

  return (
    <div className="stack">
      <div className="split split--wide">
      <aside className="panel">
        <h2 className="panel__title">Dry run</h2>
        <p className="muted">
          Turns an order into the exact request the engine would send. Nothing is sent to any ERP.
        </p>
        <label className="field">
          <span className="field__label">ERP instance</span>
          <select value={instanceId} onChange={(e) => setInstanceId(e.target.value)}>
            {list.map((i) => (
              <option key={i.instance_id} value={i.instance_id}>
                {i.label}
              </option>
            ))}
          </select>
        </label>
        {orderLoaded && (
          <JsonEditor label="Our order (canonical fields)" initial={orderLoaded} onChange={setOrder} rows={26} />
        )}
        <div className="actions">
          <button className="btn btn--primary" onClick={run} disabled={!instanceId || !order}>
            Run dry run
          </button>
        </div>
      </aside>

      <section className="stack">
        <Issues issues={issues} title="Something went wrong" />
        {!result && issues.length === 0 && (
          <p className="muted">Choose an instance, adjust the order if you like, and run.</p>
        )}
        {result && !result.ok && (
          <Issues issues={[result.error ?? "The order could not be mapped"]} title="The order would be rejected" />
        )}
        {result?.request && (
          <div className="panel">
            <h3 className="panel__title">Request</h3>
            {result.request.steps_before.length > 0 && (
              <ol className="steps">
                {result.request.steps_before.map((s) => (
                  <li key={s}>{s}</li>
                ))}
              </ol>
            )}
            <p className="mono request-line">
              <strong>{result.request.method}</strong> {result.request.url}
            </p>
            <table className="table">
              <tbody>
                {Object.entries(result.request.headers).map(([k, v]) => (
                  <tr key={k}>
                    <th className="mono">{k}</th>
                    <td className="mono">{v}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <h4 className="panel__subtitle">Body</h4>
            <Pre value={result.request.body} />
            <p className="muted">
              The ERP order ID will be read from: <span className="mono">{JSON.stringify(result.request.erp_order_id_from)}</span>
            </p>
          </div>
        )}
      </section>
      </div>
        {result && (
          <div className="panel">
            <h3 className="panel__title">Field mapping</h3>
            {result.differences.length > 0 && (
              <p className="muted">
                This instance has {result.differences.length} difference
                {result.differences.length === 1 ? "" : "s"} from the standard profile.
              </p>
            )}
            <table className="table">
              <thead>
                <tr>
                  <th>ERP field</th>
                  <th>Comes from</th>
                  <th>How</th>
                  <th>Value</th>
                  <th>Origin</th>
                </tr>
              </thead>
              <tbody>
                {result.rows.map((row) => (
                  <tr key={row.target} className={row.origin !== "Standard" ? "is-changed" : ""}>
                    <td className="mono">{row.target}</td>
                    <td className="mono">{row.source}</td>
                    <td>{row.how.join("; ") || "copy"}</td>
                    <td className="mono">{show(row.values)}</td>
                    <td>
                      <Badge value={row.origin} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
    </div>
  );
}

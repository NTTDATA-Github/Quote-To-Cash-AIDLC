import { useEffect, useState } from "react";
import { api, describeError, type Instance, type InstanceSummary, type StatusResult } from "./api";
import { Badge, Issues } from "./components";

interface Effective {
  operations: { fetch_status: { extract: Record<string, unknown> } };
}

export function StatusPage() {
  const [list, setList] = useState<InstanceSummary[]>([]);
  const [instanceId, setInstanceId] = useState("");
  const [inputs, setInputs] = useState<string[]>([]);
  const [fields, setFields] = useState<Record<string, string>>({});
  const [result, setResult] = useState<StatusResult | null>(null);
  const [issues, setIssues] = useState<string[]>([]);

  useEffect(() => {
    api
      .instances()
      .then((items) => {
        setList(items);
        if (items.length > 0) setInstanceId(items[0].instance_id);
      })
      .catch((e) => setIssues(describeError(e)));
  }, []);

  useEffect(() => {
    if (!instanceId) return;
    setResult(null);
    api
      .effective(instanceId)
      .then((profile) => {
        const keys = Object.keys((profile as unknown as Effective).operations.fetch_status.extract);
        setInputs(keys);
        setFields(Object.fromEntries(keys.map((k) => [k, ""])));
      })
      .catch((e) => setIssues(describeError(e)));
  }, [instanceId]);

  const test = async () => {
    setIssues([]);
    try {
      const { instance } = await api.instance(instanceId);
      setResult(await api.statusTest(instance as Instance, fields));
    } catch (e) {
      setIssues(describeError(e));
    }
  };

  return (
    <div className="split">
      <aside className="panel">
        <h2 className="panel__title">Status rules test</h2>
        <p className="muted">
          Type what the ERP would return and see which rule matches. Case and spaces are ignored.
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
        {inputs.map((key) => (
          <label key={key} className="field">
            <span className="field__label mono">{key}</span>
            <input
              className="mono"
              value={fields[key] ?? ""}
              onChange={(e) => setFields({ ...fields, [key]: e.target.value })}
            />
          </label>
        ))}
        <div className="actions">
          <button className="btn btn--primary" onClick={test} disabled={!instanceId}>
            Test
          </button>
        </div>
      </aside>

      <section className="stack">
        <Issues issues={issues} title="Something went wrong" />
        {result && (
          <div className="panel">
            <h3 className="panel__title">
              Result: <Badge value={result.result.status} />
            </h3>
            <p className="muted">
              {result.result.rule_number === null
                ? "No rule matched, so the order would not move. An operator would be warned."
                : `Rule ${result.result.rule_number} matched.`}
            </p>
            <table className="table">
              <thead>
                <tr>
                  <th className="num">#</th>
                  <th>When the ERP says</th>
                  <th>Our status</th>
                  <th>Rule from</th>
                </tr>
              </thead>
              <tbody>
                {result.rules.map((rule, index) => (
                  <tr key={index} className={result.result.rule_number === index + 1 ? "is-match" : ""}>
                    <td className="num">{index + 1}</td>
                    <td className="mono">
                      {Object.entries(rule.when)
                        .map(([field, values]) => `${field} is ${values.join(" or ")}`)
                        .join(" and ")}
                    </td>
                    <td>
                      <Badge value={rule.then} />
                    </td>
                    <td>
                      <Badge value={rule.origin} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}

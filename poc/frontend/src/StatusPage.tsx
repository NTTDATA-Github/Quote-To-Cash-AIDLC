import { useEffect, useState } from "react";
import { api, describeError, type Instance, type InstanceSummary, type StatusResult } from "./api";
import { ActionButton, Badge, Hint, Issues, PageHeader } from "./components";

interface Effective {
  operations: { fetch_status: { extract: Record<string, unknown> } };
}

export function StatusPage({ onGoToInstances }: { onGoToInstances: () => void }) {
  const [list, setList] = useState<InstanceSummary[]>([]);
  const [instanceId, setInstanceId] = useState("");
  const [inputs, setInputs] = useState<string[]>([]);
  const [sources, setSources] = useState<Record<string, unknown>>({});
  const [examples, setExamples] = useState<Record<string, string>>({});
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
        const extract = (profile as unknown as Effective).operations.fetch_status.extract;
        const keys = Object.keys(extract);
        setInputs(keys);
        setSources(extract);
        const rules = ((profile as unknown as { status_rules?: { when: Record<string, string[]> }[] }).status_rules ?? []);
        const found: Record<string, string> = {};
        for (const rule of rules) {
          for (const [field, values] of Object.entries(rule.when ?? {})) {
            if (!(field in found) && values.length > 0) found[field] = values.join(", ");
          }
        }
        setExamples(found);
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

  const header = (
    <PageHeader
      title="Status test"
      description="Enter the values an ERP returns to see which rule matches and the resulting order status."
    />
  );

  if (list.length === 0 && issues.length === 0) {
    return (
      <>
        {header}
        <div className="panel empty">
          <p className="muted">No instances available.</p>
          <button className="btn btn--primary" onClick={onGoToInstances}>
            Go to ERP instances
          </button>
        </div>
      </>
    );
  }

  return (
    <>
    {header}
    <div className="split">
      <aside className="panel">
        <h3 className="panel__title">ERP response values</h3>
        <label className="field">
          <span className="field__label">Instance</span>
          <select value={instanceId} onChange={(e) => setInstanceId(e.target.value)}>
            {list.map((i) => (
              <option key={i.instance_id} value={i.instance_id}>
                {i.label}
              </option>
            ))}
          </select>
        </label>
        <p className="field__hint">
          Response fields read by Read status. Leave a field empty if the ERP does not return it.
        </p>
        {inputs.map((key) => (
          <label key={key} className="field">
            <span className="field__label mono">{key}</span>
            <Hint>
              Response path:{" "}
              <span className="mono">
                {typeof sources[key] === "string" ? String(sources[key]) : JSON.stringify(sources[key])}
              </span>
            </Hint>
            <input
              className="mono"
              placeholder={examples[key] ? `e.g. ${examples[key].split(", ")[0]}` : "e.g. value returned by the ERP"}
              value={fields[key] ?? ""}
              onChange={(e) => setFields({ ...fields, [key]: e.target.value })}
            />
            {examples[key] && <Hint>Values used in rules: {examples[key]}</Hint>}
          </label>
        ))}
        <div className="actions">
          <ActionButton
            label="Test"
            variant="primary"
            onClick={() => void test()}
            disabledReason={!instanceId ? "Select an instance." : null}
          />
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
                ? "No rule matched. The order status is unchanged and an operator alert is raised."
                : `Rule ${result.result.rule_number} matched.`}
            </p>
            <table className="table">
              <thead>
                <tr>
                  <th className="num">#</th>
                  <th>Condition</th>
                  <th>Status</th>
                  <th>Defined in</th>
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
    </>
  );
}

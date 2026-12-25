import { useQuery } from "@tanstack/react-query";
import { Check, X } from "lucide-react";
import { useState } from "react";
import { Badge, Caption, Code, Panel, TextInput } from "@/components";
import { queries } from "@/data/queries";
import type { RuleTraceOutcome, StatusField, StatusRule } from "@/data/types";
import { OUTCOME } from "../wording";
import styles from "./StatusRules.module.css";

const TRACE: Record<RuleTraceOutcome, { icon: typeof Check | null; text: string }> = {
  matched: { icon: Check, text: "matches, wins" },
  no_match: { icon: X, text: "no match" },
  not_checked: { icon: null, text: "not checked" },
};

/** Type the values an ERP could send and see which rule wins, before saving anything. */
export function TryValues({
  rules,
  fields,
  sample,
}: {
  rules: StatusRule[];
  fields: StatusField[];
  sample: Record<string, string>;
}) {
  const [values, setValues] = useState(sample);
  const trial = useQuery(queries.statusTrial(rules, values));
  const result = trial.data;
  const winner = rules.find((r) => r.id === result?.matchedRuleId);

  return (
    <Panel title="Try values">
      <div className={styles.inputs}>
        {fields.map((f) => (
          <label key={f.key} className={styles.input}>
            <Code tone="field">{f.erpField}</Code>
            <TextInput
              mono
              maxLength={40}
              value={values[f.key] ?? ""}
              onChange={(e) => {
                setValues({ ...values, [f.key]: e.target.value });
              }}
            />
          </label>
        ))}
      </div>
      {result && (
        <>
          <div className={styles.result} aria-live="polite">
            Resellers would see{" "}
            <Badge tone={OUTCOME[result.outcome].tone} size="large">
              {OUTCOME[result.outcome].label}
            </Badge>
            <Caption>
              {winner
                ? `Rule ${rules.indexOf(winner) + 1}: ${winner.why}`
                : "No rule matched, so the status stays as it was and you get a warning."}
            </Caption>
          </div>
          <ol className={styles.trace} aria-label="How the rules were checked">
            {result.trace.map((t) => {
              const rule = rules.find((r) => r.id === t.ruleId);
              const { icon: Icon, text } = TRACE[t.outcome];
              return (
                <li key={t.ruleId} className={t.outcome === "matched" ? styles.traceWin : styles.traceRow}>
                  <code>{rule ? rules.indexOf(rule) + 1 : "?"}</code>
                  <span>{rule?.name}</span>
                  <span className={styles.traceOutcome}>
                    {Icon && <Icon aria-hidden="true" size={12} />}
                    {text}
                  </span>
                </li>
              );
            })}
          </ol>
        </>
      )}
    </Panel>
  );
}

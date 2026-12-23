import { Badge, Button, Caption, Field, Select } from "@/components";
import type { StatusRule, StatusRuleSet } from "@/data/types";
import { OUTCOME } from "../wording";
import { describeGroup } from "./ruleTree";
import styles from "./StatusRules.module.css";

interface RuleListProps {
  ruleSet: StatusRuleSet;
  rules: StatusRule[];
  erpShortName: string;
  selectedId: string | undefined;
  readOnly: boolean;
  onSelect: (id: string) => void;
  onAdd: () => void;
  onConnectionChange: (connectionId: string | undefined) => void;
}

const ALL = "";

export function RuleList(props: RuleListProps) {
  const { ruleSet, rules, erpShortName, selectedId, readOnly, onSelect, onAdd, onConnectionChange } = props;

  return (
    <section className={styles.listPanel} aria-label="Rules in order">
      {ruleSet.connectionsWithOwnRules.length > 0 && (
        <div className={styles.listHead}>
          <Field label="Rules for" inline>
            <Select
              aria-label="Rules for"
              value={ruleSet.connection?.id ?? ALL}
              onChange={(e) => {
                onConnectionChange(e.target.value === ALL ? undefined : e.target.value);
              }}
            >
              <option value={ALL}>All {erpShortName} connections</option>
              {ruleSet.connectionsWithOwnRules.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name} (with its own rules)
                </option>
              ))}
            </Select>
          </Field>
        </div>
      )}
      <ol className={styles.ruleList}>
        {rules.map((rule, i) => (
          <li key={rule.id}>
            <button
              type="button"
              className={styles.ruleButton}
              aria-current={rule.id === selectedId}
              onClick={() => {
                onSelect(rule.id);
              }}
            >
              <code className={styles.ruleNumber}>{i + 1}</code>
              <span className={styles.ruleText}>
                <span className={styles.ruleName}>{rule.name}</span>
                <Caption>When {describeGroup(rule.when, ruleSet.fields)}</Caption>
                {rule.scope.kind === "connection" && (
                  <span className={styles.scopeTag}>{rule.scope.connectionName} only</span>
                )}
              </span>
              <Badge tone={OUTCOME[rule.then].tone}>{OUTCOME[rule.then].label}</Badge>
            </button>
          </li>
        ))}
      </ol>
      <div className={styles.listFoot}>
        <Caption>Nothing matches: status stays the same, and you get a warning.</Caption>
        {!readOnly && <Button onClick={onAdd}>+ Add rule</Button>}
      </div>
    </section>
  );
}

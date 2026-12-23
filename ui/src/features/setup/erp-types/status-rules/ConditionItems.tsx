import { useState } from "react";
import { Button, Caption, Code, Segmented, Select, TextInput } from "@/components";
import type { Condition, ConditionGroup, ConditionOp, StatusField } from "@/data/types";
import { newId, oneOf } from "@/lib/ids";
import { OPERATOR, OPERATORS } from "../wording";
import { addItem, newCondition, parseValues, removeItem, setMatch } from "./ruleTree";
import styles from "./StatusRules.module.css";

interface ItemsProps {
  /** The rule's top-level group; every edit returns a new copy of it. */
  root: ConditionGroup;
  /** The group whose items are shown. */
  group: ConditionGroup;
  fields: StatusField[];
  readOnly: boolean;
  onChange: (root: ConditionGroup) => void;
}

const GROUP_MATCH = [
  { value: "all", label: "all of" },
  { value: "any", label: "any of" },
] as const;

function fieldName(fields: StatusField[], key: string): string {
  return fields.find((f) => f.key === key)?.erpField ?? key;
}

function ConditionRow({
  c,
  fields,
  onRemove,
}: {
  c: Condition;
  fields: StatusField[];
  onRemove?: () => void;
}) {
  const name = fieldName(fields, c.field);
  const op = OPERATOR[c.op];
  return (
    <li className={styles.condition}>
      <Code tone="field">{name}</Code>
      <span>{op.label}</span>
      {c.values.map((v) => (
        <Code key={v} tone="value">
          {v}
        </Code>
      ))}
      {onRemove && (
        <Button size="small" aria-label={`Remove condition: ${name} ${op.label}`} onClick={onRemove}>
          ×
        </Button>
      )}
    </li>
  );
}

function AddCondition({ fields, onAdd }: { fields: StatusField[]; onAdd: (c: Condition) => void }) {
  const [field, setField] = useState(fields[0]?.key ?? "");
  const [op, setOp] = useState<ConditionOp>("any_of");
  const [values, setValues] = useState("");
  const takesValues = OPERATOR[op].takesValues;
  const parsed = parseValues(values);
  const valid = field !== "" && (!takesValues || parsed.length > 0);

  return (
    <div className={styles.addCondition}>
      <Select
        aria-label="Field"
        value={field}
        onChange={(e) => {
          setField(e.target.value);
        }}
      >
        {fields.map((f) => (
          <option key={f.key} value={f.key}>
            {f.erpField}
          </option>
        ))}
      </Select>
      <Select
        aria-label="Operator"
        value={op}
        onChange={(e) => {
          setOp(oneOf(OPERATORS, e.target.value) ?? "any_of");
        }}
      >
        {OPERATORS.map((o) => (
          <option key={o} value={o}>
            {OPERATOR[o].label}
          </option>
        ))}
      </Select>
      {takesValues && (
        <TextInput
          mono
          aria-label="Values, separated by commas"
          placeholder="A, B"
          value={values}
          maxLength={200}
          onChange={(e) => {
            setValues(e.target.value);
          }}
        />
      )}
      <Button
        size="small"
        disabled={!valid}
        onClick={() => {
          onAdd(newCondition(newId("condition"), field, op, parsed));
          setValues("");
        }}
      >
        + Condition
      </Button>
    </div>
  );
}

/** The conditions and nested groups of one group, with controls to change them. */
export function ConditionItems({ root, group, fields, readOnly, onChange }: ItemsProps) {
  const remove = (id: string) => () => {
    onChange(removeItem(root, id));
  };

  return (
    <>
      <ul className={styles.items}>
        {group.items.map((item) =>
          item.kind === "condition" ? (
            <ConditionRow
              key={item.id}
              c={item}
              fields={fields}
              onRemove={readOnly ? undefined : remove(item.id)}
            />
          ) : (
            <li key={item.id} className={styles.group}>
              <div className={styles.groupHead}>
                <Caption>{group.match === "all" ? "and" : "or"}</Caption>
                <Segmented
                  label="Group match"
                  size="small"
                  options={GROUP_MATCH}
                  value={item.match}
                  disabled={readOnly}
                  onChange={(match) => {
                    onChange(setMatch(root, item.id, match));
                  }}
                />
                {!readOnly && (
                  <Button size="small" onClick={remove(item.id)}>
                    Remove group
                  </Button>
                )}
              </div>
              <ConditionItems
                root={root}
                group={item}
                fields={fields}
                readOnly={readOnly}
                onChange={onChange}
              />
            </li>
          ),
        )}
      </ul>
      {!readOnly && (
        <AddCondition
          fields={fields}
          onAdd={(c) => {
            onChange(addItem(root, group.id, c));
          }}
        />
      )}
    </>
  );
}

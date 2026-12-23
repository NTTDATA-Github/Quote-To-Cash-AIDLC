import {
  Badge,
  Button,
  Caption,
  Cluster,
  Field,
  Panel,
  Segmented,
  Select,
  Stack,
  TextInput,
} from "@/components";
import type { ConditionGroup, StatusField, StatusRule } from "@/data/types";
import { newId, oneOf } from "@/lib/ids";
import { OUTCOME, OUTCOMES } from "../wording";
import { ConditionItems } from "./ConditionItems";
import { addItem, newGroup } from "./ruleTree";
import styles from "./StatusRules.module.css";

interface RuleEditorProps {
  rule: StatusRule;
  position: number;
  fields: StatusField[];
  erpShortName: string;
  readOnly: boolean;
  onChange: (rule: StatusRule) => void;
  onDelete: () => void;
}

const MATCH_OPTIONS = [
  { value: "all", label: "all of these are true" },
  { value: "any", label: "any of these is true" },
] as const;

export function RuleEditor({
  rule,
  position,
  fields,
  erpShortName,
  readOnly,
  onChange,
  onDelete,
}: RuleEditorProps) {
  const scope =
    rule.scope.kind === "connection"
      ? `Own rule of ${rule.scope.connectionName}, checked first`
      : `All ${erpShortName} connections`;
  const setWhen = (when: ConditionGroup) => {
    onChange({ ...rule, when });
  };

  return (
    <Panel title={`Rule ${position}: ${rule.name}`} actions={<Caption>{scope}</Caption>}>
      {!readOnly && (
        <Field label="Name">
          <TextInput
            value={rule.name}
            maxLength={60}
            onChange={(e) => {
              onChange({ ...rule, name: e.target.value });
            }}
          />
        </Field>
      )}

      <Cluster gap="sm">
        <span className={styles.strong}>When</span>
        <Segmented
          label="Match"
          options={MATCH_OPTIONS}
          value={rule.when.match}
          disabled={readOnly}
          onChange={(match) => {
            setWhen({ ...rule.when, match });
          }}
        />
      </Cluster>

      <Stack gap="sm">
        <ConditionItems
          root={rule.when}
          group={rule.when}
          fields={fields}
          readOnly={readOnly}
          onChange={setWhen}
        />
        {!readOnly && (
          <Button
            size="small"
            className={styles.addGroup}
            onClick={() => {
              setWhen(addItem(rule.when, rule.when.id, newGroup(newId("group"))));
            }}
          >
            + Group
          </Button>
        )}
        <Caption>
          Operators: is any of, is none of, is empty, is not empty, contains, greater than, less than
        </Caption>
      </Stack>

      <div className={styles.then}>
        <span className={styles.strong}>Then resellers see</span>
        {readOnly ? (
          <Badge tone={OUTCOME[rule.then].tone}>{OUTCOME[rule.then].label}</Badge>
        ) : (
          <Select
            aria-label="Outcome"
            value={rule.then}
            onChange={(e) => {
              const then = oneOf(OUTCOMES, e.target.value);
              if (then) onChange({ ...rule, then });
            }}
          >
            {OUTCOMES.map((o) => (
              <option key={o} value={o}>
                {OUTCOME[o].label}
              </option>
            ))}
          </Select>
        )}
        {readOnly ? (
          <Caption>{rule.why}</Caption>
        ) : (
          <TextInput
            aria-label="Why"
            placeholder="Why, in plain words"
            value={rule.why}
            maxLength={160}
            className={styles.why}
            onChange={(e) => {
              onChange({ ...rule, why: e.target.value });
            }}
          />
        )}
      </div>

      {!readOnly && (
        <Cluster>
          <Button variant="danger" size="small" onClick={onDelete}>
            Delete rule
          </Button>
        </Cluster>
      )}
    </Panel>
  );
}

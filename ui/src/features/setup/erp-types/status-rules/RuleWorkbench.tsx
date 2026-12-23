import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button, Caption, Cluster, ErrorText, Stack } from "@/components";
import { api } from "@/data/api";
import { keys } from "@/data/queries";
import type { StatusRule, StatusRuleSet } from "@/data/types";
import { newId } from "@/lib/ids";
import { RuleEditor } from "./RuleEditor";
import { RuleList } from "./RuleList";
import { newGroup, replaceRule } from "./ruleTree";
import styles from "./StatusRules.module.css";
import { TryValues } from "./TryValues";

interface RuleWorkbenchProps {
  initial: StatusRuleSet;
  erpShortName: string;
  readOnly: boolean;
  onConnectionChange: (connectionId: string | undefined) => void;
}

/** One edit session over a rule set: pick a rule, edit it, try values, then save or discard. */
export function RuleWorkbench({ initial, erpShortName, readOnly, onConnectionChange }: RuleWorkbenchProps) {
  const queryClient = useQueryClient();
  const [rules, setRules] = useState<StatusRule[]>(initial.rules);
  const [selectedId, setSelectedId] = useState(initial.rules[0]?.id);
  const [dirty, setDirty] = useState(false);

  const ref = { typeId: initial.typeId, version: initial.version, connectionId: initial.connection?.id };
  const save = useMutation({
    mutationFn: () => api.saveStatusRules({ ...ref, rules }),
    onSuccess: (saved) => {
      queryClient.setQueryData(keys.statusRules(ref), saved);
    },
  });

  const edit = (next: StatusRule[]) => {
    setRules(next);
    setDirty(true);
  };

  const addRule = () => {
    const rule: StatusRule = {
      id: newId("rule"),
      name: "New rule",
      scope: { kind: "type" },
      when: newGroup(newId("group"), "all"),
      then: "NO_CHANGE",
      why: "",
    };
    edit([...rules, rule]);
    setSelectedId(rule.id);
  };

  const deleteRule = (id: string) => {
    const remaining = rules.filter((r) => r.id !== id);
    edit(remaining);
    setSelectedId(remaining[0]?.id);
  };

  const selected = rules.find((r) => r.id === selectedId);
  const position = selected ? rules.indexOf(selected) + 1 : 0;

  return (
    <Stack gap="lg">
      {!readOnly && (
        <Cluster justify="between">
          <Caption>
            {dirty
              ? "You have changes that aren't saved to the draft yet."
              : "Changes are saved to the draft."}
          </Caption>
          <Cluster>
            <Button
              disabled={!dirty || save.isPending}
              onClick={() => {
                setRules(initial.rules);
                setDirty(false);
              }}
            >
              Discard changes
            </Button>
            <Button
              variant="primary"
              disabled={!dirty || save.isPending}
              onClick={() => {
                save.mutate();
              }}
            >
              {save.isPending ? "Saving…" : "Save to draft"}
            </Button>
          </Cluster>
        </Cluster>
      )}
      {save.isError && (
        <p role="alert">
          <ErrorText>Couldn't save. {save.error.message}</ErrorText>
        </p>
      )}
      <div className={styles.workbench}>
        <RuleList
          ruleSet={initial}
          rules={rules}
          erpShortName={erpShortName}
          selectedId={selectedId}
          readOnly={readOnly}
          onSelect={setSelectedId}
          onAdd={addRule}
          onConnectionChange={onConnectionChange}
        />
        <Stack gap="lg">
          {selected && (
            <RuleEditor
              key={selected.id}
              rule={selected}
              position={position}
              fields={initial.fields}
              erpShortName={erpShortName}
              readOnly={readOnly}
              onChange={(next) => {
                edit(replaceRule(rules, next));
              }}
              onDelete={() => {
                deleteRule(selected.id);
              }}
            />
          )}
          <TryValues rules={rules} fields={initial.fields} sample={initial.sample} />
        </Stack>
      </div>
    </Stack>
  );
}

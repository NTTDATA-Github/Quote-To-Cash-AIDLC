import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import {
  Badge,
  Button,
  Caption,
  Code,
  IntegrationNote,
  Muted,
  Panel,
  QueryState,
  Stack,
  Table,
} from "@/components";
import { api } from "@/data/api";
import { keys, queries } from "@/data/queries";
import type { ErrorMatch, ErrorRule, ErrorRuleInput } from "@/data/types";
import { useErpType } from "../useErpType";
import { actionLabel, describeGiveUp, describeSchedule } from "../wording";
import { formatStatuses } from "./errorRuleSchema";
import { ErrorRuleForm } from "./ErrorRuleForm";
import styles from "./Errors.module.css";

function MatchText({ match }: { match: ErrorMatch }) {
  if (match.afterSending) return <>Timeout after sending an order</>;
  const codes = formatStatuses(match.statuses);
  if (match.header) {
    return (
      <>
        {codes} with{" "}
        <Code tone="plain">
          {match.header.name}: {match.header.value}
        </Code>
      </>
    );
  }
  if (match.messageContains) return <>{`${codes}, message contains "${match.messageContains}"`}</>;
  if (match.otherwise) return <>{codes}, anything else</>;
  return <>{codes}</>;
}

/** Which form is open: none, adding, or editing one rule. */
type Editing = { mode: "closed" } | { mode: "add" } | { mode: "edit"; rule: ErrorRule };

export function ErrorsPage() {
  const { type, edited, readOnly } = useErpType();
  const ref = { typeId: type.id, version: edited.version };
  const settings = useQuery(queries.errorSettings(ref));
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState<Editing>({ mode: "closed" });

  const save = useMutation({
    mutationFn: (rule: ErrorRuleInput) =>
      api.saveErrorRule({ ...ref, ruleId: editing.mode === "edit" ? editing.rule.id : undefined, rule }),
    onSuccess: (saved) => {
      queryClient.setQueryData(keys.errorSettings(ref), saved);
      setEditing({ mode: "closed" });
    },
  });

  const open = (next: Editing) => {
    save.reset();
    setEditing(next);
  };

  return (
    <Stack gap="lg">
      <IntegrationNote />
      <QueryState query={settings}>
        {({ rules, retry }) => (
          <Stack gap="lg">
            <Panel
              title="Rules, checked top to bottom"
              actions={
                !readOnly && (
                  <Button
                    onClick={() => {
                      open({ mode: "add" });
                    }}
                  >
                    Add rule
                  </Button>
                )
              }
            >
              <Table
                label="Error rules"
                headers={[
                  `When ${type.shortName} answers`,
                  "We treat it as",
                  "Resellers are told",
                  <span key="a" className="visually-hidden">
                    Actions
                  </span>,
                ]}
              >
                {rules.map((rule) => {
                  const action = actionLabel(rule.action, type.shortName);
                  return (
                    <tr key={rule.id}>
                      <td>
                        <MatchText match={rule.match} />
                      </td>
                      <td>
                        <Badge tone={action.tone}>{action.label}</Badge>
                      </td>
                      <td>
                        {rule.resellerMessage ? (
                          `"${rule.resellerMessage}"`
                        ) : (
                          <Caption>{rule.silentNote ?? "Nothing"}</Caption>
                        )}
                      </td>
                      <td>
                        {rule.builtIn ? (
                          <Caption>Built in</Caption>
                        ) : (
                          !readOnly && (
                            <Button
                              aria-label={`Edit rule: ${formatStatuses(rule.match.statuses)}`}
                              onClick={() => {
                                open({ mode: "edit", rule });
                              }}
                            >
                              Edit
                            </Button>
                          )
                        )}
                      </td>
                    </tr>
                  );
                })}
              </Table>
              {readOnly && (
                <Caption as="p">
                  v{edited.version} is live and read-only. Pick the draft to change its rules.
                </Caption>
              )}
            </Panel>

            {editing.mode !== "closed" && (
              <ErrorRuleForm
                key={editing.mode === "edit" ? editing.rule.id : "new"}
                rule={editing.mode === "edit" ? editing.rule : undefined}
                erpShortName={type.shortName}
                saving={save.isPending}
                saveError={save.error?.message}
                onSave={(rule) => {
                  save.mutate(rule);
                }}
                onCancel={() => {
                  open({ mode: "closed" });
                }}
              />
            )}

            <Panel title="Retries">
              <dl className={styles.facts}>
                <div>
                  <dt>Retry schedule</dt>
                  <dd>{describeSchedule(retry)}</dd>
                </div>
                <div>
                  <dt>Give up after</dt>
                  <dd>{describeGiveUp(retry)}</dd>
                </div>
                <div>
                  <dt>Read only the message at</dt>
                  <dd>
                    <Code>{retry.messagePath}</Code>
                  </dd>
                </div>
              </dl>
            </Panel>
            <Muted as="p">
              "Timeout after sending" is never retried blindly: we look the order up in {type.shortName}{" "}
              first, so it can't be created twice.
            </Muted>
          </Stack>
        )}
      </QueryState>
    </Stack>
  );
}

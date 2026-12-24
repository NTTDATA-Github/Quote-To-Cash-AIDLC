import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { IntegrationNote, Muted, QueryState, Stack } from "@/components";
import { queries } from "@/data/queries";
import { useErpType } from "../useErpType";
import { RuleWorkbench } from "./RuleWorkbench";

export function StatusRulesPage() {
  const { type, edited, readOnly } = useErpType();
  const [connectionId, setConnectionId] = useState<string | undefined>(undefined);
  const ref = { typeId: type.id, version: edited.version, connectionId };
  const ruleSet = useQuery(queries.statusRules(ref));

  return (
    <Stack gap="lg">
      <IntegrationNote />
      <Muted as="p">
        {type.shortName} sends codes in one or more fields. Rules turn them into what resellers see. They're
        checked top to bottom and the first match wins. Custom rules for one connection are checked first.
      </Muted>
      <QueryState query={ruleSet}>
        {(set) => (
          <RuleWorkbench
            // A fresh copy of the server data starts a fresh edit session.
            key={`${String(ruleSet.dataUpdatedAt)}-${connectionId ?? "type"}`}
            initial={set}
            erpShortName={type.shortName}
            readOnly={readOnly}
            onConnectionChange={setConnectionId}
          />
        )}
      </QueryState>
    </Stack>
  );
}

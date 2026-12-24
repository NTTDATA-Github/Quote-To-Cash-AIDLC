import { useMutation, useQuery } from "@tanstack/react-query";
import { clsx } from "clsx";
import { useId, useState } from "react";
import { Field, IntegrationNote, QueryState, Segmented, Select, Stack } from "@/components";
import { testerApi } from "@/data/tester/api";
import { testerQueries } from "@/data/tester/queries";
import type { RequestRef, RunMode, RunResult, TesterSetup } from "@/data/tester/types";
import type { Id } from "@/data/types";
import { useErpType } from "../useErpType";
import { RequestPanel } from "./RequestPanel";
import { ResponsePanel } from "./ResponsePanel";
import styles from "./Tester.module.css";

export function RequestTesterPage() {
  const { type } = useErpType();
  const setup = useQuery(testerQueries.setup(type.id));
  return (
    <Stack gap="lg">
      <IntegrationNote />
      <QueryState query={setup}>
        {(s) =>
          s.connections.length === 0 || s.operations.length === 0 ? (
            <p>{type.name} has no requests to try yet.</p>
          ) : (
            <TesterWorkbench setup={s} erpName={type.name} erpShortName={type.shortName} />
          )
        }
      </QueryState>
    </Stack>
  );
}

function first<T>(list: T[]): T {
  const item = list[0];
  if (item === undefined) throw new Error("The tester setup is empty.");
  return item;
}

function refKey(ref: RequestRef, mode: RunMode): string {
  return [ref.connectionId, ref.orderId, ref.operationId, mode].join("|");
}

interface WorkbenchProps {
  setup: TesterSetup;
  erpName: string;
  erpShortName: string;
}

function TesterWorkbench({ setup, erpName, erpShortName }: WorkbenchProps) {
  const journeyId = useId();
  const [connectionId, setConnectionId] = useState<Id>(first(setup.connections).id);
  const [orderId, setOrderId] = useState<Id>(setup.orders[0]?.id ?? "");
  const [mode, setMode] = useState<RunMode>("preview");
  const [operationId, setOperationId] = useState<Id>(
    setup.operations.find((o) => o.id === "status")?.id ?? first(setup.operations).id,
  );
  const [results, setResults] = useState<Record<string, RunResult>>({});

  const ref: RequestRef = { typeId: setup.typeId, connectionId, orderId, operationId };
  const key = refKey(ref, mode);
  const connection = setup.connections.find((c) => c.id === connectionId) ?? first(setup.connections);
  const operation = setup.operations.find((o) => o.id === operationId) ?? first(setup.operations);
  const blocked = mode === "live" && operation.writes && connection.environment !== "test";
  const testConnection = setup.connections.find((c) => c.environment === "test");

  const request = useQuery(testerQueries.request(ref));
  const run = useMutation({
    mutationFn: (input: RequestRef & { mode: RunMode }) => testerApi.runRequest(input),
    onSuccess: (result, input) => {
      setResults((prev) => ({ ...prev, [refKey(input, input.mode)]: result }));
    },
  });

  return (
    <Stack gap="lg">
      <div className={styles.controls}>
        <Field label="Connection">
          <Select
            className={styles.picker}
            value={connectionId}
            onChange={(e) => {
              setConnectionId(e.target.value);
              run.reset();
            }}
          >
            {setup.connections.map((c) => (
              <option key={c.id} value={c.id}>
                {c.label}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Order">
          <Select
            className={styles.picker}
            value={orderId}
            onChange={(e) => {
              setOrderId(e.target.value);
              run.reset();
            }}
          >
            {setup.orders.map((o) => (
              <option key={o.id} value={o.id}>
                {o.label}
              </option>
            ))}
          </Select>
        </Field>
        <div className={styles.mode}>
          <span className={styles.lab} aria-hidden="true">
            Mode
          </span>
          <Segmented
            label="Mode"
            value={mode}
            onChange={(m) => {
              setMode(m);
              run.reset();
            }}
            options={[
              { value: "preview", label: "Preview only" },
              { value: "live", label: "Send for real" },
            ]}
          />
        </div>
        <p className={styles.modeNote}>
          {mode === "preview"
            ? `Nothing reaches ${erpShortName}. You see the exact request this would send.`
            : "Reading is safe on any system. Sending orders is only allowed on test systems."}
        </p>
      </div>
      <div className={styles.layout}>
        <nav aria-labelledby={journeyId} className={styles.journey}>
          <h2 id={journeyId} className={styles.lab}>
            An order's journey
          </h2>
          <ul className={styles.operations}>
            {setup.operations.map((o) => (
              <li key={o.id}>
                <button
                  type="button"
                  className={styles.operation}
                  aria-current={o.id === operationId ? "true" : undefined}
                  onClick={() => {
                    setOperationId(o.id);
                    run.reset();
                  }}
                >
                  <span className={clsx(styles.method, o.method === "POST" && styles.methodPost)}>
                    {o.method}
                  </span>
                  <span className={styles.operationText}>
                    <span className={styles.operationName}>{o.name}</span>
                    <span className={styles.operationWhen}>{o.when}</span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </nav>
        <QueryState query={request}>
          {(prepared) => (
            <RequestPanel
              key={key}
              request={prepared}
              erpName={erpName}
              running={run.isPending}
              blocked={blocked}
              onRun={() => {
                run.mutate({ ...ref, mode });
              }}
            />
          )}
        </QueryState>
        <ResponsePanel
          key={key}
          refWithMode={{ ...ref, mode }}
          result={results[key]}
          blocked={blocked}
          runError={run.error?.message}
          emptyText={
            blocked
              ? `Sending orders for real only works on a test system, so no real order is ever created by accident.${testConnection ? ` Pick "${testConnection.label}" above.` : ""}`
              : mode === "preview"
                ? "Press Run. Preview sends nothing — nothing comes back to show here."
                : `Press Run to send this to ${erpShortName} and see the answer.`
          }
        />
      </div>
    </Stack>
  );
}

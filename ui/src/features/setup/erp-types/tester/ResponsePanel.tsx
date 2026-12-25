import { useMutation } from "@tanstack/react-query";
import { clsx } from "clsx";
import { Check } from "lucide-react";
import { useId, useState } from "react";
import { Badge, Button, ButtonLink, CodeBlock, ErrorText } from "@/components";
import { testerApi } from "@/data/tester/api";
import type { RequestRef, RunMode, RunResult } from "@/data/tester/types";
import styles from "./Tester.module.css";

const clock = new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit" });

interface ResponsePanelProps {
  refWithMode: RequestRef & { mode: RunMode };
  result: RunResult | undefined;
  blocked: boolean;
  runError: string | undefined;
  emptyText: string;
}

/** "200" for a real success; any other status (e.g. NetSuite's "not found" 404 for
 * `find_existing` — a normal, expected answer, not an error) is shown bare, never with a
 * misleading "OK" tacked on regardless of what the status actually was. */
function statusText(httpStatus: number | null): string {
  if (httpStatus === null) return "";
  return httpStatus >= 200 && httpStatus < 300 ? `${httpStatus} OK` : `${httpStatus}`;
}

/** "Not run yet", "Saved answer from 10:52 · 200 OK", "200 OK · 412 ms", "404 · 110 ms",
 * "Preview only — nothing was sent", "Failed: …" or "Blocked on live systems". */
export function resultBadge(result: RunResult | undefined, blocked: boolean) {
  if (blocked) return { tone: "danger", text: "Blocked on live systems" } as const;
  if (!result) return { tone: "neutral", text: "Not run yet" } as const;
  if (result.error) return { tone: "danger", text: `Failed: ${result.error}` } as const;
  if (result.mode === "preview") {
    if (result.savedAt && result.httpStatus !== null) {
      return {
        tone: "success",
        text: `Saved answer from ${clock.format(new Date(result.savedAt))} · ${statusText(result.httpStatus)}`,
      } as const;
    }
    return { tone: "neutral", text: "Preview only — nothing was sent" } as const;
  }
  const status = result.httpStatus !== null ? `${statusText(result.httpStatus)} · ` : "";
  return { tone: "success", text: `${status}${result.durationMs ?? 0} ms` } as const;
}

/** What the ERP answered and what the portal made of it. */
export function ResponsePanel({ refWithMode, result, blocked, runError, emptyText }: ResponsePanelProps) {
  const headId = useId();
  const understoodId = useId();
  const [raw, setRaw] = useState(false);
  const save = useMutation({ mutationFn: () => testerApi.saveTestExample(refWithMode) });
  const badge = resultBadge(result, blocked);
  const shown = blocked ? undefined : result;
  return (
    <div className={styles.answer}>
      <section className={styles.panel} aria-labelledby={headId}>
        <div className={styles.answerHead}>
          <h2 id={headId}>What came back</h2>
          <Badge tone={badge.tone}>{badge.text}</Badge>
        </div>
        {runError && !blocked && (
          <p role="alert">
            <ErrorText>Couldn't run it. {runError}</ErrorText>
          </p>
        )}
        {shown ? (
          <>
            {raw ? (
              <CodeBlock label="Raw answer">{shown.raw}</CodeBlock>
            ) : (
              <ul className={styles.values} aria-label="Readable view">
                {shown.values.map((v) => (
                  <li key={v.key} className={styles.value}>
                    <span className={styles.mono}>
                      <span className={styles.valueKey}>{v.key}</span>:{" "}
                      <span className={styles.valueText}>{v.value === "" ? '""' : v.value}</span>
                    </span>
                    <span className={clsx(styles.usedFor, v.usedFor === null && styles.notUsed)}>
                      {v.usedFor ?? "Not used"}
                    </span>
                  </li>
                ))}
              </ul>
            )}
            <p className={styles.caption}>
              {raw ? "Raw answer. " : "Readable view. "}
              <button
                type="button"
                className={styles.linkButton}
                onClick={() => {
                  setRaw(!raw);
                }}
              >
                {raw ? "Show readable view" : "Show raw answer"}
              </button>
            </p>
          </>
        ) : (
          <p className={styles.empty}>{emptyText}</p>
        )}
      </section>
      {shown && !shown.error && (
        <section className={styles.understood} aria-labelledby={understoodId}>
          <h2 id={understoodId}>What the portal understood</h2>
          <dl className={styles.understoodList}>
            {shown.understood.map((u) => (
              <div key={u.label}>
                <dt>{u.label}</dt>
                <dd>{u.value}</dd>
              </div>
            ))}
          </dl>
          <div className={styles.understoodActions}>
            <Button
              className={styles.successButton}
              disabled={save.isPending || save.isSuccess}
              onClick={() => {
                save.mutate();
              }}
            >
              {save.isPending ? "Saving…" : "Save as a test example"}
            </Button>
            <ButtonLink
              className={styles.successButton}
              to="/setup/erp-types/$typeId/mapping"
              params={{ typeId: refWithMode.typeId }}
              search={(prev) => prev}
            >
              Not right? Fix the mapping
            </ButtonLink>
          </div>
          {save.data && (
            <p role="status" className={styles.savedNote}>
              <Check aria-hidden="true" size={14} className={styles.savedIcon} />
              Saved as a test example: {save.data.name}. It runs again on every change.
            </p>
          )}
          {save.isError && (
            <p role="alert">
              <ErrorText>Couldn't save it. {save.error.message}</ErrorText>
            </p>
          )}
        </section>
      )}
    </div>
  );
}

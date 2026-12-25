import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Badge, Caption, Code, Panel, QueryState, Segmented, Split, type Tone } from "@/components";
import { typeDocumentQueries } from "@/data/typeDocument/queries";
import type { CheckState, DocumentView } from "@/data/typeDocument/types";
import { useErpType } from "../useErpType";
import styles from "./TypeJsonPage.module.css";

const CHECK_TONE: Record<CheckState, Tone> = {
  pass: "success",
  fail: "danger",
  waiting: "progress",
};

type ViewMode = "type" | "merged";

/** The file's text with line numbers, changed lines marked (not edited here - FE-03 is
 * the minimal read-only view; editing, the assistant and version compare already have a
 * real fixture API in `data/typeDocument` and can follow in a later ticket). */
function DocumentText({ text, changedLines }: { text: string; changedLines: number[] }) {
  const changed = new Set(changedLines);
  return (
    <div className={styles.lines} aria-label="Setup JSON">
      {text.split("\n").map((line, i) => {
        const n = i + 1;
        return (
          <div key={n} className={changed.has(n) ? styles.lineChanged : styles.line}>
            <span className={styles.lineNumber}>{n}</span>
            <span className={styles.lineMark} aria-hidden="true">
              {changed.has(n) ? "±" : ""}
            </span>
            <span>{line}</span>
          </div>
        );
      })}
    </div>
  );
}

function Checks({ checks }: { checks: DocumentView["checks"] }) {
  return (
    <Panel title="Checks before saving">
      <ul className={styles.checks}>
        {checks.map((c) => (
          <li key={c.id}>
            <Badge tone={CHECK_TONE[c.state]}>{c.label}</Badge>
            {c.detail && <Caption as="p">{c.detail}</Caption>}
          </li>
        ))}
      </ul>
    </Panel>
  );
}

function Changes({ version, changes }: { version: number; changes: string[] }) {
  return (
    <Panel title={`Changed in draft v${version}`}>
      {changes.length === 0 ? (
        <Caption as="p">Nothing changed from the previous version yet.</Caption>
      ) : (
        <ul className={styles.changes}>
          {changes.map((c, i) => (
            <li key={i}>{c}</li>
          ))}
        </ul>
      )}
      <Caption as="p">Changed lines are marked in the file.</Caption>
    </Panel>
  );
}

function TabMap({ tabMap }: { tabMap: DocumentView["tabMap"] }) {
  return (
    <Panel title="How the tabs map to this file">
      <ul className={styles.tabMap}>
        {tabMap.map((m) => (
          <li key={m.keys}>
            <Code>{m.keys}</Code> → {m.tab}
          </li>
        ))}
      </ul>
    </Panel>
  );
}

function DocumentPanel({ view }: { view: DocumentView }) {
  const [mode, setMode] = useState<ViewMode>("type");
  const merged = view.merged;
  const showingMerged = mode === "merged" && merged !== null;
  const showing = showingMerged ? merged.text : view.text;
  const changedLines = showingMerged ? merged.changedLines : view.changedLines;

  return (
    <Panel
      flush
      title="Setup file"
      actions={
        merged && (
          <Segmented
            label="Show"
            size="small"
            value={mode}
            onChange={setMode}
            options={[
              { value: "type", label: `Draft v${view.version}` },
              { value: "merged", label: `What ${merged.connection.name} runs (merged)` },
            ]}
          />
        )
      }
    >
      <div className={styles.modeCaption}>
        <Caption as="p">
          {showingMerged
            ? "Read-only: the ERP type, plus this connection's own changes. Lines marked ± differ from the ERP type."
            : "Shared by every connection using this ERP type. Every other tab edits this same file."}
        </Caption>
      </div>
      <DocumentText text={showing} changedLines={changedLines} />
    </Panel>
  );
}

export function TypeJsonPage() {
  const { type, edited } = useErpType();
  const document = useQuery(typeDocumentQueries.document({ typeId: type.id, version: edited.version }));
  return (
    <QueryState query={document}>
      {(view) => (
        <Split
          main={<DocumentPanel view={view} />}
          side={
            <>
              <Checks checks={view.checks} />
              <Changes version={view.version} changes={view.changes} />
              <TabMap tabMap={view.tabMap} />
            </>
          }
        />
      )}
    </QueryState>
  );
}

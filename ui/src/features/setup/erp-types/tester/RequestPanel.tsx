import { clsx } from "clsx";
import { useState } from "react";
import { Button, Caption, Table } from "@/components";
import type { PreparedRequest, RequestPart } from "@/data/tester/types";
import { HIDDEN, originLabel, ORIGINS, toCurl } from "./curl";
import styles from "./Tester.module.css";

interface RequestPanelProps {
  request: PreparedRequest;
  erpName: string;
  running: boolean;
  blocked: boolean;
  onRun: () => void;
}

const ORIGIN_CLASS = {
  connection: styles.fromConnection,
  setup: styles.fromSetup,
  order: styles.fromOrder,
  secret: styles.fromSecret,
};

const SWATCH_CLASS = {
  connection: styles.swatchConnection,
  setup: styles.swatchSetup,
  order: styles.swatchOrder,
  secret: styles.swatchSecret,
};

type CopyState = "idle" | "copied" | "failed";

function PartsTable({ label, parts }: { label: string; parts: RequestPart[] }) {
  return (
    <Table label={label} headers={["Name", "Value", "Comes from"]}>
      {parts.map((p) => (
        <tr key={p.name}>
          <td className={styles.mono}>{p.name}</td>
          <td className={styles.mono}>{p.value ?? HIDDEN}</td>
          <td className={styles.comesFrom}>{p.comesFrom}</td>
        </tr>
      ))}
    </Table>
  );
}

/** The selected request: its address coloured by origin, how we sign in, and its parts. */
export function RequestPanel({ request, erpName, running, blocked, onRun }: RequestPanelProps) {
  const [showHeaders, setShowHeaders] = useState(false);
  const [copy, setCopy] = useState<CopyState>("idle");
  const { operation } = request;

  const copyCurl = () => {
    if (typeof navigator.clipboard === "undefined") {
      setCopy("failed");
      return;
    }
    navigator.clipboard.writeText(toCurl(request)).then(
      () => {
        setCopy("copied");
      },
      () => {
        setCopy("failed");
      },
    );
  };

  return (
    <section className={styles.panel} aria-label={`Request: ${operation.name}`}>
      <div className={styles.urlRow}>
        <div className={styles.url}>
          <span className={clsx(styles.method, operation.method === "POST" && styles.methodPost)}>
            {operation.method}
          </span>
          <span className={styles.urlText}>
            {request.url.map((s, i) => {
              const where = s.from
                ? `${originLabel(s.origin, erpName)}: ${s.from}`
                : originLabel(s.origin, erpName);
              return (
                // Segments come in a fixed order from the server, so their position is a stable key.
                <span key={i} className={ORIGIN_CLASS[s.origin]} title={where}>
                  {s.origin === "secret" ? HIDDEN : s.text}
                  <span className="visually-hidden"> ({where})</span>
                </span>
              );
            })}
          </span>
        </div>
        <Button variant="primary" className={styles.run} disabled={blocked || running} onClick={onRun}>
          {running ? "Running…" : "Run"}
        </Button>
      </div>
      <ul className={styles.legend} aria-label="Colours in the address">
        {ORIGINS.map((o) => (
          <li key={o}>
            <span className={clsx(styles.swatch, SWATCH_CLASS[o])} aria-hidden="true" />
            {originLabel(o, erpName)}
          </li>
        ))}
      </ul>
      <p className={styles.signIn}>
        <svg
          width="16"
          height="16"
          viewBox="0 0 24 24"
          fill="none"
          aria-hidden="true"
          className={styles.clock}
        >
          <path d="M12 8v4l3 2" />
          <circle cx="12" cy="12" r="9" />
        </svg>
        <span>{request.signIn}</span>
      </p>
      <div>
        <h3 className={styles.lab}>{request.partsTitle}</h3>
        <PartsTable label={request.partsTitle} parts={request.parts} />
        <div className={styles.links}>
          <Button
            size="small"
            aria-expanded={showHeaders}
            onClick={() => {
              setShowHeaders(!showHeaders);
            }}
          >
            Headers ({request.headers.length})
          </Button>
          <Button size="small" onClick={copyCurl}>
            Copy as cURL, secrets hidden
          </Button>
          <span role="status" className={styles.copyStatus}>
            {copy === "copied" && "Copied"}
            {copy === "failed" && "Couldn't copy. Your browser blocked the clipboard."}
          </span>
        </div>
        {showHeaders && (
          <div className={styles.headers}>
            <PartsTable label="Headers" parts={request.headers} />
            <Caption as="p">Secrets are filled in by the server and never shown here.</Caption>
          </div>
        )}
      </div>
    </section>
  );
}

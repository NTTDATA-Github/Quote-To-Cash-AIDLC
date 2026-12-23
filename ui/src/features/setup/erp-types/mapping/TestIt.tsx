import { useMemo, useState } from "react";
import { Badge, Caption, Table, TextInput } from "@/components";
import { evaluateTest, runExamples, testInputNames } from "@/data/mapping/engine";
import type { LiveTest, SavedExample, SourceField } from "@/data/mapping/types";
import styles from "./Mapping.module.css";

interface TestItProps {
  test: LiveTest;
  sources: SourceField[];
  examples: SavedExample[];
}

/** Type values and see what the field becomes; saved examples are run again on every change. */
export function TestIt({ test, sources, examples }: TestItProps) {
  const names = testInputNames(test);
  const [inputs, setInputs] = useState<Record<string, string>>(() =>
    Object.fromEntries(names.map((n) => [n, sources.find((s) => s.name === n)?.sample ?? ""])),
  );
  const output = useMemo(() => evaluateTest(test, inputs), [test, inputs]);
  const runs = useMemo(() => runExamples(test, examples), [test, examples]);
  return (
    <div>
      <h3 className={styles.lab}>Test it</h3>
      <div className={styles.testRow}>
        {names.map((n) => (
          <label key={n} className={styles.testInput}>
            <span className={styles.mono}>{n}</span>
            <TextInput
              mono
              className={test.kind === "last_chars" ? styles.wideInput : styles.narrowInput}
              maxLength={80}
              value={inputs[n] ?? ""}
              onChange={(e) => {
                setInputs({ ...inputs, [n]: e.target.value });
              }}
            />
          </label>
        ))}
        <span className={styles.equals} aria-hidden="true">
          =
        </span>
        <output className={styles.output} aria-live="polite" aria-label="Result">
          {output ?? "empty (see What if…)"}
        </output>
      </div>
      {examples.length > 0 && (
        <>
          <Table label="Saved examples" headers={["Saved example", "Should give", "Now"]}>
            {examples.map((ex) => {
              const run = runs.find((r) => r.exampleId === ex.id);
              return (
                <tr key={ex.id}>
                  <td className={styles.mono}>{ex.label}</td>
                  <td className={styles.mono}>{ex.expected}</td>
                  <td>
                    {run?.passed ? <Badge tone="success">Pass</Badge> : <Badge tone="danger">Fail</Badge>}
                  </td>
                </tr>
              );
            })}
          </Table>
          <Caption as="p">
            Saved examples run again on every change, so nobody breaks this by accident.
          </Caption>
        </>
      )}
    </div>
  );
}

import { Link } from "@tanstack/react-router";
import { clsx } from "clsx";
import { useId, useMemo, useState } from "react";
import { Button, Caption, Cluster, Code, ErrorText, Select } from "@/components";
import type { FieldMappingChange } from "@/data/mapping/api";
import {
  MISSING_CHOICES,
  type FieldMapping,
  type MappingSet,
  type MissingChoice,
  type Transform,
} from "@/data/mapping/types";
import type { Id } from "@/data/types";
import { oneOf } from "@/lib/ids";
import styles from "./Mapping.module.css";
import {
  availableSources,
  CHOOSABLE_TRANSFORMS,
  missingLabel,
  SOURCE_TRANSFORMS,
  TRANSFORM_LABEL,
} from "./mappingWording";
import { SourcePicker } from "./SourcePicker";
import { TestIt } from "./TestIt";

interface FieldDetailProps {
  field: FieldMapping;
  set: MappingSet;
  erpName: string;
  erpShortName: string;
  readOnly: boolean;
  saving: boolean;
  saveError: string | undefined;
  savedNote: string | null;
  onSave: (change: FieldMappingChange) => void;
}

function initialMissing(field: FieldMapping): Record<Id, MissingChoice> {
  return Object.fromEntries(field.missing.map((m) => [m.id, m.choice]));
}

/** The selected field: where it comes from, how it is made, what the sample gives, and how to test it. */
export function FieldDetail({
  field,
  set,
  erpName,
  erpShortName,
  readOnly,
  saving,
  saveError,
  savedNote,
  onSave,
}: FieldDetailProps) {
  const titleId = useId();
  const howId = useId();
  const [transform, setTransform] = useState<Transform>(field.transform);
  const [missing, setMissing] = useState(initialMissing(field));
  const initialSource = field.sources[0]?.name ?? null;
  const [source, setSource] = useState<string | null>(initialSource);
  const [pickerOpen, setPickerOpen] = useState(
    SOURCE_TRANSFORMS.includes(field.transform) && field.sources.length === 0,
  );
  const needsSource = SOURCE_TRANSFORMS.includes(transform);
  const sourcePool = useMemo(
    () => availableSources(set.fields, field.direction),
    [set.fields, field.direction],
  );
  const chosenSample = source ? sourcePool.find((s) => s.name === source)?.sample : undefined;
  const dirty =
    transform !== field.transform ||
    field.missing.some((m) => missing[m.id] !== m.choice) ||
    (needsSource && source !== initialSource);

  function chooseTransform(t: Transform) {
    setTransform(t);
    if (SOURCE_TRANSFORMS.includes(t) && !source) setPickerOpen(true);
  }

  // A chosen source previews as its own sample value - exact for Copy, an approximation
  // for Look up/Translate until the field is saved and the real engine runs it.
  const previewValue = needsSource && source ? (chosenSample ?? field.sampleResult) : field.sampleResult;
  const previewUnset = !(needsSource && source) && field.transform === "unset";

  const scopeText =
    field.connectionId !== null && set.connection
      ? `Only ${set.connection.name} · its own change`
      : `All ${erpShortName} connections`;
  const jsonLink = { to: "/setup/erp-types/$typeId/json", params: { typeId: set.typeId } } as const;

  return (
    <section className={styles.detail} aria-labelledby={titleId}>
      <div className={styles.detailHead}>
        <div>
          <h2 id={titleId} className={styles.fieldTitle}>
            {field.target}
          </h2>
          <Code>{field.technicalName}</Code>
        </div>
        <span className={styles.scopeTag}>{scopeText}</span>
      </div>

      <div>
        <h3 className={styles.lab}>Made from</h3>
        {readOnly || !needsSource ? (
          field.sources.length === 0 ? (
            <Caption>No {erpShortName} field chosen yet.</Caption>
          ) : (
            <ul className={styles.sources}>
              {field.sources.map((s) => (
                <li key={s.name} className={styles.source}>
                  <span className={styles.sourceName}>{s.name}</span>
                  <span className={styles.sourceSample}>{s.sample === "" ? '""' : s.sample}</span>
                </li>
              ))}
            </ul>
          )
        ) : source && !pickerOpen ? (
          <div className={styles.sourcesRow}>
            <span className={styles.source}>
              <span className={styles.sourceName}>{source}</span>
              <span className={styles.sourceSample}>{chosenSample === "" ? '""' : chosenSample}</span>
            </span>
            <Button
              size="small"
              onClick={() => {
                setPickerOpen(true);
              }}
            >
              Change
            </Button>
          </div>
        ) : (
          <SourcePicker
            erpShortName={erpShortName}
            options={sourcePool}
            onPick={(name) => {
              setSource(name);
              setPickerOpen(false);
            }}
            onCancel={
              source
                ? () => {
                    setPickerOpen(false);
                  }
                : undefined
            }
          />
        )}
      </div>

      <div>
        <h3 className={styles.lab} id={howId}>
          How
        </h3>
        {readOnly ? (
          <ul className={styles.recipes} aria-labelledby={howId}>
            {CHOOSABLE_TRANSFORMS.map((t) => (
              <li key={t} className={clsx(styles.recipe, t === transform && styles.recipeOn)}>
                {TRANSFORM_LABEL[t]}
                {t === transform && <span className="visually-hidden"> (used)</span>}
              </li>
            ))}
          </ul>
        ) : (
          <div role="group" aria-labelledby={howId} className={styles.recipes}>
            {CHOOSABLE_TRANSFORMS.map((t) => (
              <button
                key={t}
                type="button"
                aria-pressed={t === transform}
                className={clsx(styles.recipe, t === transform && styles.recipeOn)}
                onClick={() => {
                  chooseTransform(t);
                }}
              >
                {TRANSFORM_LABEL[t]}
              </button>
            ))}
          </div>
        )}
        {transform !== field.transform && (
          <Caption as="p">
            Changed from {TRANSFORM_LABEL[field.transform]} to {TRANSFORM_LABEL[transform]}. Save the field to
            the draft to keep it.
          </Caption>
        )}
      </div>

      <div className={styles.formula}>
        <p className={styles.sentence}>
          {field.formula.map((part, i) =>
            part.kind === "word" ? (
              // Formula parts have no IDs and never move, so their position is a stable key.
              <span key={i}>{part.text}</span>
            ) : (
              <Code key={i} tone={part.kind}>
                {part.text}
              </Code>
            ),
          )}
        </p>
        <div className={styles.formulaFoot}>
          <Caption>
            Reads like a sentence.{" "}
            <Link {...jsonLink} search={(prev) => prev}>
              See it in the JSON
            </Link>
          </Caption>
          {field.code && (
            <Link {...jsonLink} search={(prev) => prev} className={styles.codeLink}>
              {field.code}
            </Link>
          )}
        </div>
      </div>

      <div className={clsx(styles.sample, previewUnset ? styles.sampleUnset : styles.sampleDone)}>
        <span className={styles.sampleLabel}>With sample order {set.sampleOrder}</span>
        <span className={styles.sampleValue}>{previewValue}</span>
      </div>

      {field.missing.length > 0 && (
        <div>
          <h3 className={styles.lab}>If a value is missing or unexpected</h3>
          <ul className={styles.policies}>
            {field.missing.map((p) => {
              const choice = missing[p.id] ?? p.choice;
              return (
                <li key={p.id} className={styles.policy}>
                  <span>{p.situation}</span>
                  {readOnly ? (
                    <span className={styles.policyChoice}>{missingLabel(choice, field.direction)}</span>
                  ) : (
                    <Select
                      aria-label={p.situation}
                      value={choice}
                      onChange={(e) => {
                        const next = oneOf(MISSING_CHOICES, e.target.value);
                        if (next) setMissing({ ...missing, [p.id]: next });
                      }}
                    >
                      {p.choices.map((c) => (
                        <option key={c} value={c}>
                          {missingLabel(c, field.direction)}
                        </option>
                      ))}
                    </Select>
                  )}
                </li>
              );
            })}
          </ul>
        </div>
      )}

      {field.test && <TestIt test={field.test} sources={field.sources} examples={field.examples} />}

      {readOnly ? (
        <Caption as="p">
          v{set.version} of {erpName} is live and read-only. Pick the draft to change this field.
        </Caption>
      ) : (
        <>
          <div className={styles.saveRow}>
            <Caption>
              {savedNote ?? (dirty ? "You have changes that aren't saved to the draft yet." : "")}
            </Caption>
            <Cluster>
              <Button
                disabled={!dirty || saving}
                onClick={() => {
                  setTransform(field.transform);
                  setMissing(initialMissing(field));
                  setSource(initialSource);
                  setPickerOpen(false);
                }}
              >
                Discard changes
              </Button>
              <Button
                variant="primary"
                disabled={!dirty || saving}
                onClick={() => {
                  onSave({
                    fieldId: field.id,
                    transform,
                    missing,
                    source: needsSource ? source : undefined,
                  });
                }}
              >
                {saving ? "Saving…" : "Save field to draft"}
              </Button>
            </Cluster>
          </div>
          {saveError && (
            <p role="alert">
              <ErrorText>Couldn't save. {saveError}</ErrorText>
            </p>
          )}
        </>
      )}
    </section>
  );
}

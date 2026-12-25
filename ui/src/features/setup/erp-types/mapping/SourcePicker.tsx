import { useId, useState } from "react";
import { Button, Caption, TextInput } from "@/components";
import type { SourceField } from "@/data/mapping/types";
import styles from "./Mapping.module.css";

interface SourcePickerProps {
  erpShortName: string;
  options: SourceField[];
  onPick: (name: string) => void;
  /** Shown only when there's already a chosen source to go back to. */
  onCancel?: () => void;
}

/** A searchable list of the ERP fields available to map a target field from (FE-01). */
export function SourcePicker({ erpShortName, options, onPick, onCancel }: SourcePickerProps) {
  const [query, setQuery] = useState("");
  const groupId = useId();
  const needle = query.trim().toLowerCase();
  const matches = needle
    ? options.filter((o) => o.name.toLowerCase().includes(needle) || o.sample.toLowerCase().includes(needle))
    : options;

  return (
    <div className={styles.picker}>
      <div className={styles.pickerRow}>
        <TextInput
          type="search"
          aria-label={`Search ${erpShortName} fields`}
          placeholder={`Search ${erpShortName} fields…`}
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
          }}
        />
        {onCancel && (
          <Button size="small" onClick={onCancel}>
            Cancel
          </Button>
        )}
      </div>
      {matches.length === 0 ? (
        <Caption as="p">
          No {erpShortName} field matches "{query}".
        </Caption>
      ) : (
        <div className={styles.pickerOptions} role="group" aria-label={`${erpShortName} fields`} id={groupId}>
          {matches.map((o) => (
            <button
              key={o.name}
              type="button"
              className={styles.pickerOption}
              onClick={() => {
                onPick(o.name);
              }}
            >
              <span className={styles.sourceName}>{o.name}</span>
              <span className={styles.sourceSample}>{o.sample === "" ? '""' : o.sample}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

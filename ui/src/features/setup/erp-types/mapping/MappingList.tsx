import { clsx } from "clsx";
import { TextInput } from "@/components";
import type { MappingDirection, MappingSet } from "@/data/mapping/types";
import type { Id } from "@/data/types";
import styles from "./Mapping.module.css";
import {
  matchesFilter,
  TRANSFORM_LABEL,
  transformTone,
  visibleFields,
  type MappingFilter,
} from "./mappingWording";

interface MappingListProps {
  set: MappingSet;
  direction: MappingDirection;
  erpShortName: string;
  filter: MappingFilter;
  search: string;
  selectedId: Id | undefined;
  onFilter: (filter: MappingFilter) => void;
  onSearch: (search: string) => void;
  onSelect: (id: Id) => void;
}

const TONE_CLASS = { brand: styles.howBrand, warning: styles.howWarning, neutral: styles.howNeutral };

export function MappingList({
  set,
  direction,
  erpShortName,
  filter,
  search,
  selectedId,
  onFilter,
  onSearch,
  onSelect,
}: MappingListProps) {
  const rows = visibleFields(set.fields, direction, filter, search);
  const unsetCount = set.fields.filter((f) => f.direction === direction && matchesFilter(f, "unset")).length;
  const filters: { value: MappingFilter; label: string }[] = [
    { value: "all", label: "All" },
    { value: "calculated", label: "Calculated" },
    ...(set.connection ? [{ value: "connection" as const, label: `Only ${set.connection.name}` }] : []),
    { value: "unset", label: `Not filled yet · ${unsetCount}` },
  ];
  return (
    <section className={styles.listPanel} aria-label="Fields">
      <div className={styles.listTools}>
        <TextInput
          className={styles.search}
          aria-label="Search fields"
          placeholder="e.g. SoldToParty, price"
          value={search}
          maxLength={80}
          onChange={(e) => {
            onSearch(e.target.value);
          }}
        />
        <div role="group" aria-label="Show" className={styles.filters}>
          <span className={styles.filtersLabel} aria-hidden="true">
            Show
          </span>
          {filters.map((f) => (
            <button
              key={f.value}
              type="button"
              aria-pressed={filter === f.value}
              className={clsx(styles.filter, f.value === "unset" && unsetCount > 0 && styles.filterWarning)}
              onClick={() => {
                onFilter(f.value);
              }}
            >
              {f.label}
            </button>
          ))}
        </div>
      </div>
      <p className="visually-hidden" aria-live="polite">
        {rows.length} of {set.totalFields[direction]} fields
      </p>
      <div className={styles.listScroll}>
        <div className={styles.listHead} aria-hidden="true">
          <span>
            {direction === "read" ? `From ${erpShortName}` : "From the order"}{" "}
            <span className={styles.count}>
              · {rows.length} of {set.totalFields[direction]} fields
            </span>
          </span>
          <span />
          <span>{direction === "read" ? "Fills our field" : `Fills ${erpShortName} field`}</span>
        </div>
        {rows.length === 0 ? (
          <p className={styles.emptyList}>No fields match. Try another filter or search.</p>
        ) : (
          <ul className={styles.rows}>
            {rows.map((r) => (
              <li key={r.id}>
                <button
                  type="button"
                  className={styles.row}
                  aria-current={r.id === selectedId ? "true" : undefined}
                  onClick={() => {
                    onSelect(r.id);
                  }}
                >
                  <span className={styles.fromList}>
                    {r.from.map((name) => (
                      <span key={name} className={styles.fromChip}>
                        {name}
                      </span>
                    ))}
                  </span>
                  <span className={styles.arrow} aria-hidden="true">
                    →
                  </span>
                  <span className="visually-hidden">fills</span>
                  <span className={styles.toCell}>
                    <span className={styles.toName}>{r.target}</span>
                    <span className={styles.tags}>
                      <span className={clsx(styles.how, TONE_CLASS[transformTone(r.transform)])}>
                        {TRANSFORM_LABEL[r.transform]}
                      </span>
                      {r.connectionId !== null && set.connection && (
                        <span className={styles.ownTag}>{set.connection.tag}</span>
                      )}
                    </span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}

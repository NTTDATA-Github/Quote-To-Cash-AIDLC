import { useQuery } from "@tanstack/react-query";
import { clsx } from "clsx";
import { useId, useState } from "react";
import { Button, Field, Select } from "@/components";
import { orderQueries } from "@/data/orders/queries";
import { oneOf } from "@/lib/ids";
import styles from "./Orders.module.css";
import { ORDER_RANGES, ORDER_STATUSES, type OrdersSearch } from "./search";
import { ORDER_STATUS, RANGE_LABEL } from "./wording";

interface OrderFiltersProps {
  search: OrdersSearch;
  /** Applies new filters. Paging restarts at the first page. */
  onChange: (next: OrdersSearch) => void;
}

const ANY = "";

function RemovableChip({ label, onRemove }: { label: string; onRemove: () => void }) {
  return (
    <button
      type="button"
      className={clsx(styles.chip, styles.chipOn)}
      aria-label={`Remove filter: ${label}`}
      onClick={onRemove}
    >
      {label} ×
    </button>
  );
}

export function OrderFilters({ search, onChange }: OrderFiltersProps) {
  const [q, setQ] = useState(search.q ?? "");
  const [menuOpen, setMenuOpen] = useState(false);
  const menuId = useId();
  const subsidiaries = useQuery(orderQueries.subsidiaries());
  const subsidiaryName =
    subsidiaries.data?.find((s) => s.id === search.subsidiary)?.name ?? search.subsidiary;

  const apply = (patch: Partial<OrdersSearch>) => {
    onChange({ ...search, ...patch, page: undefined });
  };

  return (
    <div className={styles.filters}>
      <input
        className={styles.search}
        type="search"
        aria-label="Search orders"
        placeholder="e.g. CDW-PO-10422, SO-88213"
        value={q}
        maxLength={100}
        onChange={(e) => {
          setQ(e.target.value);
          apply({ q: e.target.value.trim() || undefined });
        }}
      />
      <div className={styles.chips}>
        {search.range && (
          <RemovableChip
            label={RANGE_LABEL[search.range]}
            onRemove={() => {
              apply({ range: undefined });
            }}
          />
        )}
        <button
          type="button"
          className={clsx(styles.chip, search.problem && styles.chipOn)}
          aria-pressed={search.problem === true}
          onClick={() => {
            apply({ problem: search.problem ? undefined : true });
          }}
        >
          Has a problem
        </button>
        {search.status && (
          <RemovableChip
            label={`Status: ${ORDER_STATUS[search.status].label}`}
            onRemove={() => {
              apply({ status: undefined });
            }}
          />
        )}
        {search.subsidiary && (
          <RemovableChip
            label={`Subsidiary: ${subsidiaryName ?? ""}`}
            onRemove={() => {
              apply({ subsidiary: undefined });
            }}
          />
        )}
        <button
          type="button"
          className={styles.chip}
          aria-expanded={menuOpen}
          aria-controls={menuId}
          onClick={() => {
            setMenuOpen(!menuOpen);
          }}
        >
          + Filter
        </button>
      </div>
      <div
        id={menuId}
        hidden={!menuOpen}
        className={styles.filterMenu}
        role="group"
        aria-label="Add a filter"
      >
        <Field label="Received">
          <Select
            value={search.range ?? ANY}
            onChange={(e) => {
              apply({ range: oneOf(ORDER_RANGES, e.target.value) });
            }}
          >
            <option value={ANY}>Any time</option>
            {ORDER_RANGES.map((r) => (
              <option key={r} value={r}>
                {RANGE_LABEL[r]}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Status">
          <Select
            value={search.status ?? ANY}
            onChange={(e) => {
              apply({ status: oneOf(ORDER_STATUSES, e.target.value) });
            }}
          >
            <option value={ANY}>Any status</option>
            {ORDER_STATUSES.map((s) => (
              <option key={s} value={s}>
                {ORDER_STATUS[s].label}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Subsidiary">
          <Select
            value={search.subsidiary ?? ANY}
            onChange={(e) => {
              apply({ subsidiary: e.target.value === ANY ? undefined : e.target.value });
            }}
          >
            <option value={ANY}>Any subsidiary</option>
            {(subsidiaries.data ?? []).map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </Select>
        </Field>
        <Button
          size="small"
          onClick={() => {
            setMenuOpen(false);
          }}
        >
          Done
        </Button>
      </div>
    </div>
  );
}

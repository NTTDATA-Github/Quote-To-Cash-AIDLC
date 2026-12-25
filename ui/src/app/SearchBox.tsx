/*
 * The top-nav "Search or ask" box's literal search (BE-03/FE-06): typing navigates to a
 * matching order/connection/subsidiary/reseller/conflict; Ctrl+K (Cmd+K on Mac) focuses
 * it from anywhere. The "ask" (natural-language) half is deliberately out of scope — see
 * BE-03's resolution notes.
 */
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { clsx } from "clsx";
import { type KeyboardEvent, useEffect, useId, useRef, useState } from "react";
import { Caption } from "@/components";
import { searchQueries } from "@/data/search/queries";
import type { SearchResult } from "@/data/search/types";
import styles from "./SearchBox.module.css";

const DEBOUNCE_MS = 150;

export function SearchBox() {
  const [raw, setRaw] = useState("");
  const [debounced, setDebounced] = useState("");
  const [open, setOpen] = useState(false);
  const [highlighted, setHighlighted] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const rootRef = useRef<HTMLDivElement>(null);
  const navigate = useNavigate();
  const listId = useId();

  useEffect(() => {
    const t = setTimeout(() => {
      setDebounced(raw);
    }, DEBOUNCE_MS);
    return () => {
      clearTimeout(t);
    };
  }, [raw]);

  const results = useQuery(searchQueries.query(debounced));
  const items = results.data ?? [];

  useEffect(() => {
    setHighlighted(0);
  }, [debounced]);

  useEffect(() => {
    const onKey = (e: globalThis.KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        inputRef.current?.focus();
        inputRef.current?.select();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
    };
  }, []);

  useEffect(() => {
    if (!open) return;
    const onPointer = (e: MouseEvent) => {
      if (e.target instanceof Node && !rootRef.current?.contains(e.target)) setOpen(false);
    };
    const onKey = (e: globalThis.KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onPointer);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onPointer);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  function go(result: SearchResult) {
    setOpen(false);
    setRaw("");
    setDebounced("");
    inputRef.current?.blur();
    switch (result.entityType) {
      case "order":
        void navigate({ to: "/orders/$orderId", params: { orderId: result.id } });
        return;
      case "connection":
        void navigate({ to: "/setup/connections/$connectionId", params: { connectionId: result.id } });
        return;
      case "subsidiary":
        void navigate({ to: "/setup/subsidiaries/$subsidiaryId", params: { subsidiaryId: result.id } });
        return;
      case "reseller":
        void navigate({ to: "/setup/resellers/$resellerId", params: { resellerId: result.id } });
        return;
      case "conflict":
        // No stable per-conflict route exists (conflicts are selected by a computed
        // group id the search result doesn't carry) — land on the queue itself.
        void navigate({ to: "/conflicts" });
    }
  }

  function onKeyDown(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setOpen(true);
      setHighlighted((h) => Math.min(h + 1, items.length - 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setHighlighted((h) => Math.max(h - 1, 0));
    } else if (e.key === "Enter") {
      e.preventDefault();
      const picked = items[highlighted];
      if (picked) go(picked);
    } else if (e.key === "Escape") {
      setOpen(false);
      inputRef.current?.blur();
    }
  }

  const showDropdown = open && raw.trim().length > 0;

  return (
    <div className={styles.root} ref={rootRef}>
      <label className={styles.search}>
        <svg
          width="15"
          height="15"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          aria-hidden="true"
        >
          <circle cx="11" cy="11" r="7" />
          <path d="M20 20l-3.5-3.5" />
        </svg>
        <input
          ref={inputRef}
          className={styles.searchInput}
          aria-label="Search or ask"
          placeholder="Search or ask"
          value={raw}
          role="combobox"
          aria-expanded={showDropdown}
          aria-controls={listId}
          aria-autocomplete="list"
          autoComplete="off"
          onChange={(e) => {
            setRaw(e.target.value);
            setOpen(true);
          }}
          onFocus={() => {
            if (raw.trim()) setOpen(true);
          }}
          onKeyDown={onKeyDown}
        />
        <kbd className={styles.kbd}>Ctrl K</kbd>
      </label>
      {showDropdown && (
        <div id={listId} role="listbox" className={styles.menu}>
          {results.isFetching && items.length === 0 ? (
            <div className={styles.empty}>Searching…</div>
          ) : items.length === 0 ? (
            <div className={styles.empty}>No matches for &ldquo;{raw.trim()}&rdquo;</div>
          ) : (
            items.map((item, i) => (
              <button
                key={`${item.entityType}-${item.id}`}
                type="button"
                role="option"
                aria-selected={i === highlighted}
                className={clsx(styles.item, i === highlighted && styles.itemActive)}
                onMouseEnter={() => {
                  setHighlighted(i);
                }}
                onClick={() => {
                  go(item);
                }}
              >
                <span className={styles.itemTitle}>{item.title}</span>
                <Caption>{item.subtitle}</Caption>
              </button>
            ))
          )}
        </div>
      )}
    </div>
  );
}

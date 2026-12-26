import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Caption, Muted, QueryState, Segmented, Split, Stack } from "@/components";
import { mappingApi, type FieldMappingChange } from "@/data/mapping/api";
import { mappingKeys, mappingQueries } from "@/data/mapping/queries";
import type { MappingDirection, MappingSet } from "@/data/mapping/types";
import type { Id } from "@/data/types";
import { useErpType } from "../useErpType";
import { FieldDetail } from "./FieldDetail";
import styles from "./Mapping.module.css";
import { MappingChatPanel } from "./MappingChatPanel";
import { MappingList } from "./MappingList";
import { defaultSelection, visibleFields, type MappingFilter } from "./mappingWording";

type Scope = "type" | "connection";

export function FieldMappingPage() {
  const { type, edited, readOnly } = useErpType();
  const ref = { typeId: type.id, version: edited.version };
  const mapping = useQuery(mappingQueries.mapping(ref));
  return (
    <QueryState query={mapping}>
      {(set) => (
        <MappingWorkbench set={set} erpName={type.name} erpShortName={type.shortName} readOnly={readOnly} />
      )}
    </QueryState>
  );
}

interface WorkbenchProps {
  set: MappingSet;
  erpName: string;
  erpShortName: string;
  readOnly: boolean;
}

function MappingWorkbench({ set, erpName, erpShortName, readOnly }: WorkbenchProps) {
  const queryClient = useQueryClient();
  const [direction, setDirection] = useState<MappingDirection>("read");
  const [scope, setScope] = useState<Scope>("type");
  const [filter, setFilter] = useState<MappingFilter>("all");
  const [search, setSearch] = useState("");
  const [picked, setPicked] = useState<Partial<Record<MappingDirection, Id>>>({});
  const [savedNote, setSavedNote] = useState<string | null>(null);
  const ref = { typeId: set.typeId, version: set.version };

  const pickedId = picked[direction];
  const visible = visibleFields(set.fields, direction, filter, search);
  const candidate =
    set.fields.find((f) => f.direction === direction && f.id === pickedId) ??
    set.fields.find((f) => f.direction === direction && f.replaces === pickedId) ??
    defaultSelection(set.fields, direction);
  // A filter or search change can leave the picked field out of the visible list;
  // fall back to the list's own first row instead of showing a field it no longer has.
  const selected = candidate && visible.some((f) => f.id === candidate.id) ? candidate : visible[0];

  const save = useMutation({
    mutationFn: (change: FieldMappingChange) => mappingApi.saveFieldMapping({ ...ref, scope, change }),
    onSuccess: (saved, change) => {
      queryClient.setQueryData(mappingKeys.mapping(ref), saved);
      const own = saved.fields.find((f) => f.id === change.fieldId || f.replaces === change.fieldId);
      setSavedNote(
        own?.connectionId && set.connection
          ? `Saved to draft v${set.version} for ${set.connection.name} only.`
          : `Saved to draft v${set.version} for all ${erpShortName} connections.`,
      );
    },
  });

  const select = (id: Id) => {
    setPicked({ ...picked, [direction]: id });
    setSavedNote(null);
    save.reset();
  };

  const connection = set.connection;
  return (
    <Split
      main={
        <Stack gap="lg">
          <div className={styles.toolbar}>
            <Segmented
              label="Direction"
              className={styles.directionToggle}
              value={direction}
              onChange={(d) => {
                setDirection(d);
                setSavedNote(null);
              }}
              options={[
                { value: "send", label: `What we put into ${erpShortName}` },
                { value: "read", label: `What we read back from ${erpShortName}` },
              ]}
            />
            {connection && (
              <div className={styles.scope}>
                <div className={styles.scopeRow}>
                  <Muted>Editing</Muted>
                  <Segmented
                    label="Scope"
                    value={scope}
                    onChange={setScope}
                    options={[
                      { value: "type", label: `${erpShortName} standard (template)` },
                      { value: "connection", label: `This connection: ${connection.name}` },
                    ]}
                  />
                </div>
                <Caption>
                  {scope === "connection"
                    ? `Saved for this connection only. Fields you do not change keep following the ${erpShortName} standard and its updates. Fields marked ${connection.shortTag} already differ.`
                    : `Saved to the ${erpShortName} standard. Connections that follow the standard get it; connections that changed this field keep their own.`}
                </Caption>
              </div>
            )}
          </div>
          <div className={styles.workbench}>
            <MappingList
              // Remounts on a direction switch so the tab-panel transition (PL-02) replays.
              key={direction}
              set={set}
              direction={direction}
              erpShortName={erpShortName}
              filter={filter}
              search={search}
              selectedId={selected?.id}
              onFilter={setFilter}
              onSearch={setSearch}
              onSelect={select}
            />
            {selected ? (
              <FieldDetail
                // A fresh copy of the saved field starts a fresh edit; the scope is in the
                // key too so switching the scope tab also replays the tab-panel transition.
                key={`${selected.id}-${selected.transform}-${selected.missing.map((m) => m.choice).join()}-${scope}`}
                field={selected}
                set={set}
                erpName={erpName}
                erpShortName={erpShortName}
                readOnly={readOnly}
                saving={save.isPending}
                saveError={save.error?.message}
                savedNote={savedNote}
                onSave={(change) => {
                  setSavedNote(null);
                  save.mutate(change);
                }}
              />
            ) : (
              <section className={styles.detail} aria-label="Field">
                <Muted as="p">No fields are mapped in this direction yet.</Muted>
              </section>
            )}
          </div>
        </Stack>
      }
      side={
        <MappingChatPanel
          // A new draft or version starts its own conversation.
          key={`${set.typeId}-${set.version}`}
          typeId={set.typeId}
          version={set.version}
          erpShortName={erpShortName}
          readOnly={readOnly}
          fieldLabel={selected?.target ?? null}
          // Chat only ever edits the type-level field (never one connection's own change —
          // see the panel's own "applies to every connection" copy below), so a selected
          // row that IS a connection's override sends the type-level id it replaces, not
          // its own (BE-29) — the real document has no field at an override's own id.
          fieldId={(selected && (selected.replaces ?? selected.id)) ?? null}
        />
      }
    />
  );
}

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { TriangleAlert } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import {
  Button,
  Caption,
  Cluster,
  Code,
  Dialog,
  ErrorText,
  Field,
  Panel,
  QueryState,
  Select,
  Table,
  TextInput,
} from "@/components";
import { resellersApi } from "@/data/resellers/api";
import type { BuysFrom, ResellerDetail } from "@/data/resellers/types";
import { queries as subsidiaryQueries } from "@/data/subsidiaries/queries";
import styles from "./Resellers.module.css";
import { useSaveReseller } from "./useSaveReseller";
import { customerIdSchema, optionalCustomerIdSchema } from "./validation";

const SHOW_FIRST = 10;

function CustomerIdCell({ resellerId, row }: { resellerId: string; row: BuysFrom }) {
  const save = useSaveReseller();
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const update = useMutation({
    mutationFn: (erpCustomerId: string) =>
      resellersApi.setCustomerId({ resellerId, subsidiaryId: row.subsidiaryId, erpCustomerId }),
    onSuccess: (saved) => {
      save(saved);
      setEditing(false);
    },
  });
  const label = `ERP customer ID at ${row.subsidiaryName}`;

  if (!editing) {
    return (
      <Cluster>
        {row.erpCustomerId ? (
          <Code>{row.erpCustomerId}</Code>
        ) : (
          <span className={styles.warn}>
            <TriangleAlert aria-hidden="true" size={12} />
            Not set, orders held
          </span>
        )}
        <Button
          size="small"
          aria-label={`Edit ${label}`}
          onClick={() => {
            setDraft(row.erpCustomerId ?? "");
            setProblem(null);
            update.reset();
            setEditing(true);
          }}
        >
          {row.erpCustomerId ? "Edit" : "Set"}
        </Button>
      </Cluster>
    );
  }
  return (
    <form
      className={styles.inlineForm}
      noValidate
      onSubmit={(e) => {
        e.preventDefault();
        const parsed = customerIdSchema.safeParse(draft);
        if (!parsed.success) {
          setProblem(parsed.error.issues[0]?.message ?? "Check the ID.");
          return;
        }
        update.mutate(parsed.data);
      }}
    >
      <TextInput
        mono
        aria-label={label}
        aria-invalid={problem !== null}
        maxLength={40}
        value={draft}
        onChange={(e) => {
          setDraft(e.target.value);
          setProblem(null);
        }}
      />
      <Button type="submit" size="small" variant="primary" disabled={update.isPending}>
        Save
      </Button>
      <Button
        size="small"
        onClick={() => {
          setEditing(false);
        }}
      >
        Cancel
      </Button>
      {(problem ?? update.error) && (
        <span role="alert" className={styles.fullRow}>
          <ErrorText>{problem ?? update.error?.message}</ErrorText>
        </span>
      )}
    </form>
  );
}

const addSchema = z.object({
  subsidiaryId: z.string().min(1, "Pick a subsidiary."),
  erpCustomerId: optionalCustomerIdSchema,
});
type AddValues = z.infer<typeof addSchema>;

function AddSubsidiaryDialog({ reseller, onClose }: { reseller: ResellerDetail; onClose: () => void }) {
  const subsidiaries = useQuery(subsidiaryQueries.subsidiaries());
  const save = useSaveReseller();
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<AddValues>({
    resolver: zodResolver(addSchema),
    defaultValues: { subsidiaryId: "", erpCustomerId: "" },
  });
  const add = useMutation({
    mutationFn: (v: AddValues) =>
      resellersApi.addBuysFrom({
        resellerId: reseller.id,
        subsidiaryId: v.subsidiaryId,
        erpCustomerId: v.erpCustomerId || null,
      }),
    onSuccess: (saved) => {
      save(saved);
      onClose();
    },
  });
  const linked = new Set(reseller.buysFrom.map((b) => b.subsidiaryId));

  return (
    <Dialog
      title="Add subsidiary"
      description={`Another subsidiary ${reseller.name} buys from.`}
      onClose={onClose}
    >
      <QueryState query={subsidiaries}>
        {(list) => (
          <form
            className={styles.dialogForm}
            noValidate
            onSubmit={(e) => {
              void handleSubmit((v) => {
                add.mutate(v);
              })(e);
            }}
          >
            <Field label="Subsidiary" hint={errors.subsidiaryId?.message}>
              <Select aria-invalid={Boolean(errors.subsidiaryId)} {...register("subsidiaryId")}>
                <option value="">Pick a subsidiary</option>
                {list
                  .filter((s) => !linked.has(s.id))
                  .map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name} ({s.connectionName})
                    </option>
                  ))}
              </Select>
            </Field>
            <Field
              label="ERP customer ID"
              hint={
                errors.erpCustomerId?.message ?? "Orders to this subsidiary are held until it's filled in."
              }
            >
              <TextInput
                mono
                maxLength={40}
                aria-invalid={Boolean(errors.erpCustomerId)}
                {...register("erpCustomerId")}
              />
            </Field>
            {add.error && (
              <p role="alert">
                <ErrorText>Couldn't add it. {add.error.message}</ErrorText>
              </p>
            )}
            <Cluster>
              <Button type="submit" variant="primary" disabled={add.isPending}>
                Add subsidiary
              </Button>
              <Button onClick={onClose}>Cancel</Button>
            </Cluster>
          </form>
        )}
      </QueryState>
    </Dialog>
  );
}

export function BuysFromPanel({ reseller }: { reseller: ResellerDetail }) {
  const [adding, setAdding] = useState(false);
  const [showAll, setShowAll] = useState(false);
  const rows = reseller.buysFrom;
  const shown = showAll ? rows : rows.slice(0, SHOW_FIRST);

  return (
    <Panel
      title="Buys from"
      actions={
        <Button
          onClick={() => {
            setAdding(true);
          }}
        >
          Add subsidiary
        </Button>
      }
    >
      {rows.length === 0 ? (
        <Caption as="p">
          They don't buy from any subsidiary yet, so they can't send orders. Add one with their ERP customer
          ID.
        </Caption>
      ) : (
        <>
          <Table label="Buys from" headers={["Subsidiary", "ERP connection", "ERP customer ID"]}>
            {shown.map((b) => (
              <tr key={b.subsidiaryId}>
                <td>
                  <Link to="/setup/subsidiaries/$subsidiaryId" params={{ subsidiaryId: b.subsidiaryId }}>
                    {b.subsidiaryName}
                  </Link>
                </td>
                <td>
                  <Link to="/setup/connections/$connectionId" params={{ connectionId: b.connectionId }}>
                    {b.connectionName}
                  </Link>
                </td>
                <td>
                  <CustomerIdCell resellerId={reseller.id} row={b} />
                </td>
              </tr>
            ))}
          </Table>
          <Cluster>
            <Caption>
              {rows.length <= SHOW_FIRST || showAll
                ? `All ${rows.length} shown.`
                : `First ${SHOW_FIRST} of ${rows.length} shown.`}{" "}
              Lists longer than {SHOW_FIRST} show the first {SHOW_FIRST} and a link to the full table.
            </Caption>
            {rows.length > SHOW_FIRST && !showAll && (
              <Button
                size="small"
                onClick={() => {
                  setShowAll(true);
                }}
              >
                Show all {rows.length}
              </Button>
            )}
          </Cluster>
        </>
      )}
      {adding && (
        <AddSubsidiaryDialog
          reseller={reseller}
          onClose={() => {
            setAdding(false);
          }}
        />
      )}
    </Panel>
  );
}

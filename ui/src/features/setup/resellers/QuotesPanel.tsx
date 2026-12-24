import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useForm } from "react-hook-form";
import {
  Badge,
  Button,
  Caption,
  Cluster,
  Code,
  Dialog,
  ErrorText,
  Field,
  Panel,
  Select,
  Table,
  TextInput,
} from "@/components";
import type { PurchaseOrderDraft } from "@/api/queries/admin";
import { resellersApi } from "@/data/resellers/api";
import { keys } from "@/data/resellers/queries";
import type { ResellerDetail } from "@/data/resellers/types";
import { formatDate, todayIso } from "../subsidiaries/dates";
import { Pager } from "../subsidiaries/parts";
import styles from "./Resellers.module.css";
import { useSaveReseller } from "./useSaveReseller";
import { quoteSchema, type QuoteFormValues } from "./validation";
import { CURRENCIES, QUOTE_STATUS, quoteLine } from "./wording";

/** FileReader gives a data: URL; the API wants only the base64 payload after the comma. */
function readFileAsBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const result = reader.result as string;
      resolve(result.slice(result.indexOf(",") + 1));
    };
    reader.onerror = () => {
      reject(new Error("Couldn't read the file."));
    };
    reader.readAsDataURL(file);
  });
}

function SendQuoteEmailButton({ reseller, quoteId }: { reseller: ResellerDetail; quoteId: string }) {
  const send = useMutation({
    mutationFn: () => resellersApi.sendQuoteEmail(quoteId),
  });
  if (send.isSuccess) return <Caption>Sent</Caption>;
  return (
    <Cluster gap="xs">
      <Button
        disabled={!reseller.contactEmail || send.isPending}
        onClick={() => {
          send.mutate();
        }}
      >
        Email it
      </Button>
      {send.error && <ErrorText>{send.error.message}</ErrorText>}
    </Cluster>
  );
}

function UploadPoDialog({ reseller, onClose }: { reseller: ResellerDetail; onClose: () => void }) {
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<PurchaseOrderDraft | null>(null);
  const [lines, setLines] = useState<{ productKey: string; quantity: string }[]>([]);
  const [clientReference, setClientReference] = useState("");

  const extract = useMutation({
    mutationFn: async (file: File) => {
      const pdfBase64 = await readFileAsBase64(file);
      return resellersApi.extractPurchaseOrder({ resellerId: reseller.id, filename: file.name, pdfBase64 });
    },
    onSuccess: (result) => {
      setDraft(result);
      setClientReference(result.poNumber);
      setLines(
        result.lines
          .filter((l): l is typeof l & { productKey: string } => l.matched && l.productKey !== null)
          .map((l) => ({ productKey: l.productKey, quantity: l.quantity })),
      );
    },
  });

  const confirm = useMutation({
    mutationFn: () => {
      if (!draft?.quoteId) throw new Error("No matching quote to submit against.");
      return resellersApi.submitOrder({
        quoteId: draft.quoteId,
        clientReference,
        lines: lines.map((l) => ({ productKey: l.productKey, quantity: Number(l.quantity) })),
      });
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: keys.detail(reseller.id) });
      onClose();
    },
  });

  return (
    <Dialog
      title="Upload purchase order"
      description={`Extract a draft from a PO ${reseller.name} emailed back, then review it before it becomes an order.`}
      onClose={onClose}
    >
      {!draft ? (
        <div className={styles.dialogForm}>
          <Field label="PO file (PDF)" hint={extract.error?.message}>
            <input
              type="file"
              accept="application/pdf"
              disabled={extract.isPending}
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) extract.mutate(file);
              }}
            />
          </Field>
          {extract.isPending && <Caption as="p">Reading the PDF…</Caption>}
        </div>
      ) : (
        <form
          className={styles.dialogForm}
          noValidate
          onSubmit={(e) => {
            e.preventDefault();
            confirm.mutate();
          }}
        >
          {draft.warnings.map((w) => (
            <p key={w} role="alert" className={styles.fullRow}>
              <ErrorText>{w}</ErrorText>
            </p>
          ))}
          {!draft.quoteId && (
            <p role="alert" className={styles.fullRow}>
              <ErrorText>No currently valid quote matches this PO closely enough to confirm.</ErrorText>
            </p>
          )}
          <Table label="Extracted lines" headers={["Product", "Description", "Quantity", "Confidence"]}>
            {draft.lines.map((l, i) => (
              <tr key={`${l.description}-${i}`}>
                <td>
                  {l.productKey ? <Code>{l.productKey}</Code> : <Badge tone="warning">Unmatched</Badge>}
                </td>
                <td>{l.description}</td>
                <td>{l.quantity}</td>
                <td>{l.confidence}%</td>
              </tr>
            ))}
          </Table>
          <Field label="Client reference (PO number)">
            <TextInput
              value={clientReference}
              onChange={(e) => {
                setClientReference(e.target.value);
              }}
            />
          </Field>
          {confirm.error && (
            <p role="alert">
              <ErrorText>Couldn't submit it. {confirm.error.message}</ErrorText>
            </p>
          )}
          <Cluster>
            <Button
              type="submit"
              variant="primary"
              disabled={!draft.quoteId || lines.length === 0 || confirm.isPending}
            >
              Confirm order
            </Button>
            <Button onClick={onClose}>Cancel</Button>
          </Cluster>
        </form>
      )}
    </Dialog>
  );
}

const QUOTES_PER_PAGE = 10;

function IssueQuoteDialog({ reseller, onClose }: { reseller: ResellerDetail; onClose: () => void }) {
  const save = useSaveReseller();
  const today = todayIso();
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<QuoteFormValues>({
    resolver: zodResolver(quoteSchema(today)),
    defaultValues: {
      subsidiaryId: reseller.buysFrom[0]?.subsidiaryId ?? "",
      product: "",
      unitPrice: "",
      currency: "USD",
      validUntil: "",
    },
  });
  const issue = useMutation({
    mutationFn: (v: QuoteFormValues) =>
      resellersApi.issueQuote({ resellerId: reseller.id, ...v, unitPrice: Number(v.unitPrice) }),
    onSuccess: (saved) => {
      save(saved);
      onClose();
    },
  });

  return (
    <Dialog
      title="Issue quote"
      description={`A price ${reseller.name} can use for one order. Order prices are checked against it.`}
      onClose={onClose}
    >
      <form
        className={styles.dialogForm}
        noValidate
        onSubmit={(e) => {
          void handleSubmit((v) => {
            issue.mutate(v);
          })(e);
        }}
      >
        <Field label="Subsidiary" hint={errors.subsidiaryId?.message}>
          <Select {...register("subsidiaryId")}>
            {reseller.buysFrom.map((b) => (
              <option key={b.subsidiaryId} value={b.subsidiaryId}>
                {b.subsidiaryName}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Product" hint={errors.product?.message ?? "The product code, e.g. NW-LAP-14"}>
          <TextInput mono maxLength={40} aria-invalid={Boolean(errors.product)} {...register("product")} />
        </Field>
        <Field label="Unit price" hint={errors.unitPrice?.message}>
          <TextInput
            inputMode="decimal"
            placeholder="19.99"
            aria-invalid={Boolean(errors.unitPrice)}
            {...register("unitPrice")}
          />
        </Field>
        <Field label="Currency">
          <Select {...register("currency")}>
            {CURRENCIES.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Valid until" hint={errors.validUntil?.message}>
          <TextInput
            type="date"
            min={today}
            aria-invalid={Boolean(errors.validUntil)}
            {...register("validUntil")}
          />
        </Field>
        {issue.error && (
          <p role="alert">
            <ErrorText>Couldn't issue it. {issue.error.message}</ErrorText>
          </p>
        )}
        <Cluster>
          <Button type="submit" variant="primary" disabled={issue.isPending}>
            Issue quote
          </Button>
          <Button onClick={onClose}>Cancel</Button>
        </Cluster>
      </form>
    </Dialog>
  );
}

export function QuotesPanel({ reseller }: { reseller: ResellerDetail }) {
  const [issuing, setIssuing] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [page, setPage] = useState(0);
  const quotes = reseller.quotes;
  const shown = quotes.slice(page * QUOTES_PER_PAGE, (page + 1) * QUOTES_PER_PAGE);
  const canIssue = reseller.buysFrom.length > 0;

  return (
    <Panel
      title="Quotes"
      actions={
        <Cluster gap="sm">
          <Button
            onClick={() => {
              setUploading(true);
            }}
          >
            Upload PO
          </Button>
          <Button
            disabled={!canIssue}
            onClick={() => {
              setIssuing(true);
            }}
          >
            Issue quote
          </Button>
        </Cluster>
      }
    >
      {quotes.length === 0 ? (
        <Caption as="p">
          {canIssue ? "No quotes yet." : "Add a subsidiary they buy from before issuing a quote."}
        </Caption>
      ) : (
        <>
          <Table label="Quotes" headers={["Quote", "Subsidiary", "Lines", "Valid until", "Status", ""]}>
            {shown.map((q) => {
              const status = QUOTE_STATUS[q.status];
              return (
                <tr key={q.id}>
                  <td>
                    <Code>{q.id}</Code>
                  </td>
                  <td>{q.subsidiaryName}</td>
                  <td>{quoteLine(q.product, q.unitPrice, q.currency)}</td>
                  <td>{formatDate(q.validUntil)}</td>
                  <td>
                    <Badge tone={status.tone}>{status.label}</Badge>
                  </td>
                  <td>
                    {q.status === "issued" && <SendQuoteEmailButton reseller={reseller} quoteId={q.id} />}
                  </td>
                </tr>
              );
            })}
          </Table>
          <Pager
            page={page}
            pageSize={QUOTES_PER_PAGE}
            total={quotes.length}
            noun="quotes"
            onPage={setPage}
          />
        </>
      )}
      <Caption as="p">
        An issued quote can be used for one order; then it becomes Accepted. Order prices are checked against
        the quote (2% tolerance).
      </Caption>
      {issuing && (
        <IssueQuoteDialog
          reseller={reseller}
          onClose={() => {
            setIssuing(false);
          }}
        />
      )}
      {uploading && (
        <UploadPoDialog
          reseller={reseller}
          onClose={() => {
            setUploading(false);
          }}
        />
      )}
    </Panel>
  );
}

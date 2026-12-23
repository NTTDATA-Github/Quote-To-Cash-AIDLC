import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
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
import { resellersApi } from "@/data/resellers/api";
import type { ResellerDetail } from "@/data/resellers/types";
import { formatDate, todayIso } from "../subsidiaries/dates";
import { Pager } from "../subsidiaries/parts";
import styles from "./Resellers.module.css";
import { useSaveReseller } from "./useSaveReseller";
import { quoteSchema, type QuoteFormValues } from "./validation";
import { CURRENCIES, QUOTE_STATUS, quoteLine } from "./wording";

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
  const [page, setPage] = useState(0);
  const quotes = reseller.quotes;
  const shown = quotes.slice(page * QUOTES_PER_PAGE, (page + 1) * QUOTES_PER_PAGE);
  const canIssue = reseller.buysFrom.length > 0;

  return (
    <Panel
      title="Quotes"
      actions={
        <Button
          disabled={!canIssue}
          onClick={() => {
            setIssuing(true);
          }}
        >
          Issue quote
        </Button>
      }
    >
      {quotes.length === 0 ? (
        <Caption as="p">
          {canIssue ? "No quotes yet." : "Add a subsidiary they buy from before issuing a quote."}
        </Caption>
      ) : (
        <>
          <Table label="Quotes" headers={["Quote", "Subsidiary", "Lines", "Valid until", "Status"]}>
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
    </Panel>
  );
}

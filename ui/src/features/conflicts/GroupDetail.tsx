import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useId, useState } from "react";
import { Badge, Button, ButtonLink, Caption, CodeBlock, ErrorText, Label } from "@/components";
import { conflictsApi } from "@/data/conflicts/api";
import { conflictKeys } from "@/data/conflicts/queries";
import type { ConflictBoard, ConflictGroup } from "@/data/conflicts/types";
import { keys } from "@/data/queries";
import { plural } from "@/lib/format";
import styles from "./Conflicts.module.css";

const SHOWN_ORDERS = 5;
const MAX_NOTE = 500;

function useUpdateGroup() {
  const queryClient = useQueryClient();
  return (group: ConflictGroup) => {
    queryClient.setQueryData<ConflictBoard>(conflictKeys.board, (board) =>
      board ? { ...board, groups: board.groups.map((g) => (g.id === group.id ? group : g)) } : board,
    );
  };
}

function Outcome({ group }: { group: ConflictGroup }) {
  const { outcome } = group;
  if (!outcome) return null;
  const badge =
    group.state === "resolved" ? (
      <Badge tone="success">Resolved</Badge>
    ) : outcome.waitingForApproval ? (
      <Badge tone="progress">Waiting for approval</Badge>
    ) : (
      <Badge tone="progress">In review</Badge>
    );
  return (
    <div className={styles.outcome} role="status">
      {badge}
      <p>{outcome.summary}</p>
      <Caption>
        By {outcome.by}
        {outcome.note ? ` · Note: ${outcome.note}` : ""}
      </Caption>
    </div>
  );
}

function ResolveForm({ group, onDecided }: { group: ConflictGroup; onDecided: () => void }) {
  const [choiceId, setChoiceId] = useState(group.choices[0]?.id ?? "");
  const [note, setNote] = useState("");
  const name = useId();
  const updateGroup = useUpdateGroup();
  const queryClient = useQueryClient();
  const resolve = useMutation({
    mutationFn: conflictsApi.resolve,
    onSuccess: (group) => {
      updateGroup(group);
      void queryClient.invalidateQueries({ queryKey: keys.consoleCounts });
      onDecided();
    },
  });
  const choice = group.choices.find((c) => c.id === choiceId);
  const firstOrder = group.orders[0];

  return (
    <form
      className={styles.form}
      onSubmit={(e) => {
        e.preventDefault();
        resolve.mutate({ group, choiceId, note });
      }}
    >
      <fieldset className={styles.choices}>
        <legend className={styles.legend}>
          <Label>What do you want to do?</Label>
        </legend>
        {group.choices.map((c) => (
          <label key={c.id} className={styles.choice} aria-label={c.label}>
            <input
              type="radio"
              name={name}
              value={c.id}
              checked={c.id === choiceId}
              onChange={() => {
                setChoiceId(c.id);
              }}
            />
            <span className={styles.choiceText}>
              <span className={styles.choiceLabel}>{c.label}</span>
              <span className={styles.choiceEffect}>{c.effect}</span>
            </span>
          </label>
        ))}
      </fieldset>
      <label className={styles.note}>
        <span>
          Note <Caption>Optional. Saved on each order's history.</Caption>
        </span>
        <textarea
          rows={2}
          maxLength={MAX_NOTE}
          placeholder="e.g. Called Summit, hold lifted at 15:00"
          value={note}
          onChange={(e) => {
            setNote(e.target.value);
          }}
        />
      </label>
      {resolve.isError && (
        <p role="alert">
          <ErrorText>Couldn't do this. {resolve.error.message}</ErrorText>
        </p>
      )}
      <div className={styles.actions}>
        <Button type="submit" variant="primary" disabled={!choice || resolve.isPending}>
          {resolve.isPending ? "Working…" : (choice?.action ?? "Choose an option")}
        </Button>
        {firstOrder && (
          <ButtonLink to="/orders/$orderId" params={{ orderId: firstOrder.orderId }}>
            Open first order
          </ButtonLink>
        )}
      </div>
    </form>
  );
}

export function GroupDetail({
  group,
  me,
  onDecided,
}: {
  group: ConflictGroup;
  me: string;
  onDecided: () => void;
}) {
  const titleId = useId();
  const updateGroup = useUpdateGroup();
  const assign = useMutation({
    mutationFn: () => conflictsApi.assignToMe(group.id),
    onSuccess: updateGroup,
  });
  const shown = group.orders.slice(0, SHOWN_ORDERS);
  const more = group.orderCount > SHOWN_ORDERS;
  const settled = group.state === "resolved" || group.outcome?.waitingForApproval === true;

  return (
    <aside className={styles.detail} aria-labelledby={titleId}>
      <div className={styles.detailHead}>
        <div>
          <Caption>
            {plural(group.orderCount, "order")} · {group.subsidiary.name}
          </Caption>
          <h2 id={titleId} className={styles.detailTitle}>
            {group.title}
          </h2>
        </div>
        {group.owner !== me && group.state !== "resolved" && (
          <Button
            disabled={assign.isPending}
            onClick={() => {
              assign.mutate();
            }}
          >
            Assign to me
          </Button>
        )}
      </div>
      {group.owner === me && <Caption as="p">Assigned to you</Caption>}
      {assign.isError && (
        <p role="alert">
          <ErrorText>Couldn't assign. {assign.error.message}</ErrorText>
        </p>
      )}
      <p>{group.explanation}</p>
      <div>
        <h3 className={styles.sectionLabel}>What the ERP said</h3>
        <CodeBlock label="What the ERP said">{group.erpSaid}</CodeBlock>
      </div>
      {group.quote && (
        <div className={styles.quote}>
          <h3 className={styles.sectionLabel}>The reseller's quote</h3>
          <p>
            <code>{group.quote.id}</code> · {group.quote.text}
          </p>
          <Link to="/setup/resellers/$resellerId" params={{ resellerId: group.quote.resellerId }}>
            Open in the reseller's quotes
          </Link>
        </div>
      )}
      {group.aiHint && (
        <div className={styles.aiHint}>
          <h3 className={styles.aiTitle}>AI hint · check before acting</h3>
          <p>{group.aiHint}</p>
        </div>
      )}
      <div className={styles.orders}>
        <h3 className={styles.sectionLabel}>
          {more ? `Orders · first ${String(SHOWN_ORDERS)} of ${String(group.orderCount)}` : "Orders"}
        </h3>
        <ul className={styles.orderList}>
          {shown.map((o) => (
            <li key={o.orderId}>
              <Link to="/orders/$orderId" params={{ orderId: o.orderId }} className={styles.mono}>
                {o.number}
              </Link>{" "}
              <Caption>{o.resellerName}</Caption>
            </li>
          ))}
        </ul>
        {more && (
          <Link to="/orders" search={{ problem: true, subsidiary: group.subsidiary.id }}>
            Show every problem order for {group.subsidiary.name} in Orders
          </Link>
        )}
        <Caption as="p">
          Your decision applies to every order in this group. New orders with the same cause join it until you
          close it.
        </Caption>
      </div>
      <Outcome group={group} />
      {!settled && <ResolveForm key={group.id} group={group} onDecided={onDecided} />}
    </aside>
  );
}

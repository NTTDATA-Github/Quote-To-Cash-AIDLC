import { useMutation, useQueryClient } from "@tanstack/react-query";
import { clsx } from "clsx";
import { useId, useState, type ReactNode } from "react";
import { Badge, Button, Code, CodeBlock, ErrorText, type Tone } from "@/components";
import { ordersApi } from "@/data/orders/api";
import { orderKeys } from "@/data/orders/queries";
import type { Delivery, OrderDetail, OrderEvent } from "@/data/orders/types";
import { plural } from "@/lib/format";
import styles from "./Orders.module.css";
import { formatDayTime, formatTime, ORDER_STATUS } from "./wording";

const TONE_CLASS: Record<Tone, string | undefined> = {
  success: styles.toneSuccess,
  danger: styles.toneDanger,
  warning: styles.toneWarning,
  neutral: styles.toneNeutral,
  progress: styles.toneProgress,
};

const GLYPH: Record<Tone, string> = {
  success: "✓",
  danger: "✕",
  warning: "▲",
  neutral: "·",
  progress: "◐",
};

function eventTone(e: OrderEvent): Tone {
  switch (e.kind) {
    case "status_checks":
      return "neutral";
    case "refused":
      return "danger";
    case "waiting":
      return "warning";
    case "update_sent":
      return e.deliveries.some((d) => d.state === "failed") ? "danger" : "success";
    default:
      return "success";
  }
}

function LinkButton({
  expanded,
  controls,
  onClick,
  children,
}: {
  expanded: boolean;
  controls: string;
  onClick: () => void;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      className={styles.linkButton}
      aria-expanded={expanded}
      aria-controls={controls}
      onClick={onClick}
    >
      {children}
    </button>
  );
}

function SentBody({ event }: { event: Extract<OrderEvent, { kind: "sent" }> }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  return (
    <>
      <p>
        Sales order <Code>{event.erpOrderNumber}</Code> created {event.where}. Setup used: {event.setupUsed}.{" "}
        <LinkButton
          expanded={open}
          controls={id}
          onClick={() => {
            setOpen(!open);
          }}
        >
          {open ? "Hide the request" : "See the exact request"}
        </LinkButton>
      </p>
      <div id={id} hidden={!open}>
        {open && <CodeBlock label={`Request sent to ${event.erpName}`}>{event.request}</CodeBlock>}
      </div>
    </>
  );
}

function ChecksBody({
  event,
  erpName,
}: {
  event: Extract<OrderEvent, { kind: "status_checks" }>;
  erpName: string;
}) {
  const [open, setOpen] = useState(false);
  const id = useId();
  return (
    <>
      <p>
        <LinkButton
          expanded={open}
          controls={id}
          onClick={() => {
            setOpen(!open);
          }}
        >
          {open ? "Hide them" : "Show them"}
        </LinkButton>
      </p>
      <ul id={id} hidden={!open} className={styles.checks} aria-label="Earlier status checks">
        {event.checks.map((c) => (
          <li key={c.at}>
            <Code>{formatTime(c.at)}</Code> · {erpName} said "{c.nativeValue}"
          </li>
        ))}
      </ul>
    </>
  );
}

function DeliveryBadge({ d }: { d: Delivery }) {
  if (d.state === "delivered") return <Badge tone="success">Delivered {formatTime(d.at)}</Badge>;
  const next = d.nextAttemptAt ? ` · next ${formatTime(d.nextAttemptAt)}` : "";
  return (
    <Badge tone="danger">
      {d.httpStatus ?? "Failed"}, {plural(d.attempts, "attempt")}
      {next}
    </Badge>
  );
}

function UpdateBody({
  event,
  order,
}: {
  event: Extract<OrderEvent, { kind: "update_sent" }>;
  order: OrderDetail;
}) {
  const queryClient = useQueryClient();
  const retry = useMutation({
    mutationFn: (endpointId: string) =>
      ordersApi.retryDelivery({ orderId: order.id, eventId: event.id, endpointId }),
    onSuccess: (updated) => {
      queryClient.setQueryData(orderKeys.detail(order.id), updated);
      void queryClient.invalidateQueries({ queryKey: [...orderKeys.all, "list"] });
    },
  });
  const failed = event.deliveries.filter((d) => d.state === "failed");

  return (
    <div className={styles.deliveries}>
      <ul className={styles.deliveryList} aria-label="Deliveries">
        {event.deliveries.map((d) => (
          <li key={d.endpointId} className={styles.delivery}>
            <Code>{d.endpoint}</Code>
            <DeliveryBadge d={d} />
          </li>
        ))}
      </ul>
      {failed.map((d) => (
        <div key={d.endpointId}>
          <Button
            size="small"
            aria-label={`Retry now for ${d.endpoint}`}
            disabled={retry.isPending}
            onClick={() => {
              retry.mutate(d.endpointId);
            }}
          >
            {retry.isPending && retry.variables === d.endpointId ? "Retrying…" : "Retry now"}
          </Button>
        </div>
      ))}
      {retry.isSuccess && (
        <p role="status">
          Delivered to <Code>{event.deliveries.find((d) => d.endpointId === retry.variables)?.endpoint}</Code>
          .
        </p>
      )}
      {retry.isError && (
        <p role="alert">
          <ErrorText>Couldn't retry. {retry.error.message}</ErrorText>
        </p>
      )}
    </div>
  );
}

function eventContent({ event, order }: { event: OrderEvent; order: OrderDetail }): {
  title: string;
  when: string;
  body: ReactNode;
} {
  switch (event.kind) {
    case "received":
      return {
        title: `Received from ${event.from}`,
        when: formatDayTime(event.at),
        body: (
          <p>
            {event.channel} {plural(event.lines, "line")}, {plural(event.units, "unit")}.
          </p>
        ),
      };
    case "checked":
      return { title: "Checked", when: formatTime(event.at), body: <p>{event.summary}</p> };
    case "sent":
      return {
        title: `Sent to ${event.erpName}`,
        when: formatTime(event.at),
        body: <SentBody event={event} />,
      };
    case "status_checks":
      return {
        title: `${plural(event.checks.length, "earlier status check")}, no change`,
        when: `${formatTime(event.at)} – ${formatTime(event.until)}`,
        body: <ChecksBody event={event} erpName={order.erpName} />,
      };
    case "status_read": {
      const label = ORDER_STATUS[event.status].label;
      return {
        title: `Status read: ${label}`,
        when: formatTime(event.at),
        body: (
          <p>
            {event.erpName} said "{event.nativeValue}", which translates to {label}.
          </p>
        ),
      };
    }
    case "update_sent":
      return {
        title: `Update "${ORDER_STATUS[event.status].label}" sent to reseller`,
        when: formatTime(event.at),
        body: <UpdateBody event={event} order={order} />,
      };
    case "refused":
      return {
        title: `Refused by ${event.erpName}`,
        when: formatTime(event.at),
        body: <p>{event.reason}</p>,
      };
    case "waiting":
      return { title: "Waiting to send", when: formatTime(event.at), body: <p>{event.reason}</p> };
  }
}

/** "What happened": every step of the order, from the reseller to the ERP and back. */
export function Timeline({ order }: { order: OrderDetail }) {
  return (
    <ol className={styles.timeline} aria-label="What happened">
      {order.events.map((event) => {
        const tone = eventTone(event);
        const { title, when, body } = eventContent({ event, order });
        return (
          <li key={event.id} className={styles.event}>
            <span className={clsx(styles.dot, TONE_CLASS[tone])} aria-hidden="true">
              {GLYPH[tone]}
            </span>
            <div className={styles.eventBody}>
              <div className={styles.eventHead}>
                <h3 className={styles.eventTitle}>{title}</h3>
                <span className={styles.when}>{when}</span>
              </div>
              <div className={styles.eventText}>{body}</div>
            </div>
          </li>
        );
      })}
    </ol>
  );
}

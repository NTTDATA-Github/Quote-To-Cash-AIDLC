import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Badge,
  Button,
  ButtonLink,
  Caption,
  Cluster,
  Code,
  CopyId,
  ErrorText,
  Facts,
  Panel,
  Table,
} from "@/components";
import { conflictQueries } from "@/data/conflicts/queries";
import { ordersApi } from "@/data/orders/api";
import { orderKeys } from "@/data/orders/queries";
import type { OrderDetail } from "@/data/orders/types";
import { plural } from "@/lib/format";
import { poCsv } from "./csv";
import { downloadText } from "./download";
import styles from "./Orders.module.css";
import { Timeline } from "./Timeline";
import { ORDER_STATUS } from "./wording";

function Header({ order }: { order: OrderDetail }) {
  const queryClient = useQueryClient();
  const resend = useMutation({
    mutationFn: () => ordersApi.resendUpdate(order.id),
    onSuccess: (result) => {
      queryClient.setQueryData(orderKeys.detail(order.id), result.order);
      void queryClient.invalidateQueries({ queryKey: [...orderKeys.all, "list"] });
    },
  });
  const status = ORDER_STATUS[order.status];
  const conflicts = useQuery(conflictQueries.board());
  const cause =
    order.status === "rejected"
      ? conflicts.data?.groups.find(
          (g) => g.state !== "resolved" && g.orders.some((o) => o.orderId === order.id),
        )
      : undefined;

  return (
    <section className={styles.card} aria-labelledby={`order-${order.id}`}>
      <div className={styles.detailHead}>
        <div>
          <Cluster>
            <h2 id={`order-${order.id}`} className={styles.orderTitle}>
              {order.number}
            </h2>
            <Badge tone={status.tone}>{status.label}</Badge>
            {order.numberIsErpNative && (
              <Caption>No PO on file — this is the ERP's own order reference</Caption>
            )}
          </Cluster>
          <div className={styles.ourOrder}>
            <CopyId label="Our order" id={order.id} />
          </div>
        </div>
        <Cluster>
          <Button
            disabled={resend.isPending}
            onClick={() => {
              resend.mutate();
            }}
          >
            {resend.isPending ? "Resending…" : "Resend update"}
          </Button>
          <Button
            onClick={() => {
              downloadText(`${order.number}.csv`, poCsv(order));
            }}
          >
            Download PO file
          </Button>
          {cause && (
            <ButtonLink variant="primary" to="/conflicts" search={{ group: cause.id }}>
              View conflict cause
            </ButtonLink>
          )}
        </Cluster>
      </div>
      {resend.isSuccess && (
        <p role="status">
          Update "{status.label}" sent again to {plural(resend.data.delivered, "endpoint")}.
        </p>
      )}
      {resend.isError && (
        <p role="alert">
          <ErrorText>Couldn't resend. {resend.error.message}</ErrorText>
        </p>
      )}
      <Facts
        items={[
          { term: "Reseller", value: order.resellerName },
          { term: "Subsidiary", value: order.subsidiary.name },
          { term: "ERP connection", value: order.connection.name },
          {
            term: "ERP order number",
            value: order.erpOrderNumber ? (
              <>
                <Code>{order.erpOrderNumber}</Code> <Caption>(never shown to resellers)</Caption>
              </>
            ) : (
              <Caption>Not created yet</Caption>
            ),
          },
        ]}
      />
    </section>
  );
}

export function OrderDetailView({ order }: { order: OrderDetail }) {
  return (
    <div className={styles.detail}>
      <Header order={order} />
      <Panel title="What happened">
        <Timeline order={order} />
      </Panel>
      <Panel title="Lines">
        <Table
          label="Lines"
          headers={["Product", "Reseller code", `${order.erpName} item`, "Ordered", "Shipped", "Invoiced"]}
          stickyHeader
        >
          {order.lines.map((l) => (
            <tr key={l.id}>
              <td>{l.product}</td>
              <td>
                <Code>{l.resellerCode}</Code>
              </td>
              <td>
                <Code>{l.erpItem}</Code>
              </td>
              <td>{l.ordered}</td>
              <td>{l.shipped}</td>
              <td>{l.invoiced}</td>
            </tr>
          ))}
        </Table>
      </Panel>
    </div>
  );
}

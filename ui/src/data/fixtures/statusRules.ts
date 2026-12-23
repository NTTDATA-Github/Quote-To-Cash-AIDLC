/* FICTIONAL SAMPLE DATA. See ./erpTypes.ts. */
import type {
  Condition,
  ConditionGroup,
  ConditionOp,
  ConnectionRef,
  StatusField,
  StatusRule,
} from "../types";

const cond = (id: string, field: string, op: ConditionOp, values: string[] = []): Condition => ({
  kind: "condition",
  id,
  field,
  op,
  values,
});

const group = (id: string, match: "all" | "any", items: ConditionGroup["items"]): ConditionGroup => ({
  kind: "group",
  id,
  match,
  items,
});

const TYPE = { kind: "type" } as const;

export interface StatusRuleFixture {
  fields: StatusField[];
  sample: Record<string, string>;
  /** Rules of the ERP type, per version. */
  byVersion: Record<number, StatusRule[]>;
  /** Each connection's own rules, checked before the type's. */
  byConnection: Record<string, { connection: ConnectionRef; rules: StatusRule[] }>;
}

const sapFields: StatusField[] = [
  { key: "process", erpField: "OverallSDProcessStatus", label: "Process status" },
  { key: "billing", erpField: "OverallOrdReltdBillgStatus", label: "Billing status" },
  { key: "rejection", erpField: "OverallSDDocumentRejectionSts", label: "Rejection status" },
  { key: "credit", erpField: "TotalCreditCheckStatus", label: "Credit check" },
  { key: "delivery_block", erpField: "DeliveryBlockReason", label: "Delivery block" },
];

const sapBase = (confirmed: ConditionGroup): StatusRule[] => [
  {
    id: "sap-cancelled",
    name: "Cancelled",
    scope: TYPE,
    when: group("g-cancel", "all", [cond("c-rej", "rejection", "any_of", ["C"])]),
    then: "CANCELLED",
    why: "Every line rejected: this is how SAP cancels.",
  },
  {
    id: "sap-closed",
    name: "Fully invoiced",
    scope: TYPE,
    when: group("g-closed", "all", [cond("c-bill", "billing", "any_of", ["C"])]),
    then: "CLOSED",
    why: "Billing complete.",
  },
  {
    id: "sap-confirmed",
    name: "Accepted",
    scope: TYPE,
    when: confirmed,
    then: "CONFIRMED",
    why: "SAP accepted it and credit is not blocking.",
  },
];

export const statusRuleFixtures: Record<string, StatusRuleFixture> = {
  "sap-s4": {
    fields: sapFields,
    sample: { process: "A", billing: "A", rejection: "", credit: "A", delivery_block: "" },
    byVersion: {
      1: sapBase(group("g-conf", "all", [cond("c-proc", "process", "any_of", ["A", "B", "C"])])),
      2: sapBase(
        group("g-conf", "all", [
          cond("c-proc", "process", "any_of", ["A", "B", "C"]),
          group("g-conf-credit", "any", [
            cond("c-cred-empty", "credit", "empty"),
            cond("c-cred-a", "credit", "any_of", ["A"]),
          ]),
        ]),
      ),
    },
    byConnection: {
      "sap-eu": {
        connection: { id: "sap-eu", name: "Northwind SAP, EU" },
        rules: [
          {
            id: "sap-eu-hold",
            name: "On hold",
            scope: { kind: "connection", connectionId: "sap-eu", connectionName: "Northwind SAP, EU" },
            when: group("g-hold", "any", [
              cond("c-hold-credit", "credit", "any_of", ["B"]),
              cond("c-hold-block", "delivery_block", "any_of", ["01", "02"]),
            ]),
            then: "NO_CHANGE",
            why: "Credit or delivery hold: not confirmed yet.",
          },
        ],
      },
    },
  },
  netsuite: {
    fields: [{ key: "status", erpField: "status", label: "Order status" }],
    sample: { status: "Pending Fulfillment" },
    byVersion: {
      3: [
        {
          id: "ns-cancelled",
          name: "Cancelled",
          scope: TYPE,
          when: group("g-ns-cancel", "all", [cond("c-ns-cancel", "status", "any_of", ["Cancelled"])]),
          then: "CANCELLED",
          why: "NetSuite cancelled the order.",
        },
        {
          id: "ns-closed",
          name: "Billed",
          scope: TYPE,
          when: group("g-ns-closed", "all", [cond("c-ns-closed", "status", "any_of", ["Billed", "Closed"])]),
          then: "CLOSED",
          why: "Fully billed or closed in NetSuite.",
        },
        {
          id: "ns-confirmed",
          name: "Accepted",
          scope: TYPE,
          when: group("g-ns-conf", "all", [
            cond("c-ns-conf", "status", "any_of", [
              "Pending Fulfillment",
              "Partially Fulfilled",
              "Pending Billing",
            ]),
          ]),
          then: "CONFIRMED",
          why: "NetSuite accepted the order.",
        },
      ],
    },
    byConnection: {},
  },
  odoo: {
    fields: [{ key: "state", erpField: "state", label: "Order state" }],
    sample: { state: "sale" },
    byVersion: {
      1: [
        {
          id: "odoo-cancelled",
          name: "Cancelled",
          scope: TYPE,
          when: group("g-o-cancel", "all", [cond("c-o-cancel", "state", "any_of", ["cancel"])]),
          then: "CANCELLED",
          why: "Odoo cancelled the order.",
        },
        {
          id: "odoo-closed",
          name: "Done",
          scope: TYPE,
          when: group("g-o-done", "all", [cond("c-o-done", "state", "any_of", ["done"])]),
          then: "CLOSED",
          why: "The order is locked as done in Odoo.",
        },
        {
          id: "odoo-confirmed",
          name: "Sales order",
          scope: TYPE,
          when: group("g-o-conf", "all", [cond("c-o-conf", "state", "any_of", ["sale"])]),
          then: "CONFIRMED",
          why: "The quotation was confirmed as a sales order.",
        },
      ],
    },
    byConnection: {},
  },
};

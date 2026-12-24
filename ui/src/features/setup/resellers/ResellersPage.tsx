import { useQuery } from "@tanstack/react-query";
import { getRouteApi, useNavigate } from "@tanstack/react-router";
import { useState, type ReactNode } from "react";
import { ButtonLink, Caption, Dialog, Page, PageHeader, Panel, QueryState } from "@/components";
import { queries } from "@/data/resellers/queries";
import type { RegisteredReseller, ResellerSummary } from "@/data/resellers/types";
import { queries as subsidiaryQueries } from "@/data/subsidiaries/queries";
import { ListDetail } from "../subsidiaries/parts";
import { RegisteredSecrets } from "./RegisteredSecrets";
import { RegisterResellerForm } from "./RegisterResellerForm";
import { ResellerDetailView } from "./ResellerDetailView";
import { ResellerList } from "./ResellerList";
import { filterResellers, type ResellerFilters } from "./wording";

const detailRoute = getRouteApi("/setup/resellers/$resellerId");

function DetailPane({ id }: { id: string }) {
  const detail = useQuery(queries.reseller(id));
  return <QueryState query={detail}>{(r) => <ResellerDetailView key={r.id} r={r} />}</QueryState>;
}

function ListAndDetail({ list, selectedId }: { list: ResellerSummary[]; selectedId?: string }) {
  const [filters, setFilters] = useState<ResellerFilters>({
    search: "",
    hasProblem: false,
    setupMissing: false,
  });
  const [page, setPage] = useState(0);
  const visible = filterResellers(list, filters);
  const shownId = selectedId ?? visible[0]?.id ?? list[0]?.id;
  return (
    <ListDetail
      list={
        <ResellerList
          visible={visible}
          filters={filters}
          onFilters={(next) => {
            setFilters(next);
            setPage(0);
          }}
          page={page}
          onPage={setPage}
          fallbackCurrentId={selectedId ? undefined : shownId}
        />
      }
      detail={
        shownId ? (
          <DetailPane id={shownId} />
        ) : (
          <Panel title="No resellers yet">
            <Caption as="p">Register the first reseller so they can send orders.</Caption>
          </Panel>
        )
      }
    />
  );
}

function ResellersScreen({ selectedId, dialog }: { selectedId?: string; dialog?: ReactNode }) {
  const list = useQuery(queries.resellers());
  return (
    <Page>
      <PageHeader
        title="Resellers"
        description="One row per reseller: which subsidiaries they buy from, their ERP customer ID with each, their quotes, and where we send updates."
        actions={
          <ButtonLink to="/setup/resellers/new" variant="primary">
            Register reseller
          </ButtonLink>
        }
      />
      <QueryState query={list}>{(rows) => <ListAndDetail list={rows} selectedId={selectedId} />}</QueryState>
      {dialog}
    </Page>
  );
}

export function ResellersIndexPage() {
  return <ResellersScreen />;
}

export function ResellerDetailPage() {
  const { resellerId } = detailRoute.useParams();
  return <ResellersScreen selectedId={resellerId} />;
}

function RegisterResellerDialog() {
  const navigate = useNavigate();
  const subsidiaries = useQuery(subsidiaryQueries.subsidiaries());
  // Held only in memory, so the secrets can't be shown again after this dialog closes.
  const [registered, setRegistered] = useState<RegisteredReseller | null>(null);
  const [dirty, setDirty] = useState(false);
  const close = () => {
    void navigate({ to: "/setup/resellers" });
  };
  const confirmClose = () => !dirty || window.confirm("Discard what you've filled in?");
  if (registered) {
    const done = () => {
      void navigate({ to: "/setup/resellers/$resellerId", params: { resellerId: registered.reseller.id } });
    };
    return (
      <Dialog
        title={`${registered.reseller.name} is registered`}
        description="Send these to the reseller now. They are shown only once."
        onClose={done}
      >
        <RegisteredSecrets result={registered} onDone={done} />
      </Dialog>
    );
  }
  return (
    <Dialog
      title="Register reseller"
      description="They can send orders once at least one subsidiary has their ERP customer ID."
      onClose={close}
      confirmClose={confirmClose}
    >
      <QueryState query={subsidiaries}>
        {(list) => (
          <RegisterResellerForm
            subsidiaries={list}
            onCancel={close}
            onRegistered={setRegistered}
            onDirtyChange={setDirty}
          />
        )}
      </QueryState>
    </Dialog>
  );
}

export function RegisterResellerPage() {
  return <ResellersScreen dialog={<RegisterResellerDialog />} />;
}

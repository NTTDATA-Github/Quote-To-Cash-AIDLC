import { useQuery } from "@tanstack/react-query";
import { getRouteApi, useNavigate } from "@tanstack/react-router";
import { useState, type ReactNode } from "react";
import { ButtonLink, Dialog, EmptyState, Page, PageHeader, Panel, QueryState } from "@/components";
import { queries } from "@/data/subsidiaries/queries";
import type { SubsidiarySummary } from "@/data/subsidiaries/types";
import { AddSubsidiaryForm } from "./AddSubsidiaryForm";
import { filterSubsidiaries, type ListFilters } from "./listing";
import { ListDetail } from "./parts";
import { SubsidiaryDetailView } from "./SubsidiaryDetailView";
import { SubsidiaryList } from "./SubsidiaryList";

const detailRoute = getRouteApi("/setup/subsidiaries/$subsidiaryId");

function DetailPane({ id }: { id: string }) {
  const detail = useQuery(queries.subsidiary(id));
  return <QueryState query={detail}>{(s) => <SubsidiaryDetailView key={s.id} s={s} />}</QueryState>;
}

function ListAndDetail({ list, selectedId }: { list: SubsidiarySummary[]; selectedId?: string }) {
  const [filters, setFilters] = useState<ListFilters>({
    search: "",
    grouping: "connection",
    needsSetup: false,
  });
  const [page, setPage] = useState(0);
  const visible = filterSubsidiaries(list, filters);
  const shownId = selectedId ?? visible[0]?.id ?? list[0]?.id;

  return (
    <ListDetail
      list={
        <SubsidiaryList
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
          <Panel>
            <EmptyState
              heading="No subsidiaries yet"
              action={
                <ButtonLink to="/setup/subsidiaries/new" variant="primary">
                  Add subsidiary
                </ButtonLink>
              }
            >
              Add the first company in your group to start receiving orders.
            </EmptyState>
          </Panel>
        )
      }
    />
  );
}

function SubsidiariesScreen({ selectedId, dialog }: { selectedId?: string; dialog?: ReactNode }) {
  const list = useQuery(queries.subsidiaries());
  return (
    <Page>
      <PageHeader
        title="Subsidiaries"
        description="Each company in your group sends orders to one ERP connection, under its own ERP company. Here is where they go and who buys from them."
        actions={
          <ButtonLink to="/setup/subsidiaries/new" variant="primary">
            Add subsidiary
          </ButtonLink>
        }
      />
      <QueryState query={list}>{(rows) => <ListAndDetail list={rows} selectedId={selectedId} />}</QueryState>
      {dialog}
    </Page>
  );
}

export function SubsidiariesIndexPage() {
  return <SubsidiariesScreen />;
}

export function SubsidiaryDetailPage() {
  const { subsidiaryId } = detailRoute.useParams();
  return <SubsidiariesScreen selectedId={subsidiaryId} />;
}

function AddSubsidiaryDialog() {
  const navigate = useNavigate();
  const connections = useQuery(queries.connections());
  const close = () => {
    void navigate({ to: "/setup/subsidiaries" });
  };
  return (
    <Dialog
      title="Add subsidiary"
      description="A company in your group that receives orders in its own ERP company."
      onClose={close}
    >
      <QueryState query={connections}>
        {(list) => (
          <AddSubsidiaryForm
            connections={list}
            onCancel={close}
            onAdded={(added) => {
              void navigate({ to: "/setup/subsidiaries/$subsidiaryId", params: { subsidiaryId: added.id } });
            }}
          />
        )}
      </QueryState>
    </Dialog>
  );
}

export function AddSubsidiaryPage() {
  return <SubsidiariesScreen dialog={<AddSubsidiaryDialog />} />;
}

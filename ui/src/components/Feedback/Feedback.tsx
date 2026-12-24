import type { UseQueryResult } from "@tanstack/react-query";
import type { ErrorComponentProps } from "@tanstack/react-router";
import { Link } from "@tanstack/react-router";
import type { ReactNode } from "react";
import { Page } from "../Layout/Layout";
import { PageHeader } from "../PageHeader/PageHeader";
import { Panel } from "../Panel/Panel";
import { Caption, Code, ErrorText } from "../Text/Text";

/** Loading and error states for a query; renders children once data is there. */
export function QueryState<T>({
  query,
  children,
}: {
  query: UseQueryResult<T>;
  children: (data: T) => ReactNode;
}) {
  if (query.isPending) {
    return (
      <Caption as="p">
        <span role="status">Loading…</span>
      </Caption>
    );
  }
  if (query.isError) {
    return (
      <p role="alert">
        <ErrorText>Couldn't load this. {query.error.message}</ErrorText>
      </p>
    );
  }
  return <>{children(query.data)}</>;
}

/** Shown when a route's data can't be loaded. */
export function RouteError({ error }: ErrorComponentProps) {
  return (
    <Page>
      <div role="alert">
        <Panel title="Couldn't open this page">
          <p>{error instanceof Error ? error.message : "Something went wrong."}</p>
          <Link to="/conflicts">Go to Conflicts</Link>
        </Panel>
      </div>
    </Page>
  );
}

/** Placeholder for a screen that is designed but not built yet. */
export function NotBuilt({
  title,
  design,
  embedded,
}: {
  title: string;
  design: string;
  /** Set when a parent route already renders the page's own <main> (Page). */
  embedded?: boolean;
}) {
  const body = (
    <>
      <PageHeader title={title} />
      <Panel>
        <p>This screen is designed but not built yet.</p>
        <Caption as="p">
          Design: <Code>design/admin-console/screens/{design}</Code>
        </Caption>
      </Panel>
    </>
  );
  return embedded ? body : <Page>{body}</Page>;
}

import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { QueryState } from "./Feedback";

function harness(queryFn: () => Promise<string>) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  function Harness() {
    const query = useQuery({ queryKey: ["test"], queryFn });
    return <QueryState query={query}>{(data) => <p>Loaded: {data}</p>}</QueryState>;
  }
  return render(
    <QueryClientProvider client={queryClient}>
      <Harness />
    </QueryClientProvider>,
  );
}

describe("QueryState", () => {
  it("shows the default loading caption, then the children once the query resolves", async () => {
    harness(() => Promise.resolve("ok"));
    expect(screen.getByRole("status")).toHaveTextContent("Loading…");
    expect(await screen.findByText("Loaded: ok")).toBeInTheDocument();
  });

  it("shows the given skeleton instead of the default caption while pending", () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    function Harness() {
      const query = useQuery({ queryKey: ["test"], queryFn: () => Promise.resolve("ok") });
      return (
        <QueryState query={query} skeleton={<p>Custom skeleton</p>}>
          {(data) => <p>Loaded: {data}</p>}
        </QueryState>
      );
    }
    render(
      <QueryClientProvider client={queryClient}>
        <Harness />
      </QueryClientProvider>,
    );
    expect(screen.getByText("Custom skeleton")).toBeInTheDocument();
    expect(screen.queryByText("Loading…")).not.toBeInTheDocument();
  });

  it("shows an ErrorState with the failure detail, and refetches on retry", async () => {
    const queryFn = vi.fn().mockRejectedValueOnce(new Error("network down")).mockResolvedValueOnce("ok");
    const user = userEvent.setup();
    harness(queryFn);

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Something didn't load");
    expect(screen.getByText("network down")).not.toBeVisible();

    await user.click(screen.getByRole("button", { name: "Retry" }));
    await waitFor(() => {
      expect(queryFn).toHaveBeenCalledTimes(2);
    });
    expect(await screen.findByText("Loaded: ok")).toBeInTheDocument();
  });
});

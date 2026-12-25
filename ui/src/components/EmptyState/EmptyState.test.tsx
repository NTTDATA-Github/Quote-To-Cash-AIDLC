import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { EmptyState } from "./EmptyState";

describe("EmptyState", () => {
  it("shows the heading and explanation, with no action by default", () => {
    render(<EmptyState heading="No conflicts match these filters.">Try a different filter.</EmptyState>);
    expect(screen.getByText("No conflicts match these filters.")).toBeInTheDocument();
    expect(screen.getByText("Try a different filter.")).toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("runs the action when given one", async () => {
    const user = userEvent.setup();
    const onClear = vi.fn();
    render(
      <EmptyState
        heading="No subsidiaries match."
        action={
          <button type="button" onClick={onClear}>
            Clear filters
          </button>
        }
      />,
    );
    await user.click(screen.getByRole("button", { name: "Clear filters" }));
    expect(onClear).toHaveBeenCalledOnce();
  });
});

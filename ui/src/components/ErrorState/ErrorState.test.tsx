import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ErrorState } from "./ErrorState";

describe("ErrorState", () => {
  it("shows the default heading as an alert, with the error detail collapsed by default", () => {
    render(<ErrorState detail="ECONNREFUSED 127.0.0.1:8000" />);
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("Something didn't load");
    expect(screen.getByText("ECONNREFUSED 127.0.0.1:8000")).not.toBeVisible();
    expect(screen.queryByRole("button", { name: "Retry" })).not.toBeInTheDocument();
  });

  it("reveals the detail once the disclosure is opened", async () => {
    const user = userEvent.setup();
    render(<ErrorState detail="ECONNREFUSED 127.0.0.1:8000" />);
    await user.click(screen.getByText("Error detail"));
    expect(screen.getByText("ECONNREFUSED 127.0.0.1:8000")).toBeVisible();
  });

  it("calls onRetry when the retry action is clicked", async () => {
    const user = userEvent.setup();
    const onRetry = vi.fn();
    render(<ErrorState heading="Couldn't load this" onRetry={onRetry} />);
    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(onRetry).toHaveBeenCalledOnce();
  });
});

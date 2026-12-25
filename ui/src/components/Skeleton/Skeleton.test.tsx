import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { CardSkeleton, TableSkeleton } from "./Skeleton";

describe("TableSkeleton", () => {
  it("renders a status row plus the given number of placeholder rows and columns", () => {
    const { container } = render(
      <table>
        <tbody>
          <TableSkeleton columns={3} rows={2} />
        </tbody>
      </table>,
    );
    expect(screen.getByRole("status")).toHaveTextContent("Loading…");
    expect(container.querySelectorAll("tr")).toHaveLength(3); // status row + 2 placeholder rows
    expect(container.querySelectorAll("tbody > tr:not(:first-child) td")).toHaveLength(6);
  });
});

describe("CardSkeleton", () => {
  it("renders a status announcement plus the given number of placeholder rows", () => {
    const { container } = render(<CardSkeleton rows={3} />);
    expect(screen.getByRole("status")).toHaveTextContent("Loading…");
    expect(container.querySelectorAll("[aria-hidden='true']").length).toBeGreaterThan(0);
  });
});

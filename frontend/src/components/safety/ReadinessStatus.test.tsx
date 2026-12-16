import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import { ReadinessIndicator, useReportReadiness, type ReadinessItem } from "./ReadinessStatus";

const safety = vi.hoisted(() => ({
  value: { view: { known: true }, status: { estopped: false, fault: null as string | null }, statusStale: false },
}));
vi.mock("./SafetyProvider", () => ({ useSafety: () => safety.value }));

function Page({ items }: { items: ReadinessItem[] }) {
  useReportReadiness("page", items);
  return null;
}

beforeEach(() => {
  safety.value = { view: { known: true }, status: { estopped: false, fault: null }, statusStale: false };
});

test("with nothing reported it shows a green Ready check", () => {
  render(<ReadinessIndicator />);
  const button = screen.getByTestId("readiness-status");
  expect(button).toHaveTextContent("Ready");
  expect(button).toHaveClass("text-emerald-300");
  fireEvent.click(button);
  expect(screen.getByText("All checks clear.")).toBeInTheDocument();
});

test("page checks show as warnings and errors, errors first, and clear on unmount", () => {
  const { rerender } = render(<><ReadinessIndicator /><Page items={[
    { level: "warning", text: "Waiting for automatic preflight to clear." },
    { level: "error", text: "Clear the reported safety fault first." },
  ]} /></>);
  const button = screen.getByTestId("readiness-status");
  expect(button).toHaveTextContent("1 error, 1 warning");
  expect(button).toHaveClass("text-rose-200");
  fireEvent.click(button);
  const items = within(screen.getByRole("region", { name: "Readiness checks" })).getAllByRole("listitem");
  expect(items.map((item) => item.textContent)).toEqual([
    "Error: Clear the reported safety fault first.",
    "Warning: Waiting for automatic preflight to clear.",
  ]);
  act(() => rerender(<ReadinessIndicator />));
  expect(screen.getByTestId("readiness-status")).toHaveTextContent("Ready");
});

test("E-stop, a fault and a lost connection are reported on every page", () => {
  safety.value = { view: { known: false }, status: { estopped: true, fault: "bus timeout" }, statusStale: true };
  render(<ReadinessIndicator />);
  expect(screen.getByTestId("readiness-status")).toHaveTextContent("2 errors, 1 warning");
  fireEvent.click(screen.getByTestId("readiness-status"));
  expect(screen.getAllByRole("listitem").map((item) => item.textContent)).toEqual([
    "Error: E-stop is latched.",
    "Error: Fault: bus timeout",
    "Warning: Waiting for the robot connection.",
  ]);
});

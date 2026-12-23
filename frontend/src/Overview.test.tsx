import { expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import Overview from "./Overview";
import App from "./App";
import { mockApi, plot, renderWithQuery, workspace } from "./test/helpers";

it("shows the KPI cards", () => {
  const ws = workspace([plot(1, "verified"), plot(2, "suspicious"), plot(3, "unconfirmed")]);
  render(<Overview ws={ws} detail={() => {}} />);
  const card = (label: string) => screen.getByText(label).closest("article")!;
  // The headline is what a reviewer confirmed; the declared total is only a note.
  expect(card("確認済みの推計削減量").textContent).toContain("3.21");
  expect(card("確認済みの推計削減量").textContent).toContain("11.89");
  expect(card("登録圃場").textContent).toContain("3");
  expect(card("観測と整合").textContent).toContain("1 / 3");
  expect(card("未確認の通知").textContent).toContain("0");
});

it("shows the pending J-Credit methodology label", () => {
  const ws = { ...workspace([plot(1, "verified")]), methodology_pending: true };
  render(<Overview ws={ws} detail={() => {}} />);
  expect(screen.getByText(/J-クレジット方法論：原典PDF待ち/)).toBeTruthy();
});

it("shows the empty state when the season has no fields", async () => {
  mockApi({
    "GET /mrv/projects": [{ id: "niigata-demo", name: "niigata-demo" }],
    "GET /mrv/workspace": workspace([]),
  });
  renderWithQuery(<App />);
  expect(await screen.findByText("該当する記録はありません。")).toBeTruthy();
});

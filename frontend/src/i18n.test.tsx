import { expect, it } from "vitest";
import { fireEvent, screen } from "@testing-library/react";
import App from "./App";
import { mockApi, plot, renderWithQuery, workspace } from "./test/helpers";

it("switches the interface between Japanese and English", async () => {
  mockApi({
    "GET /mrv/projects": [{ id: "niigata-demo", name: "niigata-demo" }],
    "GET /mrv/workspace": workspace([plot(1, "unconfirmed")]),
  });
  renderWithQuery(<App />);
  expect(await screen.findByRole("heading", { name: "概要", level: 1 })).toBeTruthy();
  expect((await screen.findAllByText("日付未確認")).length).toBeGreaterThan(0);
  fireEvent.click(screen.getByRole("button", { name: "言語を変更" }));
  expect(await screen.findByRole("heading", { name: "Overview", level: 1 })).toBeTruthy();
  expect(screen.getAllByText("Dates unconfirmed").length).toBeGreaterThan(0);
  fireEvent.click(screen.getByRole("button", { name: "Change language" }));
  expect(await screen.findByRole("heading", { name: "概要", level: 1 })).toBeTruthy();
});

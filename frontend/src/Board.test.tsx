import { expect, it } from "vitest";
import { fireEvent, screen } from "@testing-library/react";
import Board from "./Board";
import { id, mockApi, plot, renderWithQuery, workspace } from "./test/helpers";

it("starts a re-check job and shows its progress", async () => {
  const calls = mockApi({
    "POST /mrv/recheck": { job: "recheck:1", total: 4 },
    "GET /mrv/jobs/recheck:1": {
      id: "recheck:1",
      kind: "recheck",
      status: "running",
      total: 4,
      done: 2,
      failed: 1,
      errors: [{ sid: "N-02:2026", error: "RuntimeError: timeout" }],
    },
  });
  const ws = workspace([plot(1, "verified"), plot(5, "unconfirmed")]);
  renderWithQuery(<Board ws={ws} id={id} refresh={() => {}} detail={() => {}} />);
  expect(screen.getByRole("heading", { name: /日付未確認/ })).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "衛星データを一括再確認" }));
  const bar = await screen.findByRole("progressbar", { name: "再確認の進捗" });
  expect(bar.getAttribute("value")).toBe("3");
  expect(bar.getAttribute("max")).toBe("4");
  expect(screen.getByText(/3 \/ 4 · 失敗 1/)).toBeTruthy();
  expect(calls[0]).toMatchObject({
    method: "POST",
    path: "/mrv/recheck",
  });
});

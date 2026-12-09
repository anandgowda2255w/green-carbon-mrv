import { expect, it } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import Farmer from "./Farmer";
import { id, mockApi, plot } from "./test/helpers";

const farmer = { ...id, actor: "farmer-1" };
const declarations = (calls: { path: string }[]) =>
  calls.filter((c) => c.path.endsWith("/declaration"));

it("records start and end with the chosen date", async () => {
  const calls = mockApi({ "POST /mrv/season/N-01:2026/declaration": {} });
  render(<Farmer fields={[plot(1, "verified")]} id={farmer} refresh={() => {}} />);
  fireEvent.change(screen.getByLabelText("記録日"), { target: { value: "2026-06-20" } });
  fireEvent.click(screen.getByRole("button", { name: "中干し開始" }));
  await waitFor(() => expect(declarations(calls)).toHaveLength(1));
  fireEvent.click(screen.getByRole("button", { name: "中干し終了" }));
  await waitFor(() => expect(declarations(calls)).toHaveLength(2));
  expect(declarations(calls).map((c) => c)).toMatchObject([
    { body: { action: "start", day: "2026-06-20" } },
    { body: { action: "end", day: "2026-06-20" } },
  ]);
});

it("saves a voice declaration only after confirmation", async () => {
  const calls = mockApi({
    "POST /mrv/voice": { field_id: "N-01", action: "start", day: "2026-06-19" },
    "POST /mrv/season/N-01:2026/declaration": {},
  });
  render(<Farmer fields={[plot(1, "verified")]} id={farmer} refresh={() => {}} />);
  fireEvent.change(screen.getByPlaceholderText("昨日から3番の田んぼで中干しを始めた"), {
    target: { value: "昨日から中干しを始めた" },
  });
  fireEvent.click(screen.getByRole("button", { name: "内容を読み取る" }));
  expect(await screen.findByText("申告内容の確認")).toBeTruthy();
  expect(screen.getByText(/N-01 · 2026-06-19 · 開始/)).toBeTruthy();
  expect(declarations(calls)).toHaveLength(0);
  fireEvent.click(screen.getByRole("button", { name: "確認して保存" }));
  await waitFor(() => expect(declarations(calls)).toHaveLength(1));
  expect(declarations(calls)[0]).toMatchObject({
    body: { action: "start", day: "2026-06-19" },
  });
});

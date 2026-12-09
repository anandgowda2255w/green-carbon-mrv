import { expect, it } from "vitest";
import { screen } from "@testing-library/react";
import FieldDetail from "./FieldDetail";
import { id, mockApi, plot, renderWithQuery } from "./test/helpers";

it("renders the timeline, formula, orbit and evidence", async () => {
  mockApi({
    "GET /mrv/season/N-01:2026": {
      formula: ["average(7, 7) = 7 days", "1.19 × 1 × 1 = 1.19 kg CH4/ha/day"],
      check: {
        status: "verified",
        reason: "Declaration falls within both transition brackets",
        orbit: "descending-46",
        windows: [
          {
            start: "2026-06-20",
            end: "2026-07-02",
            start_bracket: ["2026-06-14", "2026-06-20"],
            end_bracket: ["2026-07-02", "2026-07-08"],
          },
        ],
      },
      evidence: [
        {
          id: "sat-1",
          kind: "satellite",
          date: "2026-06-20",
          vv: -13,
          vh: -19,
          pixels: 17,
          orbit: "descending-46",
          source: "synthetic fixture",
        },
        { id: "rain-1", kind: "weather", date: "2026-06-18", rain_mm: 24, source: "synthetic" },
      ],
      audit: [],
    },
  });
  renderWithQuery(<FieldDetail field={plot(1, "verified")} id={id} />);
  expect(await screen.findByText("N-01 · 観測タイムライン")).toBeTruthy();
  expect(screen.getByText(/衛星観測の乾燥期間 2026-06-20/)).toBeTruthy();
  expect(screen.getByText("使用した軌道: descending-46")).toBeTruthy();
  expect(screen.getByText("average(7, 7) = 7 days")).toBeTruthy();
  expect(screen.getByText("satellite")).toBeTruthy();
  expect(screen.getByText(/VV -13 \/ VH -19 dB · 17 px/)).toBeTruthy();
  expect(screen.getByText("24 mm")).toBeTruthy();
});

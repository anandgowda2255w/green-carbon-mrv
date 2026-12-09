import { beforeEach, expect, it, vi } from "vitest";
import { fireEvent, render, screen, within } from "@testing-library/react";
import MapPage from "./MapPage";
import { plot } from "./test/helpers";

const map = vi.hoisted(() => ({ fail: false }));
vi.mock("maplibre-gl", () => ({
  default: {
    Map: class {
      constructor() {
        if (map.fail) throw new Error("WebGL unavailable");
      }
      on() {}
      remove() {}
    },
    LngLatBounds: class {
      extend() {}
    },
  },
}));

const fields = [plot(1, "verified"), plot(2, "suspicious"), plot(5, "unconfirmed")];
beforeEach(() => {
  map.fail = false;
});

it("filters the field list by status", () => {
  render(<MapPage fields={fields} detail={() => {}} />);
  const picker = screen.getByLabelText("圃場");
  expect(within(picker).getAllByRole("option")).toHaveLength(4);
  fireEvent.change(screen.getByLabelText("すべての状態"), {
    target: { value: "suspicious" },
  });
  const options = within(picker).getAllByRole("option").map((o) => o.textContent);
  expect(options).toEqual(["圃場を選択", "N-02"]);
});

it("lists every status, including unconfirmed, in the legend", () => {
  render(<MapPage fields={fields} detail={() => {}} />);
  const legend = screen.getByLabelText("凡例");
  expect(within(legend).getByText("日付未確認")).toBeTruthy();
  expect(within(legend).getAllByRole("listitem")).toHaveLength(5);
});

it("falls back to the field list when the map cannot start", () => {
  map.fail = true;
  render(<MapPage fields={fields} detail={() => {}} />);
  expect(screen.getByText("地図を表示できません。下の圃場を選択してください。")).toBeTruthy();
  fireEvent.change(screen.getByLabelText("圃場"), { target: { value: "N-01:2026" } });
  expect(screen.getByRole("heading", { name: "N-01" })).toBeTruthy();
});

import { expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { fmt } from "./api";
import { Status } from "./ui";
import "./i18n";
it("formats the estimate without changing the source precision", () => {
  expect(fmt(11.89324, 3)).toBe("11.893");
});
it("labels status in Japanese, including a text alternative to colour", () => {
  render(<Status value="suspicious" />);
  expect(screen.getByText("要確認")).toBeTruthy();
});

import { expect, it } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import Assistant from "./Assistant";
import { id, mockApi } from "./test/helpers";

it("shows the answer, tools and citation chips", async () => {
  mockApi({
    "POST /chat": {
      answer: "架空の例 [synthetic.pdf, p. 2]",
      tools: ["search_documents"],
      citations: [{ file: "synthetic.pdf", page: 2, text: "架空の例" }],
    },
  });
  render(<Assistant id={id} />);
  fireEvent.change(screen.getByRole("textbox"), { target: { value: "要件は?" } });
  fireEvent.click(screen.getByRole("button", { name: "送信" }));
  const chip = await screen.findByText("synthetic.pdf · p. 2");
  expect(chip.className).toContain("chip");
  expect(screen.getByText("search_documents")).toBeTruthy();
});

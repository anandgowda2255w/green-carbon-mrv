import { afterEach, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor } from "@testing-library/react";
import Root from "./SignIn";
import { renderWithQuery, workspace } from "./test/helpers";

afterEach(() => sessionStorage.clear());

function server(login: { status: number; body: unknown }) {
  const seen: Record<string, string | null> = {};
  const fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const request = input instanceof Request ? input : null;
    const path = new URL(request ? request.url : String(input), "http://localhost")
      .pathname.replace(/^\/api/, "");
    const auth = request
      ? request.headers.get("Authorization")
      : new Headers(init?.headers).get("Authorization");
    seen[path] = auth;
    const json = (body: unknown, status = 200) =>
      new Response(JSON.stringify(body), {
        status,
        headers: { "Content-Type": "application/json" },
      });
    if (path === "/auth/config") return json({ demo: false });
    if (path === "/auth/login") return json(login.body, login.status);
    if (!auth) return json({ detail: "Please sign in." }, 401);
    if (path === "/mrv/projects") return json([{ id: "niigata-demo", name: "n" }]);
    if (path === "/mrv/workspace") return json(workspace([]));
    return json({}, 404);
  });
  vi.stubGlobal("fetch", fetch);
  return seen;
}

async function fill(password: string) {
  fireEvent.change(await screen.findByLabelText("ユーザー名"), {
    target: { value: "alice" },
  });
  fireEvent.change(screen.getByLabelText("パスワード"), {
    target: { value: password },
  });
  fireEvent.click(screen.getByRole("button", { name: "サインイン" }));
}

it("shows the sign-in page and no demo role switcher when demo mode is off", async () => {
  server({ status: 401, body: {} });
  renderWithQuery(<Root />);
  expect(await screen.findByLabelText("パスワード")).toBeTruthy();
  expect(screen.queryByLabelText("デモ用ロール")).toBeNull();
});

it("reports a failed sign-in without saying which part was wrong", async () => {
  server({ status: 401, body: { detail: "x" } });
  renderWithQuery(<Root />);
  await fill("wrong password");
  expect((await screen.findByRole("alert")).textContent).toContain(
    "ユーザー名またはパスワードが違うか",
  );
  expect(sessionStorage.length).toBe(0);
});

it("signs in, sends the token and signs out", async () => {
  const seen = server({
    status: 200,
    body: { token: "t0ken", actor: "alice", role: "aggregator" },
  });
  renderWithQuery(<Root />);
  await fill("correct horse battery");
  const out = await screen.findByRole("button", { name: "サインアウト" });
  await waitFor(() => expect(seen["/mrv/workspace"]).toBe("Bearer t0ken"));
  fireEvent.click(out);
  expect(await screen.findByLabelText("パスワード")).toBeTruthy();
  expect(sessionStorage.length).toBe(0);
});

import type { ReactNode } from "react";
import { vi } from "vitest";
import { render } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { Identity, Plot, Workspace } from "../api";

export const id: Identity = {
  actor: "aggregator",
  project: "niigata-demo",
  year: 2026,
};

export function plot(n: number, status: string, extra: Partial<Plot> = {}): Plot {
  const fid = "N-0" + n;
  return {
    id: fid,
    sid: fid + ":2026",
    farmer: "farmer-1",
    area: 1.5,
    lat: 37.78,
    lon: 138.92,
    geometry: {},
    approximate: false,
    synthetic: true,
    status,
    stage: status,
    reason: "",
    orbit: "descending-46",
    start: "2026-06-18",
    end: "2026-07-03",
    estimate: { reduction_tco2e: n, low_tco2e: n - 0.5, high_tco2e: n + 0.5 },
    evidence_count: 7,
    evidence_summary: { satellite: 5, weather: 2 },
    advice: "2026-07-01",
    days_drained: 0,
    as_of: "2026-06-17",
    ...extra,
  };
}

export function workspace(fields: Plot[]): Workspace {
  return {
    fields,
    alerts: [],
    confirmed: { reduction_tco2e: 3.21, low_tco2e: 2.2, high_tco2e: 4.6 },
    confirmed_fields: 1,
    total: { reduction_tco2e: 11.893, low_tco2e: 8.1, high_tco2e: 17.4 },
    monthly: fields.length ? { "2026-06": 6.2, "2026-07": 5.7 } : {},
    methodology: "simplified_ipcc",
    methodology_pending: false,
    version: "educational-1.0",
    varying_factors: ["ef_c"],
  };
}

type Call = { method: string; path: string; body: unknown };

/** Replace fetch. `routes` maps "METHOD /path" (without /api) to a JSON reply. */
export function mockApi(routes: Record<string, unknown>) {
  const calls: Call[] = [];
  const fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const request = input instanceof Request ? input : null;
    const url = new URL(request ? request.url : String(input), "http://localhost");
    const method = (init?.method || request?.method || "GET").toUpperCase();
    const path = url.pathname.replace(/^\/api/, "");
    const raw = init?.body;
    calls.push({
      method,
      path,
      body: typeof raw === "string" ? JSON.parse(raw) : raw,
    });
    const key = method + " " + path;
    if (!(key in routes)) return new Response("{}", { status: 404 });
    return new Response(JSON.stringify(routes[key]), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    });
  });
  vi.stubGlobal("fetch", fetch);
  return calls;
}

export function renderWithQuery(ui: ReactNode) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
}

import createClient from "openapi-fetch";
import type { paths, components } from "./schema";
export type Plot = components["schemas"]["Plot"];
export type Workspace = components["schemas"]["Workspace"];
export type Alert = components["schemas"]["Alert"];
export type Identity = { actor: string; project: string; year: number };
export type Citation = { file: string; page: number; text: string };
export type Evidence = {
  id: string;
  kind: string;
  date?: string;
  vv?: number;
  vh?: number;
  pixels?: number;
  orbit?: string;
  reason?: string;
  rain_mm?: number;
  assessment?: string;
  thumbnail?: string;
  source: string;
  vision?: string;
};
export type Job = {
  id: string;
  status: string;
  total: number;
  done: number;
  failed: number;
  errors: { sid: string; error: string }[];
};
export type Audit = {
  id: number;
  at: string;
  actor: string;
  entity: string;
  record: string;
  before: unknown;
  after: unknown;
};
export type Detail = {
  formula: string[];
  check: {
    status?: string;
    reason?: string;
    orbit?: string | null;
    windows?: {
      start: string;
      end: string;
      start_bracket: string[];
      end_bracket: string[];
    }[];
  };
  evidence: Evidence[];
  audit: Audit[];
};
// Same-origin API. fetch is looked up per call so tests can replace it.
export const client = createClient<paths>({
  baseUrl: location.origin + "/api",
  fetch: (request) => fetch(request),
});
export const headers = (actor: string) => ({ "X-Demo-User": actor });
export const params = (id: Identity) =>
  new URLSearchParams({
    project: id.project,
    year: String(id.year),
  }).toString();
export async function request<T>(
  path: string,
  actor: string,
  body?: unknown,
): Promise<T> {
  const form = body instanceof FormData;
  const response = await fetch("/api" + path, {
    method: body === undefined ? "GET" : "POST",
    headers: {
      ...headers(actor),
      ...(!form && body !== undefined
        ? { "Content-Type": "application/json" }
        : {}),
    },
    body: form ? body : body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) throw new Error("Request failed");
  return response.json();
}
export async function load(id: Identity) {
  const out = await client.GET("/mrv/workspace", {
    params: { query: { project: id.project, year: id.year } },
    headers: headers(id.actor),
  });
  if (!out.data) throw new Error("Workspace unavailable");
  return out.data;
}
export async function download(path: string, actor: string, name: string) {
  const r = await fetch("/api" + path, { headers: headers(actor) });
  if (!r.ok) throw new Error("Download failed");
  const url = URL.createObjectURL(await r.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
export const fmt = (n: number, digits = 2) =>
  new Intl.NumberFormat("en-US", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(n);
export const statuses = [
  "verified",
  "suspicious",
  "unconfirmed",
  "insufficient",
  "ineligible",
] as const;
export type Status = (typeof statuses)[number];
export const colors: Record<string, string> = {
  verified: "#36866a",
  suspicious: "#b45739",
  unconfirmed: "#c0922b",
  insufficient: "#64849c",
  ineligible: "#827b66",
};

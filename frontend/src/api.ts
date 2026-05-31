import type { CompoundDetail, CompoundSummary } from "./types";

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";

function responseDetail(body: string): string {
  const trimmed = body.trim();
  if (!trimmed) {
    return "";
  }

  try {
    const parsed: unknown = JSON.parse(trimmed);
    if (parsed && typeof parsed === "object") {
      const payload = parsed as { detail?: unknown; message?: unknown };
      if (typeof payload.detail === "string") {
        return payload.detail;
      }
      if (typeof payload.message === "string") {
        return payload.message;
      }
    }
  } catch {
    return trimmed;
  }

  return trimmed;
}

async function readJson<T>(response: Response, label: string): Promise<T> {
  if (response.ok) {
    return response.json() as Promise<T>;
  }

  const body = await response.text().catch(() => "");
  const parsedDetail = responseDetail(body);
  const detail = parsedDetail ? ` - ${parsedDetail}` : "";
  throw new Error(`${label}: ${response.status} ${response.statusText}${detail}`);
}

export async function fetchCompounds(): Promise<CompoundSummary[]> {
  const response = await fetch(`${API_BASE}/compounds`);
  return readJson<CompoundSummary[]>(response, "Failed to fetch compounds");
}

export async function fetchCompound(compoundId: string): Promise<CompoundDetail> {
  const response = await fetch(`${API_BASE}/compounds/${encodeURIComponent(compoundId)}`);
  return readJson<CompoundDetail>(response, `Failed to fetch compound ${compoundId}`);
}

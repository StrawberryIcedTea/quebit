import type { ApiError, BenchmarksResponse, CompileRequest, CompileResult, DevicesResponse, ModelsResponse, Run, SuiteCaseDetail, SuiteListing } from "@/lib/types";

export const UNREACHABLE = "Could not reach the QueBit server. Is `uv run quebit-web` still running?";

/** Thrown for anything the API reports as an error, with the message to show. */
export class ApiFailure extends Error {}

async function call<T>(path: string, body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, body === undefined ? undefined : {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch {
    throw new ApiFailure(UNREACHABLE);
  }
  let data: T | ApiError;
  try {
    data = (await response.json()) as T | ApiError;
  } catch {
    // Next answers with an HTML error page when it cannot reach the Python server.
    throw new ApiFailure(UNREACHABLE);
  }
  if (data && typeof data === "object" && "error" in data) throw new ApiFailure(data.error);
  return data as T;
}

export const api = {
  models: () => call<ModelsResponse>("/api/models"),
  benchmarks: () => call<BenchmarksResponse>("/api/benchmarks"),
  devices: () => call<DevicesResponse>("/api/devices"),
  suite: () => call<SuiteListing>("/api/suite"),
  suiteCase: (id: string) => call<SuiteCaseDetail>(`/api/suite/case?id=${encodeURIComponent(id)}`),
  compile: (request: CompileRequest) => call<CompileResult>("/api/compile", request),
  record: (run: { label: string; notes: string; model: string }) => call<Run>("/api/runs", run),
};

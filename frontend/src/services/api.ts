import type {
  AdjustRequest,
  AdjustResponse,
  AnalyzeRequest,
  AnalyzeResponse,
  DemoScenariosResponse,
  ErrorBody,
  ErrorCode,
  EvaluateRequest,
  EvaluateResponse,
  HealthResponse,
  LessonRequest,
  LessonResponse,
  TranscribeResponse,
} from "../types/api";

export type ApiErrorKind = "http" | "network" | "aborted" | "timeout";

/** A failed API call, already phrased for the learner. */
export class ApiError extends Error {
  readonly kind: ApiErrorKind;
  readonly code: ErrorCode | "network_error" | "aborted" | "timeout";
  readonly retryable: boolean;
  readonly status: number | null;

  constructor(options: {
    kind: ApiErrorKind;
    code: ApiError["code"];
    message: string;
    retryable: boolean;
    status?: number | null;
  }) {
    super(options.message);
    this.name = "ApiError";
    this.kind = options.kind;
    this.code = options.code;
    this.retryable = options.retryable;
    this.status = options.status ?? null;
  }
}

const DEFAULT_TIMEOUT_MS = 70_000;

function isErrorBody(value: unknown): value is ErrorBody {
  if (typeof value !== "object" || value === null || !("error" in value)) return false;
  const error = (value as { error: unknown }).error;
  return (
    typeof error === "object" &&
    error !== null &&
    typeof (error as { code?: unknown }).code === "string" &&
    typeof (error as { message?: unknown }).message === "string"
  );
}

async function request<T>(
  path: string,
  init: RequestInit & { timeoutMs?: number } = {},
): Promise<T> {
  const { timeoutMs = DEFAULT_TIMEOUT_MS, signal, ...rest } = init;
  const timeout = AbortSignal.timeout(timeoutMs);
  const combined = signal ? AbortSignal.any([signal, timeout]) : timeout;

  let response: Response;
  try {
    response = await fetch(path, { ...rest, signal: combined });
  } catch {
    if (signal?.aborted) {
      throw new ApiError({ kind: "aborted", code: "aborted", message: "Cancelled.", retryable: false });
    }
    if (timeout.aborted) {
      throw new ApiError({
        kind: "timeout",
        code: "timeout",
        message: "This is taking longer than usual. Your recording is safe, so please try again.",
        retryable: true,
      });
    }
    throw new ApiError({
      kind: "network",
      code: "network_error",
      message: "We couldn't reach SpeakBloom. Check your connection and try again.",
      retryable: true,
    });
  }

  let body: unknown = null;
  const text = await response.text();
  if (text) {
    try {
      body = JSON.parse(text);
    } catch {
      body = null;
    }
  }

  if (!response.ok) {
    if (isErrorBody(body)) {
      throw new ApiError({
        kind: "http",
        code: body.error.code,
        message: body.error.message,
        retryable: Boolean(body.error.retryable),
        status: response.status,
      });
    }
    throw new ApiError({
      kind: "http",
      code: "internal_error",
      message: "Something went wrong on our side. Please try again.",
      retryable: response.status >= 500,
      status: response.status,
    });
  }
  return body as T;
}

function postJson<T>(path: string, payload: unknown, signal?: AbortSignal): Promise<T> {
  return request<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    signal,
  });
}

export const api = {
  health: (signal?: AbortSignal) => request<HealthResponse>("/health", { signal, timeoutMs: 10_000 }),

  transcribe: (audio: Blob, filename: string, signal?: AbortSignal) => {
    const form = new FormData();
    form.append("audio", audio, filename);
    return request<TranscribeResponse>("/api/transcribe", { method: "POST", body: form, signal });
  },

  analyze: (payload: AnalyzeRequest, signal?: AbortSignal) =>
    postJson<AnalyzeResponse>("/api/analyze", payload, signal),

  evaluate: (payload: EvaluateRequest, signal?: AbortSignal) =>
    postJson<EvaluateResponse>("/api/evaluate", payload, signal),

  lesson: (payload: LessonRequest, signal?: AbortSignal) =>
    postJson<LessonResponse>("/api/coach/lesson", payload, signal),
  adjust: (payload: AdjustRequest, signal?: AbortSignal) =>
    postJson<AdjustResponse>("/api/coach/adjust", payload, signal),

  demoScenarios: (signal?: AbortSignal) =>
    request<DemoScenariosResponse>("/api/demo/scenarios", { signal, timeoutMs: 10_000 }),
};

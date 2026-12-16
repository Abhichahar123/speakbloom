import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError } from "../services/api";

export interface RequestError {
  message: string;
  retryable: boolean;
  code: string;
}

export type RunResult<T> = { ok: true; value: T } | { ok: false; reason: "busy" | "stale" | "failed" };

function toRequestError(error: unknown): RequestError {
  if (error instanceof ApiError) {
    return { message: error.message, retryable: error.retryable, code: error.code };
  }
  return { message: "Something went wrong. Please try again.", retryable: true, code: "unknown" };
}

/**
 * One request slot. While a request is in flight, further `run` calls are
 * ignored (duplicate-submit guard). `cancel()` aborts the request and makes
 * any late response stale, so it can never overwrite newer state.
 */
export function useRequest() {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<RequestError | null>(null);
  const inFlight = useRef(false);
  const generation = useRef(0);
  const controller = useRef<AbortController | null>(null);

  const cancel = useCallback(() => {
    generation.current += 1;
    controller.current?.abort();
    controller.current = null;
    inFlight.current = false;
    setPending(false);
    setError(null);
  }, []);

  useEffect(() => cancel, [cancel]);

  const run = useCallback(async <T,>(task: (signal: AbortSignal) => Promise<T>): Promise<RunResult<T>> => {
    if (inFlight.current) return { ok: false, reason: "busy" };
    inFlight.current = true;
    const myGeneration = ++generation.current;
    const abort = new AbortController();
    controller.current = abort;
    setPending(true);
    setError(null);
    try {
      const value = await task(abort.signal);
      if (myGeneration !== generation.current) return { ok: false, reason: "stale" };
      return { ok: true, value };
    } catch (caught) {
      if (myGeneration !== generation.current) return { ok: false, reason: "stale" };
      if (caught instanceof ApiError && caught.kind === "aborted") return { ok: false, reason: "stale" };
      setError(toRequestError(caught));
      return { ok: false, reason: "failed" };
    } finally {
      if (myGeneration === generation.current) {
        inFlight.current = false;
        controller.current = null;
        setPending(false);
      }
    }
  }, []);

  const clearError = useCallback(() => setError(null), []);

  return { pending, error, run, cancel, clearError };
}

import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { ApiError } from "../services/api";
import { useRequest } from "./useRequest";

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

describe("useRequest", () => {
  it("ignores duplicate submissions while one is in flight", async () => {
    const { result } = renderHook(() => useRequest());
    const first = deferred<string>();
    let calls = 0;
    let firstRun!: Promise<unknown>;
    let secondRun!: Promise<unknown>;
    act(() => {
      firstRun = result.current.run(() => {
        calls += 1;
        return first.promise;
      });
      secondRun = result.current.run(async () => {
        calls += 1;
        return "second";
      });
    });
    await expect(secondRun).resolves.toEqual({ ok: false, reason: "busy" });
    expect(result.current.pending).toBe(true);
    await act(async () => {
      first.resolve("first");
      await firstRun;
    });
    await expect(firstRun).resolves.toEqual({ ok: true, value: "first" });
    expect(calls).toBe(1);
    expect(result.current.pending).toBe(false);
  });

  it("drops a late response after cancel so it cannot overwrite newer state", async () => {
    const { result } = renderHook(() => useRequest());
    const slow = deferred<string>();
    let run!: Promise<unknown>;
    act(() => {
      run = result.current.run(() => slow.promise);
    });
    act(() => result.current.cancel());
    await act(async () => {
      slow.resolve("late");
    });
    await expect(run).resolves.toEqual({ ok: false, reason: "stale" });
    expect(result.current.pending).toBe(false);
  });

  it("exposes a retryable error from the API for a retry button", async () => {
    const { result } = renderHook(() => useRequest());
    await act(async () => {
      await result.current.run(async () => {
        throw new ApiError({ kind: "http", code: "provider_timeout", message: "Slow.", retryable: true });
      });
    });
    expect(result.current.error).toEqual({ message: "Slow.", retryable: true, code: "provider_timeout" });

    // A retry clears the old error and can succeed.
    await act(async () => {
      await result.current.run(async () => "ok");
    });
    expect(result.current.error).toBeNull();
  });
});

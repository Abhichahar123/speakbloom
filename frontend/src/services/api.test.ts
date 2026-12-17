import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, HEALTH_ATTEMPTS, api, healthWhenAwake } from "./api";

function mockFetch(impl: (input: RequestInfo | URL, init?: RequestInit) => Promise<Response>) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(impl);
}

afterEach(() => {
  vi.useRealTimers();
});

describe("api client", () => {
  it("asks /api/status, because ad blockers block onrender.com/health", async () => {
    const fetchMock = mockFetch(async () => new Response(JSON.stringify({ status: "ok" }), { status: 200 }));
    await api.health();
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock.mock.calls[0]?.[0]).toBe("/api/status");
  });

  it("returns parsed JSON on success", async () => {
    mockFetch(async () => new Response(JSON.stringify({ status: "ok" }), { status: 200 }));
    await expect(api.health()).resolves.toEqual({ status: "ok" });
  });

  it("surfaces the server's learner-facing error and retry flag", async () => {
    mockFetch(
      async () =>
        new Response(
          JSON.stringify({
            error: { code: "provider_timeout", message: "Took too long.", retryable: true },
          }),
          { status: 504 },
        ),
    );
    const error = await api.health().catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({
      kind: "http",
      code: "provider_timeout",
      message: "Took too long.",
      retryable: true,
      status: 504,
    });
  });

  it("does not leak non-standard error bodies (e.g. proxy HTML)", async () => {
    mockFetch(async () => new Response("<html>Bad Gateway</html>", { status: 502 }));
    const error = (await api.health().catch((e: unknown) => e)) as ApiError;
    expect(error.code).toBe("internal_error");
    expect(error.message).not.toContain("html");
    expect(error.retryable).toBe(true);
  });

  it("maps network failures to a retryable, friendly error", async () => {
    mockFetch(async () => {
      throw new TypeError("Failed to fetch");
    });
    const error = (await api.health().catch((e: unknown) => e)) as ApiError;
    expect(error.kind).toBe("network");
    expect(error.retryable).toBe(true);
    expect(error.message).toMatch(/connection/i);
  });

  it("distinguishes caller cancellation from failure", async () => {
    mockFetch(
      (_input, init) =>
        new Promise((_resolve, reject) => {
          init?.signal?.addEventListener("abort", () => reject(new DOMException("Aborted", "AbortError")));
        }),
    );
    const controller = new AbortController();
    const pending = api.health(controller.signal).catch((e: unknown) => e);
    controller.abort();
    const error = (await pending) as ApiError;
    expect(error.kind).toBe("aborted");
    expect(error.retryable).toBe(false);
  });

  it("sends audio as multipart with the real filename", async () => {
    const spy = mockFetch(async () => new Response(JSON.stringify({ transcript: "hi" })));
    const blob = new Blob(["x"], { type: "audio/ogg" });
    await api.transcribe(blob, "recording.ogg");
    const init = spy.mock.calls[0]?.[1];
    const form = init?.body as FormData;
    const file = form.get("audio") as File;
    expect(file.name).toBe("recording.ogg");
    expect(file.type).toBe("audio/ogg");
  });
});

describe("healthWhenAwake", () => {
  const healthy = () => new Response(JSON.stringify({ status: "ok" }), { status: 200 });
  const asleep = () => new Response("<html>waking up</html>", { status: 502 });

  it("keeps asking while the server wakes up, and says so after each failed try", async () => {
    const fetchMock = mockFetch(async () => healthy());
    fetchMock.mockImplementationOnce(async () => asleep());
    fetchMock.mockImplementationOnce(async () => {
      throw new TypeError("Failed to fetch");
    });
    const onWaiting = vi.fn();
    await expect(healthWhenAwake(new AbortController().signal, onWaiting, 0)).resolves.toEqual({ status: "ok" });
    expect(fetchMock).toHaveBeenCalledTimes(3);
    expect(onWaiting).toHaveBeenCalledTimes(2);
  });

  it("gives up after the last try with that try's error", async () => {
    const fetchMock = mockFetch(async () => asleep());
    const onWaiting = vi.fn();
    const error = await healthWhenAwake(new AbortController().signal, onWaiting, 0).catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ kind: "http", status: 502 });
    expect(fetchMock).toHaveBeenCalledTimes(HEALTH_ATTEMPTS);
    expect(onWaiting).toHaveBeenCalledTimes(HEALTH_ATTEMPTS - 1);
  });

  it("stops at once when cancelled during a pause", async () => {
    const fetchMock = mockFetch(async () => asleep());
    const controller = new AbortController();
    const pending = healthWhenAwake(controller.signal, () => controller.abort(), 60_000);
    await expect(pending).rejects.toMatchObject({ kind: "aborted" });
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
});

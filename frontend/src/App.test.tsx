import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "./App";
import { HEALTH_ATTEMPTS, HEALTH_PAUSE_MS } from "./services/api";
import { MEMORY_KEY } from "./lib/memory";
import { analysis, evaluation, lesson, skillState, text } from "./test/builders";
import type { DemoScenario, HealthResponse } from "./types/api";

const HEALTH: HealthResponse = {
  status: "ok",
  version: "0.1.0",
  transcription: { name: "sarvam", model: "saaras:v4", configured: false },
  analysis: { name: "gemini", model: "test-model", configured: true },
  demo_fixtures_available: false,
};

type Handler = (body: unknown) => { status: number; body: unknown };

function mockServer(routes: Record<string, Handler | Handler[]>) {
  const calls: { path: string; body: unknown }[] = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const path = new URL(String(input), "http://localhost").pathname;
    const body = typeof init?.body === "string" ? JSON.parse(init.body) : null;
    calls.push({ path, body });
    const route = routes[path];
    const handler = Array.isArray(route) ? route.shift() : route;
    if (!handler)
      return new Response(JSON.stringify({ error: { code: "not_found", message: "Not found.", retryable: false } }), {
        status: 404,
      });
    const result = handler(body);
    return new Response(JSON.stringify(result.body), {
      status: result.status,
      headers: { "Content-Type": "application/json" },
    });
  });
  vi.stubGlobal("fetch", fetchMock);
  return calls;
}

const ok =
  (body: unknown): Handler =>
  () => ({ status: 200, body });

const ANSWER = "Hello, my name is Priya. I am belong to Delhi.";

async function reachFeedback(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole("button", { name: "Start speaking" }));
  await user.click(screen.getByRole("button", { name: "Type my answer" }));
  await user.type(screen.getByRole("textbox"), ANSWER);
  await user.click(screen.getByRole("button", { name: "Get feedback" }));
  await screen.findByText("Your next step");
}

beforeEach(() => localStorage.clear());
afterEach(() => vi.unstubAllGlobals());

describe("App", () => {
  it("changing the explanation language re-renders text without any new request", async () => {
    const calls = mockServer({ "/api/status": ok(HEALTH), "/api/analyze": ok(analysis()) });
    const user = userEvent.setup();
    render(<App />);
    await reachFeedback(user);

    const analyzeCalls = () => calls.filter((call) => call.path === "/api/analyze").length;
    expect(analyzeCalls()).toBe(1);
    expect(screen.getByText("You told me your name.")).toBeInTheDocument();

    await user.click(
      within(screen.getByRole("group", { name: "Explanation language" })).getByRole("button", { name: "हिंदी" }),
    );
    expect(screen.getByText("हिंदी: You told me your name.")).toBeInTheDocument();
    expect(analyzeCalls()).toBe(1);
    expect(calls.some((call) => call.path === "/api/transcribe")).toBe(false);
  });

  it("sends the bounded history and the learner-confirmed text, not the recording", async () => {
    const calls = mockServer({ "/api/status": ok(HEALTH), "/api/analyze": ok(analysis()) });
    const user = userEvent.setup();
    render(<App />);
    await reachFeedback(user);
    const body = calls.find((call) => call.path === "/api/analyze")?.body as Record<string, unknown>;
    expect(body.transcript).toBe(ANSWER);
    expect(body.learning_context).toEqual([]);
    expect(body.demo_fixture_id).toBeNull();
  });

  it("shows a friendly retry when analysis fails and keeps the learner's text", async () => {
    mockServer({
      "/api/status": ok(HEALTH),
      "/api/analyze": [
        () => ({
          status: 503,
          body: {
            error: { code: "provider_unavailable", message: "Feedback is having trouble right now.", retryable: true },
          },
        }),
        ok(analysis()),
      ],
    });
    const user = userEvent.setup();
    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Start speaking" }));
    await user.click(screen.getByRole("button", { name: "Type my answer" }));
    await user.type(screen.getByRole("textbox"), ANSWER);
    await user.click(screen.getByRole("button", { name: "Get feedback" }));

    expect(await screen.findByText("Feedback is having trouble right now.")).toBeInTheDocument();
    expect(screen.getByRole("textbox")).toHaveValue(ANSWER);
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Your next step")).toBeInTheDocument();
  });

  it("practises, shows the result and saves skill history without transcripts", async () => {
    const calls = mockServer({
      "/api/status": ok(HEALTH),
      "/api/analyze": ok(analysis()),
      "/api/evaluate": ok(evaluation()),
    });
    const user = userEvent.setup();
    render(<App />);
    await reachFeedback(user);

    await user.click(screen.getByRole("button", { name: "Practise this" }));
    expect(screen.getByText("Say this")).toBeInTheDocument();
    // Only controls the engine reports as useful are shown.
    expect(screen.getByRole("button", { name: "Make it easier" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Give me a hint" })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Type your try" }));
    await user.type(screen.getByRole("textbox"), "I belong to Delhi.");
    await user.click(screen.getByRole("button", { name: "Check my try" }));

    expect(await screen.findByText("You said it correctly.")).toBeInTheDocument();
    expect(screen.getByText("Completed with help")).toBeInTheDocument();
    // Describes the step, never claims the learner repeated (a new sentence counts too).
    expect(screen.getByText(/This was the listen-and-repeat step/)).toBeInTheDocument();
    expect(screen.queryByText(/You repeated it/)).not.toBeInTheDocument();
    expect(screen.getByText("Next: a little less help.")).toBeInTheDocument();

    const evaluateBody = calls.find((call) => call.path === "/api/evaluate")?.body as Record<string, unknown>;
    expect(evaluateBody.attempt_transcript).toBe("I belong to Delhi.");

    const saved = localStorage.getItem(MEMORY_KEY) ?? "";
    expect(JSON.parse(saved).skills.describing_location.guided_successes).toBe(1);
    expect(saved).not.toContain("belong to Delhi");
  });

  it("marks the quoted words green only when the attempt succeeded", async () => {
    const stillOriginal = evaluation({
      outcome: "needs_help",
      demonstrated: "not_yet",
      reason_code: "concept_missing",
      evidence: { attempt_phrase: "I am belong to Delhi", span: { start: 0, end: 20 } },
      feedback: text("That sounds like your first version."),
      comparison: { skill_id: "describing_location", before: "I am belong to Delhi", after: "I am belong to Delhi." },
      lesson: lesson({ attempts: 1, consecutive_needs_help: 1 }),
      skill_state: skillState({ label: "needs_another_attempt", recent_outcomes: ["needs_help"] }),
    });
    mockServer({
      "/api/status": ok(HEALTH),
      "/api/analyze": ok(analysis()),
      "/api/evaluate": [ok(stillOriginal), ok(evaluation({ lesson: lesson({ attempts: 2, level: "hint" }) }))],
    });
    const user = userEvent.setup();
    render(<App />);
    await reachFeedback(user);
    await user.click(screen.getByRole("button", { name: "Practise this" }));

    async function check(attempt: string) {
      await user.click(screen.getByRole("button", { name: "Type your try" }));
      await user.type(screen.getByRole("textbox"), attempt);
      await user.click(screen.getByRole("button", { name: "Check my try" }));
    }

    await check("I am belong to Delhi.");
    await screen.findByText("That sounds like your first version.");
    const missed = screen.getAllByText("I am belong to Delhi").find((node) => node.tagName === "MARK");
    expect(missed).toHaveAttribute("data-tone", "focus");

    await user.click(screen.getByRole("button", { name: "Next try" }));
    await check("I belong to Delhi.");
    await screen.findByText("You said it correctly.");
    const used = screen.getAllByText("I belong to Delhi").find((node) => node.tagName === "MARK");
    expect(used).toHaveAttribute("data-tone", "evidence");
  });

  it("ignores a second click while a request is in flight", async () => {
    let release: () => void = () => undefined;
    const gate = new Promise<void>((resolve) => (release = resolve));
    const calls: string[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const path = new URL(String(input), "http://localhost").pathname;
        calls.push(path);
        if (path === "/api/analyze") await gate;
        const body = path === "/api/status" ? HEALTH : analysis();
        return new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
      }),
    );
    const user = userEvent.setup();
    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Start speaking" }));
    await user.click(screen.getByRole("button", { name: "Type my answer" }));
    await user.type(screen.getByRole("textbox"), ANSWER);
    const submit = screen.getByRole("button", { name: "Get feedback" });
    await user.click(submit);
    await user.click(submit);
    release();
    await screen.findByText("Your next step");
    expect(calls.filter((path) => path === "/api/analyze")).toHaveLength(1);
  });

  it("hides the corrected sentence when the lesson starts from a hint", async () => {
    const hintLesson = lesson({ level: "hint", level_locked: true });
    mockServer({ "/api/status": ok(HEALTH), "/api/analyze": ok(analysis({ lesson: hintLesson })) });
    const user = userEvent.setup();
    render(<App />);
    await reachFeedback(user);
    expect(screen.queryByText("I belong to Delhi.")).not.toBeInTheDocument();
    expect(screen.getByText(text("Do you need 'am' before 'belong'?").en)).toBeInTheDocument();
  });

  it("runs a demo journey without live AI, labelled throughout and never saved", async () => {
    const saved = JSON.stringify({
      version: 1,
      preferences: { feedback_depth: "detailed", explanation_language: "en" },
      skills: {
        describing_location: {
          skill_id: "describing_location",
          level: "independent",
          guided_successes: 1,
          independent_successes: 3,
          recent_outcomes: ["success"],
          needs_review: false,
          label: "used_independently",
          updated_at: "2026-12-01T00:00:00Z",
        },
      },
    });
    localStorage.setItem(MEMORY_KEY, saved);
    const scenario: DemoScenario = {
      id: "confident",
      title: "Confident learner",
      description: "Scripted.",
      preferences: { feedback_depth: "gentle", explanation_language: "en" },
      question: "Tell me about yourself.",
      initial_transcript: ANSWER,
      analysis_fixture_id: "confident-analysis",
      attempts: [
        {
          label: "Correct it",
          transcript: "I belong to Delhi.",
          fixture_id: "confident-belong-1",
          skill_id: "describing_location",
        },
      ],
    };
    const calls = mockServer({
      "/api/status": ok({
        ...HEALTH,
        analysis: { ...HEALTH.analysis, configured: false },
        demo_fixtures_available: true,
      }),
      "/api/demo/scenarios": ok({ source: "demo_fixture", scenarios: [scenario] }),
      "/api/analyze": ok(analysis({ source: "demo_fixture", model: null })),
      "/api/evaluate": ok(evaluation({ source: "demo_fixture", model: null })),
    });
    const user = userEvent.setup();
    render(<App />);

    await user.click(await screen.findByRole("button", { name: "Start this demo" }));
    expect(screen.getByRole("note")).toHaveTextContent("not live AI");
    await user.click(screen.getByRole("button", { name: "Get feedback" }));
    await screen.findByText("Your next step");
    expect(screen.getAllByText("Scripted demo response").length).toBeGreaterThan(0);

    const analyzeBody = calls.find((call) => call.path === "/api/analyze")?.body as Record<string, unknown>;
    expect(analyzeBody.demo_fixture_id).toBe("confident-analysis");
    expect(analyzeBody.learning_context).toEqual([]);

    await user.click(screen.getByRole("button", { name: "Practise this" }));
    await user.click(screen.getByRole("button", { name: "Use scripted try: Correct it" }));
    await user.click(screen.getByRole("button", { name: "Check my try" }));
    await screen.findByText("You said it correctly.");

    const evaluateBody = calls.find((call) => call.path === "/api/evaluate")?.body as Record<string, unknown>;
    expect(evaluateBody.demo_fixture_id).toBe("confident-belong-1");
    expect(evaluateBody.attempt_transcript).toBe("I belong to Delhi.");
    expect(localStorage.getItem(MEMORY_KEY)).toBe(saved);
  });

  it("waits for a sleeping server instead of calling it unreachable at once", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      const asleep: Handler = () => ({
        status: 503,
        body: { error: { code: "x", message: "Starting.", retryable: true } },
      });
      mockServer({ "/api/status": [asleep, ok(HEALTH)] });
      render(<App />);
      expect(await screen.findByText(/Connecting to the SpeakBloom server/)).toBeInTheDocument();
      await vi.advanceTimersByTimeAsync(HEALTH_PAUSE_MS);
      await waitFor(() => expect(screen.getByRole("button", { name: "Start speaking" })).toBeEnabled());
      expect(screen.queryByText(/Connecting to the SpeakBloom server/)).not.toBeInTheDocument();
      expect(screen.queryByText(/can't reach/)).not.toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });

  it("says the server can't be reached only after every try has failed", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      const calls = mockServer({ "/api/status": () => ({ status: 502, body: "Bad gateway" }) });
      render(<App />);
      await screen.findByText(/Connecting to the SpeakBloom server/);
      for (let pause = 1; pause < HEALTH_ATTEMPTS; pause += 1) {
        await vi.advanceTimersByTimeAsync(HEALTH_PAUSE_MS);
      }
      expect(await screen.findByText(/can't reach the SpeakBloom server/)).toBeInTheDocument();
      expect(calls.filter((call) => call.path === "/api/status")).toHaveLength(HEALTH_ATTEMPTS);
      expect(screen.getByRole("button", { name: "Start speaking" })).toBeDisabled();
    } finally {
      vi.useRealTimers();
    }
  });

  it("explains when live feedback isn't configured instead of failing later", async () => {
    mockServer({ "/api/status": ok({ ...HEALTH, analysis: { ...HEALTH.analysis, configured: false } }) });
    render(<App />);
    expect(await screen.findByText(/Live AI feedback isn't set up on this server/)).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole("button", { name: "Start speaking" })).toBeDisabled());
  });
});

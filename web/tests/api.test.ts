import { it, expect, vi } from "vitest";
import { feedbackBody, searchBody, captureBody, api } from "@/lib/api";
import { isSafeHttpUrl } from "@/lib/url";

it("only transmits applicable feedback keys", () => {
  for (const action of ["open", "done", "archive", "not_useful"] as const)
    expect(feedbackBody({ action })).toStrictEqual({ action });
  expect(feedbackBody({ action: "snooze" })).toStrictEqual({
    action: "snooze",
  });
  for (const snooze_days of [0, 366, 1.5, NaN])
    expect(() => feedbackBody({ action: "snooze", snooze_days })).toThrow();
  for (const snooze_days of [1, 365])
    expect(feedbackBody({ action: "snooze", snooze_days }).snooze_days).toBe(
      snooze_days,
    );
  vi.useFakeTimers();
  vi.setSystemTime(new Date("2026-01-01T00:00Z"));
  const snooze_until = "2027-01-01T00:00:00Z";
  expect(feedbackBody({ action: "snooze", snooze_until }).snooze_until).toBe(
    snooze_until,
  );
  for (const time of [
    "2026-01-01T00:00Z",
    "2026-02-01T00:00",
    "2027-01-01T00:00:01Z",
    "bad",
    "2026-02-31T00:00Z",
  ])
    expect(() =>
      feedbackBody({ action: "snooze", snooze_until: time }),
    ).toThrow();
  expect(() =>
    feedbackBody({ action: "snooze", snooze_until, snooze_days: 2 }),
  ).toThrow();
});
it("validates limits, omits empty filters and capture fields", () => {
  for (const limit of [0, 51, 1.1, NaN])
    expect(() => searchBody({ query: "abc", limit })).toThrow();
  expect(
    searchBody({ query: " a ", tags: [], consumption_status: [] }),
  ).toStrictEqual({ query: "a", limit: 10 });
  const data = { source_type: "web_note" as const, raw_content: "abc" };
  expect(
    captureBody({ ...data, user_intent: " ", raw_title: "" }),
  ).toStrictEqual(data);
  for (const raw_content of ["  ", "a".repeat(500001)])
    expect(() => captureBody({ ...data, raw_content })).toThrow();
  expect(() => captureBody({ ...data, source_type: "web_url" })).toThrow();
});
it("validates external links and rejects ambiguous authorities", () => {
  for (const value of [
    "javascript:alert(1)",
    "http:host",
    "https:///host",
    "//test",
    "data:text/html,test",
    "http://",
    "https://host:80000",
  ])
    expect(isSafeHttpUrl(value)).toBe(false);
  expect(isSafeHttpUrl("https://example.com/?q=书")).toBe(true);
});
it("redacts server validation errors", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(new Response("private", { status: 422 })),
  );
  await expect(api.health()).rejects.toMatchObject({
    status: 422,
    detail: expect.not.stringContaining("private"),
  });
});

it.each([
  ["health", 10000],
  ["daily", 30000],
] as const)("applies the %s timeout", async (name, delay) => {
  vi.useFakeTimers();
  vi.stubGlobal(
    "fetch",
    vi.fn(
      (_, opts) =>
        new Promise((_, reject) =>
          opts.signal.addEventListener("abort", () =>
            reject(new Error("private")),
          ),
        ),
    ),
  );
  const result = expect(api[name]()).rejects.toMatchObject({
    isTimeout: true,
    isNetworkError: false,
  });
  await vi.advanceTimersByTimeAsync(delay - 1);
  expect(vi.getTimerCount()).toBe(1);
  await vi.advanceTimersByTimeAsync(1);
  await result;
});

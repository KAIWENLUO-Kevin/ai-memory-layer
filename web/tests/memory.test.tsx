import { it, vi, expect } from "vitest";
import { screen, fireEvent, waitFor, act } from "@testing-library/react";
import { QueryClient } from "@tanstack/react-query";
import { mount, response } from "./ui";
import { api } from "@/lib/api";
import { loadPage } from "@/lib/lists";
import { FeedbackBar } from "@/components/FeedbackBar";
import Inbox from "@/app/inbox/page";
import { Detail } from "@/components/Detail";
import type {
  Daily,
  MemoryView,
  SearchResponse,
  Consumption,
  Action,
} from "@/lib/types";

const row = {
  id: "a",
  memory_id: "a",
  title: "标题",
  created_at: "2026-01-01",
  processing_status: "ready",
  consumption_status: "inbox",
  tags: [],
  related_memories: [],
  cleaned_markdown:
    "**文章** [坏链接](javascript:alert) <script>danger</script>",
  ai_summary: "摘要",
  ai_inferred_use_case: "推测",
};
it("merges two single-status pages in server order before slicing", async () => {
  const spy = vi.spyOn(api, "list").mockImplementation(async (p) => {
    const state = p.get("processing_status");
    expect(["processing", "pending"]).toContain(state);
    const last = Number(p.get("offset"));
    return Array.from(
      { length: 65 },
      (_, i) =>
        ({
          id: String(2 * i + Number(state === "pending")).padStart(3, "0"),
          created_at: row.created_at,
        }) as MemoryView,
    ).slice(last, last + Number(p.get("limit")));
  });
  const page = await loadPage({ processing: "busy", offset: 100, limit: 20 });
  expect(page.map((m) => Number(m.id))).toEqual(
    Array.from({ length: 21 }, (_, i) => 29 - i),
  );
  expect(spy).toHaveBeenCalledTimes(2);
});
it("failed list rows do not fetch details automatically; retry conflicts refresh", async () => {
  const fetcher = vi.fn(async (url: string) =>
    url.endsWith("retry")
      ? response({}, 409)
      : response([{ ...row, processing_status: "failed" }]),
  );
  vi.stubGlobal("fetch", fetcher);
  mount(<Inbox />);
  expect(await screen.findByText("查看原因")).toHaveAttribute(
    "href",
    "/memories/a",
  );
  expect(fetcher).toHaveBeenCalledTimes(1);
  fireEvent.click(screen.getByText("重试处理"));
  expect(await screen.findByText(/任务状态已变化/)).toBeVisible();
  await waitFor(() => expect(fetcher).toHaveBeenCalledTimes(3));
});
it("separates AI from absent intent and renders safe Markdown before link completes", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => response(row)),
  );
  const { container } = mount(<Detail id="a" />);
  expect(await screen.findByText("保存时未填写意图")).toBeVisible();
  expect(screen.getByText("推测")).toBeVisible();
  expect(screen.getByText(/后台关联发现/)).toBeVisible();
  expect(container.querySelector("script,a[href^='javascript']")).toBeNull();
  expect(screen.getByText("文章").tagName).toBe("STRONG");
});
it("refreshes Inbox immediately on quick focus even with fresh data", async () => {
  const fetcher = vi
    .fn()
    .mockResolvedValueOnce(response([row]))
    .mockResolvedValueOnce(response([{ ...row, title: "新收藏" }]));
  vi.stubGlobal("fetch", fetcher);
  mount(<Inbox />);
  await screen.findByText("标题");
  fireEvent.focus(window);
  expect(await screen.findByText("新收藏")).toBeVisible();
  expect(fetcher).toHaveBeenCalledTimes(2);
});
it("stops after 20 polls", async () => {
  vi.useFakeTimers();
  const fetcher = vi.fn(async () =>
    response({ ...row, processing_status: "pending" }),
  );
  vi.stubGlobal("fetch", fetcher);
  mount(<Detail id="a" />);
  for (let i = 0; i < 25; i++)
    await act(() => vi.advanceTimersByTimeAsync(3001));
  expect(fetcher).toHaveBeenCalledTimes(21);
});
const cases: [Action, string, Consumption, Consumption, boolean][] = [
  ["done", "已消化", "inbox", "done", false],
  ["archive", "归档", "inbox", "archived", false],
  ["snooze", "推迟", "inbox", "snoozed", false],
  ["not_useful", "这次没用", "inbox", "inbox", true],
  ["not_useful", "这次没用", "snoozed", "snoozed", true],
  ["open", "打开学习", "snoozed", "inbox", true],
  ["open", "打开学习", "done", "done", false],
  ["not_useful", "这次没用", "done", "done", false],
];
it.each(cases)(
  "syncs %s (%s) from %s",
  async (action, label, from, to, keep) => {
    const client = new QueryClient();
    const item = { ...row, consumption_status: from };
    const filtered = ["search", { query: "a", consumption_status: [from] }];
    const daily = ["recall", "daily", "2026-12-20"];
    for (const key of [daily, filtered, ["search", { query: "a" }]])
      client.setQueryData(key, { items: [item], total: 1 });
    client.setQueryData(["memory", "a"], item);
    client.setQueryData(["memories", {}], [item]);
    const fetcher = vi.fn(async () =>
      response(
        {
          action,
          memory_id: "a",
          consumption_status: to,
          resurface_score: 0.4,
        },
        201,
      ),
    );
    vi.stubGlobal("fetch", fetcher);
    mount(<FeedbackBar id="a" eventId="event" />, client);
    fireEvent.click(screen.getByText(label));
    if (action === "snooze") fireEvent.click(screen.getByText("7 天"));
    await waitFor(() =>
      expect(client.getQueryState(["memories", {}])?.isInvalidated).toBe(true),
    );
    expect(fetcher).toHaveBeenCalledTimes(1);
    expect(
      JSON.parse(
        (fetcher.mock.calls as unknown as [string, RequestInit][])[0][1]
          .body as string,
      ),
    ).toStrictEqual({
      action,
      recall_event_id: "event",
      ...(action === "snooze" && { snooze_days: 7 }),
    });
    expect(client.getQueryData<Daily>(daily)?.total).toBe(Number(keep));
    expect(client.getQueryData<SearchResponse>(filtered)?.total).toBe(
      Number(from === to),
    );
    expect(
      client.getQueryData<SearchResponse>(["search", { query: "a" }])?.items[0]
        .consumption_status,
    ).toBe(to);
    expect(client.getQueryData(["memory", "a"])).toMatchObject({
      consumption_status: to,
      resurface_score: 0.4,
      id: "a",
    });
    if (action === "not_useful" && keep)
      expect(screen.getByText(/已记录负反馈/)).toBeVisible();
  },
);
it("locks across views, avoids optimistic success and never retries an event", async () => {
  let finish!: (r: Response) => void;
  const fetcher = vi.fn(() => new Promise<Response>((r) => (finish = r)));
  vi.stubGlobal("fetch", fetcher);
  mount(
    <>
      <FeedbackBar id="a" />
      <FeedbackBar id="a" />
    </>,
  );
  const buttons = screen.getAllByText("归档");
  fireEvent.click(buttons[0]);
  fireEvent.click(buttons[1]);
  await waitFor(() => expect(buttons[1]).toBeDisabled());
  finish(response({}, 503));
  expect(await screen.findByRole("alert")).toBeVisible();
  expect(fetcher).toHaveBeenCalledTimes(1);
  expect(screen.queryByText("已归档")).toBeNull();
});

it("shows friendly 404 and no controls", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => response({}, 404)),
  );
  mount(<Detail id="missing" />);
  expect(await screen.findByText("返回首页")).toHaveAttribute("href", "/");
  expect(screen.queryByText("推迟")).toBeNull();
});
it("uses both Inbox filters and resets offset on changing them", async () => {
  const fetcher = vi.fn(async (url: string) =>
    response(
      url.includes("offset=20") || url.includes("failed")
        ? []
        : Array.from({ length: 21 }, (_, i) => ({ ...row, id: String(i) })),
    ),
  );
  vi.stubGlobal("fetch", fetcher);
  mount(<Inbox />);
  await waitFor(() => expect(screen.getByText("下一页")).toBeEnabled());
  expect(screen.getAllByRole("article")).toHaveLength(20);
  fireEvent.click(screen.getByText("下一页"));
  await screen.findByText("当前筛选无结果");
  fireEvent.click(screen.getByText("已归档"));
  fireEvent.change(screen.getByRole("combobox"), {
    target: { value: "failed" },
  });
  await screen.findByText("当前筛选无结果");
  const url = new URL(fetcher.mock.calls.at(-1)![0]);
  expect(Object.fromEntries(url.searchParams)).toEqual({
    consumption_status: "archived",
    processing_status: "failed",
    limit: "21",
  });
});
it("redacts unknown job errors and refreshes after retry", async () => {
  const fetcher = vi
    .fn()
    .mockResolvedValueOnce(
      response({
        ...row,
        processing_status: "failed",
        ingestion_job: { last_error: "private secret" },
      }),
    )
    .mockResolvedValueOnce(response({}, 202))
    .mockResolvedValueOnce(response(row));
  vi.stubGlobal("fetch", fetcher);
  mount(<Detail id="a" />);
  expect(await screen.findByRole("alert")).not.toHaveTextContent("private");
  fireEvent.click(screen.getByText("重试处理"));
  expect(await screen.findByText("已就绪")).toBeVisible();
});

it("orders mixed UTC precision by microsecond and descending UUID across busy pages", async () => {
  const stream = (
    processing_status: "pending" | "processing",
    times: [string, string][],
  ) =>
    times.map(([suffix, time]): MemoryView => ({
      ...row,
      id: "00000000-0000-4000-8000-00000000000" + suffix,
      created_at: "2026-01-01T12:00:00" + time,
      processing_status,
      consumption_status: "inbox",
      raw_capture_id: row.id,
      updated_at: row.created_at,
      canonical_url: null,
      user_intent: null,
      ai_key_points: null,
      resurface_score: 0,
      next_review_at: null,
      last_interacted_at: null,
    }));
  const pending = stream("pending", [
    ["a", ".5Z"],
    ["1", ".000002Z"],
    ["f", "Z"],
  ]);
  const processing = stream("processing", [
    ["b", ".500000Z"],
    ["9", ".500000+00:00"],
    ["e", ".000001Z"],
    ["2", ".000000+00:00"],
  ]);
  vi.spyOn(api, "list").mockImplementation(async (p) => {
    const rows =
      p.get("processing_status") === "pending" ? pending : processing;
    const offset = Number(p.get("offset"));
    return rows.slice(offset, offset + Number(p.get("limit")));
  });
  const page = async (offset: number, limit: number) =>
    (await loadPage({ processing: "busy", offset, limit })).map((m) =>
      m.id.slice(-1),
    );
  expect(await page(0, 7)).toEqual(["b", "a", "9", "1", "e", "f", "2"]);
  // The extra element probes whether the following page exists.
  const first = await page(0, 2),
    second = await page(2, 2),
    third = await page(4, 2),
    last = await page(6, 2);
  expect([first, second, third, last]).toEqual([
    ["b", "a", "9"],
    ["9", "1", "e"],
    ["e", "f", "2"],
    ["2"],
  ]);
});

it("separates the higher-contrast AI use label from the warm intent quote", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => response({ ...row, user_intent: "真实保存意图" })),
  );
  mount(<Detail id="a" />);
  const label = await screen.findByText("AI 推测用途");
  expect(label).toHaveClass("text-pine");
  expect(label.closest("blockquote")).toBeNull();
  expect(screen.getByText("真实保存意图").closest("blockquote")).toHaveClass(
    "intent",
  );
});

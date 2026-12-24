import { it, vi, expect } from "vitest";
import { screen, fireEvent, act, waitFor } from "@testing-library/react";
import { mount, response } from "./ui";
import Home from "@/app/page";
import Search from "@/app/search/page";
import { api } from "@/lib/api";

const item = {
  id: "a",
  memory_id: "a",
  title: "回忆",
  consumption_status: "inbox",
  processing_status: "ready",
  created_at: "2026-01-01",
  tags: [],
  user_intent: "写报告",
  ai_summary: "摘要",
  recall_event_id: "abc",
  reason_text: "理由",
  rank_position: 1,
  evidence_memories: [],
};
const daily = {
  items: [item],
  generated_at: item.created_at,
  cached: true,
  total: 1,
};
it("Inbox works while recall waits; evidence appears only when supplied", async () => {
  let finish!: (r: Response) => void;
  const fetcher = vi.fn(async (url: string) =>
    url.includes("recall")
      ? new Promise<Response>((r) => (finish = r))
      : response([{ ...item, title: "待处理" }]),
  );
  vi.stubGlobal("fetch", fetcher);
  mount(<Home />);
  expect(await screen.findByText("待处理")).toBeVisible();
  finish(response(daily));
  expect(await screen.findByText("理由")).toBeVisible();
  expect(screen.queryByText(/关联证据/)).toBeNull();
  expect(screen.getAllByText("回忆")).toHaveLength(1);
  fireEvent.focus(window);
  expect(
    fetcher.mock.calls.filter(([url]) => url.includes("recall")),
  ).toHaveLength(1);
  fireEvent.click(screen.getByText("换一批"));
  await waitFor(() =>
    expect(
      fetcher.mock.calls.some(([url]) => url.endsWith("limit=3&refresh=true")),
    ).toBe(true),
  );
  finish(
    response({
      ...daily,
      items: [
        {
          ...item,
          evidence_memories: [
            { title: "依据", memory_id: "b", created_at: item.created_at },
          ],
        },
      ],
    }),
  );
  expect(await screen.findByText("依据")).toHaveAttribute(
    "href",
    "/memories/b",
  );
});
it("rolls over in the foreground at UTC midnight once", async () => {
  vi.useFakeTimers();
  vi.setSystemTime(new Date("2026-01-01T23:59:59Z"));
  vi.spyOn(api, "list").mockResolvedValue([]);
  const spy = vi.spyOn(api, "daily").mockResolvedValue({
    items: [],
    total: 0,
    cached: false,
    generated_at: item.created_at,
  });
  const { client } = mount(<Home />);
  await act(() => vi.advanceTimersByTimeAsync(2000));
  fireEvent(document, new Event("visibilitychange"));
  await act(() => vi.advanceTimersByTimeAsync(100));
  expect(spy).toHaveBeenCalledTimes(2);
  expect(spy.mock.calls.every(([force]) => !force)).toBe(true);
  expect(client.getQueryData(["recall", "daily", "2026-01-02"])).toBeDefined();
});
it("submits filters and safely highlights a snippet with related links", async () => {
  const fetcher = vi.fn(async () =>
    response({
      query: "abc",
      total: 1,
      items: [
        {
          ...item,
          matched_snippet: "<img>abc",
          score: 0.1,
          match_sources: ["dense"],
          related_memories: [
            {
              title: "更多",
              memory_id: "b",
              direction: "incoming",
              relation_type: "same_project",
              reason: "同主题",
              strength: 0.9,
            },
          ],
        },
      ],
    }),
  );
  vi.stubGlobal("fetch", fetcher);
  const { container } = mount(<Search />);
  expect(fetcher).not.toHaveBeenCalled();
  fireEvent.change(screen.getByLabelText("搜索记忆"), {
    target: { value: "abc" },
  });
  fireEvent.change(screen.getByLabelText("标签"), {
    target: { value: "AI,工具" },
  });
  fireEvent.click(screen.getByText("待消化"));
  fireEvent.click(screen.getByRole("button", { name: "搜索" }));
  expect(await screen.findByText("更多")).toHaveAttribute(
    "href",
    "/memories/b",
  );
  expect(container.querySelector("mark")).toHaveTextContent("abc");
  expect(container.querySelector("img")).toBeNull();
  expect(
    JSON.parse(
      (fetcher.mock.calls as unknown as [string, RequestInit][])[0][1]
        .body as string,
    ),
  ).toMatchObject({ consumption_status: ["inbox"], tags: ["AI", "工具"] });
  fireEvent.focus(window);
  expect(fetcher).toHaveBeenCalledTimes(1);
});

it("isolates 503 recall from the Inbox and retries without forcing generation", async () => {
  const fetcher = vi.fn(async (url: string) =>
    url.includes("recall") ? response({}, 503) : response([item]),
  );
  vi.stubGlobal("fetch", fetcher);
  mount(<Home />);
  expect(await screen.findByRole("alert")).toHaveTextContent(/暂不可用/);
  expect(await screen.findByText("回忆")).toBeVisible();
  fireEvent.click(screen.getByText("重试"));
  await waitFor(() =>
    expect(
      fetcher.mock.calls.filter(([u]) => u.includes("recall")).length,
    ).toBe(2),
  );
  expect(fetcher.mock.calls.every(([u]) => !u.includes("refresh=true"))).toBe(
    true,
  );
});
it("keeps a clean first-run and shows completion only after acting on the last card", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) =>
      url.includes("recall")
        ? response(daily)
        : url.endsWith("feedback")
          ? response(
              {
                action: "archive",
                memory_id: "a",
                consumption_status: "archived",
              },
              201,
            )
          : response([]),
    ),
  );
  mount(<Home />);
  expect(await screen.findByText("立即录入第一条记忆")).toBeVisible();
  fireEvent.click(await screen.findByText("归档"));
  expect(await screen.findByText("今日回顾已完成")).toBeVisible();
});
it("does not resurrect a result when a slow search finishes after feedback", async () => {
  let finish!: (r: Response) => void;
  const fetcher = vi.fn(async (url: string) =>
    url.endsWith("search")
      ? new Promise<Response>((r) => (finish = r))
      : response(
          { action: "archive", memory_id: "a", consumption_status: "archived" },
          201,
        ),
  );
  vi.stubGlobal("fetch", fetcher);
  const { FeedbackBar } = await import("@/components/FeedbackBar");
  mount(
    <>
      <Search />
      <FeedbackBar id="a" />
    </>,
  );
  fireEvent.change(screen.getByLabelText("搜索记忆"), {
    target: { value: "abc" },
  });
  fireEvent.click(screen.getByText("待消化"));
  fireEvent.click(screen.getByRole("button", { name: "搜索" }));
  fireEvent.click(screen.getByText("归档"));
  await waitFor(() => expect(screen.getAllByText("已归档")).toHaveLength(2));
  finish(
    response({
      query: "abc",
      total: 1,
      items: [{ ...item, score: 0.1, match_sources: [] }],
    }),
  );
  expect(await screen.findByText(/没有匹配的记忆/)).toBeVisible();
  expect(fetcher).toHaveBeenCalledTimes(2);
});

it("restores the last submission instead of the last cache key created", async () => {
  const fetcher = vi.fn(async (_: string, init: RequestInit) =>
    response({
      query: JSON.parse(String(init.body)).query,
      total: 0,
      items: [],
    }),
  );
  vi.stubGlobal("fetch", fetcher);
  const { client, unmount } = mount(<Search />);
  for (const [i, value] of ["first", "second", "first"].entries()) {
    fireEvent.change(screen.getByLabelText("搜索记忆"), { target: { value } });
    fireEvent.click(screen.getByRole("button", { name: "搜索" }));
    await waitFor(() => expect(fetcher).toHaveBeenCalledTimes(i + 1));
    await screen.findByText(/没有匹配的记忆/);
  }
  unmount();
  mount(<Search />, client);
  expect(screen.getByLabelText("搜索记忆")).toHaveValue("first");
  expect(fetcher).toHaveBeenCalledTimes(3);
});

it("handles unavailable embeddings without clearing search criteria", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => response({}, 503)),
  );
  mount(<Search />);
  fireEvent.change(screen.getByLabelText("搜索记忆"), {
    target: { value: "pgvector" },
  });
  fireEvent.click(screen.getByRole("button", { name: "搜索" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    /向量服务暂不可用/,
  );
  expect(screen.getByLabelText("搜索记忆")).toHaveValue("pgvector");
});

it("switches UTC keys on a click before the midnight timer fires", async () => {
  vi.useFakeTimers();
  vi.setSystemTime(new Date("2026-01-01T23:59:50Z"));
  const requests: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      if (!url.includes("/recall/daily")) return response([item]);
      requests.push(new URL(url).search);
      return response(daily);
    }),
  );
  const { client } = mount(<Home />);
  await act(() => vi.advanceTimersByTimeAsync(10));
  const key = ["recall", "daily"];
  expect(client.getQueryState([...key, "2026-01-01"])?.status).toBe("success");
  const button = screen.getByText("换一批");
  expect(button).toBeEnabled();
  expect(requests).toEqual(["?limit=3"]);

  vi.setSystemTime(new Date("2026-01-02T00:00:05Z"));
  expect(client.getQueryState([...key, "2026-01-02"])).toBeUndefined();
  fireEvent.click(button);
  await act(() => vi.advanceTimersByTimeAsync(10));
  expect(client.getQueryState([...key, "2026-01-02"])?.status).toBe("success");
  expect(requests).toEqual(["?limit=3", "?limit=3"]);
  await act(() => vi.advanceTimersByTimeAsync(11000));
  expect(requests).toHaveLength(2);
});

it.each([
  [true, "今日回顾已完成", "可以换一批，或继续阅读。"],
  [
    false,
    "给新记忆一点时间",
    "新收藏先留在收件箱，沉淀几天或产生新关联后会自动重现。",
  ],
] as const)(
  "restores the empty daily view after reload (cached=%s)",
  async (cached, heading, hint) => {
    vi.spyOn(api, "daily").mockResolvedValue({
      generated_at: daily.generated_at,
      cached,
      total: 0,
      items: [],
    });
    vi.spyOn(api, "list").mockResolvedValue([]);
    mount(<Home />);
    expect(await screen.findByRole("heading", { level: 3 })).toHaveTextContent(
      heading,
    );
    expect(screen.getByText(hint)).toBeVisible();
  },
);

it("waits for the first-memory check without flashing a cleared Inbox", async () => {
  let resolveCheck!: (value: Response) => void;
  const check = new Promise<Response>((resolve) => {
    resolveCheck = resolve;
  });
  const fetcher = vi.fn(async (url: string) => {
    if (url.includes("recall")) return response(daily);
    return url.endsWith("memories?limit=1") ? check : response([]);
  });
  vi.stubGlobal("fetch", fetcher);
  mount(<Home />);
  await waitFor(() =>
    expect(
      fetcher.mock.calls.some(([url]) => url.endsWith("memories?limit=1")),
    ).toBe(true),
  );
  expect(screen.queryByText("待消化收件箱已清空")).toBeNull();
  expect(screen.queryByText("立即录入第一条记忆")).toBeNull();
  resolveCheck(response([]));
  expect(await screen.findByText("立即录入第一条记忆")).toBeVisible();
  expect(screen.queryByText("待消化收件箱已清空")).toBeNull();
});

it("disables browser history suggestions over search filters", () => {
  mount(<Search />);
  expect(screen.getByRole("searchbox")).toHaveAttribute("autocomplete", "off");
});

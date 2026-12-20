import type {
  CaptureInput,
  CaptureResult,
  FeedbackRequest,
  FeedbackResponse,
  SearchRequest,
  SearchResponse,
  Daily,
  MemoryView,
  MemoryDetail,
} from "./types";
import { isSafeHttpUrl } from "./url";

const base = (
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000"
).replace(/\/+$/, "");
if (!isSafeHttpUrl(base) || /[?#]/.test(base))
  throw new Error("请检查 API 地址");

export class ApiError extends Error {
  constructor(
    public status: number,
    public detail: string,
    public isTimeout = false,
    public isNetworkError = false,
  ) {
    super(detail);
  }
}
function check(ok: unknown, message: string): asserts ok {
  if (!ok) throw new ApiError(422, message);
}
function fits(text: string, limit: number) {
  return !text.includes("\0") && Array.from(text).length <= limit;
}

export function feedbackBody({
  action,
  recall_event_id,
  snooze_days,
  snooze_until,
}: FeedbackRequest): FeedbackRequest {
  const data: FeedbackRequest = { action };
  if (recall_event_id) data.recall_event_id = recall_event_id;
  if (action !== "snooze") return data;
  check(
    !(snooze_days !== undefined && snooze_until !== undefined),
    "请选择一种推迟方式",
  );
  if (snooze_days !== undefined) {
    check(
      Number.isInteger(snooze_days) && snooze_days >= 1 && snooze_days <= 365,
      "请填写 1 至 365 的整数",
    );
    data.snooze_days = snooze_days;
  }
  if (snooze_until !== undefined) {
    const match =
      /^(\d{4})-(\d\d)-(\d\d)T(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d(?:\.\d+)?)?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)$/.exec(
        snooze_until,
      );
    const diff = Date.parse(snooze_until) - Date.now();
    check(
      match &&
        diff > 0 &&
        diff <= 365 * 86400000 &&
        Number(match[3]) <=
          new Date(Date.UTC(+match[1], +match[2], 0)).getUTCDate(),
      "请使用未来 365 天内带时区的时间",
    );
    data.snooze_until = snooze_until;
  }
  return data;
}
export function searchBody({
  query,
  limit = 10,
  consumption_status,
  tags,
}: SearchRequest): SearchRequest {
  query = query.trim();
  check(query && fits(query, 500), "请输入 1 至 500 字的搜索内容");
  check(
    Number.isInteger(limit) && limit >= 1 && limit <= 50,
    "结果数应为 1 至 50 的整数",
  );
  const data: SearchRequest = { query, limit };
  if (consumption_status?.length) data.consumption_status = consumption_status;
  const clean = tags?.map((t) => t.trim()).filter(Boolean);
  if (clean?.length) {
    check(
      clean.length <= 20 && clean.every((t) => fits(t, 100)),
      "最多 20 个标签，每个不超过 100 字",
    );
    data.tags = clean;
  }
  return data;
}
export function captureBody({
  source_type,
  raw_title,
  raw_content,
  source_url,
  user_intent,
}: CaptureInput): CaptureInput {
  check(
    raw_content.trim() && fits(raw_content, 500000),
    "请输入非空正文，最多 500,000 字",
  );
  const data: CaptureInput = { source_type, raw_content };
  if (source_url?.trim() || source_type === "web_url") {
    check(
      isSafeHttpUrl(source_url) && fits(source_url, 2048),
      "请填写有效的 HTTP 或 HTTPS 链接，最多 2048 字",
    );
    data.source_url = source_url;
  }
  if (raw_title?.trim()) {
    check(fits(raw_title, 512), "标题最多 512 字");
    data.raw_title = raw_title;
  }
  if (user_intent?.trim()) {
    check(fits(user_intent, 2000), "保存意图最多 2000 字");
    data.user_intent = user_intent;
  }
  return data;
}
async function request<T>(
  path: string,
  body?: unknown,
  timeout = 10000,
): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeout);
  try {
    const response = await fetch(base + "/api/v1/" + path, {
      signal: controller.signal,
      redirect: "error",
      cache: "no-store",
      credentials: "omit",
      ...(body !== undefined && {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      }),
    });
    if (!response.ok) {
      const errors: Record<number, string> = {
        404: "没有找到这条记忆",
        409: "任务状态已变化，请查看最新进度",
        422: "提交内容不符合要求，请检查输入",
        503:
          path === "search"
            ? "向量服务暂不可用，请稍后重试"
            : path.startsWith("recall/")
              ? "重现服务暂不可用，可以先阅读收件箱"
              : "服务暂不可用，请稍后重试",
      };
      throw new ApiError(
        response.status,
        errors[response.status] ?? "请求失败，请稍后重试",
      );
    }
    return await response.json();
  } catch (e) {
    if (e instanceof ApiError) throw e;
    if (controller.signal.aborted)
      throw new ApiError(0, "请求超时，请检查本地服务及提交状态", true);
    throw new ApiError(0, "无法连接，请检查本地服务 " + base, false, true);
  } finally {
    clearTimeout(timer);
  }
}
const memory = (id: string) => "memories/" + encodeURIComponent(id);
export const api = {
  health: () => request<{ status: string }>("health"),
  capture: (data: CaptureInput) =>
    request<CaptureResult>("captures", captureBody(data)),
  list: (params: URLSearchParams) =>
    request<MemoryView[]>("memories?" + params),
  detail: (id: string) => request<MemoryDetail>(memory(id)),
  retry: (id: string) => request<{ job_id: string }>(memory(id) + "/retry", {}),
  feedback: (id: string, data: FeedbackRequest) =>
    request<FeedbackResponse>(memory(id) + "/feedback", feedbackBody(data)),
  search: (data: SearchRequest) =>
    request<SearchResponse>("search", searchBody(data)),
  daily: (refresh = false) =>
    request<Daily>(
      "recall/daily?limit=3" + (refresh ? "&refresh=true" : ""),
      undefined,
      30000,
    ),
};

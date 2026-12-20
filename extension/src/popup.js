// @ts-check
import { originFor } from "./api.js";
import { extract, cleanUrl } from "./extractor.js";

const title = document.getElementById("title"),
  info = document.getElementById("info");
const status = document.getElementById("status");
const intent = /** @type {HTMLTextAreaElement} */ (
  document.getElementById("intent")
);
const button = /** @type {HTMLButtonElement} */ (
  document.getElementById("save")
);
const detail = /** @type {HTMLAnchorElement} */ (
  document.getElementById("detail")
);
if (!title || !info || !status) throw Error();

/** @param {"api"|"web"} kind */
function select(kind) {
  return /** @type {HTMLSelectElement} */ (document.getElementById(kind));
}
const settings = await chrome.storage.local.get(["apiBaseUrl", "webBaseUrl"]);
for (const kind of /** @type {const} */ (["api", "web"])) {
  const input = select(kind),
    key = kind + "BaseUrl";
  try {
    input.value = originFor(settings[key], kind);
  } catch {
    input.selectedIndex = -1;
    status.textContent = "请重新选择本机地址";
  }
  input.onchange = async () => {
    try {
      await chrome.storage.local.set({ [key]: originFor(input.value, kind) });
    } catch {
      if (status) status.textContent = "设置未保存，请重试";
    }
  };
}

async function current() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab?.url || !tab.id || !/^https?:\/\//i.test(tab.url)) return null;
  const source_url = cleanUrl(tab.url);
  const [{ result }] = await chrome.scripting.executeScript({
    target: { tabId: tab.id },
    func: extract,
  });
  if (!result || result.metadata.domain !== new URL(source_url).hostname)
    return null;
  return { ...result, source_url };
}
const capture = await current().catch(() => null);
if (!capture) {
  title.textContent = "无法提取此页";
  info.textContent =
    "请打开可访问的 HTTP 或 HTTPS 网页，或选中一段正文后重试。";
} else {
  const { domain, capture_mode, truncated } = capture.metadata;
  title.textContent = capture.raw_title || domain;
  info.textContent = [
    domain,
    capture_mode === "selection" ? "选区" : "正文",
    Array.from(capture.raw_content).length +
      " 字" +
      (truncated ? "（已截断）" : ""),
  ].join(" · ");
  button.disabled = false;
  button.onclick = async () => {
    if (button.disabled) return;
    button.disabled = true;
    intent.disabled = true;
    status.textContent = "正在保存…";
    try {
      const web = originFor(select("web").value, "web");
      const result = await chrome.runtime.sendMessage({
        type: "SAVE_CAPTURE",
        payload: {
          ...capture,
          user_intent: intent.value.trim() ? intent.value : undefined,
        },
      });
      if (result?.memory_id) {
        status.textContent = result.deduplicated
          ? "该内容已收藏过。已有的保存意图不会被覆盖，可前往详情查看。"
          : "已入队，正在后台处理。";
        detail.href = web + "/memories/" + encodeURIComponent(result.memory_id);
        detail.hidden = false;
        return;
      }
      status.textContent = result?.error || "未收到响应，请检查收件箱";
    } catch {
      status.textContent = "保存失败，请检查本机设置和连接";
    }
    button.disabled = false;
    intent.disabled = false;
  };
  document.addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
      e.preventDefault();
      button.click();
    }
  });
}

// @ts-check
import { cleanUrl } from "./extractor.js";

export const defaults = {
  api: "http://127.0.0.1:8000",
  web: "http://localhost:3000",
};
/** @param {unknown} value @param {"api"|"web"} kind */
export function originFor(value, kind) {
  if (value === undefined) return defaults[kind];
  if (typeof value !== "string") throw Error();
  const { origin } = new URL(value);
  const port = kind === "api" ? 8000 : 3000;
  if (
    !["localhost", "127.0.0.1"].some(
      (host) => origin === "http://" + host + ":" + port,
    ) ||
    ![origin, origin + "/"].includes(value)
  )
    throw Error();
  return origin;
}

/** @param {unknown} payload @param {chrome.runtime.MessageSender} sender */
export async function save(payload, sender) {
  if (
    sender.id !== chrome.runtime.id ||
    sender.url !== chrome.runtime.getURL("src/popup.html")
  )
    throw Error();
  if (!payload || typeof payload !== "object") throw Error();
  const {
    source_type,
    source_url,
    raw_content,
    raw_title,
    metadata,
    user_intent,
  } = /** @type {Record<string,unknown>} */ (payload);
  if (
    source_type !== "chrome_ext" ||
    typeof raw_content !== "string" ||
    !raw_content.trim() ||
    typeof source_url !== "string"
  )
    throw Error();
  const storage = await chrome.storage.local.get("apiBaseUrl");
  const base = originFor(storage.apiBaseUrl, "api");
  const body = JSON.stringify({
    source_type,
    source_url: cleanUrl(source_url),
    raw_content,
    raw_title,
    metadata,
    user_intent,
  });
  const res = await fetch(base + "/api/v1/captures", {
    method: "POST",
    body,
    headers: { "Content-Type": "application/json" },
    redirect: "error",
    credentials: "omit",
    signal: AbortSignal.timeout(10000),
  });
  if (res.status !== 200 && res.status !== 202)
    return {
      error: res.status === 422 ? "请检查录入内容" : "服务异常，请稍后重试",
    };
  const { memory_id, deduplicated } = await res.json();
  if (typeof memory_id !== "string" || !/^[a-z0-9-]+$/i.test(memory_id))
    throw Error();
  return {
    memory_id,
    deduplicated: res.status === 200 && deduplicated === true,
  };
}

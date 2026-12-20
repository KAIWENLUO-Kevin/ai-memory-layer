// @ts-check
import { save } from "./api.js";

chrome.runtime.onMessage.addListener((message, sender, reply) => {
  if (message?.type !== "SAVE_CAPTURE") return false;
  save(message.payload, sender).then(reply, (err) =>
    reply({
      error:
        err?.name === "TimeoutError"
          ? "请求超时，请先检查收件箱"
          : "保存失败，请检查本地服务和设置",
    }),
  );
  return true;
});

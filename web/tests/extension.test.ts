import { expect, it, vi, afterEach } from "vitest";
import { extract, cleanUrl } from "../../extension/src/extractor";
import { originFor, save } from "../../extension/src/api";
import manifest from "../../extension/manifest.json";

afterEach(() => {
  document.body.replaceChildren();
  document.title = "";
  window.getSelection()?.removeAllRanges();
});
it("matches manifest permissions and restricted settings", () => {
  expect(manifest.permissions).toEqual(["activeTab", "scripting", "storage"]);
  expect(manifest.host_permissions).toEqual([
    "http://127.0.0.1:8000/*",
    "http://localhost:8000/*",
  ]);
  for (const bad of [
    "https://localhost:8000",
    "http://127.1:8000",
    "http://localhost:8000/#",
    "http://a@localhost:8000",
    "http://localhost:8000/x/..",
    "http://localhost:8000?x",
    "http://evil.com:8000",
    "http://localhost:3000",
  ])
    expect(() => originFor(bad, "api")).toThrow();
  expect(() => originFor("http://localhost:8000", "web")).toThrow();
  expect(originFor("http://localhost:3000/", "web")).toBe(
    "http://localhost:3000",
  );
});
it("strips credentials including encoded keys and fragments", () => {
  for (const key of [
    "Token",
    "access_token",
    "ID_TOKEN",
    "refresh_token",
    "Auth",
    "api_key",
    "apikey",
    "key",
    "secret",
    "sig",
    "signature",
    "session",
    "session_id",
    "code",
    "password",
    "passwd",
    "jwt",
    "credential",
    "x-amz-signature",
    "x-amz-security-token",
    "%74oken",
  ]) {
    expect(
      cleanUrl(
        "https://u:p@test.com/?id=1&" + key + "=x&q=word&v=2#access_token=x",
      ),
    ).toBe("https://test.com/?id=1&q=word&v=2");
  }
  expect(cleanUrl("https://a.com/#intro")).toBe("https://a.com/#intro");
  expect(cleanUrl("https://a.com/" + "a".repeat(3000))).toHaveLength(2048);
  for (const url of [
    "chrome://extensions",
    "about:blank",
    "file:///a",
    "javascript:alert(1)",
    "chrome-extension://abc",
  ])
    expect(() => cleanUrl(url)).toThrow();
});
it.each([
  "article",
  "main",
  ".Post-RichText",
  ".RichContent-inner",
  "#js_content",
  "#detail-desc",
  ".note-content",
])("captures %s and leaves host unchanged", (selector) => {
  const root = document.createElement(
    selector.match(/^[a-z]/) ? selector : "div",
  );
  if (selector.startsWith(".")) root.className = selector.slice(1);
  if (selector.startsWith("#")) root.id = selector.slice(1);
  document.body.append("noise", root);
  root.insertAdjacentHTML(
    "beforeend",
    '<p>正文</p><form>private</form><nav>noise</nav><textarea>x</textarea><input type="password" value="secret"><p style="display:none">no</p><b hidden>no</b><div aria-hidden="true">no</div><i style="visibility:hidden">no</i>',
  );
  expect(extract()?.raw_content).toBe("正文");
  expect(root.querySelector("form")).toBeTruthy();
});
it("prioritizes safe selection and ignores hidden and abnormal ranges", () => {
  document.body.insertAdjacentHTML(
    "beforeend",
    "<article>text</article><div>selected<input><b hidden>no</b></div><textarea>password</textarea>",
  );
  const sel = window.getSelection()!;
  sel.selectAllChildren(document.querySelector("div")!);
  expect(extract()).toMatchObject({
    raw_content: "selected",
    metadata: { capture_mode: "selection" },
  });
  sel.selectAllChildren(document.querySelector("textarea")!);
  expect(extract()?.raw_content).toBe("text");
  vi.spyOn(sel, "getRangeAt").mockImplementation(() => {
    throw Error();
  });
  expect(extract()?.raw_content).toBe("text");
});
it("rejects empty and bounds both title and content", () => {
  expect(extract()).toBeNull();
  document.title = "长".repeat(600);
  document.body.textContent = "a".repeat(500001);
  const result = extract()!;
  expect(result.raw_title).toHaveLength(512);
  expect(result.raw_content).toHaveLength(500000);
  expect(result.metadata.truncated).toBe(true);
});
it("worker independently guards sender, storage, destination and redirects", async () => {
  const fetcher = vi.fn().mockResolvedValue(
    new Response(JSON.stringify({ memory_id: "abc", deduplicated: false }), {
      status: 202,
    }),
  );
  vi.stubGlobal("fetch", fetcher);
  const get = vi.fn().mockResolvedValue({ apiBaseUrl: "http://evil.com" });
  vi.stubGlobal("chrome", {
    runtime: {
      id: "ext",
      getURL: (p: string) => "chrome-extension://ext/" + p,
    },
    storage: { local: { get } },
  });
  const sender = { id: "ext", url: "chrome-extension://ext/src/popup.html" };
  const data = {
    source_type: "chrome_ext",
    raw_content: "note",
    source_url: "https://example.org/?token=1",
    url: "https://evil.com",
  };
  await expect(save(data, { ...sender, id: "other" })).rejects.toThrow();
  await expect(save(data, sender)).rejects.toThrow();
  expect(fetcher).not.toHaveBeenCalled();
  get.mockResolvedValue({});
  await save(data, sender);
  expect(fetcher).toHaveBeenCalledWith(
    "http://127.0.0.1:8000/api/v1/captures",
    expect.objectContaining({ redirect: "error", method: "POST" }),
  );
  expect(fetcher.mock.calls[0][1].body).not.toContain("token");
});

it("preserves ordinary anchors and rejects hidden roots and sensitive selection", () => {
  expect(cleanUrl("https://host.test/?id=1#code")).toBe(
    "https://host.test/?id=1#code",
  );
  expect(cleanUrl("https://host.test/?id=1#access_token%3Dabc")).toBe(
    "https://host.test/?id=1",
  );
  document.body.insertAdjacentHTML(
    "beforeend",
    '<div hidden><article>secret</article></div><main>safe</main><form><input type="password" value="secret">private</form>',
  );
  const input = document.querySelector("input")!;
  input.focus();
  input.select();
  expect(extract()?.raw_content).toBe("safe");
});
it("keeps the channel open until SAVE_CAPTURE resolves and redacts failures", async () => {
  const addListener = vi.fn();
  vi.stubGlobal("chrome", {
    runtime: { id: "local", onMessage: { addListener }, getURL: () => "popup" },
    storage: { local: { get: async () => ({}) } },
  });
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("sensitive")));
  await import("../../extension/src/background.js");
  const handler = addListener.mock.calls[0][0],
    reply = vi.fn();
  expect(handler({ type: "other" }, {}, reply)).toBe(false);
  expect(
    handler(
      {
        type: "SAVE_CAPTURE",
        payload: {
          source_type: "chrome_ext",
          raw_content: "sensitive",
          source_url: "https://host.test",
        },
      },
      { id: "local", url: "popup" },
      reply,
    ),
  ).toBe(true);
  await vi.waitFor(() => expect(reply).toHaveBeenCalledOnce());
  expect(reply.mock.calls[0][0].error).not.toContain("sensitive");
});

it.each(["false", "FALSE"])(
  "keeps read-only article roots with contenteditable=%s",
  (value) => {
    document.body.insertAdjacentHTML(
      "beforeend",
      '<article contenteditable="' +
        value +
        '">只读正文</article><main>其他正文</main>',
    );
    expect(extract()?.raw_content).toBe("只读正文");
  },
);
it("keeps read-only paragraphs but excludes editable blocks and their descendants", () => {
  document.body.insertAdjacentHTML(
    "beforeend",
    `<article><p contenteditable="false">只读段落</p>
    <div contenteditable="">空值编辑区</div>
    <div contenteditable="true"><span contenteditable="false">编辑区内的只读块</span></div>
    <div contenteditable="plaintext-only">纯文本编辑区</div>
    <div hidden>隐藏</div><form>表单<input type="password" value="secret"></form></article>`,
  );
  expect(extract()?.raw_content).toBe("只读段落");
  window.getSelection()!.selectAllChildren(document.querySelector("span")!);
  expect(extract()).toMatchObject({
    raw_content: "只读段落",
    metadata: { capture_mode: "article" },
  });
});
it("uses only the selected substring in a read-only region", () => {
  document.body.insertAdjacentHTML(
    "beforeend",
    '<article>无关正文</article><p contenteditable="FALSE">之前选中文字之后</p>',
  );
  const node = document.querySelector("p")!.firstChild!;
  const range = document.createRange();
  range.setStart(node, 2);
  range.setEnd(node, 6);
  window.getSelection()!.addRange(range);
  const capture = extract();
  expect(capture?.metadata.capture_mode).toBe("selection");
  expect(capture?.raw_content).toBe("选中文字");
});

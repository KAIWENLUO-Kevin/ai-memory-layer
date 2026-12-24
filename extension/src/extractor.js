// @ts-check

/** @param {string} source */
export function cleanUrl(source) {
  const u = new URL(source);
  if (!["https:", "http:"].includes(u.protocol))
    throw Error("仅支持 HTTP 或 HTTPS 网页");
  u.username = u.password = "";
  const sensitive =
    /(?:^|[^a-z0-9])(?:[a-z0-9_-]*token|auth(?:orization)?|api[_-]?key|key|secret|sig(?:nature)?|session(?:[_-]?id)?|code|password|passwd|jwt|credential)(?:$|[^a-z0-9])/i;
  for (const k of [...u.searchParams.keys()])
    if (sensitive.test(k)) u.searchParams.delete(k);
  if (u.hash) {
    try {
      const fragment = decodeURIComponent(u.hash);
      if (
        fragment
          .split(/[?&#;]/)
          .some(
            (part) => part.includes("=") && sensitive.test(part.split("=")[0]),
          )
      )
        u.hash = "";
    } catch {
      u.hash = "";
    }
  }
  if (u.origin.length > 2048) throw Error("地址过长");
  return u.href.slice(0, 2048);
}

// Chrome serializes this function by value. Keep injected code self-contained.
export function extract() {
  const excluded =
    'script,style,noscript,svg,nav,footer,aside,iframe,input,textarea,select,form,button,[hidden],[aria-hidden="true" i],[contenteditable]:not([contenteditable="false" i]),template';
  /** @param {Element} element */
  function blocked(element) {
    const style = getComputedStyle(element);
    return (
      element.matches(excluded) ||
      style.display === "none" ||
      ["hidden", "collapse"].includes(style.visibility) ||
      style.opacity === "0" ||
      style.contentVisibility === "hidden"
    );
  }
  /** @param {Element} root @param {Range} [range] */
  function read(root, range) {
    for (let el = /** @type {Element|null} */ (root); el; el = el.parentElement)
      if (blocked(el)) return "";
    // Copy only visible nodes. Inspect styles on originals before detaching.
    const copy = root.cloneNode(false);
    /** @param {Node} from @param {Node} to */
    function visit(from, to) {
      for (const child of from.childNodes) {
        if (range && !range.intersectsNode(child)) continue;
        if (child instanceof Text) {
          const start = child === range?.startContainer ? range.startOffset : 0;
          const end =
            child === range?.endContainer ? range.endOffset : undefined;
          to.appendChild(document.createTextNode(child.data.slice(start, end)));
        } else if (child instanceof HTMLElement && !blocked(child)) {
          const block =
            /^(P|DIV|BR|LI|H[1-6]|TR|SECTION|PRE|BLOCKQUOTE|ARTICLE|MAIN|HR)$/.test(
              child.tagName,
            );
          if (block) to.appendChild(document.createTextNode("\n"));
          visit(child, to.appendChild(child.cloneNode(false)));
          if (block) to.appendChild(document.createTextNode("\n"));
        }
      }
    }
    visit(root, copy);
    return (copy.textContent || "")
      .replaceAll("\0", "")
      .replace(/[ \t]+\n/g, "\n")
      .replace(/\n{3,}/g, "\n\n")
      .trim();
  }
  let text = "";
  try {
    const sel = window.getSelection();
    if (
      sel?.rangeCount === 1 &&
      !sel.isCollapsed &&
      !document.activeElement?.closest(excluded)
    ) {
      const range = sel.getRangeAt(0);
      const node = range.commonAncestorContainer;
      const root = node instanceof Element ? node : node.parentElement;
      if (root && document.body.contains(root)) text = read(root, range);
    }
  } catch {
    /* A stale selection falls back to the visible article. */
  }
  const capture_mode = text ? "selection" : "article";
  if (!text) {
    for (const selector of [
      "#js_content",
      ".Post-RichText",
      ".RichContent-inner",
      "#detail-desc",
      ".note-content",
      "article",
      "main",
      '[role="main"]',
      "body",
    ]) {
      for (const root of document.querySelectorAll(selector)) {
        text = read(root);
        if (text) break;
      }
      if (text) break;
    }
  }
  if (!text) return null;
  const heading = document.getElementById("activity-name");
  const pageTitle = document.title.replaceAll("\0", "").trim();
  let title = heading ? read(heading) : "";
  if (!title && ["", "微信公众平台", "微信公众号"].includes(pageTitle)) {
    const meta = document.querySelector('meta[property="og:title"]');
    title = meta?.getAttribute("content")?.replaceAll("\0", "").trim() || "";
  }
  const chars = Array.from(text);
  return {
    source_type: "chrome_ext",
    raw_title: Array.from(title || pageTitle).slice(0, 512).join(""),
    raw_content: chars.slice(0, 500000).join(""),
    metadata: {
      domain: location.hostname,
      capture_mode,
      truncated: chars.length > 500000,
    },
  };
}

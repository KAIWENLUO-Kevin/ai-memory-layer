"use client";
import { useRef, useState, useEffect } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { Plus, X } from "lucide-react";
import { api } from "@/lib/api";

const tabs = { web_note: "闪记", web_url: "网页链接", file_import: "导入文件" };
type Mode = keyof typeof tabs;

export default function QuickCaptureModal({
  first = false,
}: {
  first?: boolean;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [opened, setOpen] = useState(false);
  useEffect(() => {
    if (opened) dialog.current?.showModal();
  }, [opened]);
  return (
    <>
      <button
        className="primary"
        onClick={() => {
          setOpen(true);
        }}
      >
        <Plus size={17} />
        {first ? "立即录入第一条记忆" : "快速录入"}
      </button>
      <dialog ref={dialog} aria-label="快速录入" onClose={() => setOpen(false)}>
        {opened && <Capture close={() => dialog.current?.close()} />}
      </dialog>
    </>
  );
}
function Capture({ close }: { close: () => void }) {
  const [mode, setMode] = useState<Mode>("web_note");
  const client = useQueryClient();
  const submit = useMutation({
    mutationFn: api.capture,
    retry: false,
    onSuccess(result) {
      void client.invalidateQueries({ queryKey: ["memories"] });
      void client.invalidateQueries({ queryKey: ["memory", result.memory_id] });
    },
  });
  return (
    <div className="space-y-4">
      <div className="flex justify-between">
        <h2>记下一刻</h2>
        <button aria-label="关闭" onClick={close}>
          <X size={18} />
        </button>
      </div>
      {submit.data ? (
        <div role="status">
          <p>
            {submit.data.deduplicated
              ? "该内容已收藏过。已有的保存意图不会被覆盖，可前往详情查看。"
              : "已入队，正在后台处理。"}
          </p>
          <Link
            className="button"
            onClick={close}
            href={"/memories/" + submit.data.memory_id}
          >
            查看详情
          </Link>
        </div>
      ) : (
        <>
          <div>
            {(Object.keys(tabs) as Mode[]).map((m) => (
              <button
                key={m}
                aria-pressed={mode === m}
                disabled={submit.isPending}
                onClick={() => {
                  setMode(m);
                  submit.reset();
                }}
              >
                {tabs[m]}
              </button>
            ))}
          </div>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (submit.isPending) return;
              const form = new FormData(e.currentTarget);
              const value = (key: string) => String(form.get(key) ?? "");
              submit.mutate({
                source_type: mode,
                raw_title: value("title"),
                source_url: value("url"),
                user_intent: value("intent"),
                raw_content: value("body"),
              });
            }}
          >
            <fieldset disabled={submit.isPending} className="space-y-3">
              <Fields mode={mode} key={mode} pending={submit.isPending}>
                <label>
                  保存意图（可选）
                  <textarea
                    rows={2}
                    name="intent"
                    placeholder="我为什么存它？"
                    maxLength={2000}
                  />
                </label>
                <p className="meta">
                  若后端配置了外部模型，内容会发送至该服务商。
                </p>
                {submit.error && <p role="alert">{submit.error.message}</p>}
              </Fields>
            </fieldset>
          </form>
        </>
      )}
    </div>
  );
}
function Fields({
  mode,
  pending,
  children,
}: {
  mode: Mode;
  pending: boolean;
  children: React.ReactNode;
}) {
  const [body, setBody] = useState(""),
    [title, setTitle] = useState("");
  const [error, setError] = useState(""),
    [reading, setReading] = useState(false);
  function read(file?: File) {
    setBody("");
    setTitle("");
    setError("");
    if (!file) return;
    if (
      !/\.(md|markdown|txt)$/i.test(file.name) ||
      file.size > 2000000 ||
      !file.size
    ) {
      setError("请选择非空 Markdown 或文本文件，最多 500,000 字");
      return;
    }
    const reader = new FileReader();
    reader.onerror = () => setError("读取失败，请重新选择文件");
    reader.onloadend = () => setReading(false);
    reader.onload = () => {
      const text = String(reader.result);
      if (
        !text.trim() ||
        Array.from(text).length > 500000 ||
        text.includes("\0")
      ) {
        setError("文件正文须为 1 至 500,000 字的非空文本");
        return;
      }
      setBody(text);
      setTitle(file.name.replace(/\.[^.]+$/, "").slice(0, 512));
    };
    setReading(true);
    reader.readAsText(file);
  }
  return (
    <>
      {mode === "web_url" && (
        <>
          <label>
            网页地址
            <input
              type="url"
              name="url"
              required
              maxLength={2048}
              placeholder="https://"
            />
          </label>
          <p className="meta">
            V1 不做服务端硬爬，请粘贴摘录。完整网页一键采集请使用 Chrome 插件。
          </p>
        </>
      )}
      {mode === "file_import" && (
        <>
          <label>
            选择文件（.md / .markdown / .txt）
            <input
              required={!body}
              type="file"
              disabled={reading}
              accept=".md,.markdown,.txt"
              onChange={(e) => read(e.target.files?.[0])}
            />
          </label>
          {error && <p role="alert">{error}</p>}
        </>
      )}
      <label>
        标题（可选）
        <input
          name="title"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          maxLength={512}
        />
      </label>
      <label>
        {mode === "file_import" ? "正文预览" : "正文或摘录"}
        <textarea
          rows={5}
          required
          name="body"
          readOnly={mode === "file_import"}
          value={body}
          maxLength={500000}
          onChange={(e) => setBody(e.target.value)}
        />
      </label>
      {children}
      <button
        className="primary w-full"
        disabled={pending || (mode === "file_import" && (reading || !body))}
      >
        {pending ? "保存中…" : reading ? "读取中…" : "保存"}
      </button>
    </>
  );
}

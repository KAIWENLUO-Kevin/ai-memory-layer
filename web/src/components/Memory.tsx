"use client";
import Link from "next/link";
import { ArrowUpRight, RefreshCw, Quote, LoaderCircle } from "lucide-react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { verifyMemory } from "@/lib/sync";
import { isSafeHttpUrl } from "@/lib/url";
import type { MemoryView, Related, Processing } from "@/lib/types";
import { FeedbackBar } from "./FeedbackBar";

export const statuses = {
  inbox: "待消化",
  snoozed: "已推迟",
  done: "已消化",
  archived: "已归档",
};
export const format = (time: string) =>
  new Date(time).toLocaleString("zh-CN", {
    dateStyle: "medium",
    timeStyle: "short",
  });
export function State({
  error,
  retry,
  children,
}: {
  error?: Error | null;
  retry?: () => void;
  children?: React.ReactNode;
}) {
  return (
    <div className="panel text-center" role={error ? "alert" : "status"}>
      {error ? (
        <p>
          {error instanceof ApiError
            ? error.detail
            : "暂时无法读取，请稍后重试"}
        </p>
      ) : (
        (children ?? (
          <div className="skeleton" aria-label="正在加载">
            <LoaderCircle size={18} />
            正在读取…
          </div>
        ))
      )}
      {retry && (
        <button onClick={retry}>
          <RefreshCw size={15} />
          重试
        </button>
      )}
    </div>
  );
}
export function External({
  url,
  children,
}: {
  url?: string | null;
  children?: React.ReactNode;
}) {
  return isSafeHttpUrl(url) ? (
    <a href={url} target="_blank" rel="noopener noreferrer">
      {children ?? (
        <>
          原文 <ArrowUpRight className="inline" size={14} />
        </>
      )}
    </a>
  ) : (
    <>{children}</>
  );
}
export function IntentQuote({
  value,
  detail = false,
}: {
  value?: string | null;
  detail?: boolean;
}) {
  if (!value?.trim() && !detail) return null;
  return (
    <blockquote className="intent">
      <span>
        <Quote size={14} />
        我当初为什么存它
      </span>
      <p className="whitespace-pre-wrap">
        {value?.trim() ? value : "保存时未填写意图"}
      </p>
    </blockquote>
  );
}
export function Summary({ value }: { value?: string | null }) {
  return value ? (
    <p className="summary">
      <b>AI 摘要</b> {value}
    </p>
  ) : null;
}
export function Meta({
  item,
}: {
  item: Pick<
    MemoryView,
    "created_at" | "consumption_status" | "canonical_url" | "tags"
  >;
}) {
  return (
    <div className="meta flex flex-wrap items-center gap-x-3 gap-y-1">
      <span>{format(item.created_at)} 收藏</span>
      <span>{statuses[item.consumption_status]}</span>
      <External url={item.canonical_url} />
      {item.tags?.map((tag) => (
        <span key={tag} className="badge">
          #{tag}
        </span>
      ))}
    </div>
  );
}
export function RelatedMemoryList({
  items,
  detail = false,
}: {
  items?: Related[];
  detail?: boolean;
}) {
  if (!items?.length)
    return detail ? (
      <p className="meta">
        暂无关联记忆，后台关联发现可能仍在执行，稍后可刷新查看。
      </p>
    ) : null;
  return (
    <ul className="divide-rule divide-y">
      {items.map((item, i) => (
        <li key={i} className="py-2">
          <Link href={"/memories/" + item.memory_id}>{item.title}</Link>{" "}
          <small>
            {item.direction === "incoming" ? "← 指向本篇" : "→ 指向关联篇"} ·{" "}
            {item.relation_type} · 强度 {item.strength.toFixed(2)}
          </small>
          <p className="meta">{item.reason}</p>
        </li>
      ))}
    </ul>
  );
}
const processing = {
  pending: ["排队中", "processing"],
  processing: ["处理中", "processing"],
  failed: ["处理失败", "error"],
  ready: ["已就绪", "success"],
};
export function Badge({ value }: { value: Processing }) {
  const [label, tone] = processing[value];
  return (
    <span className="badge" style={{ color: "var(--status-" + tone + ")" }}>
      {label}
    </span>
  );
}
export function Retry({ id }: { id: string }) {
  const client = useQueryClient();
  const task = useMutation({
    mutationFn: () => api.retry(id),
    onSettled: () => verifyMemory(client, id),
    retry: false,
  });
  return (
    <>
      <button disabled={task.isPending} onClick={() => task.mutate()}>
        <RefreshCw size={14} />
        重试处理
      </button>
      {task.error && <small role="alert">{task.error.message}</small>}
      {task.isSuccess && <small>已重新入队</small>}
    </>
  );
}
export function MemoryRow({ item }: { item: MemoryView }) {
  const href = "/memories/" + item.id;
  return (
    <article className="row space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="mr-auto">
          <Link href={href}>{item.title}</Link>
        </h3>
        <Badge value={item.processing_status} />
        {item.processing_status === "failed" && (
          <>
            <Retry id={item.id} />
            <Link className="text-sm" href={href}>
              查看原因
            </Link>
          </>
        )}
      </div>
      <Meta item={item} />
      <IntentQuote value={item.user_intent} />
      <Summary value={item.ai_summary} />
      <FeedbackBar id={item.id} />
    </article>
  );
}

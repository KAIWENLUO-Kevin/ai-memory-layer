"use client";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import Markdown from "react-markdown";
import { RefreshCw } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { busy, usePoll } from "@/lib/lists";
import {
  IntentQuote,
  Summary,
  State,
  Meta,
  External,
  Badge,
  format,
  Retry,
  RelatedMemoryList,
} from "./Memory";
import { FeedbackBar } from "./FeedbackBar";

function reason(error?: string | null) {
  return error &&
    /^(cleaning|understanding|embedding|linking|storage|worker): ((invalid output|operation|database) failed|lease expired)$/.test(
      error,
    )
    ? error
    : "暂无可显示的失败原因";
}
export function Detail({ id }: { id: string }) {
  const detail = useQuery({
    queryKey: ["memory", id],
    queryFn: () => api.detail(id),
    refetchOnWindowFocus: true,
  });
  const m = detail.data;
  usePoll(id, !!m && busy(m), detail);
  if (
    detail.error instanceof ApiError &&
    [404, 422].includes(detail.error.status)
  )
    return (
      <State>
        没有找到这条记忆。<Link href="/">返回首页</Link>
      </State>
    );
  if (detail.error || !m)
    return (
      <State
        error={detail.error}
        retry={detail.error ? () => detail.refetch() : undefined}
      />
    );
  return (
    <div className="grid items-start gap-8 lg:grid-cols-[minmax(0,1fr)_18rem]">
      <article className="min-w-0 space-y-6">
        <Badge value={m.processing_status} />
        <h1>{m.title}</h1>
        <Meta item={m} />
        <p className="meta">
          重现分数 {m.resurface_score?.toFixed(2)}
          {m.last_interacted_at &&
            " · 最近交互 " + format(m.last_interacted_at)}
          {m.next_review_at && " · 下次回顾 " + format(m.next_review_at)}
        </p>
        <IntentQuote value={m.user_intent} detail />
        {busy(m) && (
          <p role="status">
            后台正在处理，前 60 秒会自动检查进度。
            <button onClick={() => detail.refetch()}>刷新状态</button>
          </p>
        )}
        {m.processing_status === "failed" && (
          <div role="alert">
            {reason(m.ingestion_job?.last_error)} <Retry id={id} />
          </div>
        )}
        {m.ai_summary || m.ai_key_points?.length || m.ai_inferred_use_case ? (
          <section className="panel space-y-3">
            <Summary value={m.ai_summary} />
            {!!m.ai_key_points?.length && (
              <>
                <h3>AI 要点</h3>
                <ul className="list-disc pl-5">
                  {m.ai_key_points.map((p, i) => (
                    <li key={i}>{p}</li>
                  ))}
                </ul>
              </>
            )}
            {m.ai_inferred_use_case && (
              <div className="meta border-t border-rule pt-3">
                <b className="text-pine">AI 推测用途</b>
                <p>{m.ai_inferred_use_case}</p>
              </div>
            )}
          </section>
        ) : null}
        <FeedbackBar id={id} />
        {m.cleaned_markdown && (
          <section className="reading">
            <h2>正文</h2>
            <Markdown
              skipHtml
              components={{
                a: ({ href, children }) => (
                  <External url={href}>{children}</External>
                ),
                img: ({ alt }) => <>{alt}</>,
              }}
            >
              {m.cleaned_markdown}
            </Markdown>
          </section>
        )}
      </article>
      <aside className="panel space-y-3">
        <h2>关联记忆</h2>
        {m.processing_status === "ready" || m.related_memories?.length ? (
          <RelatedMemoryList items={m.related_memories} detail />
        ) : (
          <small>处理完成后可查看关联。</small>
        )}
        <button disabled={detail.isFetching} onClick={() => detail.refetch()}>
          <RefreshCw size={14} />
          刷新关联
        </button>
      </aside>
    </div>
  );
}

"use client";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, RefreshCw, BookMarked, Sun, Link2 } from "lucide-react";
import { api } from "@/lib/api";
import { useList } from "@/lib/lists";
import type { RecallCard } from "@/lib/types";
import {
  State,
  MemoryRow,
  format,
  IntentQuote,
  Meta,
} from "@/components/Memory";
import { FeedbackBar } from "@/components/FeedbackBar";
import { FirstCaptureButton } from "@/components/Shell";

const utcDay = () => new Date().toISOString().slice(0, 10);
function useDay() {
  const [day, set] = useState(utcDay);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const sync = useCallback(function sync() {
    clearTimeout(timer.current);
    const now = Date.now();
    set(utcDay());
    timer.current = setTimeout(sync, 86400000 - (now % 86400000));
  }, []);
  useEffect(() => {
    sync();
    document.addEventListener("visibilitychange", sync);
    return () => {
      clearTimeout(timer.current);
      document.removeEventListener("visibilitychange", sync);
    };
  }, [sync]);
  return { day, sync };
}
function RecallReason({ item }: { item: RecallCard }) {
  return (
    <div className="reason">
      <b>为什么今天推荐</b>
      <p>{item.reason_text}</p>
      {!!item.evidence_memories?.length && (
        <div className="mt-3 space-y-1 text-sm">
          <b>关联证据</b>
          {item.evidence_memories.map((m) => (
            <div key={m.memory_id}>
              <Link2 size={14} className="mr-1 inline" />
              <Link href={"/memories/" + m.memory_id}>{m.title}</Link>{" "}
              <small>{format(m.created_at)}</small>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
function Card({ item }: { item: RecallCard }) {
  return (
    <article className="panel space-y-4">
      <div className="flex items-start gap-3">
        <span className="rank">#{item.rank_position}</span>
        <h2>
          <Link href={"/memories/" + item.memory_id}>{item.title}</Link>
        </h2>
      </div>
      <Meta item={item} />
      <IntentQuote value={item.user_intent} />
      <RecallReason item={item} />
      <FeedbackBar id={item.memory_id} eventId={item.recall_event_id} />
    </article>
  );
}

function Today() {
  const { day, sync } = useDay(),
    client = useQueryClient();
  const queryKey = ["recall", "daily", day];
  const result = useQuery({
    queryKey,
    queryFn: () => api.daily(),
    staleTime: Infinity,
    gcTime: 86400000,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
    retry: false,
  });
  const daily = result.data;
  const completed = Boolean(
    daily?.completed || (daily?.cached && daily.items.length === 0),
  );
  function refresh() {
    if (day !== utcDay()) return sync();
    if (result.isFetching) return;
    void client
      .fetchQuery({
        queryKey,
        queryFn: () => api.daily(true),
        retry: false,
        staleTime: 0,
      })
      .catch(() => {
        /* error rendered below */
      });
  }
  return (
    <section className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="eyebrow flex items-center gap-2">
            <Sun size={17} />
            Today · 3 Memories Worth Revisiting
          </p>
          <h1 className="mt-2">今日重现</h1>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {daily && (
            <small>
              {format(daily.generated_at)} ·{" "}
              {daily.cached ? "今日缓存" : "刚生成"}
            </small>
          )}
          <button disabled={result.isFetching} onClick={refresh}>
            <RefreshCw
              className={result.isFetching ? "animate-spin" : ""}
              size={16}
            />
            换一批
          </button>
        </div>
      </div>
      {result.error && (
        <State error={result.error} retry={() => result.refetch()} />
      )}
      {result.isPending && <State />}
      {daily &&
        (daily.items.length ? (
          <div
            className={
              "recalls grid gap-5 " +
              (daily.items.length > 1 ? "lg:grid-cols-2" : "")
            }
          >
            {daily.items.map((m) => (
              <Card key={m.recall_event_id} item={m} />
            ))}
          </div>
        ) : (
          <State>
            <BookMarked className="mx-auto mb-3 text-pine" />
            <h3>{completed ? "今日回顾已完成" : "给新记忆一点时间"}</h3>
            <p className="mt-1 text-muted">
              {completed
                ? "可以换一批，或继续阅读。"
                : "新收藏先留在收件箱，沉淀几天或产生新关联后会自动重现。"}
            </p>
            <Link className="button" href="/inbox">
              查看收件箱 <ArrowRight size={15} />
            </Link>
          </State>
        ))}
    </section>
  );
}
function Preview() {
  const list = useList({
    consumption: "inbox",
    offset: 0,
    limit: 10,
    preview: true,
  });
  const check = useQuery({
    queryKey: ["memories", { limit: 1 }],
    queryFn: () => api.list(new URLSearchParams("limit=1")),
    enabled: list.data?.length === 0,
    staleTime: 5000,
  });
  return (
    <section className="space-y-4 pt-5">
      <div className="flex items-end justify-between">
        <div>
          <p className="eyebrow">Knowledge Inbox</p>
          <h2>待消化</h2>
        </div>
        <Link className="text-sm" href="/inbox">
          查看全部收件箱 →
        </Link>
      </div>
      {list.error ? (
        <State error={list.error} retry={() => list.refetch()} />
      ) : !list.data || (!list.data.length && check.isPending) ? (
        <State />
      ) : list.data.length ? (
        <div className="panel divide-rule divide-y">
          {list.data.map((m) => (
            <MemoryRow key={m.id} item={m} />
          ))}
        </div>
      ) : check.error ? (
        <State error={check.error} retry={() => check.refetch()} />
      ) : (
        <State>
          {check.data?.length === 0 ? (
            <>
              <p className="mb-3">用 Chrome 插件保存网页，或从一条闪记开始。</p>
              <FirstCaptureButton />
            </>
          ) : (
            "待消化收件箱已清空"
          )}
        </State>
      )}
    </section>
  );
}
export default function Home() {
  return (
    <>
      <Today />
      <Preview />
    </>
  );
}

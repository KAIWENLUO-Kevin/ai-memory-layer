"use client";
import Link from "next/link";
import { Search as Glass } from "lucide-react";
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, searchBody } from "@/lib/api";
import type { SearchHit, SearchRequest, Consumption } from "@/lib/types";
import {
  State,
  statuses,
  Meta,
  IntentQuote,
  Summary,
  RelatedMemoryList,
} from "@/components/Memory";
import { FeedbackBar } from "@/components/FeedbackBar";

function Snippet({ text, query }: { text: string; query: string }) {
  const terms = query
    .split(/\s+/)
    .filter(Boolean)
    .map((word) => word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  if (!terms.length) return text;
  return text
    .split(new RegExp("(" + terms.join("|") + ")", "ig"))
    .map((piece, i) => (i % 2 ? <mark key={i}>{piece}</mark> : piece));
}
function Hit({ item, query }: { item: SearchHit; query: string }) {
  return (
    <article className="row space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="mr-auto">
          <Link href={"/memories/" + item.memory_id}>{item.title}</Link>
        </h3>
        {item.match_sources.map((source) => (
          <span className="badge" key={source}>
            {source === "dense" ? "语义" : "关键词"} · {source}
          </span>
        ))}
        <small>融合分数 {item.score.toFixed(4)}</small>
      </div>
      <Meta item={item} />
      <IntentQuote value={item.user_intent} />
      <Summary value={item.ai_summary} />
      {item.matched_snippet && (
        <p className="snippet">
          <Snippet text={item.matched_snippet} query={query} />
        </p>
      )}
      <RelatedMemoryList items={item.related_memories} />
      <FeedbackBar id={item.memory_id} />
    </article>
  );
}
export default function Search() {
  const client = useQueryClient();
  const [params, set] = useState<SearchRequest | undefined>(() =>
    client.getQueryData<SearchRequest>(["lastSearch"]),
  );
  const [filters, select] = useState<Consumption[]>(
    params?.consumption_status ?? [],
  );
  const [error, fail] = useState("");
  const result = useQuery({
    queryKey: ["search", params],
    queryFn: () => api.search(params!),
    enabled: false,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
    retry: false,
  });
  function submit(data: FormData) {
    try {
      const next = searchBody({
        query: String(data.get("query")),
        consumption_status: filters,
        tags: String(data.get("tags")).split(/[,，]/),
      });
      fail("");
      client.setQueryData(["lastSearch"], next);
      set(next);
      void client
        .fetchQuery({
          queryKey: ["search", next],
          queryFn: () => api.search(next),
          retry: false,
        })
        .catch(() => {
          /* error shown by observer */
        });
    } catch (e) {
      if (e instanceof Error) fail(e.message);
    }
  }
  const data = result.data;
  return (
    <>
      <div>
        <p className="eyebrow">Ask Your Memory</p>
        <h1>搜索记忆</h1>
      </div>
      <form
        className="space-y-3"
        onSubmit={(e) => {
          e.preventDefault();
          submit(new FormData(e.currentTarget));
        }}
      >
        <div className="flex gap-2">
          <input
            type="search"
            name="query"
            autoComplete="off"
            aria-label="搜索记忆"
            required
            maxLength={500}
            defaultValue={params?.query}
            placeholder="还记得什么？输入一句话或关键词"
          />
          <button className="primary shrink-0" disabled={result.isFetching}>
            <Glass size={17} />
            搜索
          </button>
        </div>
        <div className="flex flex-wrap items-center gap-1">
          {(Object.keys(statuses) as Consumption[]).map((status) => (
            <button
              type="button"
              key={status}
              aria-pressed={filters.includes(status)}
              onClick={() =>
                select(
                  filters.includes(status)
                    ? filters.filter((s) => s !== status)
                    : [...filters, status],
                )
              }
            >
              {statuses[status]}
            </button>
          ))}
          <label className="ml-auto">
            <input
              aria-label="标签"
              name="tags"
              placeholder="标签，用逗号分隔"
              defaultValue={params?.tags?.join(",")}
            />
          </label>
        </div>
      </form>
      {error && <p role="alert">{error}</p>}
      {result.error ? (
        <State error={result.error} retry={() => result.refetch()} />
      ) : result.isFetching ? (
        <State />
      ) : data ? (
        data.total ? (
          <section>
            <p className="meta mb-3">
              「{data.query}」本次命中 {data.total} 条
            </p>
            <div className="panel divide-rule divide-y">
              {data.items.map((i) => (
                <Hit key={i.memory_id} item={i} query={data.query} />
              ))}
            </div>
          </section>
        ) : (
          <State>没有匹配的记忆，请换用关键词或检查筛选条件。</State>
        )
      ) : (
        <p className="meta">可以试试文章中的关键词，或描述当初保存它的原因。</p>
      )}
    </>
  );
}

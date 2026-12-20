"use client";
import { useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { MemoryRow, State, statuses } from "@/components/Memory";
import QuickCaptureModal from "@/components/QuickCaptureModal";
import { useList, type Filters } from "@/lib/lists";

export default function Inbox() {
  const [filters, set] = useState<Filters>({
    limit: 20,
    offset: 0,
    consumption: "inbox",
  });
  const { limit, offset, consumption, processing } = filters;
  const list = useList(filters);
  return (
    <>
      <div>
        <p className="eyebrow">Knowledge Inbox</p>
        <h1>收件箱</h1>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-1">
          {Object.entries({ ...statuses, all: "全部" }).map(([key, text]) => (
            <button
              key={key}
              aria-pressed={(consumption ?? "all") === key}
              onClick={() =>
                set({
                  ...filters,
                  offset: 0,
                  consumption:
                    key === "all" ? undefined : (key as Filters["consumption"]),
                })
              }
            >
              {text}
            </button>
          ))}
        </div>
        <label>
          处理状态{" "}
          <select
            value={processing ?? ""}
            onChange={(e) =>
              set({
                ...filters,
                offset: 0,
                processing: (e.target.value ||
                  undefined) as Filters["processing"],
              })
            }
          >
            <option value="">全部</option>
            <option value="busy">处理中</option>
            <option value="ready">已就绪</option>
            <option value="failed">失败</option>
          </select>
        </label>
      </div>
      {list.error ? (
        <State error={list.error} retry={() => list.refetch()} />
      ) : !list.data ? (
        <State />
      ) : list.data.length ? (
        <section className="panel divide-rule divide-y">
          {list.data.slice(0, limit).map((item) => (
            <MemoryRow key={item.id} item={item} />
          ))}
        </section>
      ) : (
        <State>
          {processing || offset || (consumption && consumption !== "inbox") ? (
            "当前筛选无结果"
          ) : (
            <>
              <p className="mb-3">
                {consumption ? "待消化收件箱已清空" : "还没有记忆"}，可以用
                Chrome 插件收藏网页。
              </p>
              <QuickCaptureModal first />
            </>
          )}
        </State>
      )}
      <div className="flex items-center justify-center gap-4">
        <button
          disabled={!offset}
          onClick={() => set({ ...filters, offset: offset - limit })}
        >
          <ChevronLeft size={16} />
          上一页
        </button>
        <small>第 {1 + offset / limit} 页</small>
        <button
          disabled={(list.data?.length ?? 0) <= limit || offset >= 100000}
          onClick={() => set({ ...filters, offset: offset + limit })}
        >
          下一页
          <ChevronRight size={16} />
        </button>
      </div>
    </>
  );
}

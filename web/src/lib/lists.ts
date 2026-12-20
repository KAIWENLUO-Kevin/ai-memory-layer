import { useEffect, useRef } from "react";
import { useQuery, type UseQueryResult } from "@tanstack/react-query";
import { api } from "./api";
import type { Consumption, MemoryView, Processing } from "./types";

export interface Filters {
  consumption?: Consumption;
  processing?: "busy" | "ready" | "failed";
  offset: number;
  limit: number;
  preview?: boolean;
}
export const busy = (item: MemoryView) =>
  ["pending", "processing"].includes(item.processing_status);
export async function loadPage({
  consumption,
  processing,
  offset,
  limit,
  preview,
}: Filters) {
  function fetchPage(
    status: Processing | undefined,
    start: number,
    size: number,
  ) {
    const params = new URLSearchParams({ limit: String(size) });
    if (start) params.set("offset", String(start));
    if (consumption) params.set("consumption_status", consumption);
    if (status) params.set("processing_status", status);
    return api.list(params);
  }
  if (processing !== "busy")
    return fetchPage(processing, offset, preview ? limit : limit + 1);
  // Each stream may contribute the whole prefix. Preserve Postgres timestamp
  // precision and UUID tie-breaks before applying the combined offset.
  const needed = offset + limit + 1;
  async function prefix(status: Processing) {
    const rows: MemoryView[] = [];
    while (rows.length < needed) {
      const size = Math.min(100, needed - rows.length);
      const batch = await fetchPage(status, rows.length, size);
      rows.push(...batch);
      if (batch.length < size) break;
    }
    return rows;
  }
  const groups = await Promise.all([prefix("pending"), prefix("processing")]);
  const merged = [...new Map(groups.flat().map((m) => [m.id, m])).values()];
  const stamp = (m: MemoryView) => {
    const [sec, frac = ""] = m.created_at
      .replace(/(Z|\+00:00)$/, "")
      .split(".");
    return `${sec}.${frac.padEnd(6, "0")}`;
  };
  const descending = (a: string, b: string) => (b > a ? 1 : b < a ? -1 : 0);
  return merged
    .sort((a, b) => descending(stamp(a), stamp(b)) || descending(a.id, b.id))
    .slice(offset, needed);
}

export function usePoll(
  key: string,
  active: boolean,
  { dataUpdatedAt, refetch, isError, isFetching }: UseQueryResult,
) {
  const remaining = useRef({ key, count: 0 });
  useEffect(() => {
    if (!active || key !== remaining.current.key)
      remaining.current = { key, count: 0 };
    if (!active || isError || isFetching || remaining.current.count >= 20)
      return;
    const timer = setTimeout(() => {
      if (document.visibilityState === "visible") {
        remaining.current.count++;
        void refetch({ cancelRefetch: false });
      }
    }, 3000);
    return () => clearTimeout(timer);
  }, [key, active, isError, isFetching, dataUpdatedAt, refetch]);
}

export function useList(filters: Filters) {
  const result = useQuery({
    queryKey: ["memories", filters],
    queryFn: () => loadPage(filters),
    staleTime: 5000,
    refetchOnWindowFocus: "always",
  });
  const { refetch } = result;
  useEffect(() => {
    // Chrome focus can return inside staleTime, including from a different window.
    const refresh = () => {
      if (document.visibilityState === "visible")
        void refetch({ cancelRefetch: false });
    };
    window.addEventListener("focus", refresh);
    return () => window.removeEventListener("focus", refresh);
  }, [refetch]);
  usePoll(JSON.stringify(filters), !!result.data?.some(busy), result);
  return result;
}

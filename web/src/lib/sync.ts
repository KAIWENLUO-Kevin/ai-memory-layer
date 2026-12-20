import type { QueryClient, QueryKey } from "@tanstack/react-query";
import type {
  Daily,
  FeedbackResponse,
  MemoryDetail,
  SearchRequest,
  SearchResponse,
} from "./types";

export function verifyMemory(client: QueryClient, id: string) {
  void client.invalidateQueries({ queryKey: ["memory", id] });
  void client.invalidateQueries({ queryKey: ["memories"] });
}
// A request started before the feedback commit may still publish an older
// snapshot. Patch that response as well, without another embedding or LLM call.
function patchResults<T>(
  client: QueryClient,
  prefix: QueryKey,
  update: (data: T, key: QueryKey) => T | undefined,
) {
  for (const entry of client.getQueryCache().findAll({ queryKey: prefix })) {
    const patch = () => {
      client.setQueryData<T>(entry.queryKey, (old) =>
        old ? update(old, entry.queryKey) : undefined,
      );
    };
    patch();
    if (entry.state.fetchStatus === "fetching")
      void entry.promise?.then(patch, () => {
        /* failed requests publish no data */
      });
  }
}

export function applyFeedback(client: QueryClient, result: FeedbackResponse) {
  const {
    memory_id: id,
    consumption_status,
    next_review_at,
    resurface_score,
    last_interacted_at,
    action,
  } = result;
  client.setQueryData<MemoryDetail>(
    ["memory", id],
    (old) =>
      old && {
        ...old,
        consumption_status,
        next_review_at,
        resurface_score,
        last_interacted_at,
      },
  );
  patchResults<Daily>(client, ["recall", "daily"], (old) => {
    if (!old.items.some((item) => item.memory_id === id)) return;
    const items = old.items.flatMap((item) => {
      if (item.memory_id !== id) return [item];
      if (
        item.consumption_status === "done" ||
        ["done", "archive", "snooze"].includes(action)
      )
        return [];
      return [
        { ...item, consumption_status, next_review_at, score: resurface_score },
      ];
    });
    return {
      ...old,
      items,
      total: items.length,
      completed: items.length === 0,
    };
  });
  patchResults<SearchResponse>(client, ["search"], (old, key) => {
    if (!old.items.some((hit) => hit.memory_id === id)) return;
    const filter = (key[1] as SearchRequest)?.consumption_status;
    const items = old.items.flatMap((hit) => {
      if (hit.memory_id !== id) return [hit];
      return filter?.length && !filter.includes(consumption_status)
        ? []
        : [{ ...hit, consumption_status }];
    });
    return { ...old, items, total: items.length };
  });
  verifyMemory(client, id);
}

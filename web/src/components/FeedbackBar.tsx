"use client";
import {
  useIsMutating,
  useMutation,
  useQueryClient,
} from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Archive, BookOpen, Check, Clock3, ThumbsDown } from "lucide-react";
import type { FeedbackRequest } from "@/lib/types";
import { api } from "@/lib/api";
import { applyFeedback, verifyMemory } from "@/lib/sync";

const actions = [
  ["open", "打开学习", BookOpen],
  ["snooze", "推迟", Clock3],
  ["done", "已消化", Check],
  ["not_useful", "这次没用", ThumbsDown],
  ["archive", "归档", Archive],
] as const;
const messages = {
  open: "已记录阅读",
  done: "已消化，进入 30 天冷却期",
  archive: "已归档",
  not_useful: "已记录负反馈（下次刷新将降权）",
  snooze: "已推迟",
};
export function FeedbackBar({ id, eventId }: { id: string; eventId?: string }) {
  const [choose, setChoose] = useState(false);
  const client = useQueryClient(),
    router = useRouter();
  const mutationKey = ["feedback", id];
  const locked = useIsMutating({ mutationKey }) > 0;
  const mutation = useMutation({
    mutationKey,
    retry: false,
    mutationFn: (data: FeedbackRequest) =>
      api.feedback(id, { ...data, recall_event_id: eventId }),
    onSuccess: (result) => {
      applyFeedback(client, result);
      if (result.action === "open") router.push("/memories/" + id);
    },
    onError: () => verifyMemory(client, id),
  });
  function send(data: FeedbackRequest) {
    if (client.isMutating({ mutationKey })) return;
    setChoose(false);
    mutation.mutate(data);
  }
  return (
    <div>
      <div className="feedback flex flex-wrap gap-1">
        {actions.map(([action, title, Icon]) => (
          <button
            key={action}
            disabled={locked}
            aria-expanded={action === "snooze" ? choose : undefined}
            onClick={() =>
              action === "snooze" ? setChoose(!choose) : send({ action })
            }
          >
            <Icon size={15} />
            {title}
          </button>
        ))}
      </div>
      {choose && (
        <form
          className="feedback flex flex-wrap items-center"
          onSubmit={(e) => {
            e.preventDefault();
            send({
              action: "snooze",
              snooze_days: Number(new FormData(e.currentTarget).get("days")),
            });
          }}
        >
          {[3, 7, 14].map((days) => (
            <button
              key={days}
              type="button"
              disabled={locked}
              onClick={() => send({ action: "snooze", snooze_days: days })}
            >
              {days} 天
            </button>
          ))}
          <input
            aria-label="自定义天数"
            type="number"
            min={1}
            max={365}
            required
            name="days"
            placeholder="天数"
            style={{ width: "6rem" }}
          />
          <button disabled={locked}>确定</button>
        </form>
      )}
      {mutation.data && (
        <small role="status">{messages[mutation.data.action]}</small>
      )}
      {mutation.error && <small role="alert">{mutation.error.message}</small>}
    </div>
  );
}

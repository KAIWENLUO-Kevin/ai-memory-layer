"use client";
import QuickCaptureModal from "./QuickCaptureModal";
import {
  QueryClient,
  QueryClientProvider,
  useQuery,
} from "@tanstack/react-query";
import { createContext, useContext, useState } from "react";
import { Layers2, Inbox, Plus, Search, Sun } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { api } from "@/lib/api";

const OpenCapture = createContext<(() => void) | undefined>(undefined);

export function FirstCaptureButton() {
  const open = useContext(OpenCapture);
  return (
    <button className="primary" onClick={open}>
      <Plus size={17} />
      立即录入第一条记忆
    </button>
  );
}

function Health() {
  const health = useQuery({
    queryKey: ["health"],
    queryFn: api.health,
    staleTime: 30000,
    refetchOnWindowFocus: true,
    refetchInterval: 30000,
  });
  return (
    <span className="badge">
      <span
        style={{
          color: health.isError
            ? "var(--status-error)"
            : "var(--status-success)",
        }}
      >
        ●
      </span>
      {health.isPending ? "连接中" : health.isError ? "离线" : "本地在线"}
    </span>
  );
}
export default function Shell({ children }: { children: React.ReactNode }) {
  const [client] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          // Loopback stays reachable offline. Never queue feedback for reconnect.
          queries: { retry: false, networkMode: "always" },
          mutations: { retry: false, networkMode: "always" },
        },
      }),
  );
  const path = usePathname();
  const [captureOpen, setCaptureOpen] = useState(false);
  const openCapture = () => setCaptureOpen(true);
  return (
    <QueryClientProvider client={client}>
      <header className="border-b border-rule">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-3 px-5 py-4 sm:gap-6">
          <Link
            className="brand mr-auto flex items-center gap-2 text-2xl"
            href="/"
          >
            <Layers2 size={29} />
            拾忆
          </Link>
          <nav className="order-last flex w-full justify-between sm:order-none sm:mr-auto sm:w-auto">
            {(
              [
                ["/", "今日", Sun],
                ["/inbox", "收件箱", Inbox],
                ["/search", "搜索", Search],
              ] as const
            ).map(([url, title, Icon]) => (
              <Link
                href={url}
                key={url}
                aria-current={path === url ? "page" : undefined}
              >
                <Icon size={17} />
                {title}
              </Link>
            ))}
          </nav>
          <button className="primary" onClick={openCapture}>
            <Plus size={17} />
            快速录入
          </button>
          <Health />
        </div>
      </header>
      <main className="mx-auto max-w-6xl space-y-7 px-5 pt-10 pb-24 sm:pt-14">
        <OpenCapture.Provider value={openCapture}>
          {children}
        </OpenCapture.Provider>
      </main>
      <QuickCaptureModal
        opened={captureOpen}
        onClose={() => setCaptureOpen(false)}
      />
    </QueryClientProvider>
  );
}

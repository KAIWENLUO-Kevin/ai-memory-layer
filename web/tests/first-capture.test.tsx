import { it, expect, vi, beforeEach } from "vitest";
import { render, fireEvent, screen, within } from "@testing-library/react";
import Shell from "@/components/Shell";
import Home from "@/app/page";
import Inbox from "@/app/inbox/page";
import { response } from "./ui";

beforeEach(() => {
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function () {
    this.open = false;
    this.dispatchEvent(new Event("close"));
  };
});

it.each([
  { route: "/", Page: Home, entry: "立即录入第一条记忆" },
  { route: "/inbox", Page: Inbox, entry: "立即录入第一条记忆" },
  { route: "/", Page: Home, entry: "快速录入" },
])(
  "keeps the $entry dialog after the first list refresh on $route",
  async ({ Page, entry }) => {
    const id = "f33a1383-6bdd-4e19-b896-94b7c0e8554e";
    const row = {
      id,
      title: "第一条新记忆",
      created_at: "2026-01-01T12:00:00Z",
      processing_status: "pending",
      consumption_status: "inbox",
      tags: [],
    };
    let saved = false;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        const path = new URL(url).pathname;
        if (path.endsWith("/health")) return response({ status: "ok" });
        if (path.endsWith("/recall/daily"))
          return response({
            items: [],
            total: 0,
            cached: false,
            generated_at: row.created_at,
          });
        if (path.endsWith("/memories")) return response(saved ? [row] : []);
        if (path.endsWith("/captures")) {
          saved = true;
          return response({ memory_id: id, deduplicated: false }, 202);
        }
        throw new Error("unexpected endpoint");
      }),
    );
    render(
      <Shell>
        <Page />
      </Shell>,
    );
    await screen.findByText("立即录入第一条记忆");
    expect(screen.queryAllByRole("article")).toHaveLength(0);
    fireEvent.click(screen.getByText(entry));
    const dialog = screen.getByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText(/正文/), {
      target: { value: "第一条正文" },
    });
    fireEvent.click(within(dialog).getByText("保存"));

    expect(await screen.findByText(row.title)).toBeVisible();
    expect(screen.getAllByRole("article")).toHaveLength(1);
    expect(screen.queryByText("立即录入第一条记忆")).toBeNull();
    expect(dialog).toBeInTheDocument();
    expect(dialog).toHaveAttribute("open");
    expect(within(dialog).getByText("已入队，正在后台处理。")).toBeVisible();
    expect(
      within(dialog).getByRole("link", { name: "查看详情" }),
    ).toHaveAttribute("href", "/memories/" + id);
    fireEvent.click(within(dialog).getByRole("button", { name: "关闭" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    fireEvent.click(screen.getByText("快速录入"));
    expect(
      within(screen.getByRole("dialog")).getByLabelText(/正文/),
    ).toHaveValue("");
    expect(screen.getByText("保存")).toBeEnabled();
  },
);

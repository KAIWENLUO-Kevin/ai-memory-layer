import { it, vi, expect, beforeEach } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { response } from "./ui";
import Shell from "@/components/Shell";
import { api } from "@/lib/api";
beforeEach(() => {
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function () {
    this.open = false;
  };
  vi.spyOn(api, "health").mockResolvedValue({ status: "ok" });
  render(<Shell>{null}</Shell>);
  fireEvent.click(screen.getByText("快速录入"));
});
it.each(["web_note", "web_url", "file_import"])(
  "sends %s",
  async (source_type) => {
    const fetcher = vi
      .fn()
      .mockResolvedValue(
        response({ memory_id: "abc", deduplicated: false }, 202),
      );
    vi.stubGlobal("fetch", fetcher);
    if (source_type === "web_url") {
      fireEvent.click(screen.getByText("网页链接"));
      fireEvent.change(screen.getByLabelText("网页地址"), {
        target: { value: "https://test.com/" },
      });
    }
    if (source_type === "file_import") {
      fireEvent.click(screen.getByText("导入文件"));
      fireEvent.change(screen.getByLabelText(/选择文件/), {
        target: { files: [new File(["正文"], "笔记.md")] },
      });
      await screen.findByDisplayValue("笔记");
    } else
      fireEvent.change(screen.getByLabelText(/正文/), {
        target: { value: "正文" },
      });
    fireEvent.change(screen.getByLabelText(/保存意图/), {
      target: { value: "  原样  " },
    });
    fireEvent.click(screen.getByText("保存"));
    expect(await screen.findByText("查看详情")).toHaveAttribute(
      "href",
      "/memories/abc",
    );
    expect(JSON.parse(fetcher.mock.calls[0][1].body)).toMatchObject({
      source_type,
      raw_content: "正文",
      user_intent: "  原样  ",
    });
  },
);
it.each(["", "原意图"])(
  "dedup makes no claims for original intent %s",
  async (original) => {
    const db = { intent: original };
    vi.stubGlobal(
      "fetch",
      vi.fn(async (_, init) => {
        db.intent ||= JSON.parse(init.body).user_intent;
        return response({ memory_id: "abc", deduplicated: true });
      }),
    );
    fireEvent.change(screen.getByLabelText(/正文/), {
      target: { value: "正文" },
    });
    fireEvent.change(screen.getByLabelText(/保存意图/), {
      target: { value: "补充" },
    });
    fireEvent.click(screen.getByText("保存"));
    expect(await screen.findByText(/已有的保存意图不会被覆盖/)).toBeVisible();
    expect(db.intent).toBe(original || "补充");
  },
);

it.each([
  ["empty.md", ""],
  ["large.txt", "a".repeat(500001)],
  ["binary.txt", "abc\0"],
])("rejects invalid file %s before capture", async (name, text) => {
  const fetcher = vi.fn();
  vi.stubGlobal("fetch", fetcher);
  fireEvent.click(screen.getByText("导入文件"));
  fireEvent.change(screen.getByLabelText(/选择文件/), {
    target: { files: [new File([text], name)] },
  });
  expect(await screen.findByRole("alert")).toBeVisible();
  expect(screen.getByText("保存")).toBeDisabled();
  expect(fetcher).not.toHaveBeenCalled();
});

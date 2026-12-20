import "./globals.css";
import Shell from "@/components/Shell";
export const metadata = {
  title: "拾忆 · Memory Layer",
  description: "记录当初的心意，重读值得记住的内容。",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="zh-CN">
      <body className="bg-paper text-ink">
        <Shell>{children}</Shell>
      </body>
    </html>
  );
}

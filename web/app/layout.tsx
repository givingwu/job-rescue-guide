import "./style.css";
export const metadata = { title: "失业自救指南 · 重新出发" };
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="zh-CN">
      <body>{children}</body>
    </html>
  );
}

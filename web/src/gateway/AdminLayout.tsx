import type { ReactNode } from "react";
import { Logo, currentAccount, signOut } from "./Logo";

const LINKS = [
  { href: "/admin", label: "Dashboard" },
  { href: "/admin/run", label: "Chi tiết kiểm định" },
  { href: "/admin/public-kg", label: "KG công khai" },
  { href: "/admin/policy", label: "Chính sách" },
];

export default function AdminLayout({ current, children }: { current: string; children: ReactNode }) {
  const account = currentAccount("admin");
  return (
    <div className="gw">
      <div className="gw-admin">
        <nav className="gw-side" aria-label="Cổng quản trị">
          <span className="gw-brand"><Logo />Gateway · Admin</span>
          {LINKS.map((link) => (
            <a key={link.href} href={link.href} aria-current={current === link.href ? "page" : undefined}>{link.label}</a>
          ))}
          <a href="/admin#ngoai-le">Ngoại lệ <span className="gw-badge">1</span></a>
          <a href="/admin#nhat-ky">Nhật ký</a>
          <span style={{ flex: 1, minHeight: 24 }} />
          <a href="/paper">Cổng bài báo</a>
          <a href="/login" onClick={signOut}>Đăng xuất · {account.name}</a>
        </nav>
        <main className="gw-main">{children}</main>
      </div>
    </div>
  );
}

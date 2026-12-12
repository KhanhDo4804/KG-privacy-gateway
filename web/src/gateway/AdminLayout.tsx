import { useEffect, useState, type ReactNode } from "react";
import { ApiError, logout, me } from "./api";
import { Logo, saveAccount, signOut, type Account } from "./Logo";

const LINKS = [
  { href: "/admin", label: "Dashboard" },
  { href: "/admin/run", label: "Chi tiết kiểm định" },
  { href: "/admin/log", label: "Nhật ký" },
  { href: "/admin/public-kg", label: "KG công khai" },
  { href: "/admin/policy", label: "Chính sách" },
];

/** Khung cổng admin. Vai trò lấy từ phiên trên máy chủ: chưa đăng nhập về /login, tài khoản user về /user. */
export default function AdminLayout({ current, children }: { current: string; children: ReactNode }) {
  const [account, setAccount] = useState<Account | null>(null);

  useEffect(() => {
    let live = true;
    me().then((value) => {
      if (!live) return;
      if (value.role !== "admin") { window.location.assign("/user"); return; }
      setAccount(value);
      saveAccount(value);
    }).catch((error) => {
      if (live && error instanceof ApiError && error.status === 401) window.location.assign("/login");
    });
    return () => { live = false; };
  }, []);

  const signOutNow = async (event: React.MouseEvent) => {
    event.preventDefault();
    try { await logout(); } catch { /* vẫn rời trang */ }
    signOut();
    window.location.assign("/login");
  };

  return (
    <div className="gw">
      <div className="gw-admin">
        <nav className="gw-side" aria-label="Cổng quản trị">
          <span className="gw-brand"><Logo />Gateway · Admin</span>
          {LINKS.map((link) => (
            <a key={link.href} href={link.href} aria-current={current === link.href ? "page" : undefined}>{link.label}</a>
          ))}
          <span style={{ flex: 1, minHeight: 24 }} />
          <a href="/paper">Cổng bài báo</a>
          <a href="/login" onClick={signOutNow}>Đăng xuất{account ? ` · ${account.name}` : ""}</a>
        </nav>
        <main className="gw-main">{children}</main>
      </div>
    </div>
  );
}

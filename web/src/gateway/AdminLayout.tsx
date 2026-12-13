import { useEffect, useState, type ReactNode } from "react";
import { BookOpen, ClipboardCheck, FileClock, History, LayoutDashboard, LogOut, Menu, Network, SlidersHorizontal, Users, X } from "lucide-react";
import { ApiError, logout, me } from "./api";
import { initials, Logo, saveAccount, signOut, type Account } from "./Logo";

const LINKS = [
  { href: "/admin", label: "Tổng quan", icon: LayoutDashboard },
  { href: "/admin/run", label: "Chi tiết kiểm định", icon: ClipboardCheck },
  { href: "/admin/policy-request", label: "Yêu cầu chính sách", icon: FileClock },
  { href: "/admin/accounts", label: "Quản lý tài khoản", icon: Users },
  { href: "/admin/log", label: "Nhật ký", icon: History },
  { href: "/admin/public-kg", label: "KG công khai", icon: Network },
  { href: "/admin/policy", label: "Chính sách", icon: SlidersHorizontal },
];

/** Khung cổng admin. Vai trò lấy từ phiên trên máy chủ: chưa đăng nhập về /login, tài khoản user về /user. */
export default function AdminLayout({ current, children }: { current: string; children: ReactNode }) {
  const [account, setAccount] = useState<Account | null>(null);
  const [menuOpen, setMenuOpen] = useState(false);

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
    <div className="gw gw-admin-theme">
      <div className="gw-admin">
        <aside className="gw-side">
          <div className="gw-side-header">
            <a className="gw-admin-brand" href="/admin">
              <Logo size={36} />
              <span><strong>Gateway</strong><small>Cổng quản trị</small></span>
            </a>
            <button type="button" className="gw-side-toggle" aria-label={menuOpen ? "Đóng menu" : "Mở menu"}
              aria-controls="gw-admin-menu" aria-expanded={menuOpen} onClick={() => setMenuOpen((open) => !open)}>
              {menuOpen ? <X size={20} aria-hidden="true" /> : <Menu size={20} aria-hidden="true" />}
            </button>
          </div>
          <div id="gw-admin-menu" className="gw-side-body" data-open={menuOpen}>
            <nav className="gw-side-nav" aria-label="Cổng quản trị">
              {LINKS.map(({ href, label, icon: Icon }) => (
                <a key={href} className="gw-side-link" href={href} aria-current={current === href ? "page" : undefined}
                  onClick={() => setMenuOpen(false)}>
                  <Icon size={18} aria-hidden="true" />{label}
                </a>
              ))}
            </nav>
            <div className="gw-side-footer">
              <a className="gw-side-link" href="/paper"><BookOpen size={18} aria-hidden="true" />Cổng bài báo</a>
              <div className="gw-side-account">
                {account && (
                  <div className="gw-side-user">
                    <span className="gw-avatar" aria-hidden="true">{initials(account)}</span>
                    <span title={account.name}>{account.name}</span>
                  </div>
                )}
                <a className="gw-side-signout" href="/login" onClick={signOutNow} aria-label="Đăng xuất" title="Đăng xuất">
                  <LogOut size={18} aria-hidden="true" />
                </a>
              </div>
            </div>
          </div>
        </aside>
        <main className="gw-main">{children}</main>
      </div>
    </div>
  );
}

export function Logo({ size = 28 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 36 36" aria-hidden="true">
      <rect x="1" y="1" width="34" height="34" rx="9" fill="#0F766E" />
      <circle cx="12" cy="13" r="3.2" fill="#CCFBF1" />
      <circle cx="24" cy="13" r="3.2" fill="#CCFBF1" />
      <circle cx="18" cy="24" r="3.2" fill="#CCFBF1" />
      <path d="M12 13L24 13M12 13L18 24M24 13L18 24" stroke="#CCFBF1" strokeWidth="1.6" />
    </svg>
  );
}

export interface Account { email: string; name: string; dept: string; role: "user" | "admin" }

const KEY = "gateway.account";

/** Tài khoản trình diễn. Bản thật sẽ hỏi API đăng nhập. */
export function accountFor(email: string): Account {
  const clean = email.trim().toLowerCase();
  if (clean.startsWith("hoa") || clean.startsWith("admin")) {
    return { email: clean, name: "Hoa Nguyễn", dept: "Bảo vệ dữ liệu", role: "admin" };
  }
  return { email: clean, name: "Lan Trần", dept: "Phòng CNTT", role: "user" };
}

export function saveAccount(account: Account) {
  try { sessionStorage.setItem(KEY, JSON.stringify(account)); } catch { /* trình duyệt chặn lưu tạm */ }
}

export function currentAccount(fallback: Account["role"]): Account {
  try {
    const raw = sessionStorage.getItem(KEY);
    if (raw) {
      const parsed = JSON.parse(raw) as Account;
      if (parsed.role === fallback) return parsed;
    }
  } catch { /* dùng tài khoản mặc định */ }
  return accountFor(fallback === "admin" ? "hoa.nguyen@minhhoa.test" : "lan.tran@minhhoa.test");
}

export function signOut() {
  try { sessionStorage.removeItem(KEY); } catch { /* không có gì để xóa */ }
}

export const initials = (name: string) =>
  name.split(" ").filter(Boolean).slice(-2).map((part) => part[0]).join("").toUpperCase();

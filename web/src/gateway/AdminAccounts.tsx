import { useEffect, useRef, useState, type FormEvent } from "react";
import { ClipboardCheck, Pencil, UserPlus, Users } from "lucide-react";
import { ApiError, adminAccounts, adminRuns, createEmployee, updateEmployee, type ManagedAccount, type RunSummary } from "./api";
import AdminLayout from "./AdminLayout";
import AdminRunTable from "./AdminRunTable";

const errorText = (error: unknown, fallback: string) => error instanceof ApiError ? error.message : fallback;

function EmployeeForm({ account, onSave, onCancel }: {
  account?: ManagedAccount; onSave: (account: ManagedAccount) => void; onCancel: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const save = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const field = (name: string) => String(data.get(name) ?? "");
    setBusy(true);
    setError("");
    try {
      const saved = account
        ? await updateEmployee(account.email, field("name"), field("dept"), data.has("active"), field("password"))
        : await createEmployee(field("email").trim(), field("name"), field("dept"), field("password"));
      onSave(saved);
    } catch (failure) {
      setError(errorText(failure, "Không lưu được tài khoản."));
    } finally {
      setBusy(false);
    }
  };
  return (
    <section className="gw-card" aria-labelledby="gw-employee-form-title">
      <h2 className="gw-h2" id="gw-employee-form-title">{account ? `Sửa tài khoản ${account.email}` : "Thêm tài khoản nhân viên"}</h2>
      <form onSubmit={save}>
        <fieldset className="gw-account-form gw-stack" disabled={busy}>
          <div className="gw-grid gw-grid-2">
            {!account && <label className="gw-field">Tên đăng nhập
              <input className="gw-input" name="email" autoComplete="off" required minLength={3} maxLength={120} />
            </label>}
            <label className="gw-field">Tên hiển thị
              <input className="gw-input" name="name" required maxLength={120} defaultValue={account?.name} />
            </label>
            <label className="gw-field">Phòng ban
              <input className="gw-input" name="dept" maxLength={120} defaultValue={account?.dept} />
            </label>
            <label className="gw-field">{account ? "Mật khẩu mới" : "Mật khẩu"}
              <input className="gw-input" name="password" type="password" autoComplete="new-password" required={!account} minLength={8} maxLength={200} />
              <span className="gw-small">{account ? "Để trống nếu giữ mật khẩu hiện tại. Mật khẩu mới cần ít nhất 8 ký tự." : "Ít nhất 8 ký tự."}</span>
            </label>
          </div>
          {account && <label className="gw-row">
            <input type="checkbox" name="active" defaultChecked={account.active} /> Cho phép đăng nhập
          </label>}
          {error && <p role="alert" className="gw-banner bad">{error}</p>}
          <div className="gw-row">
            <button type="submit" className="gw-btn">{busy ? "Đang lưu…" : "Lưu tài khoản"}</button>
            <button type="button" className="gw-btn-sec" onClick={onCancel}>Hủy</button>
          </div>
        </fieldset>
      </form>
    </section>
  );
}

function EmployeeRuns({ account }: { account: ManagedAccount }) {
  const [runs, setRuns] = useState<RunSummary[] | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let live = true;
    adminRuns(account.email).then((data) => { if (live) setRuns(data.runs); })
      .catch((failure) => { if (live) setError(errorText(failure, "Không tải được các lần kiểm định.")); });
    return () => { live = false; };
  }, [account.email]);
  return (
    <section className="gw-card" aria-labelledby="gw-account-runs-title">
      <h2 id="gw-account-runs-title" className="gw-h2">Các lần kiểm định của {account.name}</h2>
      {error && <p role="alert" className="gw-banner bad">{error}</p>}
      {!error && !runs && <p role="status" className="gw-muted">Đang tải các lần kiểm định…</p>}
      {runs && (runs.length ? <AdminRunTable runs={runs} showAccount={false} /> : <p className="gw-muted">Tài khoản này chưa có lần kiểm định nào.</p>)}
    </section>
  );
}

export default function AdminAccounts() {
  const [data, setData] = useState<{ accounts: ManagedAccount[]; editable: boolean } | null>(null);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState("");
  const [form, setForm] = useState<{ account?: ManagedAccount } | null>(null);
  const details = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let live = true;
    adminAccounts().then((value) => { if (live) setData(value); })
      .catch((failure) => { if (live) setError(errorText(failure, "Không tải được danh sách tài khoản.")); });
    return () => { live = false; };
  }, []);
  useEffect(() => { if (selected) details.current?.scrollIntoView?.({ block: "nearest" }); }, [selected]);

  const search = query.trim().toLocaleLowerCase("vi");
  const visible = data?.accounts.filter(({ name, email, dept }) =>
    [name, email, dept].some((value) => value.toLocaleLowerCase("vi").includes(search)));
  const account = data?.accounts.find((item) => item.email === selected);
  const saved = (updated: ManagedAccount) => {
    setData((current) => current && {
      ...current,
      accounts: [...current.accounts.filter((item) => item.email !== updated.email), updated]
        .sort((a, b) => a.email.localeCompare(b.email)),
    });
    setMessage(form?.account ? "Đã lưu thay đổi." : "Đã thêm tài khoản nhân viên.");
    setForm(null);
  };
  const openForm = (employee?: ManagedAccount) => { setMessage(""); setForm({ account: employee }); };
  return (
    <AdminLayout current="/admin/accounts">
      <div className="gw-admin-heading"><h1 className="gw-h1">Quản lý tài khoản</h1></div>
      {error && <p role="alert" className="gw-banner bad">{error}</p>}
      {message && <p role="status" className="gw-banner ok">{message}</p>}
      {!data && !error && <p role="status" className="gw-muted">Đang tải tài khoản…</p>}
      {data && (
        <>
          {form && <EmployeeForm key={form.account?.email ?? "new"} account={form.account} onSave={saved} onCancel={() => setForm(null)} />}
          <section className="gw-card" aria-labelledby="gw-accounts-title">
            <div className="gw-panel-head">
              <h2 id="gw-accounts-title" className="gw-h2"><Users size={18} aria-hidden="true" /> Danh sách tài khoản</h2>
              {data.editable && <button className="gw-btn gw-btn-sm" type="button" disabled={!!form} onClick={() => openForm()}>
                <UserPlus size={16} aria-hidden="true" /> Thêm nhân viên
              </button>}
            </div>
            {!data.editable && <p className="gw-small">Cần kết nối PostgreSQL để thêm hoặc chỉnh sửa tài khoản.</p>}
            <label className="gw-field gw-account-search">Tìm tài khoản
              <input className="gw-input" type="search" placeholder="Tên, tên đăng nhập hoặc phòng ban"
                value={query} onChange={(event) => setQuery(event.target.value)} />
            </label>
            {visible?.length ? <div className="gw-table-wrap gw-account-list">
              <table className="gw-table" aria-labelledby="gw-accounts-title">
                <thead><tr>
                  <th scope="col">Tài khoản</th><th scope="col">Phòng ban</th><th scope="col">Vai trò</th>
                  <th scope="col">Trạng thái</th><th scope="col">Thao tác</th>
                </tr></thead>
                <tbody>
                  {visible.map((item) => (
                    <tr key={item.email} data-selected={selected === item.email}>
                      <th scope="row">{item.name}<span className="gw-small gw-account-login">{item.email}</span></th>
                      <td>{item.dept || "—"}</td><td>{item.role === "admin" ? "Quản trị viên" : "Nhân viên"}</td>
                      <td><span className={item.active ? "gw-chip ok" : "gw-chip neutral"}>{item.active ? "Đang hoạt động" : "Đã khóa"}</span></td>
                      <td><div className="gw-row">
                        <button type="button" className="gw-btn-sec gw-btn-sm" aria-label={`Xem kiểm định của ${item.name}`}
                          aria-pressed={selected === item.email} onClick={() => setSelected(item.email)}>
                          <ClipboardCheck size={16} aria-hidden="true" /> Xem kiểm định
                        </button>
                        {data.editable && item.role === "user" && (
                          <button type="button" className="gw-btn-sec gw-btn-sm" aria-label={`Sửa tài khoản ${item.email}`}
                            disabled={!!form} onClick={() => openForm(item)}>
                            <Pencil size={15} aria-hidden="true" /> Sửa
                          </button>
                        )}
                      </div></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div> : <p className="gw-muted">Không tìm thấy tài khoản.</p>}
          </section>
          <div ref={details}>{account && <EmployeeRuns key={account.email} account={account} />}</div>
        </>
      )}
    </AdminLayout>
  );
}

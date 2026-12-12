import { useState, type FormEvent } from "react";
import { Logo, accountFor, saveAccount } from "./Logo";

export default function Login() {
  const [email, setEmail] = useState("lan.tran@minhhoa.test");
  const [password, setPassword] = useState("matkhau-demo");
  const [error, setError] = useState("");

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!email.trim() || !password) {
      setError("Nhập email và mật khẩu.");
      return;
    }
    const account = accountFor(email);
    saveAccount(account);
    window.location.assign(account.role === "admin" ? "/admin" : "/user");
  };

  return (
    <div className="gw">
      <div className="gw-login">
        <div className="gw-login-box">
          <div className="gw-brand"><Logo size={34} />Gateway</div>
          <div className="gw-card" style={{ padding: 32, gap: 24 }}>
            <div className="gw-stack" style={{ gap: 6 }}>
              <h1 className="gw-h1">Đăng nhập</h1>
              <p className="gw-muted">Quyền của tài khoản quyết định cổng bạn được vào.</p>
            </div>
            <form className="gw-stack" onSubmit={submit} noValidate>
              <div className="gw-field">
                <label htmlFor="gw-email">Email công việc</label>
                <input id="gw-email" className="gw-input" type="email" autoComplete="username" value={email}
                  onChange={(event) => { setEmail(event.target.value); setError(""); }} />
              </div>
              <div className="gw-field">
                <label htmlFor="gw-password">Mật khẩu</label>
                <input id="gw-password" className="gw-input" type="password" autoComplete="current-password" value={password}
                  onChange={(event) => { setPassword(event.target.value); setError(""); }} />
              </div>
              {error && <p className="gw-error" role="alert">{error}</p>}
              <button type="submit" className="gw-btn" style={{ height: 48 }}>Đăng nhập</button>
            </form>
          </div>
        </div>
      </div>
    </div>
  );
}

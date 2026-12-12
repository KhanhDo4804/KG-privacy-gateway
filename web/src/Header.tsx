import { Database, GitFork } from "lucide-react";

/** Thanh đầu trang của cổng bài báo. */
export default function Header() {
  return (
    <header>
      <a className="brand" href="/paper"><span className="brand-icon"><GitFork size={23} /></span>Gateway</a>
      <i />
      <nav className="flows" aria-label="Luồng trình diễn">
        <a href="/paper" aria-current="page">Luồng bài báo</a>
        <a href="/login">Đăng nhập Gateway</a>
      </nav>
      <div className="dataset"><Database size={15} /> FB15k-237</div>
    </header>
  );
}

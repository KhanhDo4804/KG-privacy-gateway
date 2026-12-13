import type { ComponentType } from "react";
import App from "../App";
import AdminAccounts from "./AdminAccounts";
import AdminDashboard from "./AdminDashboard";
import AdminLog from "./AdminLog";
import AdminPolicy from "./AdminPolicy";
import AdminPolicyRequest from "./AdminPolicyRequest";
import AdminPublicKG from "./AdminPublicKG";
import AdminRun from "./AdminRun";
import Login from "./Login";
import UserPortal from "./UserPortal";
import "./gateway.css";

const PAGES: Record<string, ComponentType> = {
  "/": Login,
  "/login": Login,
  "/user": UserPortal,
  "/admin": AdminDashboard,
  "/admin/run": AdminRun,
  "/admin/accounts": AdminAccounts,
  "/admin/log": AdminLog,
  "/admin/public-kg": AdminPublicKG,
  "/admin/policy": AdminPolicy,
  "/admin/policy-request": AdminPolicyRequest,
};

/** Định tuyến theo đường dẫn. Các đường dẫn khác (/paper, ...) vẫn do App cũ xử lý. */
export default function Root() {
  const path = window.location.pathname.replace(/\/+$/, "") || "/";
  const Page = PAGES[path];
  return Page ? <Page /> : <App />;
}

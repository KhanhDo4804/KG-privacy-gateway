import { ChevronDown, ClipboardCheck, LayoutDashboard, Network, Shield, ShieldAlert } from "lucide-react";

export const sourceOverviewId = "tong-quan-du-lieu";
export const sourceTriplesPage = { id: "source-triples", label: "Dựng triple nguồn", href: "/company?view=source-triples" } as const;
export const auditoringPages = [
  { id: "auditoring", label: "Dữ liệu che 2 khóa", title: "Auditoring · Dữ liệu che 2 khóa", href: "/company?view=auditoring" },
  { id: "auditoring-full", label: "Dữ liệu che hết", title: "Auditoring · Dữ liệu che hết", href: "/company?view=auditoring-full" },
] as const;
/** The two-key audit keeps its address. */
export const auditoringPage = auditoringPages[0];

export const anonymizationModes = [
  { id: "two-key", label: "Masking 2 khóa" },
  { id: "masked", label: "Masking hết" },
] as const;

export const overMaskingModes = [
  { id: "over-masking-two-key", label: "Dữ liệu 2 khóa" },
  { id: "over-masking-full", label: "Dữ liệu che hết" },
] as const;

type DatasetPage = "overview" | typeof sourceTriplesPage.id | (typeof auditoringPages)[number]["id"]
  | (typeof anonymizationModes)[number]["id"] | (typeof overMaskingModes)[number]["id"];

export default function DatasetNavigation({ page = "overview" }: { page?: DatasetPage }) {
  return (
    <nav className="source-menu" aria-label="Các mục dữ liệu công ty">
      <a href={page === "overview" ? `#${sourceOverviewId}` : "/company"} aria-current={page === "overview" ? "location" : undefined}>
        <LayoutDashboard size={18} aria-hidden="true" /> Tổng quan dữ liệu
      </a>
      <a href={sourceTriplesPage.href} aria-current={page === sourceTriplesPage.id ? "page" : undefined}>
        <Network size={18} aria-hidden="true" /> {sourceTriplesPage.label}
      </a>
      <details open={anonymizationModes.some(({ id }) => id === page)}>
        <summary>
          <Shield size={16} aria-hidden="true" /> <span>Masking dữ liệu</span> <ChevronDown size={14} aria-hidden="true" />
        </summary>
        <ul className="source-submenu">
          {anonymizationModes.map(({ id, label }) => <li key={id}>
            <a href={`/company?dataset=${id}`} aria-current={page === id ? "page" : undefined}>{label}</a>
          </li>)}
        </ul>
      </details>
      <details open={overMaskingModes.some(({ id }) => id === page)}>
        <summary>
          <ShieldAlert size={16} aria-hidden="true" /> <span>Over-masking</span> <ChevronDown size={14} aria-hidden="true" />
        </summary>
        <ul className="source-submenu">
          {overMaskingModes.map(({ id, label }) => <li key={id}>
            <a href={`/company?view=${id}`} aria-current={page === id ? "page" : undefined}>{label}</a>
          </li>)}
        </ul>
      </details>
      <details open={auditoringPages.some(({ id }) => id === page)}>
        <summary>
          <ClipboardCheck size={16} aria-hidden="true" /> <span>Auditoring</span> <ChevronDown size={14} aria-hidden="true" />
        </summary>
        <ul className="source-submenu">
          {auditoringPages.map(({ id, label, href }) => <li key={id}>
            <a href={href} aria-current={page === id ? "page" : undefined}>{label}</a>
          </li>)}
        </ul>
      </details>
    </nav>
  );
}

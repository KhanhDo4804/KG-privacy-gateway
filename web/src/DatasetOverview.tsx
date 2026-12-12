import type { ReactNode } from "react";
import { Building2, ChevronDown, Database, FileQuestion, GitFork, Globe2, Layers3, LockKeyhole, Network, Users, type LucideIcon } from "lucide-react";
import { count, queryLabels, relationLabel } from "./companyModel";
import { dealExposureLabels, type DealSummary } from "./dealModel";
import "./datasetOverview.css";

export type DatasetScope = { regular: string[]; sensitive: string[] };
type Metric = { label: string; value: number | undefined; icon: LucideIcon };

function Overview({ tone, name, seed, description, purpose, recipient, metrics, children }: {
  tone: "company" | "deal"; name: string; seed: number; description: string; purpose: string; recipient: string;
  metrics: Metric[]; children: ReactNode;
}) {
  return (
    <div className={`dataset-overview dataset-overview--${tone}`}>
      <section className="overview-hero" aria-label={name}>
        <div className="overview-intro">
          <p className="overview-source"><Database size={15} aria-hidden="true" /> Bộ dữ liệu mô phỏng <span>·</span> Seed {seed}</p>
          <h2>{name}</h2>
          <p>{description}</p>
        </div>
        <dl className="overview-context">
          <div><dt>Mục đích sử dụng</dt><dd>{purpose || "Chưa khai báo"}</dd></div>
          <div><dt>Bên nhận dữ liệu</dt><dd>{recipient || "Chưa khai báo"}</dd></div>
        </dl>
      </section>
      <dl className="overview-metrics" aria-label="Quy mô bản nháp">
        {metrics.map(({ label, value, icon: Icon }) => (
          <div key={label} className="overview-metric">
            <dt><Icon size={18} aria-hidden="true" /><span>{label}</span></dt>
            <dd>{count(value)}</dd>
          </div>
        ))}
      </dl>
      {children}
    </div>
  );
}

function FieldList({ fields }: { fields: string[] }) {
  return <ul className="overview-fields">{fields.map((key) => <li key={key}>{relationLabel(key)}</li>)}</ul>;
}

function FieldGroup({ title, fields, examples, icon: Icon, sensitive = false }: {
  title: string; fields: string[]; examples?: string[]; icon: LucideIcon; sensitive?: boolean;
}) {
  const shown = examples ? examples.filter((key) => fields.includes(key)) : fields;
  const remaining = fields.filter((key) => !shown.includes(key));
  return (
    <div className={`overview-field-group${sensitive ? " overview-field-group--sensitive" : ""}`}>
      <div className="overview-field-title">
        <Icon size={19} aria-hidden="true" />
        <h4>{title}</h4>
        <span>{count(fields.length)} loại quan hệ</span>
      </div>
      <FieldList fields={shown} />
      {remaining.length > 0 && <details className="overview-details">
        <summary>Xem thêm {count(remaining.length)} loại quan hệ</summary>
        <FieldList fields={remaining} />
      </details>}
    </div>
  );
}

const personnelExamples = ["belongs_to_department", "works_at_branch", "works_on_project", "has_job_title", "has_skill"];

export function CompanyDatasetOverview({ seed, subjects, nodes, triples, scope, purpose, recipient }: {
  seed: number; subjects: number; nodes?: number; triples?: number; scope: DatasetScope; purpose: string; recipient: string;
}) {
  return (
    <Overview tone="company" name="Dữ liệu nhân sự Minh Hòa" seed={seed} purpose={purpose} recipient={recipient}
      description="Bản nháp đồ thị nhân sự do quy trình gán nhãn tạo ra, chuẩn bị kiểm toán trước khi chia sẻ."
      metrics={[
        { label: "Nhân viên", value: subjects, icon: Users },
        { label: "Node trong bản nháp", value: nodes, icon: Network },
        { label: "Cạnh trong bản nháp", value: triples, icon: GitFork },
      ]}>
      <section className="overview-schema">
        <div className="overview-section-heading">
          <h3>Cấu trúc hai khóa</h3>
          <p>Theo quy ước gán nhãn, quan hệ công việc gắn với node tên, quan hệ nhạy cảm gắn với mã ANO_.</p>
        </div>
        <div className="overview-schema-grid">
          <FieldGroup title="Node mang tên" icon={Building2} fields={scope.regular} examples={personnelExamples} />
          <FieldGroup title="Mã đã masking ANO_" icon={LockKeyhole} fields={scope.sensitive} sensitive />
        </div>
      </section>
    </Overview>
  );
}

export function DealDatasetOverview({ summary, purpose, recipient }: { summary: DealSummary; purpose: string; recipient: string }) {
  const exposure = summary.main_exposure;
  return (
    <Overview tone="deal" name="Dữ liệu thẩm định nhân sự" seed={summary.seed} purpose={purpose} recipient={recipient}
      description={`Bản nháp mức ${summary.level} dùng cho thẩm định M&A. Tên nhân viên được thay bằng mã ANO_.`}
      metrics={[
        { label: "Nhân viên đã che tên", value: summary.release_counts.subjects, icon: Users },
        { label: "Cạnh trong bản gửi", value: summary.release_counts.triples, icon: GitFork },
        { label: "Truy vấn thẩm định", value: summary.queries.length, icon: FileQuestion },
      ]}>
      <section className="overview-schema">
        <div className="overview-section-heading"><h3>Phạm vi bản gửi {summary.level}</h3></div>
        <div className="overview-schema-grid">
          <FieldGroup title="Quan hệ nhân sự" icon={Layers3} fields={summary.scope.regular} />
          <FieldGroup title="Quan hệ nhạy cảm" icon={LockKeyhole} fields={summary.scope.sensitive} sensitive />
        </div>
      </section>
      <div className="overview-support">
        <div className="overview-reference">
          <Globe2 size={23} aria-hidden="true" />
          <div><strong>Nguồn đối chiếu của bên mua</strong><p>Hồ sơ nghề nghiệp, trang đội ngũ và các nguồn công khai khác</p></div>
          <div><strong>{count(summary.public_profiles[exposure])} hồ sơ</strong><p>{dealExposureLabels[exposure].split(" · ")[0]} · mức đối chiếu chính</p></div>
        </div>
        <details className="overview-details overview-queries">
          <summary><FileQuestion size={17} aria-hidden="true" /> Câu hỏi của bên mua <ChevronDown size={15} aria-hidden="true" /></summary>
          <ul>{summary.queries.map((key) => <li key={key}>{queryLabels[key] ?? key}</li>)}</ul>
        </details>
      </div>
    </Overview>
  );
}

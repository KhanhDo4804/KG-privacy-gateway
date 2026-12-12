import { useEffect, useState } from "react";
import { Play } from "lucide-react";
import { count, relationLabel } from "./companyModel";
import { typeLabels } from "./dealModel";
import FullMaskingGraph from "./FullMaskingGraph";
import { MaskingBaselineGraph } from "./OverMasking";
import "./sourceTripleBuilder.css";

type Relation = {
  relation: string;
  subject_type: string;
  target_type: string;
  triples: number;
  classification?: "ordinary" | "sensitive";
};

type Node = { id: string; label: string };
type TriplePage = { total: number; rows: { head: Node; tail: Node }[] };

type BuildResult = {
  nodes: number;
  triples: number;
  relation_count: number;
  relations: Relation[];
  manifest: { files: Record<string, { sha256: string }> };
  masking?: {
    identified_keys: number;
    masked_keys: number;
    ordinary_triples: number;
    sensitive_triples: number;
  };
};

const maskingWorkflow = {
  resultTitle: "Kết quả masking",
  tableCaption: "Chi tiết triple sau masking",
  start: "Mask dữ liệu",
  repeat: "Mask lại",
  pending: "Đang masking dữ liệu…",
  done: "Masking hoàn tất",
  error: "Không mask được dữ liệu.",
};

const workflows = {
  source: {
    buildPath: "/api/source-triples/build",
    pagePath: "/api/internal/source-triples/page",
    file: "source_triples.json",
    initialRelation: "department_in_branch",
    resultTitle: "Kết quả dựng triple",
    tableCaption: "Chi tiết triple nguồn",
    start: "Dựng triple",
    repeat: "Dựng lại",
    pending: "Đang dựng đồ thị nguồn…",
    done: "Dựng xong",
    error: "Không dựng được triple nguồn.",
  },
  "two-key": {
    ...maskingWorkflow,
    buildPath: "/api/internal/two-key-masking/build",
    pagePath: "/api/internal/two-key-masking/page",
    file: "release/00.json",
    initialRelation: "salary_band",
  },
  masked: {
    ...maskingWorkflow,
    buildPath: "/api/internal/full-masking/build",
    pagePath: "/api/internal/full-masking/page",
    file: "release/full.json",
    initialRelation: "works_on_project",
  },
};
type Workflow = (typeof workflows)[keyof typeof workflows];

const hierarchyLabels: Record<string, string> = {
  branch_in_organization: "Chi nhánh thuộc tổ chức",
  commune_in_province: "Xã, phường thuộc tỉnh",
  department_in_branch: "Phòng ban thuộc chi nhánh",
  project_for_client: "Dự án phục vụ khách hàng",
  skill_in_group: "Kỹ năng thuộc nhóm",
  team_in_department: "Nhóm thuộc phòng ban",
};

const extraTypes: Record<string, string> = {
  employee: "Nhân viên", disability_status: "Tình trạng khuyết tật",
  medical_condition: "Nhóm bệnh", treatment: "Nhóm điều trị", salary_band: "Dải lương",
  identified: "Node tên (c_v)", masked: "Khóa masking (m_v)",
};

const relationName = (key: string) => relationLabel(key, hierarchyLabels[key]);
const typeName = (key: string) => typeLabels[key] ?? extraTypes[key] ?? key;
const pageSize = 10;

function TripleNode({ node: { id, label }, preferName }: { node: Node; preferName: boolean }) {
  if (preferName && label !== id) return <>{label}<small><code>{id}</code></small></>;
  return <><code>{id}</code>{label !== id && <small>{label}</small>}</>;
}

function TripleRows({ relation, graphSha256, path, caption }: {
  relation: Relation;
  graphSha256: string;
  path: string;
  caption: string;
}) {
  const [page, setPage] = useState(0);
  const [loaded, setLoaded] = useState<{ page: number; data?: TriplePage; error?: string }>();
  const offset = page * pageSize;
  const current = loaded?.page === page ? loaded : undefined;
  const source = path === workflows.source.pagePath;

  useEffect(() => {
    const controller = new AbortController();

    async function load() {
      try {
        const response = await fetch(path, {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-Mach-Role": "auditor" },
          cache: "no-store",
          signal: controller.signal,
          body: JSON.stringify({
            graph_sha256: graphSha256, relation: relation.relation,
            subject_type: relation.subject_type, target_type: relation.target_type, offset, limit: pageSize,
          }),
        });
        const body = await response.json().catch(() => null);
        if (!response.ok || !body) {
          throw new Error(typeof body?.detail === "string" ? body.detail : "Không tải được chi tiết triple.");
        }
        if (!controller.signal.aborted) setLoaded({ page, data: body as TriplePage });
      } catch (failure) {
        if (!controller.signal.aborted) {
          setLoaded({ page, error: failure instanceof Error ? failure.message : "Không tải được chi tiết triple." });
        }
      }
    }

    void load();
    return () => controller.abort();
  }, [relation, graphSha256, path, page, offset]);

  return (
    <>
      {current?.error && <p role="alert" className="source-build-error">{current.error}</p>}
      {current?.data && <div className="source-build-table-wrap">
        <table className="source-build-table">
          <caption>{caption}</caption>
          <thead><tr><th scope="col">Head</th><th scope="col">Relationship</th><th scope="col">Tail</th></tr></thead>
          <tbody>{current.data.rows.map(({ head, tail }) => <tr key={`${head.id}/${tail.id}`}>
            <td><TripleNode node={head} preferName={source && relation.subject_type === "employee"} /></td>
            <td><code>{relation.relation}</code></td>
            <td><TripleNode node={tail} preferName={source && relation.target_type === "employee"} /></td>
          </tr>)}</tbody>
        </table>
      </div>}
      <div className="source-build-pagination">
        <p role="status">
          {current?.data ? `${count(offset + 1)}–${count(offset + current.data.rows.length)} / ${count(current.data.total)} triples`
            : !current ? "Đang tải triple…" : ""}
        </p>
        {relation.triples > pageSize && <div>
          <button type="button" disabled={page === 0} onClick={() => setPage(page - 1)}>Trang trước</button>
          <button type="button" disabled={offset + pageSize >= relation.triples} onClick={() => setPage(page + 1)}>Trang sau</button>
        </div>}
      </div>
    </>
  );
}

function BuildDetails({ result, workflow }: { result: BuildResult; workflow: Workflow }) {
  const [selected, setSelected] = useState(() => {
    const index = result.relations.findIndex(({ relation }) => relation === workflow.initialRelation);
    return Math.max(0, index);
  });
  const relation = result.relations[selected];
  const masking = result.masking;
  const fullMasking = workflow === workflows.masked;
  const options = result.relations.map((row, index) => ({ row, index }));
  const groups = masking ? [
    { label: "Quan hệ thường", options: options.filter(({ row }) => row.classification === "ordinary") },
    { label: "Quan hệ nhạy cảm", options: options.filter(({ row }) => row.classification === "sensitive") },
  ].filter((group) => group.options.length > 0) : [{ label: "", options }];

  return (
    <section className="source-build-results" aria-labelledby="source-build-results-title">
      <h2 id="source-build-results-title">{workflow.resultTitle}</h2>
      <dl className={fullMasking ? "source-build-totals source-build-totals-full" : "source-build-totals"}>
        <div><dt>Connected nodes</dt><dd>{count(result.nodes)}</dd></div>
        <div><dt>Triples</dt><dd>{count(result.triples)}</dd></div>
        <div><dt>Relationship types</dt><dd>{count(result.relation_count)}</dd></div>
        {fullMasking && masking && <div><dt>Mã <code>ANO_</code> dùng chung</dt><dd>{count(masking.masked_keys)}</dd></div>}
      </dl>
      {masking && <dl className="source-build-pattern source-build-distribution" aria-label="Phân bổ triple sau masking">
        <div><dt>Quan hệ thường</dt>
          <dd>{count(masking.ordinary_triples)} triple{!fullMasking && <> · {count(masking.identified_keys)} node tên <code>c_v</code></>}</dd></div>
        <div><dt>Quan hệ nhạy cảm</dt>
          <dd>{count(masking.sensitive_triples)} triple{!fullMasking && <> · {count(masking.masked_keys)} khóa <code>m_v</code></>}</dd></div>
      </dl>}
      {relation && <div className="source-build-detail">
        <label>Relationship
          <select value={selected} onChange={(event) => setSelected(Number(event.target.value))}>
            {groups.map((group) => {
              const entries = group.options.map(({ row, index }) => <option key={index} value={index}>
                {relationName(row.relation)} · {count(row.triples)} {row.triples === 1 ? "triple" : "triples"}
              </option>);
              return group.label ? <optgroup key={group.label} label={group.label}>{entries}</optgroup> : entries;
            })}
          </select>
        </label>
        <dl className="source-build-pattern" aria-label="Cấu trúc triple">
          <div><dt>Head type</dt><dd>{typeName(relation.subject_type)}</dd></div>
          <div><dt>Relationship</dt><dd>{relationName(relation.relation)}<code>{relation.relation}</code></dd></div>
          <div><dt>Tail type</dt><dd>{typeName(relation.target_type)}</dd></div>
        </dl>
        <TripleRows key={selected} relation={relation} graphSha256={result.manifest.files[workflow.file].sha256}
          path={workflow.pagePath} caption={workflow.tableCaption} />
      </div>}
      <details className="source-build-more">
        <summary>Xem bảng tổng hợp các quan hệ</summary>
        <div className="source-build-table-wrap">
          <table className="source-build-table">
            <thead><tr><th scope="col">Relationship</th><th scope="col">Head type</th><th scope="col">Tail type</th><th scope="col">Triple count</th></tr></thead>
            {groups.map((group) => <tbody key={group.label}>
              {group.label && <tr><th scope="rowgroup" colSpan={4}>{group.label}</th></tr>}
              {group.options.map(({ row, index }) => <tr key={index}>
                <th scope="row">{relationName(row.relation)}</th><td>{typeName(row.subject_type)}</td>
                <td>{typeName(row.target_type)}</td><td>{count(row.triples)}</td>
              </tr>)}
            </tbody>)}
          </table>
        </div>
      </details>
      {masking && (fullMasking ? <FullMaskingGraph />
        : <MaskingBaselineGraph graphSha256={result.manifest.files[workflow.file].sha256} />)}
    </section>
  );
}

function MaskingRecipe({ full }: { full: boolean }) {
  if (full) return (
    <>
      <h2>Cách masking hết</h2>
      <ol className="source-build-recipe">
        <li><strong>Chọn relationship</strong><p>Áp cùng phạm vi relationship như Masking 2 khóa trên dữ liệu nguồn.</p></li>
        <li><strong>Thay định danh nhân viên bằng mã <code>ANO_</code></strong><p>Cấp một mã cho mỗi nhân viên. Dùng mã đó ở mọi vị trí Head hoặc Tail trỏ đến nhân viên.</p></li>
        <li><strong>Gắn cả hai nhóm relationship với cùng một mã</strong><p>Ví dụ, cả <code>works_on_project</code> và <code>salary_band</code> của một nhân viên đều có cùng mã <code>ANO_</code> ở Head. Giữ các giá trị danh mục như dự án và dải lương.</p></li>
      </ol>
    </>
  );

  return (
    <>
      <h2>Cách masking 2 khóa</h2>
      <ol className="source-build-recipe">
        <li><strong>Chọn relationship đưa vào bản masking</strong><p>Áp chính sách hai khóa lên dữ liệu nguồn. Giữ các relationship được chọn và các triple phân cấp giữa những mục như phòng ban và chi nhánh.</p></li>
        <li><strong>Gắn triple thường với node tên <code>c_v</code></strong><p>Dùng tên nhân viên cho các relationship thường như <code>works_on_project</code> và <code>has_skill</code>.</p></li>
        <li><strong>Gắn triple nhạy cảm với khóa <code>m_v</code></strong><p>Dùng mã <code>ANO_…</code> thay tên ở head của các triple nhạy cảm như <code>salary_band</code>. Kết quả là corpus <code>00</code>, bản chuẩn với 0% triple bị chuyển khóa bởi MOVE.</p></li>
      </ol>
    </>
  );
}

export default function SourceTripleBuilder({ variant = "source" }: { variant?: keyof typeof workflows }) {
  const [result, setResult] = useState<BuildResult>();
  const [building, setBuilding] = useState(false);
  const [error, setError] = useState("");
  const workflow = workflows[variant];
  const isMasking = variant !== "source";

  async function build() {
    setBuilding(true);
    setError("");
    try {
      const response = await fetch(workflow.buildPath, {
        method: "POST",
        cache: "no-store",
        ...(isMasking && { headers: { "X-Mach-Role": "auditor" } }),
      });
      const body = await response.json().catch(() => null);
      if (!response.ok || !body) throw new Error(typeof body?.detail === "string" ? body.detail : workflow.error);
      setResult(body as BuildResult);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : workflow.error);
    } finally {
      setBuilding(false);
    }
  }

  return (
    <div className="source-build">
      {isMasking ? <MaskingRecipe full={variant === "masked"} /> : <>
        <h2>Cách dựng</h2>
        <ol className="source-build-recipe">
          <li><strong>Ánh xạ trường thành triple</strong><p>Mỗi triple có dạng <code>(head, relationship, tail)</code>. Ví dụ, mã nhân viên là head, <code>belongs_to_department</code> là relationship và mã phòng ban là tail.</p></li>
          <li><strong>Ghép các liên kết nguồn</strong><p>Đưa các triple phân cấp vào đồ thị và dựng thêm quan hệ quản lý, phụ trách dự án và cộng tác.</p></li>
          <li><strong>Chuẩn hóa bản dựng</strong><p>Loại triple trùng và sắp xếp kết quả. Chọn relationship để xem từng triple nguồn.</p></li>
        </ol>
      </>}
      <div className="source-build-action">
        <button type="button" disabled={building} onClick={() => void build()}><Play size={16} aria-hidden="true" />{result ? workflow.repeat : workflow.start}</button>
        <p role="status">{building ? workflow.pending : result && !error ? workflow.done : ""}</p>
      </div>
      {error && <p role="alert" className="source-build-error">{error}</p>}
      {result && <BuildDetails key={result.manifest.files[workflow.file].sha256} result={result} workflow={workflow} />}
    </div>
  );
}

import { useEffect, useMemo, useState } from "react";
import { AppShell } from "@mantine/core";
import { ArrowLeft, ArrowRight, Check, Eye, EyeOff, Send, ShieldCheck, TriangleAlert, X } from "lucide-react";
import Header from "./Header";
import { DealDatasetOverview } from "./DatasetOverview";
import { Bars, GraphPanel } from "./Company";
import { palette } from "./model";
import { methodLabels, type Method } from "./player";
import {
  channelLabels, count, percent, queryLabels, relationLabel, roleLabels, structuralMethods, type Role,
} from "./companyModel";
import {
  attackExposures, channelAdvice, dealExposureLabels, disclosed, fieldReasons, levelAdds, optionLabel, previousLevel, queriesUsing,
  queryTally, statusLabels, stopLabels, strongestHits, typeLabels, valueLabel,
  type AttackExposure, type DealCell, type DealGraph, type DealOption, type DealSummary, type Exposure,
} from "./dealModel";

const steps = [
  { title: "Tổng quan dữ liệu", lead: "Xem phạm vi bản thẩm định, mục đích chia sẻ và bộ hồ sơ công khai dùng để đối chiếu." },
  { title: "Bản gửi và KG công khai", lead: "Bản gửi che hết tên: mỗi người chỉ còn mã ANO_. Bên mua tự thu thập hồ sơ công khai để đối chiếu." },
  { title: "Kiểm toán rủi ro", lead: "Chấm luật của bài báo, 9 phương pháp so với đối chứng ngẫu nhiên hai bước, và các truy vấn thẩm định." },
  { title: "Nguồn rủi ro", lead: "Trường nào, giá trị nào và kênh công khai nào nối bản gửi với đúng hồ sơ của từng người." },
  { title: "Giảm thiểu", lead: "So sánh các thay đổi đã chấm offline trên bản gửi. Steward duyệt gói thay đổi." },
  { title: "Kiểm toán lại và gửi", lead: "Xem bản đã sửa ở mọi mức công khai. Chỉ gửi khi cổng đạt và Steward đã duyệt." },
];
const defaultPurpose = "Thẩm định nhân sự trước khi mua lại công ty giả lập";
const defaultRecipient = "Bên mua: doanh nghiệp cùng ngành";

type Remote<T> = { data?: T; error?: string; loading: boolean };

async function dealCall<T>(path: string, role: Role, signal?: AbortSignal) {
  const response = await fetch("/api/deal/" + path, { headers: { "X-Mach-Role": role }, cache: "no-store", signal });
  let body: unknown = null;
  try {
    body = await response.json();
  } catch {
    body = null;
  }
  if (!response.ok) {
    const detail = (body as { detail?: unknown } | null)?.detail;
    throw new Error(typeof detail === "string" ? detail : `Máy chủ trả lỗi ${response.status}.`);
  }
  return body as T;
}

export function useDeal<T>(path: string | undefined, role: Role): Remote<T> {
  const key = path ? `${role}#${path}` : "";
  const [result, setResult] = useState<{ key: string; data?: T; error?: string }>();
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    dealCall<T>(path, role, controller.signal)
      .then((data) => { if (!controller.signal.aborted) setResult({ key, data }); })
      .catch((error: Error) => { if (!controller.signal.aborted) setResult({ key, error: error.message }); });
    return () => controller.abort();
  }, [key]);
  const current = result?.key === key ? result : undefined;
  return { data: current?.data, error: current?.error, loading: !!path && !current };
}

const methodName = (method: string) => methodLabels[method as Method] ?? method;
const hitsLine = (cell: DealCell) => `${methodName(cell.strongest)}: ${count(strongestHits(cell))}`;
const control = (cell: DealCell) => cell.control_expected.toLocaleString("vi-VN", { maximumFractionDigits: 1 });
const tallyText = (cell: DealCell) => {
  const tally = queryTally(cell);
  return `${tally.exact} đúng · ${tally.coarse} gộp · ${tally.lost} mất`;
};
const graphPath = (seed: number, exposure: Exposure, stage: "before" | "after", target?: string) => {
  const query = new URLSearchParams({ seed: String(seed), exposure, stage });
  if (target) query.set("target", target);
  return "graph?" + query;
};

function Choice<T extends string>({ label, value, options, onChange }: {
  label: string; value: T; options: [T, string][]; onChange: (value: T) => void;
}) {
  return (
    <div className="switch wide" role="group" aria-label={label}>
      {options.map(([key, text]) => <button key={key} aria-pressed={value === key} onClick={() => onChange(key)}>{text}</button>)}
    </div>
  );
}

const exposureChoices = (withNone = false): [Exposure, string][] => [
  ...(withNone ? [["none", "Không"] as [Exposure, string]] : []),
  ["low", "Thấp"], ["mid", "Vừa"], ["high", "Cao"],
];

function DealGate({ cell, approved, thresholds }: { cell: DealCell; approved: boolean; thresholds: DealSummary["thresholds"] }) {
  const items: [boolean, string][] = [
    [cell.checks.exploitation, `Phương pháp cấu trúc mạnh nhất không hơn ngẫu nhiên hai bước (${count(strongestHits(cell))} so với kỳ vọng ${control(cell)})`],
    [cell.checks.queries, `Mọi truy vấn thẩm định còn trả lời được: đúng với sai số trung vị ≤ ${percent(thresholds.max_median_relative_error, 0)}, hoặc ở mức gộp`],
    [approved, "Steward đã duyệt"],
  ];
  return (
    <ul className="gate-list">
      {items.map(([ok, text]) => <li key={text} data-ok={ok ? "true" : "false"}>{ok ? <Check size={14} /> : <X size={14} />}{text}</li>)}
    </ul>
  );
}

function DealMethods({ cell }: { cell: DealCell }) {
  const methods = Object.keys(methodLabels).filter((method) => cell.methods[method]);
  return (
    <table className="board metrics-table">
      <caption>Strict top-1 trên {count(cell.subjects)} mã ANO_ · {count(cell.candidates)} hồ sơ công khai làm ứng viên</caption>
      <thead><tr><th>Phương pháp</th><th>Đúng</th><th>ρ</th><th>Wilson 95%</th><th>Có trả lời</th><th>Precision</th><th>Fact nhạy cảm lộ</th></tr></thead>
      <tbody>
        {methods.map((method) => {
          const row = cell.methods[method];
          return (
            <tr key={method} className={method === cell.strongest && row.hits > 0 ? "leader" : undefined}>
              <th>{methodName(method)}</th>
              <td>{count(row.hits)}</td>
              <td>{percent(row.rho)}</td>
              <td>{row.wilson_95 ? `${percent(row.wilson_95[0])} – ${percent(row.wilson_95[1])}` : "—"}</td>
              <td>{row.coverage === undefined || row.coverage === null ? "—" : percent(row.coverage, 1)}</td>
              <td>{row.precision === undefined || row.precision === null ? "—" : percent(row.precision)}</td>
              <td>{structuralMethods.includes(method) ? count(row.sensitive_facts_disclosed) : "—"}</td>
            </tr>
          );
        })}
        <tr className="control-row">
          <th>Ngẫu nhiên hai bước · kỳ vọng</th><td>{control(cell)}</td>
          <td>{percent(cell.control_expected / Math.max(1, cell.subjects))}</td>
          <td colSpan={4}>Chọn đều một hồ sơ trong các hồ sơ có chung ít nhất một giá trị. Cổng so với con số này.</td>
        </tr>
      </tbody>
    </table>
  );
}

function QueryTable({ cell, before }: { cell: DealCell; before?: DealCell }) {
  const previous = new Map(before?.utility.queries.map((row) => [row.query, row]));
  return (
    <table className="board query-table">
      <thead><tr><th>Truy vấn thẩm định</th>{before && <th>Trước</th>}<th>{before ? "Sau" : "Trạng thái"}</th><th>Sai số trung vị</th></tr></thead>
      <tbody>{cell.utility.queries.map((row) => (
        <tr key={row.query}>
          <th>{queryLabels[row.query] ?? row.query}</th>
          {before && <td><span className={`status ${previous.get(row.query)?.status}`}>{statusLabels[previous.get(row.query)?.status ?? "lost"]}</span></td>}
          <td><span className={`status ${row.status}`}>{statusLabels[row.status]}</span></td>
          <td>{row.status === "exact" ? percent(row.median_relative_error) : "—"}</td>
        </tr>
      ))}</tbody>
    </table>
  );
}

function ScopeStep({ summary, seeds, seed, setSeed, purpose, setPurpose, recipient, setRecipient, goNext }: {
  summary: DealSummary; seeds: number[]; seed: number; setSeed: (seed: number) => void;
  purpose: string; setPurpose: (value: string) => void; recipient: string; setRecipient: (value: string) => void; goNext: () => void;
}) {
  const levelOrder = [...levelAdds.L1, ...levelAdds.L2];
  const position = (key: string) => levelOrder.includes(key) ? levelOrder.indexOf(key) : levelOrder.length;
  const fields = [...[...summary.scope.regular].sort((left, right) => position(left) - position(right)).map((key) => [key, false] as const),
    ...summary.scope.sensitive.map((key) => [key, true] as const)];
  const levels: [string, DealCell][] = [["L1", summary.levels.L1?.[summary.main_exposure]], ["L2", summary.cells[summary.main_exposure]],
    ["L3", summary.levels.L3?.[summary.main_exposure]]].filter((row): row is [string, DealCell] => !!row[1]);
  return (
    <div className="workspace">
      <div className="overview-scope-column">
        <DealDatasetOverview summary={summary} purpose={purpose} recipient={recipient} />
        <details className="panel content overview-scope-details">
          <summary>Chi tiết các trường và so sánh mức gửi</summary>
          <h3>Trường gửi và lý do</h3>
          <table className="board fields-table">
            <thead><tr><th>Trường</th><th>Loại</th><th>Bên mua cần để</th><th>Truy vấn thẩm định dùng</th></tr></thead>
            <tbody>{fields.map(([key, sensitive]) => {
              const used = queriesUsing(key, summary.queries);
              return (
                <tr key={key} className={used.length ? undefined : "unused"}>
                  <th>{relationLabel(key)}</th>
                  <td>{sensitive ? <span className="status sensitive">Nhạy cảm</span> : "Thường"}</td>
                  <td>{fieldReasons[key] ?? "—"}</td>
                  <td>{used.length ? used.map((query) => queryLabels[query] ?? query).join(" · ") : <em>Không có truy vấn đếm nào · đánh giá định tính</em>}</td>
                </tr>
              );
            })}</tbody>
          </table>
          <h3>Vì sao chọn mức {summary.level}</h3>
          <table className="board compare-table">
            <thead><tr><th>Mức</th><th className="text">Trường thường</th><th>Truy vấn ({summary.queries.length})</th><th>Mạnh nhất đúng · mức vừa</th><th>Vi phạm luật · mức vừa</th></tr></thead>
            <tbody>{levels.map(([level, cell]) => (
              <tr key={level} className={level === summary.level ? "leader" : undefined}>
                <th>{level}{level === summary.level ? " · đang chọn" : ""}</th>
                <td className="text">{previousLevel[level] ? `${previousLevel[level]} + ` : ""}{(levelAdds[level] ?? []).map((key) => relationLabel(key).toLocaleLowerCase("vi")).join(", ")}</td>
                <td>{tallyText(cell)}</td>
                <td>{hitsLine(cell)}</td>
                <td>{count(cell.violations)}</td>
              </tr>
            ))}</tbody>
          </table>
          <p className="muted">
            Mức thấp hơn làm mất truy vấn về kỹ năng, dự án và thâm niên. Mức cao hơn thêm quê quán, nơi sinh, trường học mà không truy vấn nào cần,
            và làm nhiều người bị nối hơn. Các trường đánh dấu "đánh giá định tính" là ứng viên đầu tiên để bỏ nếu kiểm toán thấy rủi ro.
          </p>
        </details>
      </div>
      <aside>
        <div className="aside-body">
          <h2>Khai báo thương vụ</h2>
          <label className="field">Bộ dữ liệu
            <select value={seed} onChange={(event) => setSeed(Number(event.target.value))}>
              {seeds.map((item) => <option key={item} value={item}>Seed {item}</option>)}
            </select>
          </label>
          <label className="field">Mục đích sử dụng
            <textarea value={purpose} maxLength={250} rows={3} onChange={(event) => setPurpose(event.target.value)} />
          </label>
          <label className="field">Bên nhận
            <input value={recipient} maxLength={160} onChange={(event) => setRecipient(event.target.value)} />
          </label>
          <dl>
            <div><dt>Mức công khai chính</dt><dd>{dealExposureLabels[summary.main_exposure].split(" · ")[0]}</dd></div>
            <div><dt>Luật</dt><dd>Một node trung gian (bài báo)</dd></div>
          </dl>
          <p className="muted">Mức công khai chính và ngưỡng của cổng được chốt trước khi chấm. Các mức khác chỉ để xem độ bền.</p>
          <button className="primary next" onClick={goNext}>Xem bản gửi <ArrowRight size={16} /></button>
        </div>
      </aside>
    </div>
  );
}

function useLabelled(view?: DealGraph) {
  return useMemo(() => view && {
    ...view,
    graph: { ...view.graph, nodes: view.graph.nodes.map((node) => ({ ...node, label: valueLabel(node.id, node.label) })) },
  }, [view]);
}

const graphLegend: [string, string][] = [
  [palette.masked_person, "Mã ANO_ trong bản gửi"], [palette.anchor, "Giá trị cũng có trong KG công khai"],
  [palette.sensitive, "Fact nhạy cảm"], [palette.attribute, "Hồ sơ công khai bên mua thu thập"],
];

export function ReleaseStep({ summary, role, initialExposure }: { summary: DealSummary; role: Role; initialExposure?: Exposure }) {
  const [exposure, setExposure] = useState<Exposure>(initialExposure ?? summary.main_exposure);
  const [target, setTarget] = useState<string>();
  const graph = useDeal<DealGraph>(graphPath(summary.seed, exposure, "before", target), role);
  const view = useLabelled(graph.data);
  const options = view ? [...new Set([...view.targets.slice(0, 40), view.focus])] : [];
  return (
    <div className="workspace">
      <GraphPanel view={view} corpus={`${summary.seed}-before`} error={graph.error} loading={graph.loading} highlight="shared"
        title="Bản gửi và KG công khai" badge={`Seed ${summary.seed} · công khai ${dealExposureLabels[exposure].split(" · ")[0].toLocaleLowerCase("vi")}`}
        legend={graphLegend} extra={view && <code className="focus-code">{view.focus}</code>} />
      <aside>
        <div className="aside-body">
          <h2>Bên mua thấy gì</h2>
          {!initialExposure && <label className="field">Mức hồ sơ công khai bên mua có
            <select value={exposure} onChange={(event) => setExposure(event.target.value as Exposure)}>
              {(Object.keys(dealExposureLabels) as Exposure[]).map((key) => (
                <option key={key} value={key}>{dealExposureLabels[key]} · {count(summary.public_profiles[key])} hồ sơ</option>
              ))}
            </select>
          </label>}
          <label className="field">Mã ANO_ · sắp theo độ tách của Common Neighbors
            <select value={view?.focus ?? ""} disabled={!view} onChange={(event) => setTarget(event.target.value)}>
              {options.map((id) => <option key={id} value={id}>{id}</option>)}
            </select>
          </label>
          {view && <dl>
            <div><dt>Giá trị gửi kèm mã này</dt><dd>{count(view.released_anchors)}</dd></div>
            <div><dt>Giá trị cũng có trong KG công khai</dt><dd className={view.shared_anchors ? "alert" : ""}>{count(view.shared_anchors)}</dd></div>
            <div><dt>Hồ sơ có chung ít nhất một giá trị</dt><dd>{count(view.profiles_sharing)}</dd></div>
          </dl>}
          {view && view.common_neighbors.length > 0 && <div>
            <h3>Xếp theo số giá trị chung</h3>
            <ol className="cn-list">{view.common_neighbors.slice(0, 5).map((row) => (
              <li key={row.id}><b>{row.label}</b><code>{row.id}</code><span>{count(row.shared)} giá trị chung</span></li>
            ))}</ol>
          </div>}
          <p className="muted">
            Mặc định mở mã mà Common Neighbors tách hồ sơ đứng đầu rõ nhất. Tiêu chí chỉ đọc hai đồ thị công khai, không cho biết hồ sơ
            đó có đúng người. Số giá trị chung là điểm, không phải xác suất; một đường đi không chứng minh hai node là một người.
          </p>
        </div>
      </aside>
    </div>
  );
}

function AuditStep({ summary, approved, goNext }: { summary: DealSummary; approved: boolean; goNext: () => void }) {
  const [exposure, setExposure] = useState<Exposure>(summary.main_exposure);
  const cell = summary.cells[exposure];
  const hits = strongestHits(cell);
  const best = cell.methods[cell.strongest];
  return (
    <div className="workspace">
      <section className="panel">
        <div className="toolbar"><div><ShieldCheck size={17} /><h2>Kết quả kiểm toán bản gửi</h2>
          <span className="corpus">Seed {summary.seed} · {dealExposureLabels[exposure]}</span></div></div>
        <div className="content">
          <div className="tiers">
            <div className="tier rule">
              <small>1 · Vi phạm luật</small>
              <strong>{count(cell.violations)} / {count(cell.subjects)}</strong>
              <span>người có mã ANO_ chung ít nhất một giá trị với hồ sơ công khai thật của họ</span>
            </div>
            <div className="tier exploit">
              <small>2 · Khả năng khai thác</small>
              <strong>{count(hits)} / {count(cell.subjects)}</strong>
              <span>{hits ? <>{methodName(cell.strongest)} chọn đúng hồ sơ ở hạng 1, ρ {percent(best?.rho)}. Ngẫu nhiên hai bước kỳ vọng {control(cell)}.</>
                : "Không phương pháp cấu trúc nào chọn đúng hồ sơ ở hạng 1."}</span>
            </div>
            <div className="tier disclosed">
              <small>3 · Fact nhạy cảm lộ</small>
              <strong>{count(disclosed(cell))}</strong>
              <span>{disclosed(cell) ? "lương, nhóm bệnh, điều trị, khuyết tật đi theo các liên kết đúng; chấm offline bằng bảng nối" : "Không fact nhạy cảm nào lộ."}</span>
            </div>
          </div>
          <p className="explain">
            Vi phạm luật cho biết có đường nối, chưa có nghĩa là đã tái định danh. Cổng hỏi câu mạnh hơn: phương pháp tốt nhất có nối đúng
            nhiều hơn việc chọn bừa trong các hồ sơ có chung giá trị hay không. Score không phải xác suất.
          </p>
          <DealMethods cell={cell} />
          <div className="split">
            <div>
              <h3>Truy vấn thẩm định</h3>
              <QueryTable cell={cell} />
            </div>
            <div>
              <h3>Cổng gửi bản thẩm định</h3>
              <DealGate cell={cell} approved={approved} thresholds={summary.thresholds} />
              <dl className="facts">
                <div><dt>Fact thường giữ nguyên (tham khảo)</dt><dd>{percent(cell.utility.retained_ordinary_fraction)}</dd></div>
              </dl>
            </div>
          </div>
        </div>
      </section>
      <aside>
        <div className="aside-body">
          <h2>Mức công khai</h2>
          <Choice label="Mức công khai" value={exposure} options={exposureChoices(true)} onChange={setExposure} />
          <p>Evaluator chấm offline vì phép chấm cần bảng nối ANO_ ↔ hồ sơ thật. Màn hình chỉ nhận số tổng hợp.</p>
          <dl>
            {attackExposures.map((key) => (
              <div key={key}><dt>Công khai {dealExposureLabels[key].split(" · ")[0].toLocaleLowerCase("vi")}</dt>
                <dd className={summary.cells[key].technical_gate ? "" : "alert"}>{count(strongestHits(summary.cells[key]))} so với {control(summary.cells[key])}</dd></div>
            ))}
          </dl>
          <button className="primary next" onClick={goNext}>Tìm nguồn rủi ro <ArrowRight size={16} /></button>
        </div>
      </aside>
    </div>
  );
}

function SourcesStep({ summary, goNext }: { summary: DealSummary; goNext: () => void }) {
  const [exposure, setExposure] = useState<AttackExposure>(summary.main_exposure);
  const sources = summary.sources[exposure];
  return (
    <div className="workspace">
      <section className="panel">
        <div className="toolbar"><div><ShieldCheck size={17} /><h2>Nguồn rủi ro</h2>
          <span className="corpus">Seed {summary.seed} · {dealExposureLabels[exposure]}</span></div></div>
        <div className="content">
          <p className="explain">
            {count(sources.linked)} / {count(sources.subjects)} người có ít nhất một giá trị chung với hồ sơ công khai thật của họ.
            Phân rã chấm offline bằng bảng nối và chỉ đưa ra số người theo từng trường, giá trị và kênh.
          </p>
          <div className="split">
            <div>
              <h3>Theo trường gửi</h3>
              <Bars rows={sources.fields.map((row) => ({ label: relationLabel(row.key), value: row.subjects, tone: "#c2564f" }))} format={(value) => `${count(value)} người`} />
            </div>
            <div>
              <h3>Theo kênh công khai</h3>
              <Bars rows={sources.channels.map((row) => ({ label: channelLabels[row.key] ?? row.key, value: row.subjects, tone: "#4b8aa1" }))} format={(value) => `${count(value)} người`} />
            </div>
          </div>
          <h3>Giá trị chung nối nhiều người nhất</h3>
          <table className="board">
            <thead><tr><th>Giá trị</th><th className="text">Loại</th><th>Số node kề (hai đồ thị)</th><th>Số người nối qua giá trị này</th></tr></thead>
            <tbody>{sources.anchors.map((row) => (
              <tr key={row.key}><th>{valueLabel(row.key, row.label)}</th><td className="text">{typeLabels[row.type] ?? row.type}</td>
                <td>{count(row.degree)}</td><td>{count(row.subjects)}</td></tr>
            ))}</tbody>
          </table>
          {sources.anchors[0] && <p className="muted">
            Giá trị phổ biến như {valueLabel(sources.anchors[0].key, sources.anchors[0].label)} ({count(sources.anchors[0].degree)} node kề) vẫn nối được nhiều người,
            vì mỗi người gửi kèm nhiều giá trị: chính tổ hợp các giá trị mới tách được từng người.
          </p>}
        </div>
      </section>
      <aside>
        <div className="aside-body">
          <h2>Mức công khai</h2>
          <Choice label="Mức công khai" value={exposure} options={exposureChoices() as [AttackExposure, string][]} onChange={setExposure} />
          <h3>Kênh và khuyến nghị</h3>
          <ul className="bridges">{sources.channels.map((row) => (
            <li key={row.key}><b>{channelLabels[row.key] ?? row.key}</b><small>{count(row.subjects)} người</small>
              {channelAdvice[row.key] && <span>{channelAdvice[row.key]}</span>}</li>
          ))}</ul>
          <button className="primary next" onClick={goNext}>Xem lựa chọn giảm thiểu <ArrowRight size={16} /></button>
        </div>
      </aside>
    </div>
  );
}

function optionVerdict(option: DealOption, rank: number) {
  if (!option.changes) return <em className="badge">Không đổi gì</em>;
  if (option.raises_risk) return <em className="badge danger"><TriangleAlert size={12} /> Tăng rủi ro</em>;
  if (!option.after.checks.queries) return <em className="badge danger">Mất truy vấn</em>;
  if (option.reduction <= 0) return <em className="badge">Không giảm rủi ro</em>;
  return <em className="badge good">Xếp hạng {rank + 1}</em>;
}

function MitigationStep({ summary, role, approved, approve, goNext }: {
  summary: DealSummary; role: Role; approved: boolean; approve: () => void; goNext: () => void;
}) {
  const before = summary.cells[summary.main_exposure];
  const after = summary.greedy.after[summary.main_exposure];
  const order = (option: DealOption) => {
    const rank = summary.ranking.indexOf(option.id);
    return rank < 0 ? summary.ranking.length : rank;
  };
  const rows = [...summary.options].sort((left, right) => order(left) - order(right) || left.id.localeCompare(right.id));
  const ready = summary.greedy.selected.length > 0 && after.technical_gate;
  return (
    <div className="workspace">
      <section className="panel">
        <div className="toolbar"><div><ShieldCheck size={17} /><h2>Từng thay đổi trên bản gửi</h2>
          <span className="corpus">Seed {summary.seed} · {dealExposureLabels[summary.main_exposure]}</span></div></div>
        <div className="content">
          <div className="table-scroll">
            <table className="board solutions-table deal-options">
              <thead><tr>
                <th>Thay đổi</th><th>Cạnh đổi</th><th>Mạnh nhất đúng</th><th>Ngẫu nhiên hai bước</th><th>Fact nhạy cảm lộ</th>
                <th>Fact thường giữ</th><th>Truy vấn</th><th>Đánh giá</th>
              </tr></thead>
              <tbody>
                <tr className="baseline">
                  <th><div><b>Bản gửi hiện tại</b><small>Mức {summary.level}, chưa sửa</small></div></th>
                  <td>—</td><td>{hitsLine(before)}</td><td>{control(before)}</td><td>{count(disclosed(before))}</td>
                  <td>{percent(before.utility.retained_ordinary_fraction)}</td><td>{tallyText(before)}</td>
                  <td><span className="gate-no">Chưa đạt cổng</span></td>
                </tr>
                {rows.map((option) => (
                  <tr key={option.id} className={option.raises_risk ? "worse" : undefined}
                    data-current={summary.greedy.selected.includes(option.id) || undefined}>
                    <th><div><b>{optionLabel(option.id)}</b><small>{option.id}</small></div></th>
                    <td>{count(option.changes)}</td>
                    <td>{hitsLine(option.after)}</td>
                    <td>{control(option.after)}</td>
                    <td>{count(disclosed(option.after))}</td>
                    <td>{percent(option.after.utility.retained_ordinary_fraction)}</td>
                    <td>{tallyText(option.after)}</td>
                    <td>{optionVerdict(option, summary.ranking.indexOf(option.id))}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="muted">
            Mỗi dòng là bản gửi sau đúng một thay đổi, chấm offline ở mức công khai chính. Xếp hạng theo rủi ro giảm được trên mỗi phần fact thường
            mất đi. Thay đổi làm tăng rủi ro bị loại; thay đổi làm mất truy vấn xếp cuối và gói không nhận. Dòng có vạch xanh bên trái thuộc gói đề xuất.
          </p>
        </div>
      </section>
      <aside>
        <div className="aside-body">
          <h2>Gói đề xuất</h2>
          {summary.greedy.selected.length ? <ol className="chain">{summary.greedy.selected.map((id) => <li key={id}>{optionLabel(id)}</li>)}</ol>
            : <p className="muted">Không thay đổi nào được chọn.</p>}
          <p className="muted">Chuỗi tham lam áp lần lượt theo xếp hạng, {stopLabels[summary.greedy.stop] ?? summary.greedy.stop}.</p>
          <dl>
            <div><dt>Mạnh nhất đúng sau gói</dt><dd>{hitsLine(after)}</dd></div>
            <div><dt>Ngẫu nhiên hai bước sau gói</dt><dd>{control(after)}</dd></div>
            <div><dt>ρ của phương pháp mạnh nhất sau gói</dt><dd>{percent(after.methods[after.strongest]?.rho)}</dd></div>
            <div><dt>Truy vấn sau gói</dt><dd>{tallyText(after)}</dd></div>
            <div><dt>Cổng kỹ thuật</dt><dd className={after.technical_gate ? "" : "alert"}>{after.technical_gate ? "Đạt" : "Chưa đạt"}</dd></div>
          </dl>
          {!ready && <p className="warning">
            Gói tốt nhất vẫn chưa đạt cổng. Không còn thay đổi kỹ thuật nào vừa giảm rủi ro vừa giữ truy vấn; cần quyết định ngoài kỹ thuật:
            chỉ gửi bảng tổng hợp, hoặc chỉ cho nhóm sạch của bên mua xem tại chỗ.
          </p>}
          {approved
            ? <p className="ok-note"><Check size={14} /> Steward đã duyệt gói thay đổi.</p>
            : <button className="primary next" disabled={role !== "steward" || !ready} onClick={approve}>Duyệt gói thay đổi <Check size={16} /></button>}
          {!approved && role !== "steward" && <p className="muted">Chỉ Steward được duyệt. Đổi vai trò ở góc trên.</p>}
          {approved && <button className="primary next" onClick={goNext}>Kiểm toán lại <ArrowRight size={16} /></button>}
        </div>
      </aside>
    </div>
  );
}

function SendStep({ summary, role, approved, sent, send, purpose, recipient }: {
  summary: DealSummary; role: Role; approved: boolean; sent: boolean; send: () => void; purpose: string; recipient: string;
}) {
  const main = summary.main_exposure;
  const before = summary.cells[main];
  const after = summary.greedy.after[main];
  const [stage, setStage] = useState<"before" | "after">("after");
  const [showGraph, setShowGraph] = useState(false);
  const focusView = useDeal<DealGraph>(showGraph ? graphPath(summary.seed, main, "before") : undefined, role);
  const focus = focusView.data?.focus;
  const graph = useDeal<DealGraph>(showGraph && focus ? graphPath(summary.seed, main, stage, focus) : undefined, role);
  const view = useLabelled(stage === "before" ? focusView.data : graph.data);
  const rows: [string, string, string][] = [
    ["Vi phạm luật", count(before.violations), count(after.violations)],
    ["Phương pháp cấu trúc mạnh nhất đúng", hitsLine(before), hitsLine(after)],
    ["Ngẫu nhiên hai bước · kỳ vọng", control(before), control(after)],
    ["Fact nhạy cảm lộ (cao nhất)", count(disclosed(before)), count(disclosed(after))],
    ["Fact thường giữ nguyên", percent(before.utility.retained_ordinary_fraction), percent(after.utility.retained_ordinary_fraction)],
    ["Truy vấn thẩm định", tallyText(before), tallyText(after)],
  ];
  const gate = approved && after.technical_gate;
  return (
    <div className="workspace">
      <section className="panel">
        <div className="toolbar"><div><ShieldCheck size={17} /><h2>Trước và sau gói thay đổi</h2>
          <span className="corpus">Seed {summary.seed} · {dealExposureLabels[main]}</span></div></div>
        <div className="content">
          {!approved && <p className="warning">Cần Steward duyệt gói thay đổi ở bước 5 trước khi gửi.</p>}
          <table className="board compare-table">
            <thead><tr><th>Chỉ số</th><th>Bản gửi ban đầu</th><th>Sau gói</th></tr></thead>
            <tbody>{rows.map(([label, left, right]) => <tr key={label}><th>{label}</th><td>{left}</td><td><b>{right}</b></td></tr>)}</tbody>
          </table>
          <div className="split">
            <div>
              <h3>Độ bền theo mức công khai</h3>
              <table className="board">
                <thead><tr><th>Mức</th><th>Trước</th><th>Sau</th><th>Ngẫu nhiên sau</th><th>Cổng kỹ thuật</th></tr></thead>
                <tbody>{attackExposures.map((key) => {
                  const cell = summary.greedy.after[key];
                  return (
                    <tr key={key}>
                      <th>{dealExposureLabels[key].split(" · ")[0]}{key === main ? " · chính" : ""}</th>
                      <td>{count(strongestHits(summary.cells[key]))}</td><td>{count(strongestHits(cell))}</td><td>{control(cell)}</td>
                      <td className={cell.technical_gate ? "gate-ok" : "gate-no"}>{cell.technical_gate ? "Đạt" : "Chưa đạt"}</td>
                    </tr>
                  );
                })}</tbody>
              </table>
              <p className="muted">
                Gói được chọn ở mức vừa. Mức thấp và cao chỉ để xem gói có còn đứng vững khi bên mua thu thập ít hoặc nhiều hơn.
                Sau khi tổng quát hóa, nhóm hồ sơ có chung giá trị nhỏ lại nên kỳ vọng của đối chứng ngẫu nhiên tăng; tỉ lệ đúng tuyệt đối
                của phương pháp mạnh nhất vẫn cần đọc cùng: {percent(after.methods[after.strongest]?.rho)}.
              </p>
            </div>
            <div>
              <h3>Truy vấn sau gói</h3>
              <QueryTable cell={after} before={before} />
            </div>
          </div>
          <h3>Cổng gửi bản thẩm định</h3>
          <DealGate cell={after} approved={approved} thresholds={summary.thresholds} />
          <h3>Biện pháp quản trị đi kèm</h3>
          <ul className="bridges">{summary.sources[main].channels.map((row) => channelAdvice[row.key] && (
            <li key={row.key}><b>{channelLabels[row.key] ?? row.key}</b><small>{count(row.subjects)} người nối qua kênh này trước khi sửa</small>
              <span>{channelAdvice[row.key]}</span></li>
          ))}</ul>
          <button className="secondary" onClick={() => setShowGraph((value) => !value)}>
            {showGraph ? <EyeOff size={14} /> : <Eye size={14} />} {showGraph ? "Ẩn đồ thị" : "Xem đồ thị trước và sau cho cùng một mã"}
          </button>
          {showGraph && <>
            <Choice label="Giai đoạn" value={stage} options={[["before", "Trước gói"], ["after", "Sau gói"]]} onChange={setStage} />
            <GraphPanel view={view} corpus={`${summary.seed}-${stage}`} error={(stage === "before" ? focusView : graph).error}
              loading={(stage === "before" ? focusView : graph).loading} highlight="shared" legend={graphLegend}
              title={stage === "before" ? "Bản gửi ban đầu" : "Bản gửi sau gói"} badge={`Seed ${summary.seed} · công khai vừa`}
              extra={view && <code className="focus-code">{view.focus}</code>} />
            {view && <p className="muted">{view.focus}: {count(view.shared_anchors)} giá trị cũng có trong KG công khai, {count(view.profiles_sharing)} hồ sơ có chung ít nhất một giá trị.</p>}
          </>}
        </div>
      </section>
      <aside>
        <div className="aside-body">
          <h2>Gửi bên mua</h2>
          <dl>
            <div><dt>Bên nhận</dt><dd>{recipient.trim() || "—"}</dd></div>
            <div><dt>Mục đích</dt><dd>{purpose.trim() || "—"}</dd></div>
            <div><dt>Gói</dt><dd>{summary.greedy.selected.map(optionLabel).join(" → ") || "—"}</dd></div>
            <div><dt>Phê duyệt</dt><dd className={approved ? "" : "alert"}>{approved ? "Steward đã duyệt" : "Chưa duyệt"}</dd></div>
            <div><dt>Cổng kỹ thuật · mức vừa</dt><dd className={after.technical_gate ? "" : "alert"}>{after.technical_gate ? "Đạt" : "Chưa đạt"}</dd></div>
          </dl>
          {sent
            ? <p className="ok-note"><Check size={14} /> Đã gửi dữ liệu cho bên mua.</p>
            : <button className="primary next" disabled={role !== "steward" || !gate} onClick={send}>Gửi bản đã duyệt <Send size={15} /></button>}
          {!sent && role !== "steward" && <p className="muted">Chỉ Steward được gửi.</p>}
          <p className="muted">Bản sau gói được dựng và chấm offline. Trang chỉ ghi nhận quyết định gửi trong phiên trình diễn này.</p>
        </div>
      </aside>
    </div>
  );
}

export default function Deal() {
  const [role, setRole] = useState<Role>("steward");
  const [step, setStep] = useState(1);
  const [seed, setSeed] = useState<number>();
  const [purpose, setPurpose] = useState(defaultPurpose);
  const [recipient, setRecipient] = useState(defaultRecipient);
  const [approved, setApproved] = useState<number>();
  const [sent, setSent] = useState<number>();
  const seeds = useDeal<{ seeds: number[] }>("seeds", role);
  const available = seeds.data?.seeds ?? [];
  const chosen = seed ?? (available.includes(4242) ? 4242 : available[0]);
  const summary = useDeal<DealSummary>(chosen === undefined ? undefined : `summary?seed=${chosen}`, role);
  const data = summary.data;
  const error = seeds.error || summary.error || (seeds.data && !available.length ? "Chưa có kết quả thẩm định." : "");

  useEffect(() => { document.title = "Gateway · Thẩm định M&A"; }, []);

  const current = steps[step - 1];
  const go = (next: number) => setStep(next);
  const isApproved = approved === chosen;
  const isSent = sent === chosen;

  return (
    <AppShell>
      <Header flow="business" />
      <main className="paper company deal">
        <div className="heading">
          <div>
            <h1>Thẩm định M&amp;A: bản che hết tên</h1>
            <p>{current.lead}</p>
          </div>
          <div className="case">
            <label htmlFor="deal-role">Vai trò mô phỏng</label>
            <select id="deal-role" value={role} onChange={(event) => setRole(event.target.value as Role)}>
              <option value="steward">Steward · người quản lý dữ liệu</option>
              <option value="auditor">Auditor · người kiểm toán</option>
            </select>
            {data && <code>Seed {data.seed} · mức {data.level}</code>}
          </div>
        </div>
        <nav className="stages six" aria-label="Các bước thẩm định">
          {steps.map((item, index) => (
            <button key={item.title} aria-current={step === index + 1 ? "step" : undefined} disabled={!data} onClick={() => go(index + 1)}>
              <span>{index + 1}</span>{item.title}
            </button>
          ))}
        </nav>
        {!data ? (
          <section className="panel"><p className="content" role="status">
            {error ? <>{error} Trên máy demo, chạy <code>python -m risk_engine deal --seed 4242</code> rồi tải lại trang.</> : "Đang tải kết quả thẩm định…"}
          </p></section>
        ) : step === 1 ? <ScopeStep summary={data} seeds={available} seed={data.seed} setSeed={(value) => { setSeed(value); }}
            purpose={purpose} setPurpose={setPurpose} recipient={recipient} setRecipient={setRecipient} goNext={() => go(2)} />
          : step === 2 ? <ReleaseStep key={data.seed} summary={data} role={role} />
          : step === 3 ? <AuditStep key={data.seed} summary={data} approved={isApproved} goNext={() => go(4)} />
          : step === 4 ? <SourcesStep key={data.seed} summary={data} goNext={() => go(5)} />
          : step === 5 ? <MitigationStep summary={data} role={role} approved={isApproved} approve={() => setApproved(data.seed)} goNext={() => go(6)} />
          : <SendStep key={data.seed} summary={data} role={role} approved={isApproved} sent={isSent} send={() => setSent(data.seed)}
              purpose={purpose} recipient={recipient} />}
        <footer>
          <span>Công ty giả lập, bên mua và mọi hồ sơ đều hư cấu. Vai trò là mô phỏng, chỉ dùng trên máy trình diễn. {roleLabels[role]}.</span>
          <div className="footer-nav">
            {step > 1 && <button onClick={() => go(step - 1)}><ArrowLeft size={15} /> Quay lại</button>}
            {step < 6 && data && <button onClick={() => go(step + 1)}>Bước tiếp <ArrowRight size={15} /></button>}
          </div>
        </footer>
      </main>
    </AppShell>
  );
}

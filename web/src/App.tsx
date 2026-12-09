import { useEffect, useMemo, useState } from "react";
import { AppShell, Stepper, MantineProvider, createTheme } from "@mantine/core";
import {
  Activity,
  ArrowLeft,
  ArrowRight,
  Box,
  Check,
  ChevronRight,
  Database,
  GitFork,
  Layers3,
  MousePointer2,
  Network,
  Play,
  Pause,
  ScanLine,
  SlidersHorizontal,
  Cpu,
  Trophy,
} from "lucide-react";
import Scene from "./Scene";
import {
  AlgorithmPanel,
  ResultPanel,
  type RevealResult,
  type RhoRow,
} from "./Algorithms";
import {
  algorithmFrame,
  stepCount,
  type Method,
} from "./player";
import {
  frame,
  prepare,
  rates,
  type Case,
  type Dimension,
  type Graph,
  type Trace,
} from "./model";
const theme = createTheme({
  fontFamily: '"Be Vietnam Pro", sans-serif',
  primaryColor: "teal",
});
const titles = [
  "Toàn cảnh dữ liệu",
  "Bản phát hành hai khóa",
  "Over-masking",
  "Góc nhìn kẻ tấn công",
  "Chạy thuật toán",
  "Kết quả",
];
const subtitles = [
  "Khám phá mẫu FB15k-237",
  "Quan sát mã đã che",
  "So sánh các corpus",
  "Xem vùng ứng viên",
  "Phát lại từng bước",
  "So sánh và đối chiếu",
];
const descriptions = [
  "Mỗi node là một thực thể, mỗi cạnh là một quan hệ đã công bố trong đồ thị tri thức FB15k-237.",
  "Ở corpus 00, mã đã che chỉ nối với các fact nhạy cảm. Di chuột lên cạnh để xem tên quan hệ.",
  "Di chuyển thanh trượt để xem các cạnh công khai quanh cùng một mã đích thay đổi qua từng corpus.",
  "Anchor là láng giềng chung giúp so sánh mã đã che với các ứng viên. Đường nối thể hiện quan hệ trong dữ liệu công khai.",
  "Phát lại đúng phép tính đã chạy offline: từng anchor cộng điểm cho các ứng viên, bảng xếp hạng cập nhật theo từng bước.",
  "Kết quả cuối của 9 thuật toán trên ca này. Đáp án chỉ hiện khi bấm nút trên máy trình diễn.",
];
const icons = [Network, Layers3, GitFork, ScanLine, Cpu, Trophy];
const totalSteps = titles.length;
function useData<T>(url: string) {
  const [result, set] = useState<{ url: string; data?: T; error?: string }>({
    url: "",
  });
  useEffect(() => {
    if (!url) return;
    const ctrl = new AbortController();
    fetch(url, { signal: ctrl.signal })
      .then(async (r) => {
        const body = await r.json();
        if (!r.ok) throw Error(body.detail || "Không tải được dữ liệu.");
        return body;
      })
      .then((data) => {
        if (!ctrl.signal.aborted) set({ url, data });
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) set({ url, error: String(e.message) });
      });
    return () => ctrl.abort();
  }, [url]);
  return result.url === url ? result : { url };
}
function Header() {
  return (
    <header>
      <a className="brand" href="/paper">
        <span className="brand-icon">
          <GitFork size={24} />
        </span>
        Gateway
      </a>
      <i />
      <span>Đồ thị tri thức</span>
      <ChevronRight size={14} />
      <strong>Luồng bài báo</strong>
      <div className="dataset">
        <Database size={15} /> FB15k-237
      </div>
    </header>
  );
}
function Paper() {
  const [step, setStep] = useState(1),
    [dim, setDim] = useState<Dimension>("3"),
    [choice, setChoice] = useState(""),
    [rate, setRate] = useState("00"),
    [playing, play] = useState(false),
    [hover, setHover] = useState(""),
    [method, setMethodState] = useState<Method>("resource_allocation"),
    [position, setPosition] = useState(0),
    [speed, setSpeed] = useState(1),
    [focus, setFocus] = useState<string | undefined>(undefined),
    [reveal, setReveal] = useState<{
      key: string;
      data?: RevealResult;
      error?: string;
      loading?: boolean;
    }>({ key: "" }),
    [rho, setRho] = useState<{
      key: string;
      rows?: Record<string, RhoRow>;
      error?: string;
    }>({ key: "" });
  const cases = useData<{ cases: Case[] }>("/api/paper-flow/cases");
  const list = cases.data?.cases ?? [];
  const selected =
    list.find((c) => c.corpus + "/" + c.target === choice) ?? list[0];
  const overview = useData<Graph>("/api/paper-flow/overview");
  const trace = useData<Trace>(
    selected && step > 1
      ? "/api/paper-flow/trace?" +
          new URLSearchParams({
            corpus: selected.corpus,
            target: selected.target,
          })
      : "",
  );
  const data = step === 1 ? null : trace.data;
  const graph = step === 1 ? overview.data : data?.subgraph;
  const model = useMemo(
    () =>
      graph
        ? prepare(graph, data || null, data ? selected?.sha256 || "" : "")
        : null,
    [graph, data, selected?.sha256],
  );
  const caseKey = selected ? selected.corpus + "/" + selected.target : "";
  const revealed = reveal.key === caseKey ? reveal : { key: caseKey };
  const hasMethods = !!data?.methods;
  const steps = data && hasMethods ? stepCount(data, method) : 0;
  const view = useMemo(
    () =>
      data
        ? step <= 4
          ? frame(data, step, rate)
          : data.methods
            ? algorithmFrame(data, {
                method,
                position,
                focus,
                truth: step === 6 ? revealed.data?.identified : undefined,
                final: step === 6,
              })
            : null
        : null,
    [data, step, rate, method, position, focus, revealed.data?.identified],
  );
  const labels = useMemo(() => {
    const map = new Map<string, string>();
    for (const node of data?.subgraph.nodes ?? [])
      if (node.label && node.label !== node.id) map.set(node.id, node.label);
    for (const [id, name] of Object.entries(revealed.data?.labels ?? {}))
      if (id.startsWith("IND_")) map.set(id, name);
    return map;
  }, [data, revealed.data?.labels]);
  function setMethod(m: Method) {
    setMethodState(m);
    setPosition(0);
    setFocus(undefined);
    play(false);
  }
  useEffect(() => {
    if (!playing || step !== 5) return;
    if (position >= steps) {
      play(false);
      return;
    }
    const timer = setTimeout(() => setPosition(position + 1), 900 / speed);
    return () => clearTimeout(timer);
  }, [playing, step, position, steps, speed]);
  useEffect(() => {
    if (step !== 6 || !selected || rho.key === selected.corpus) return;
    const corpus = selected.corpus;
    const ctrl = new AbortController();
    // Một lần gọi tới bản tóm tắt đã ghim hash; không gọi /api/audit vì mỗi
    // lần gọi phải nạp lại cả corpus phía máy chủ.
    fetch("/api/paper-flow/metrics?" + new URLSearchParams({ corpus }), {
      signal: ctrl.signal,
    })
      .then(async (r) => {
        const body = await r.json();
        if (!r.ok) throw Error(body.detail || "Không tải được ρ.");
        return body.methods as Record<string, RhoRow>;
      })
      .then((rows) => {
        if (!ctrl.signal.aborted) setRho({ key: corpus, rows });
      })
      .catch((e) => {
        if (!ctrl.signal.aborted)
          setRho({ key: corpus, error: "Không tải được ρ toàn corpus: " + String(e.message) });
      });
    return () => ctrl.abort();
  }, [step, selected, rho.key]);
  async function showAnswer() {
    if (!selected) return;
    const key = caseKey;
    setReveal({ key, loading: true });
    try {
      const r = await fetch("/api/explorer/reveal", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          dataset: "fb15k_237",
          corpus: selected.corpus,
          target: selected.target,
          method: "resource_allocation",
          candidate: null,
        }),
      });
      const body = await r.json();
      if (!r.ok) throw Error(body.detail || "Không đối chiếu được đáp án.");
      setReveal({ key, data: body as RevealResult });
    } catch (e) {
      setReveal({ key, error: String((e as Error).message) });
    }
  }
  useEffect(() => {
    if (!playing || step !== 3) return;
    const timer = setTimeout(() => {
      const i = rates.indexOf(rate);
      if (i === rates.length - 1) play(false);
      else setRate(rates[i + 1]);
    }, 1000);
    return () => clearTimeout(timer);
  }, [rate, step, playing]);
  function go(n: number) {
    play(false);
    setHover("");
    setFocus(undefined);
    if (n === 5) setPosition(0);
    setStep(n);
  }
  function choose(value: string) {
    setChoice(value);
    setRate("00");
    setHover("");
    setPosition(0);
    setFocus(undefined);
    play(false);
  }
  const activeRate =
    step === 1
      ? "15"
      : step === 2
        ? "00"
        : step === 3
          ? rate
          : selected?.corpus;
  const truthShown =
    !!revealed.data?.identified && !!view?.ids.has(revealed.data.identified);
  const count = view?.ids.size ?? graph?.nodes.length,
    edges = view?.edges.length ?? graph?.edges.length;
  const failure =
    cases.error ||
    (step === 1 ? overview.error : trace.error) ||
    (graph && !model
      ? "Thiếu tọa độ cố định cho phiên bản đồ thị này."
      : undefined) ||
    (step >= 5 && data && !hasMethods
      ? "Trace của ca này chưa có dữ liệu thuật toán."
      : undefined);
  const Icon = icons[step - 1];
  return (
    <AppShell>
      <Header />
      <main>
        <div className="heading">
          <div>
            <h1>Luồng bài báo</h1>
            <p>Khảo sát rủi ro tái định danh trên đồ thị FB15k-237.</p>
          </div>
          <div className="case-field">
            <label htmlFor="case">Ca minh họa</label>
            <select
              id="case"
              value={selected ? selected.corpus + "/" + selected.target : ""}
              onChange={(e) => choose(e.target.value)}
            >
              {list.map((c, i) => (
                <option
                  key={c.target + c.corpus}
                  value={c.corpus + "/" + c.target}
                >
                  Ca {String(i + 1).padStart(2, "0")} · Corpus {c.corpus} ·{" "}
                  {c.id}
                </option>
              ))}
            </select>
          </div>
        </div>
        <div className={step >= 5 ? "workspace wide-aside" : "workspace"}>
          <nav aria-label="Các bước khảo sát">
            <h2>Lộ trình khảo sát</h2>
            <Stepper
              className="route-steps"
              orientation="vertical"
              active={step - 1}
              onStepClick={(i) => go(i + 1)}
              size="xs"
              iconSize={30}
              completedIcon={<Check size={15} />}
            >
              {titles.map((t, i) => (
                <Stepper.Step
                  key={t}
                  aria-current={step === i + 1 ? "step" : undefined}
                  label={t}
                  description={subtitles[i]}
                />
              ))}
            </Stepper>
            <div className="source">
              <Database size={16} />
              <span>
                Nguồn dữ liệu<strong>FB15k-237</strong>
              </span>
            </div>
          </nav>
          <section className="panel">
            <div className="toolbar">
              <div>
                <Icon size={18} />
                <h2>{titles[step - 1]}</h2>
              </div>
              <div className="switch" aria-label="Chế độ hiển thị">
                {(["2", "3"] as const).map((d) => (
                  <button
                    key={d}
                    aria-pressed={dim === d}
                    onClick={() => setDim(d)}
                  >
                    {d}D
                  </button>
                ))}
              </div>
            </div>
            <div className="viewport">
              {model && !failure ? (
                <Scene model={model} view={view} dim={dim} hover={setHover} />
              ) : (
                <span role="status" className="loading">
                  {failure || "Đang tải đồ thị…"}
                </span>
              )}
              <div className="scene-label">
                <span /> Corpus {activeRate}
                {step === 1 ? " · mẫu 1.000 node" : ""}
              </div>
              <div className="legend">
                {[
                  ["#ba84ff", "Mã đã che"],
                  ["#56dbe8", "Người"],
                  ["#849fae", "Thực thể"],
                  ...(step === 2 || step === 3
                    ? [["#ffbd6c", "Nhạy cảm"]]
                    : []),
                  ...(step === 3 ? [["#ff706f", "Cạnh thêm"]] : []),
                  ...(step === 4 ? [["#f6d16c", "Anchor"]] : []),
                  ...(step >= 5
                    ? [
                        ["#ffe08a", "Anchor đang xét"],
                        ["#56dbe8", "Vừa được cộng điểm"],
                        ["#7cf5c4", "Đang dẫn đầu"],
                        ...(step === 6 && truthShown
                          ? [["#ffffff", "Đáp án"]]
                          : []),
                      ]
                    : []),
                ].map(([color, l]) => (
                  <span key={l}>
                    <i style={{ background: color }} />
                    {l}
                  </span>
                ))}
              </div>
              {hover && <output>{hover}</output>}
            </div>
            <div className="canvas-footer">
              <MousePointer2 size={14} />
              {dim === "3" ? "Kéo để xoay" : "Kéo để di chuyển"} · Cuộn để thu
              phóng
            </div>
          </section>
          <aside>
            <div className="aside-title">
              <SlidersHorizontal size={17} />
              <h2>Chi tiết bước</h2>
            </div>
            <div className="aside-body">
              <div className="step-label">Bước {step} / {totalSteps}</div>
              <h3>{titles[step - 1]}</h3>
              <p>{descriptions[step - 1]}</p>
              {step === 3 && (
                <div className="playback">
                  <label htmlFor="corpus">
                    Corpus <strong>{rate}</strong>
                  </label>
                  <input
                    id="corpus"
                    type="range"
                    min={0}
                    max={4}
                    value={rates.indexOf(rate)}
                    onChange={(e) => {
                      play(false);
                      setRate(rates[+e.target.value]);
                    }}
                  />
                  <div className="ticks">
                    {rates.map((r) => (
                      <span key={r}>{r}</span>
                    ))}
                  </div>
                  <button
                    onClick={() => {
                      if (!playing && rate === rates[4]) setRate("00");
                      play(!playing);
                    }}
                  >
                    {playing ? <Pause size={13} /> : <Play size={13} />}{" "}
                    {playing ? "Tạm dừng" : "Phát diễn biến"}
                  </button>
                </div>
              )}
              {step <= 4 && (
                <dl>
                  <div>
                    <dt>
                      <Box size={15} />
                      Node hiển thị
                    </dt>
                    <dd>{count?.toLocaleString("vi-VN") ?? "…"}</dd>
                  </div>
                  <div>
                    <dt>
                      <GitFork size={15} />
                      Cạnh hiển thị
                    </dt>
                    <dd>{edges?.toLocaleString("vi-VN") ?? "…"}</dd>
                  </div>
                  <div>
                    <dt>
                      <Layers3 size={15} />
                      Corpus
                    </dt>
                    <dd>{activeRate}</dd>
                  </div>
                </dl>
              )}
              {step === 4 && (
                <label className="rate-filter">
                  Chọn corpus
                  <select
                    value={selected?.corpus || ""}
                    onChange={(e) => {
                      const c = list.find((c) => c.corpus === e.target.value);
                      if (c) choose(c.corpus + "/" + c.target);
                    }}
                  >
                    {[...new Set(list.map((c) => c.corpus))].map((r) => (
                      <option key={r}>{r}</option>
                    ))}
                  </select>
                </label>
              )}
              {step === 5 && data?.methods && (
                <AlgorithmPanel
                  trace={data}
                  method={method}
                  setMethod={setMethod}
                  position={Math.min(position, steps)}
                  setPosition={setPosition}
                  playing={playing}
                  setPlaying={play}
                  speed={speed}
                  setSpeed={setSpeed}
                  focus={focus}
                  setFocus={setFocus}
                  labels={labels}
                />
              )}
              {step === 6 && data?.methods && (
                <ResultPanel
                  trace={data}
                  method={method}
                  setMethod={setMethod}
                  labels={labels}
                  rho={rho.key === selected?.corpus ? rho : {}}
                  reveal={revealed}
                  onReveal={showAnswer}
                  truthShown={truthShown}
                />
              )}
              {step > 1 && (
                <div className="target">
                  <small>Mã đích</small>
                  <code>{selected?.target}</code>
                </div>
              )}
              <div className="note">
                <Activity size={17} />
                <p>Ca chọn có chủ đích để minh họa, không phải mẫu đại diện.</p>
              </div>
            </div>
          </aside>
        </div>
        <footer>
          <span>
            FB15k-237 <ChevronRight size={13} /> {titles[step - 1]}
          </span>
          <div>
            <button disabled={step === 1} onClick={() => go(step - 1)}>
              <ArrowLeft size={15} /> Quay lại
            </button>
            {step < totalSteps && (
              <button className="next" onClick={() => go(step + 1)}>
                Bước tiếp theo <ArrowRight size={15} />
              </button>
            )}
          </div>
        </footer>
      </main>
    </AppShell>
  );
}
export default function App() {
  return (
    <MantineProvider theme={theme}>
      {location.pathname === "/paper" ? (
        <Paper />
      ) : (
        <AppShell>
          <Header />
          <main>
            <h1>Màn này đang được làm lại</h1>
            <a className="return" href="/paper">
              Mở Luồng bài báo <ArrowRight size={16} />
            </a>
          </main>
        </AppShell>
      )}
    </MantineProvider>
  );
}

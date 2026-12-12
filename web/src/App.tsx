import { useEffect, useMemo, useRef, useState } from "react";
import { AppShell, MantineProvider, createTheme } from "@mantine/core";
import {
  ArrowLeft, ArrowRight, GitFork, Maximize, Minimize, MousePointer2, RotateCcw, ZoomIn, ZoomOut,
} from "lucide-react";
import Header from "./Header";
import Scene, { type SceneControls } from "./Scene";
import { AlgorithmPanel, GlobalSampling } from "./Algorithms";
import { ComparisonDialog, type CaseComparison } from "./Comparison";
import { algorithmFrame, kindOf, methodGroups, scoresAt, stepCount, type DemoMethod } from "./player";
import { frame, palette, prepare, type Dimension, type MethodTrace, type Trace } from "./model";

const theme = createTheme({ fontFamily: '"Be Vietnam Pro", sans-serif', primaryColor: "teal" });
const stages = ["Chưa over-masking", "Over-masking", "Chạy thuật toán"];
const emptyScores = new Map<string, number>();
type Demo = Trace & { case_id: string; cases: { id: string; corpus: string; label?: string | null }[] };
type LocalAnswer = { target: string; id?: string; error?: string };

async function fetchData<T>(url: string, init: RequestInit) {
  const response = await fetch(url, init);
  const body = await response.json();
  if (!response.ok) {
    throw new Error(typeof body.detail === "string" ? body.detail : "Không xử lý được yêu cầu.");
  }
  return body as T;
}

function Paper() {
  const [stage, setStage] = useState(1);
  const [dim, setDim] = useState<Dimension>("2");
  const [layoutReset, setLayoutReset] = useState(0);
  const [expanded, setExpanded] = useState(false);
  const [caseId, setCaseId] = useState("");
  const [loaded, setLoaded] = useState<Demo>();
  const [loadError, setLoadError] = useState("");
  const [method, setMethod] = useState<DemoMethod>("common_neighbors");
  const [result, setResult] = useState<MethodTrace>();
  const [position, setPosition] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [calculating, setCalculating] = useState(false);
  const [runError, setRunError] = useState("");
  const [speed, setSpeed] = useState(1);
  const [comparisonOpen, setComparisonOpen] = useState(false);
  const [comparison, setComparison] = useState<CaseComparison>();
  const [comparisonError, setComparisonError] = useState("");
  const [localAnswer, setLocalAnswer] = useState<LocalAnswer>();
  const pending = useRef<AbortController>(null);
  const pendingComparison = useRef<AbortController>(null);
  const pendingAnswer = useRef<AbortController>(null);
  const scene = useRef<SceneControls>(null);
  const data = !caseId || loaded?.case_id === caseId ? loaded : undefined;
  const revealed = localAnswer?.target === data?.target ? localAnswer : undefined;
  const answer = stage === 3 ? revealed?.id : undefined;
  const isRun = stage === 3;
  const group = methodGroups[1].methods.some((item) => item === method) ? methodGroups[1] : methodGroups[0];
  const isBaseline = group === methodGroups[1];
  const globalSample = isRun && method === "random_global";

  useEffect(() => {
    if (!expanded) return;
    const close = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      if (comparisonOpen) {
        event.stopPropagation();
        closeComparison();
      } else {
        setExpanded(false);
      }
    };
    window.addEventListener("keydown", close, true);
    return () => window.removeEventListener("keydown", close, true);
  }, [expanded, comparisonOpen]);

  useEffect(() => {
    const controller = new AbortController();
    const query = caseId ? "?" + new URLSearchParams({ case_id: caseId }) : "";
    fetchData<Demo>("/api/paper-flow/demo" + query, { signal: controller.signal })
      .then((trace) => {
        if (!controller.signal.aborted) setLoaded(trace);
      })
      .catch((error: Error) => {
        if (!controller.signal.aborted) setLoadError(error.message);
      });
    return () => controller.abort();
  }, [caseId]);
  useEffect(() => () => {
    pending.current?.abort();
    pendingComparison.current?.abort();
    pendingAnswer.current?.abort();
  }, []);

  const model = useMemo(() => data ? prepare(data) : undefined, [data]);
  const trace = useMemo(() => data && result ? { ...data, methods: { [method]: result } } : data,
    [data, method, result]);
  const steps = trace ? stepCount(trace, method) : 0;
  const view = useMemo(() => trace && !globalSample ? (stage === 3
    ? algorithmFrame(trace, { method, position, truth: answer })
    : frame(trace, stage)) : undefined, [trace, stage, method, position, answer, globalSample]);
  const scores = useMemo(() => stage === 3 && trace
    ? scoresAt(trace, method, position)
    : emptyScores, [stage, trace, method, position]);
  const previousScores = useMemo(() => stage === 3 && trace
    ? scoresAt(trace, method, position - 1)
    : emptyScores, [stage, trace, method, position]);
  const currentStep = stage === 3 ? result?.steps?.[position - 1] : undefined;

  useEffect(() => {
    if (!playing || stage !== 3) return;
    if (position >= steps) {
      setPlaying(false);
      return;
    }
    const timer = setTimeout(() => setPosition(position + 1), 2200 / speed);
    return () => clearTimeout(timer);
  }, [playing, stage, position, steps, speed]);

  function cancelRun() {
    pending.current?.abort();
    setCalculating(false);
    setPlaying(false);
  }

  function go(next: number) {
    if (stage === next) return;
    cancelRun();
    hideAnswer();
    setStage(next);
  }

  function switchCase(next: string) {
    if (next === (caseId || data?.case_id)) return;
    cancelRun();
    closeComparison();
    hideAnswer();
    setComparison(undefined);
    setLoadError("");
    setRunError("");
    setResult(undefined);
    setPosition(0);
    setStage(1);
    setCaseId(next);
  }

  function closeComparison() {
    pendingComparison.current?.abort();
    pendingAnswer.current?.abort();
    setLocalAnswer((previous) => previous?.id ? previous : undefined);
    setComparisonOpen(false);
  }

  function hideAnswer() {
    pendingAnswer.current?.abort();
    setLocalAnswer(undefined);
  }

  async function showAnswer() {
    if (!data) return;
    const { target, corpus } = data;
    pendingAnswer.current?.abort();
    const controller = new AbortController();
    pendingAnswer.current = controller;
    setLocalAnswer({ target });
    try {
      const response = await fetchData<{ target: string; identified: string }>("/api/explorer/reveal", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        cache: "no-store",
        signal: controller.signal,
        body: JSON.stringify({ dataset: "fb15k_237", corpus, target, method: "resource_allocation" }),
      });
      if (response.target !== target || typeof response.identified !== "string" || !response.identified) {
        throw new Error("Đáp án trả về không khớp mã đích đang xem.");
      }
      if (!controller.signal.aborted) setLocalAnswer({ target, id: response.identified });
    } catch (error) {
      if (!controller.signal.aborted) setLocalAnswer({ target, error: (error as Error).message });
    }
  }

  async function showComparison() {
    if (!data) return;
    setPlaying(false);
    setComparisonOpen(true);
    if (comparison?.case_id === data.case_id) return;
    setComparisonError("");
    pendingComparison.current?.abort();
    const controller = new AbortController();
    pendingComparison.current = controller;
    try {
      const next = await fetchData<CaseComparison>("/api/paper-flow/demo/compare", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ case_id: data.case_id }),
        signal: controller.signal,
      });
      if (!controller.signal.aborted) setComparison(next);
    } catch (error) {
      if (!controller.signal.aborted) setComparisonError((error as Error).message);
    }
  }

  function choose(next: DemoMethod) {
    if (next === method) return;
    cancelRun();
    setMethod(next);
    setPosition(0);
    setResult(undefined);
    setRunError("");
  }

  async function play() {
    if (!data) return;
    if (playing) {
      setPlaying(false);
      return;
    }
    if (result && position < steps) {
      setPlaying(true);
      return;
    }
    pending.current?.abort();
    const controller = new AbortController();
    pending.current = controller;
    setPosition(0);
    setResult(undefined);
    setRunError("");
    setCalculating(true);
    try {
      const next = await fetchData<MethodTrace>("/api/paper-flow/demo/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ method, case_id: data.case_id }),
        signal: controller.signal,
      });
      if (controller.signal.aborted) return;
      setResult(next);
      setPlaying(true);
    } catch (error) {
      if (!controller.signal.aborted) setRunError((error as Error).message);
    } finally {
      if (!controller.signal.aborted) setCalculating(false);
    }
  }

  const educationHealth = data?.case_id === "education_health";
  const rate = stage === 1 ? "00" : data?.corpus;
  const baselineCount = data?.evolution["00"].length;
  const maskedCount = data?.evolution[data.corpus].length;
  const added = data && frame(data, 2).colors.filter((color) => color === palette.added).length;
  const legend = isRun && kindOf(method) === "ppr"
    ? [[palette.masked_person, "Mã đích"], ["#8e9eff", "Lan truyền PageRank"], ["#7cf5c4", "Ứng viên dẫn đầu"]]
    : isRun && kindOf(method) === "random"
      ? [[palette.masked_person, "Mã đích"], ["#ffe08a", "Láng giềng chung"],
         [palette.person, "Ứng viên đủ điều kiện"], ["#7cf5c4", "Mẫu đã bốc"]]
      : isRun ? [[palette.masked_person, "Mã đích"], ["#ffe08a", "Láng giềng đang xét"],
       [palette.person, "Đang cộng điểm"], ["#508c99", "Cạnh đã góp điểm"],
       ["#7cf5c4", "Ứng viên dẫn đầu"], [palette.added, "Cạnh over-masking"]]
    : [[palette.masked_person, "Mã đích"], [palette.sensitive, "Thuộc tính nhạy cảm"],
       [palette.attribute, "Hồ sơ công khai"],
       ...(stage === 2 ? [[palette.added, "Cạnh thêm do over-masking"]] : [])];
  const answerOnGraph = !globalSample && !!answer && !!view?.ids.has(answer);

  return (
    <AppShell>
      {!expanded && <Header />}
      <main className={expanded ? "paper paper-expanded" : "paper"}>
        <div className="heading">
          <div>
            <h1>Demo over-masking</h1>
            <p>Theo dõi cùng một mã đã che qua hai bản phát hành và từng cách chấm điểm.</p>
          </div>
          {loaded && <div className="case">
            <label htmlFor="demo-case">Ca minh họa</label>
            <select id="demo-case" value={caseId || loaded.case_id} onChange={(e) => switchCase(e.target.value)}>
              {loaded.cases.map((item, index) => (
                <option key={item.id} value={item.id}>Ca {index + 1} · {item.label || `Corpus ${item.corpus}`}</option>
              ))}
            </select>
            {data && <code>{data.target}</code>}
          </div>}
        </div>
        <nav className="stages" aria-label="Các bước trình diễn">
          {stages.map((name, index) => (
            <button key={name} aria-current={stage === index + 1 ? "step" : undefined}
              onClick={() => go(index + 1)} disabled={!data}>
              <span>{index + 1}</span>{name}
            </button>
          ))}
        </nav>
        {isRun && <div className="method-modes" role="group" aria-label="Phần trình diễn">
          {methodGroups.map((item) => (
            <button key={item.label} aria-pressed={group === item}
              onClick={() => group !== item && choose(item.methods[0])}>
              {item.methods.length} {item.label.toLowerCase()}
            </button>
          ))}
        </div>}
        <div className="workspace">
          <section className="panel" aria-label={globalSample ? "Quy trình lấy mẫu toàn cục" : "Đồ thị của ca minh họa"}>
            <div className="toolbar">
              <div><GitFork size={17} /><h2>{isBaseline && isRun ? group.label : stages[stage - 1]}</h2>
                {rate && <span className="corpus">Corpus {rate}</span>}</div>
              <div className="graph-tools">
                {!globalSample && <>
                  <div className="switch" role="group" aria-label="Thu phóng">
                    <button aria-label="Thu nhỏ đồ thị" title="Thu nhỏ" disabled={!model}
                      onClick={() => scene.current?.zoom(1 / 1.25)}><ZoomOut size={16} /></button>
                    <button aria-label="Phóng to đồ thị" title="Phóng to" disabled={!model}
                      onClick={() => scene.current?.zoom(1.25)}><ZoomIn size={16} /></button>
                  </div>
                  <button className="graph-tool" disabled={!model} onClick={() => setLayoutReset((value) => value + 1)}>
                    <RotateCcw size={13} /> Căn lại đồ thị
                  </button>
                </>}
                <button className="graph-tool" type="button" onClick={() => setExpanded((value) => !value)}>
                  {expanded ? <Minimize size={13} /> : <Maximize size={13} />}
                  {expanded ? "Thu gọn khung" : "Mở rộng khung"}
                </button>
                {!globalSample && <div className="switch" role="group" aria-label="Chế độ hiển thị">
                  {(["2", "3"] as const).map((mode) => (
                    <button key={mode} aria-pressed={dim === mode} onClick={() => setDim(mode)}>{mode}D</button>
                  ))}
                </div>}
              </div>
            </div>
            {globalSample ? <GlobalSampling result={result} drawn={position > 0} /> : <>
              <div className="graph-scroll">
                <div className="viewport">
                  {model && view
                    ? <Scene ref={scene} model={model} view={view} dim={dim} scores={scores}
                        step={currentStep} layoutReset={layoutReset} key={data?.case_id} />
                    : <span role="status" className="loading">{loadError || "Đang tải ca minh họa…"}</span>}
                </div>
              </div>
              <div className="canvas-footer">
                <div className="legend">{[...legend, ...(answerOnGraph ? [["#ffffff", "Ứng viên đúng"]] : [])].map(([color, label]) => (
                  <span key={label}><i style={{ background: color }} />{label}</span>
                ))}</div>
                <span className="mouse-hint"><MousePointer2 size={13} />
                  Kéo node hoặc tên node · {dim === "2" ? "Kéo nền để di chuyển" : "Kéo nền để xoay"} · Cuộn để thu phóng
                </span>
              </div>
            </>}
          </section>
          <aside>
            {isRun && data ? (
              <AlgorithmPanel caseData={data} method={method} methods={group.methods} choose={choose}
                isBaseline={isBaseline} visibleIds={view?.ids}
                result={result} position={position} scores={scores} previousScores={previousScores} playing={playing}
                explainHealthRisk={educationHealth}
                onCompare={showComparison}
                calculating={calculating} onPlay={play} error={runError}
                speed={speed} setSpeed={setSpeed} seek={(value) => {
                  setPlaying(false);
                  setPosition(value);
                }} />
            ) : (
              <div className="aside-body">
                <h2>{stage === 1 ? "Bản phát hành hai khóa" : "Cạnh nối mới quanh mã đã che"}</h2>
                {educationHealth ? stage === 1 ? (
                  <>
                    <p><b>Hồ sơ công khai</b> có nơi sinh, nghề nghiệp và trường từng học, ví dụ nghề tác giả và Iowa Writers’ Workshop.</p>
                    <p><b>Hồ sơ nhạy cảm</b> có thông tin sức khỏe như chứng khó đọc, gắn với mã MASK.</p>
                  </>
                ) : (
                  <p>Mã MASK có thêm nơi từng sống <b>Exeter</b> và liên hệ học vấn với <b>University of New Hampshire</b>. Exeter cũng có trong hồ sơ công khai, tạo đường nối để thuật toán so sánh.</p>
                ) : <p>{stage === 1
                  ? "Corpus 00 hiện các quan hệ quanh mã đã che ở bên trái và các thuộc tính công khai của bốn ứng viên ở bên phải."
                  : `Các cạnh màu đỏ là quan hệ xuất hiện thêm ở corpus ${data?.corpus}. Ở bước sau, láng giềng chung sẽ ảnh hưởng đến điểm của từng ứng viên.`}</p>}
                {data && <dl>
                  <div><dt>Bậc mã đích ở corpus {rate}</dt><dd>{view?.anchors.size}</dd></div>
                  <div><dt>Cạnh quanh mã ở corpus 00</dt><dd>{baselineCount}</dd></div>
                  {stage === 2 && <>
                    <div><dt>Cạnh quanh mã ở corpus {data.corpus}</dt><dd>{maskedCount}</dd></div>
                    <div className="added-count"><dt>Cạnh xuất hiện thêm</dt><dd>+{added}</dd></div>
                  </>}
                </dl>}
                <button className="primary next" disabled={!data}
                  onClick={() => go(stage + 1)}>
                  {stage === 1 ? "Xem over-masking" : "Chọn thuật toán"} <ArrowRight size={16} />
                </button>
              </div>
            )}
            {answer && <div className="graph-answer">
              <div>
                <b>Đáp án cục bộ</b> <code>{answer}</code>
                {!globalSample && !answerOnGraph && <p>Ứng viên đúng nằm ngoài đồ thị đang xem.</p>}
              </div>
              <button className="graph-tool" onClick={hideAnswer}>Ẩn đáp án</button>
            </div>}
          </aside>
        </div>
        <footer>
          <span>Ca minh họa chọn từ FB15k-237.</span>
          {stage > 1 && <button onClick={() => go(stage - 1)}><ArrowLeft size={15} /> Quay lại</button>}
        </footer>
        {data && isRun && <ComparisonDialog opened={comparisonOpen} onClose={closeComparison} closeOnEscape={!expanded}
          trace={data} result={comparison} error={comparisonError} retry={showComparison}
          answer={answer} answerError={revealed?.error} revealing={!!revealed && !answer && !revealed.error}
          onReveal={showAnswer} onHideAnswer={hideAnswer} />}
      </main>
    </AppShell>
  );
}

export default function App() {
  const path = location.pathname;
  return (
    <MantineProvider theme={theme}>
      {path === "/paper" ? <Paper /> : (
        <AppShell>
          <Header />
          <main className="paper">
            <h1>Màn này đang được làm lại</h1>
            <a className="return" href="/paper">Mở Luồng bài báo <ArrowRight size={16} /></a>
            <a className="return" href="/login">Mở Gateway <ArrowRight size={16} /></a>
          </main>
        </AppShell>
      )}
    </MantineProvider>
  );
}

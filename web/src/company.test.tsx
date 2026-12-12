import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import App from "./App";
import { companyScene, readRevealFile, type GraphView } from "./companyModel";
import { palette } from "./model";

vi.mock("./Scene", () => ({
  default: ({ view }: { view: { ids: Set<string> } }) => <div data-testid="company-canvas">{[...view.ids].join(",")}</div>,
}));

const empty = {
  revision: 0, configuration: null, policy: null, graph: null, audit: null,
  proposal: null, approval: null, reaudit: null, publication: null,
};
const configuration = {
  dataset: "4242", seed: 4242, variant: "standard", manifest_sha256: "m",
  purpose: "Nạp KG nhân sự vào trợ lý AI nội bộ và kho phân tích nhân sự", recipient: "Trợ lý AI nội bộ và nhóm phân tích nhân sự",
};
const graphEntry = { corpus: "15", exposure: "none", status: "ready", sha256: "g15", nodes: 6, edges: 6 };
const gate = {
  passed: false, strict_violations: 68, schema_flags: 2209, median_relative_error: 0.25, unanswerable_query_count: 2, query_count: 10,
  checks: { strict: false, schema: false, retained: false, relative_error: false, approval: false },
};
const method = (hits: number, facts: number) => ({
  hits, answered: 300, rho: hits / 600, wilson_95: [0.001, 0.01], coverage: 0.5, precision: 0.01, mrr: 0.01,
  sensitive_facts_disclosed: facts,
});
const methods = {
  common_neighbors: method(0, 0), jaccard: method(0, 0), adamic_adar: method(2, 6), resource_allocation: method(3, 7),
  weighted_anchor: method(3, 7), ppr_pagerank: method(3, 3), random_global: method(2, 2), random_2hop: method(3, 3),
  relation_path: method(0, 0),
};
const cell = {
  subjects: 600, candidates: 600, violations: 68, violation_rate: 68 / 600, gate, methods,
  utility: { retained_ordinary_fraction: 0.8321, median_relative_error: 0.25, unanswerable_query_count: 2, query_count: 10, queries: [] },
  move: { moved_edges: 2209, moved_edges_by_relation: { has_skill: 473 } },
};
const repaired = {
  ...cell, violations: 0, violation_rate: 0,
  methods: Object.fromEntries(Object.keys(methods).map((key) => [key, method(0, 0)])),
  utility: { ...cell.utility, retained_ordinary_fraction: 1, median_relative_error: 0 },
  gate: { ...gate, strict_violations: 0, schema_flags: 0, median_relative_error: 0,
          checks: { strict: true, schema: true, retained: true, relative_error: true, approval: false } },
};
const project = (state: object) => ({
  project: "minh_hoa_v32",
  state: { ...empty, ...state },
  datasets: { "4242": { seed: 4242, variant: "standard", employees: 600, manifest_sha256: "m",
                        corpora: { "00": { sha256: "g00", nodes: 6, edges: 6 }, "15": { sha256: "g15", nodes: 6, edges: 6 } } } },
  methods: Object.keys(methods),
  relations: {
    works_on_project: { classification: "regular", label: "tham gia dự án" },
    leads_project: { classification: "regular", label: "dẫn dắt dự án" },
    has_medical_condition: { classification: "sensitive", label: "has medical condition" },
  },
  paper: { "15": { subjects: 2836, methods: { resource_allocation: 0.1252 } } },
  gate_thresholds: { max_strict_violations: 0, max_schema_flags: 0, minimum_retained_ordinary_fraction: 0.85, max_median_relative_error: 0.2 },
});
const view: GraphView = {
  focus: "ANO_1", targets: ["ANO_1", "ANO_2"], schema_flags: 1, focus_flags: 1,
  graph: {
    nodes: [
      { id: "ANO_1", label: "ANO_1", type: "employee", role: "masked" },
      { id: "PRJ", label: "Dự án X", type: "project", role: "context" },
      { id: "COND", label: "Nhóm bệnh A", type: "medical_condition", role: "context" },
      { id: "Lan", label: "Lan", type: "employee", role: "candidate" },
      { id: "Minh", label: "Minh", type: "employee", role: "candidate" },
    ],
    edges: [
      { id: "e1", source: "ANO_1", target: "PRJ", relation: "works_on_project", label: "", misfiled: true, sensitive: false, side: "release" },
      { id: "e2", source: "ANO_1", target: "COND", relation: "has_medical_condition", label: "", misfiled: false, sensitive: true, side: "release" },
      { id: "e3", source: "Lan", target: "PRJ", relation: "leads_project", label: "", misfiled: false, sensitive: false, side: "release" },
      { id: "e4", source: "Minh", target: "PRJ", relation: "works_on_project", label: "", misfiled: false, sensitive: false, side: "release" },
    ],
  },
  graph_counts: { shown_nodes: 5, shown_edges: 4, truncated: false },
};
const assessment = {
  corpus: "15", exposure: "none", metrics: cell, context: "Chỉ bản phát hành theo bài báo",
  trend: [{ corpus: "00", subjects: 600, violations: 0, violation_rate: 0, methods: repaired.methods },
          { corpus: "15", subjects: 600, violations: 68, violation_rate: 68 / 600, methods }],
  proposals: {
    A: { proposal_id: "pA", label: "Sửa nhãn", detail: {}, after: { none: repaired, high: repaired } },
    D: { proposal_id: "pD", label: "Tổng quát hóa", detail: {}, after: { none: { ...cell, violations: 170 }, high: cell } },
    G: { proposal_id: "pG", label: "Kiểm tra schema", detail: { flags: 2209, precision: 1, recall: 1 }, after: {} },
    H: { proposal_id: "pH", label: "Kiểm tra mẫu nhãn", after: {},
         detail: { sample_size: 60, moved_in_sample: 14, sample_error_rate: 14 / 60, sample_sizes_for_detection: { "0.05": 59 } } },
  },
  ranking: { greedy: { selected: [{ solution: "A", before_violations: 68, after_violations: 0 }], stop: "technical_gate_met" } },
};
const ok = (value: unknown) => ({ ok: true, status: 200, json: async () => value });
let current = project({});

function respond(url: string, init?: RequestInit) {
  const body = init?.body ? JSON.parse(String(init.body)) : undefined;
  const path = url.replace("/api/two-key/", "");
  if (path === "project") return ok(current);
  if (path.startsWith("graph")) return ok(view);
  if (path === "assessment") return ok(assessment);
  if (path === "audit-log") return ok({ events: [] });
  const next: Record<string, object> = {
    configure: { revision: 1, configuration },
    policy: { revision: 2, configuration, policy: { approved: true, plan_sha256: "p" } },
    audit: { revision: 4, configuration, policy: { approved: true }, graph: graphEntry, audit: { status: "ready", metrics: cell } },
    propose: { revision: 5, configuration, policy: { approved: true }, graph: graphEntry, audit: { status: "ready", metrics: cell },
               proposal: { solution: body?.solution, proposal_id: "p" + body?.solution, label: "" } },
  };
  if (next[path]) {
    current = project(next[path]);
    return ok(current.state);
  }
  throw new Error("Unexpected request " + url);
}

beforeEach(() => {
  Object.defineProperty(window, "matchMedia", {
    configurable: true,
    value: () => ({ matches: false, addEventListener() {}, removeEventListener() {} }),
  });
  window.history.replaceState({}, "", "/company?mode=work");
  current = project({});
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => respond(url, init)));
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  sessionStorage.clear();
});

const calls = () => vi.mocked(fetch).mock.calls.map(([url, init]) => [String(url), init as RequestInit | undefined] as const);

describe("Ứng dụng doanh nghiệp", () => {
  it("mở schema nguồn và bản ghi minh họa trước khi có bản phát hành", () => {
    window.history.replaceState({}, "", "/company");
    render(<App />);
    expect(screen.getByRole("heading", { level: 1, name: "Hồ sơ nhân sự" })).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "Dữ liệu công ty giả định" })).toBeNull();
    const overviewLink = screen.getByRole("link", { name: "Tổng quan dữ liệu" });
    const overview = screen.getByRole("region", { name: "Tổng quan dữ liệu đầu vào" });
    expect(overviewLink.getAttribute("href")).toBe(`#${overview.id}`);
    expect(overviewLink.getAttribute("aria-current")).toBe("location");
    const disclosure = screen.getByText("Masking dữ liệu").closest("summary")!;
    const buildLink = screen.getByRole("link", { name: "Dựng triple nguồn" });
    expect(buildLink.previousElementSibling).toBe(overviewLink);
    expect(buildLink.nextElementSibling).toBe(disclosure.parentElement);
    expect(screen.queryByRole("heading", { name: "Cách dựng" })).toBeNull();
    expect(disclosure.parentElement?.hasAttribute("open")).toBe(false);
    fireEvent.click(disclosure);
    expect(disclosure.parentElement?.hasAttribute("open")).toBe(true);
    expect(screen.getByRole("link", { name: "Masking 2 khóa" }).getAttribute("href")).toBe("/company?dataset=two-key");
    expect(screen.getByRole("link", { name: "Masking hết" }).getAttribute("href")).toBe("/company?dataset=masked");
    expect(screen.queryByText("Tệp nguồn")).toBeNull();
    expect(screen.getAllByRole("columnheader").map((header) => header.textContent)).toEqual(["Trường", "Ý nghĩa"]);
    expect(screen.getByText("600 bản ghi · 32 trường")).toBeTruthy();
    expect(screen.getByText("Dải lương")).toBeTruthy();
    expect(screen.getByText("Trường tốt nghiệp")).toBeTruthy();
    expect(screen.queryByRole("link", { name: /Chọn bản/ })).toBeNull();
    expect(calls()).toEqual([]);

    fireEvent.change(screen.getByRole("searchbox", { name: "Tìm trường" }), { target: { value: "medical_condition" } });
    expect(screen.getByText("Nhóm bệnh")).toBeTruthy();
    expect(screen.queryByText("Trường tốt nghiệp")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: /Bảng lương/ }));
    expect(screen.getByText("1.800 bản ghi · 3 trường")).toBeTruthy();
    expect(screen.getByText("amount_vnd")).toBeTruthy();
    expect(screen.getByLabelText("Bản ghi JSON minh họa").textContent).toContain('"month": "2026-08"');
  });

  it("chạy Masking hết theo yêu cầu và dùng mã ANO_ ở cả hai nhóm", async () => {
    const label = "Masking hết";
    const sha256 = "d".repeat(64);
    const buildPath = "/api/internal/full-masking/build";
    const pagePath = "/api/internal/full-masking/page";
    window.history.replaceState({}, "", "/company?dataset=masked");
    vi.mocked(fetch).mockImplementation(async (url, init) => {
      if (url === buildPath) return ok({
        nodes: 1177, triples: 12028, relation_count: 21,
        relations: [
          { relation: "works_on_project", subject_type: "masked", target_type: "project", triples: 705, classification: "ordinary" },
          { relation: "salary_band", subject_type: "masked", target_type: "salary_band", triples: 600, classification: "sensitive" },
        ],
        masking: { identified_keys: 0, masked_keys: 600, ordinary_triples: 11266, sensitive_triples: 762 },
        manifest: { files: { "release/full.json": { sha256 } } },
      }) as Response;
      if (url !== pagePath) throw new Error("Unexpected request " + url);
      const salary = JSON.parse(String(init?.body)).relation === "salary_band";
      const head = { id: "ANO_00001", label: "ANO_00001" };
      const tail = salary ? { id: "SALARY_BAND_02", label: "Dải lương" } : { id: "PRJ_01", label: "Dự án A" };
      return ok({ total: salary ? 600 : 705, rows: [{ head, tail }] }) as Response;
    });
    render(<App />);
    expect(screen.getByRole("link", { name: label }).getAttribute("aria-current")).toBe("page");
    expect(screen.getByRole("link", { name: "Tổng quan dữ liệu" }).getAttribute("href")).toBe("/company");
    expect(screen.getByRole("heading", { level: 1, name: label })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Cách masking hết" })).toBeTruthy();
    expect(calls()).toEqual([]);
    fireEvent.click(screen.getByRole("button", { name: "Mask dữ liệu" }));
    expect(await screen.findByText("1.177")).toBeTruthy();
    expect(screen.getByText(/dùng chung/).nextElementSibling?.textContent).toBe("600");
    expect(await screen.findByText("PRJ_01")).toBeTruthy();
    expect(screen.getByText("ANO_00001")).toBeTruthy();
    expect(calls()[0]?.[0]).toBe(buildPath);
    expect(calls()[1]?.[0]).toBe(pagePath);
    expect(JSON.parse(String(calls()[1]?.[1]?.body))).toMatchObject({
      relation: "works_on_project", subject_type: "masked", graph_sha256: sha256,
    });
    const relationship = screen.getByRole("combobox", { name: "Relationship" });
    const sensitive = within(relationship).getByRole("group", { name: "Quan hệ nhạy cảm" });
    const salary = within(sensitive).getByRole<HTMLOptionElement>("option", { name: /Dải lương/ });
    fireEvent.change(relationship, { target: { value: salary.value } });
    expect(await screen.findByText("SALARY_BAND_02")).toBeTruthy();
    expect(screen.getByText("ANO_00001")).toBeTruthy();
  });

  it("mask hai khóa theo yêu cầu và duyệt triple nhạy cảm hoặc triple thường", async () => {
    window.history.replaceState({}, "", "/company?dataset=two-key");
    const sha256 = "b".repeat(64);
    const summary = {
      nodes: 1777, triples: 12028, relation_count: 21,
      relations: [
        { relation: "works_on_project", subject_type: "identified", target_type: "project", triples: 705, classification: "ordinary" },
        { relation: "salary_band", subject_type: "masked", target_type: "salary_band", triples: 600, classification: "sensitive" },
      ],
      masking: { identified_keys: 600, masked_keys: 600, ordinary_triples: 11266, sensitive_triples: 762 },
      manifest: { seed: 4242, files: { "release/00.json": { bytes: 50, sha256 } } },
    };
    const buildPath = "/api/internal/two-key-masking/build";
    const pagePath = "/api/internal/two-key-masking/page";
    vi.mocked(fetch).mockImplementation(async (url, init) => {
      if (url === buildPath) return ok(summary) as Response;
      if (url === "/api/two-key/over-masking?corpus=15") {
        const before = { ...view, graph: {
          nodes: view.graph.nodes.filter(({ id }) => id === view.focus || id === "COND"),
          edges: view.graph.edges.filter(({ sensitive }) => sensitive),
        } };
        return ok({ corpus: "15", baseline_sha256: sha256, public_exposure: null,
          cases: [{ focus: view.focus, before, after: view }] }) as Response;
      }
      if (url !== pagePath) throw new Error("Unexpected request " + url);
      const { relation } = JSON.parse(String(init?.body));
      const sensitive = relation === "salary_band";
      const head = sensitive ? "ANO_00001" : "Nguyễn Lan";
      const tail = sensitive ? "SALARY_BAND_02" : "PRJ_01";
      return ok({ total: sensitive ? 600 : 705, rows: [{ head: { id: head, label: head }, tail: { id: tail, label: tail } }] }) as Response;
    });
    render(<App />);
    expect(screen.getByRole("link", { name: "Masking 2 khóa" }).getAttribute("aria-current")).toBe("page");
    expect(screen.getByRole("heading", { name: "Cách masking 2 khóa" })).toBeTruthy();
    expect(calls()).toEqual([]);
    fireEvent.click(screen.getByRole("button", { name: "Mask dữ liệu" }));
    expect(await screen.findByRole("heading", { name: "Kết quả masking" })).toBeTruthy();
    expect(screen.queryByText("Mã SHA-256 của bản dựng")).toBeNull();
    expect(screen.getByText("12.028")).toBeTruthy();
    expect(screen.queryByText("Quan hệ phân cấp")).toBeNull();
    expect(calls()[0]).toEqual([buildPath, { method: "POST", cache: "no-store", headers: { "X-Mach-Role": "auditor" } }]);
    expect(await screen.findByText("ANO_00001")).toBeTruthy();
    const detailRequest = calls().find(([url]) => url === pagePath)?.[1];
    expect(JSON.parse(String(detailRequest?.body))).toMatchObject({ relation: "salary_band", subject_type: "masked", graph_sha256: sha256 });
    expect(await screen.findByText("ANO_1 · corpus 00")).toBeTruthy();
    const relationship = screen.getByRole("combobox", { name: "Relationship" });
    const ordinary = within(relationship).getByRole("group", { name: "Quan hệ thường" });
    const sensitive = within(relationship).getByRole("group", { name: "Quan hệ nhạy cảm" });
    const projectOption = within(ordinary).getByRole<HTMLOptionElement>("option", { name: /Tham gia dự án/ });
    expect(within(sensitive).getByRole("option", { name: /Dải lương/ })).toBeTruthy();
    fireEvent.change(relationship, { target: { value: projectOption.value } });
    expect(await screen.findByText("Nguyễn Lan")).toBeTruthy();
    expect(screen.queryByText("ANO_00001")).toBeNull();
  });

  it("gộp bản che hết với KG công khai và xem ba bước của một mã", async () => {
    window.history.replaceState({}, "", "/company?view=over-masking-full");
    const node = (id: string, role: "masked" | "public" | "context") => ({ id, label: id, type: "skill", role });
    const edge = (source: string, target: string, relation: string, side: "release" | "public", sensitive = false) => ({
      id: `${source}|${relation}|${target}`, source, target, relation, label: relation, misfiled: false, sensitive, side,
    });
    const graph = (focus: string, nodes: ReturnType<typeof node>[], edges: ReturnType<typeof edge>[]): GraphView => ({
      focus, targets: [focus], schema_flags: 0, focus_flags: 0, graph: { nodes, edges },
      graph_counts: { shown_nodes: nodes.length, shown_edges: edges.length, truncated: false },
    });
    const release = [edge("ANO_00297", "SKILL_01", "has_skill", "release"),
      edge("ANO_00297", "PROJ_01", "works_on_project", "release"),
      edge("ANO_00297", "SALARY_BAND_02", "salary_band", "release", true)];
    const profiles = Array.from({ length: 5 }, (_, index) => `PUB_0000${index + 1}`);
    const profileNodes = profiles.map((id) => node(id, "public"));
    const matched = profiles.map((id) => edge(id, "SKILL_01", "has_skill", "public"));
    const published = [...matched, edge("PUB_00001", "SCHOOL_01", "graduated_from", "public")];
    const releaseNodes = [node("ANO_00297", "masked"), node("SKILL_01", "context"),
      node("PROJ_01", "context"), node("SALARY_BAND_02", "context")];
    const preview = {
      seed: 4242, public_exposure: "mid", release_sha256: "a".repeat(64), public_sha256: "b".repeat(64),
      merge: {
        release: { nodes: 1239, triples: 12451, people: 600, values: 639 },
        public: { nodes: 2407, triples: 13239, people: 2091, values: 316 },
        merged: { nodes: 3340, triples: 25543, people: 2691, values: 649 },
        shared_values: 306, duplicate_triples: 147, shared_by_type: { skill: 66 },
        matched_keys: 600, matched_pairs: 783826, matched_edges: 1274151,
      },
      cases: [{
        focus: "ANO_00297", candidates: 1190, sensitive: ["15 đến dưới 25 triệu VND"],
        ranking: profiles.map((id) => ({ id, matched: 1, relations: { has_skill: 1 } })),
        release: graph("ANO_00297", releaseNodes, release),
        public: graph("PUB_00001", [...profileNodes, node("SKILL_01", "context"), node("SCHOOL_01", "context")], published),
        match: graph("ANO_00297", [...releaseNodes, ...profileNodes], [...release, ...matched]),
      }],
    };
    vi.mocked(fetch).mockImplementation(async (url) => {
      if (url === "/api/two-key/over-masking-full") return ok(preview) as Response;
      throw new Error("Unexpected request " + url);
    });
    render(<App />);
    expect(screen.getByRole("link", { name: "Dữ liệu che hết", current: "page" }).getAttribute("href"))
      .toBe("/company?view=over-masking-full");
    expect(screen.getByRole("heading", { name: "Cách gộp" })).toBeTruthy();
    expect(calls()).toEqual([]);
    fireEvent.click(screen.getByRole("button", { name: "Gộp và khớp cạnh" }));
    expect(await screen.findByRole("heading", { name: "Kết quả gộp" })).toBeTruthy();
    expect(screen.getByText("306")).toBeTruthy();
    expect(calls()[0]?.[1]?.headers).toEqual({ "X-Mach-Role": "auditor" });
    expect(screen.getByTestId("company-canvas").textContent).toBe("ANO_00297,SKILL_01,PROJ_01,SALARY_BAND_02");
    fireEvent.click(screen.getByRole("button", { name: "2. Đồ thị công khai" }));
    expect(screen.getByTestId("company-canvas").textContent).toBe([...profiles, "SCHOOL_01", "SKILL_01"].join(","));
    fireEvent.click(screen.getByRole("button", { name: "3. Khớp cạnh" }));
    expect(screen.getByTestId("company-canvas").textContent?.split(",").sort())
      .toEqual(["ANO_00297", "PROJ_01", ...profiles, "SALARY_BAND_02", "SKILL_01"]);
    expect(screen.getByText("15 đến dưới 25 triệu VND")).toBeTruthy();
  });

  it("kiểm toán bản che hết, tổng quát hóa rồi kiểm toán lại", async () => {
    window.history.replaceState({}, "", "/company?view=auditoring-full");
    const marker = document.createElement("script");
    marker.type = "application/json";
    marker.id = "offline-full-mask-reports";
    marker.textContent = '{"rows":{}}';
    document.head.appendChild(marker);
    const names = ["common_neighbors", "jaccard", "adamic_adar", "resource_allocation", "weighted_anchor",
      "ppr_pagerank", "relation_path", "random_global", "random_2hop"];
    const cells = (hits: number) => Object.fromEntries(["low", "mid", "high"].map((exposure) => [exposure, {
      subjects: 600, candidates: 2091,
      methods: Object.fromEntries(names.map((name) => [name, { hits, answered: 600, rho: hits / 600, sensitive_facts_disclosed: 0 }])),
    }]));
    const changes = { generalize: { changed: 5651, removed: 0, generalized: 5651, ordinary_triples: 11266,
      retained_ordinary_fraction: 0.5, by_relation: { has_skill: 5651 } } };
    let fixed = false;
    let staleServer = true;
    const rows = (stage: string, name: string) => ({ [stage]: { mid: [{ masked_key: "ANO_00001", profile: "PUB_00009",
      identified_key: name, methods: ["jaccard"], shared_anchors: [{ relation: "has_skill", label: "Python" }] }] } });
    vi.mocked(fetch).mockImplementation(async (url) => {
      if (url === "/api/full-mask/auditoring/state") return ok({ fixed, changes: fixed ? changes : null }) as Response;
      if (url === "/api/full-mask/auditoring/fix") {
        if (staleServer) {
          return { ok: false, status: 422, json: async () => ({ detail: [{ loc: ["body"], type: "missing" }] }) } as Response;
        }
        fixed = true;
        return ok({ fixed, changes }) as Response;
      }
      if (url === "/api/full-mask/auditoring/reset") {
        fixed = false;
        return ok({ fixed, changes: null }) as Response;
      }
      if (url === "/api/full-mask/auditoring") {
        return ok(fixed
          ? { seed: 4242, release_sha256: "d".repeat(64), fixed, changes, before: null, after: { generalize: cells(78) } }
          : { seed: 4242, release_sha256: "c".repeat(64), fixed, changes: null, before: cells(249), after: null }) as Response;
      }
      if (url === "/company?view=auditoring-full") {
        const data = JSON.stringify({ rows: fixed ? rows("generalize", "Sau sửa") : rows("before", "Bản gốc thử") });
        return { ok: true, status: 200, text: async () => `<html><head><script type="application/json" id="offline-full-mask-reports">${data}</script></head></html>` } as Response;
      }
      throw new Error("Unexpected request " + url);
    });
    try {
      render(<App />);
      expect(screen.getByRole("heading", { name: "Auditoring · Dữ liệu che hết" })).toBeTruthy();
      expect(screen.getByRole("link", { name: "Dữ liệu che 2 khóa" }).getAttribute("href")).toBe("/company?view=auditoring");
      expect(screen.queryByRole("button", { name: "Fix" })).toBeNull();
      await waitFor(() => expect(screen.getByRole("button", { name: "Audit" }).hasAttribute("disabled")).toBe(false));
      fireEvent.click(screen.getByRole("button", { name: "Audit" }));
      expect(await screen.findByRole("heading", { name: "Kết quả tổng theo mức KG công khai" })).toBeTruthy();
      expect(await screen.findByText("Bản gốc thử")).toBeTruthy();
      expect(screen.queryByRole("radio")).toBeNull();
      expect(screen.queryByText("Lược bỏ giá trị hiếm")).toBeNull();
      fireEvent.click(screen.getByRole("button", { name: "Fix" }));
      expect((await screen.findByRole("alert")).textContent).toBe("Máy chủ đang chạy bản cũ, hãy khởi động lại audit_demo.");
      expect(screen.getByText("Bản gốc thử")).toBeTruthy();
      staleServer = false;
      fireEvent.click(screen.getByRole("button", { name: "Fix" }));
      expect(await screen.findByText("Đã tổng quát hóa dữ liệu. Bấm Audit để kiểm toán lại.")).toBeTruthy();
      expect(calls().filter(([url]) => url === "/api/full-mask/auditoring/fix").map(([, init]) => [init?.method, init?.body]))
        .toEqual([["POST", undefined], ["POST", undefined]]);
      fireEvent.click(screen.getByRole("button", { name: "Audit" }));
      expect(await screen.findByRole("heading", { name: "Kết quả Audit sau Tổng quát hóa" })).toBeTruthy();
      expect(screen.getAllByText("78 / 600").length).toBeGreaterThan(0);
      const comparison = screen.getByRole("region", { name: "So sánh trước và sau khi sửa" });
      expect(within(comparison).getAllByText("249 / 600").length).toBe(27);
      expect(within(comparison).getAllByText("−171").length).toBe(27);
      expect(within(comparison).getAllByText("−28,5 điểm %").length).toBe(27);
      expect(await screen.findByText("Sau sửa")).toBeTruthy();
      expect(screen.queryByRole("combobox", { name: "Bản" })).toBeNull();
      fireEvent.click(screen.getByRole("button", { name: "Về bản gốc" }));
      await waitFor(() => expect(screen.queryByRole("button", { name: "Về bản gốc" })).toBeNull());
      const resetRequest = calls().find(([url]) => url === "/api/full-mask/auditoring/reset")?.[1];
      expect([resetRequest?.method, resetRequest?.body]).toEqual(["POST", undefined]);
      fireEvent.click(screen.getByRole("button", { name: "Audit" }));
      expect(await screen.findByRole("heading", { name: "Kết quả tổng theo mức KG công khai" })).toBeTruthy();
      expect(await screen.findByText("Bản gốc thử")).toBeTruthy();
    } finally {
      marker.remove();
    }
  });

  it("so sánh kết quả Audit hai khóa trước và sau khi Fix", async () => {
    window.history.replaceState({}, "", "/company?view=auditoring");
    const marker = document.createElement("script");
    marker.type = "application/json";
    marker.id = "offline-auditoring-reports";
    marker.textContent = '{"reports":{}}';
    document.head.appendChild(marker);
    const names = ["common_neighbors", "jaccard", "adamic_adar", "resource_allocation", "weighted_anchor",
      "ppr_pagerank", "relation_path", "random_global", "random_2hop"];
    const summary = (hits: number, sha: string) => ({ seed: 4242, corpora: ["05", "10", "15"].map((corpus) => ({
      corpus, graph_sha256: sha.repeat(64), subjects: 200,
      methods: Object.fromEntries(names.map((name) => [name, { hits, rho: hits / 200, signals: 200 }])),
    })) });
    let fixed = false;
    vi.mocked(fetch).mockImplementation(async (url) => {
      if (url === "/api/two-key/auditoring") return ok(fixed ? summary(12, "b") : summary(80, "a")) as Response;
      if (url === "/api/two-key/auditoring/fix") {
        fixed = true;
        return ok({ status: "ready" }) as Response;
      }
      if (url === "/company?view=auditoring") {
        return { ok: true, status: 200, text: async () => "<html><head></head></html>" } as Response;
      }
      throw new Error("Unexpected request " + url);
    });
    try {
      render(<App />);
      fireEvent.click(screen.getByRole("button", { name: "Audit" }));
      expect(await screen.findByRole("heading", { name: "Kết quả tổng theo corpus" })).toBeTruthy();
      expect(screen.queryByRole("heading", { name: "So sánh trước và sau khi sửa" })).toBeNull();
      fireEvent.click(screen.getByRole("button", { name: "Fix" }));
      await waitFor(() => expect(screen.getByRole("button", { name: "Fix" }).hasAttribute("disabled")).toBe(false));
      fireEvent.click(screen.getByRole("button", { name: "Audit" }));
      const comparison = await screen.findByRole("region", { name: "So sánh trước và sau khi sửa" });
      expect(within(comparison).getAllByText("80 / 200").length).toBe(27);
      expect(within(comparison).getAllByText("12 / 200").length).toBe(27);
      expect(within(comparison).getAllByText("−68").length).toBe(27);
      expect(within(comparison).getAllByText("−34 điểm %").length).toBe(27);
    } finally {
      marker.remove();
    }
  });

  it("dựng triple theo yêu cầu và xem chi tiết từ kết quả trả về", async () => {
    window.history.replaceState({}, "", "/company");
    const examples = Array.from({ length: 12 }, (_, index) => ({
      head: { id: `DEP_${index + 1}`, label: index === 0 ? "Kỹ thuật nền tảng" : `Phòng ban ${index + 1}` },
      tail: { id: "BRANCH_01", label: "Chi nhánh Hà Nội" },
    }));
    const summary = {
      nodes: 14, triples: 13, relation_count: 2,
      relations: [
        { relation: "department_in_branch", subject_type: "department", target_type: "branch", triples: 12 },
        { relation: "salary_band", subject_type: "employee", target_type: "salary_band", triples: 1 },
      ],
      manifest: { seed: 4242, files: { "source_triples.json": { bytes: 50, sha256: "a".repeat(64) } } },
    };
    vi.mocked(fetch).mockImplementation(async (url, init) => {
      if (url === "/api/source-triples/build") return ok(summary) as Response;
      const { relation, offset, limit } = JSON.parse(String(init?.body));
      const rows = relation === "salary_band" ? [{ head: { id: "SRC_00001", label: "Nguyễn Văn An" },
        tail: { id: "SALARY_BAND_02", label: "15 đến dưới 25 triệu VND" } }] : examples;
      return ok({ total: rows.length, rows: rows.slice(offset, offset + limit) }) as Response;
    });
    const { rerender } = render(<App />);
    window.history.replaceState({}, "", screen.getByRole("link", { name: "Dựng triple nguồn" }).getAttribute("href")!);
    rerender(<App />);
    expect(screen.getByRole("link", { name: "Dựng triple nguồn" }).getAttribute("aria-current")).toBe("page");
    expect(screen.getByRole("heading", { name: "Cách dựng" })).toBeTruthy();
    expect(calls()).toEqual([]);
    fireEvent.click(screen.getByRole("button", { name: "Dựng triple" }));
    expect(await screen.findByRole("heading", { name: "Kết quả dựng triple" })).toBeTruthy();
    expect(screen.queryByText(/SHA-256/)).toBeNull();
    expect(calls()[0]).toEqual(["/api/source-triples/build", { method: "POST", cache: "no-store" }]);
    expect(await screen.findByText("Kỹ thuật nền tảng")).toBeTruthy();
    expect(calls()[1]?.[0]).toBe("/api/internal/source-triples/page");
    expect(calls()[1]?.[1]?.headers).toMatchObject({ "X-Mach-Role": "auditor" });
    expect(screen.getAllByText("Chi nhánh Hà Nội")).toHaveLength(10);
    const relationship = screen.getByRole("combobox", { name: "Relationship" });
    expect(screen.getByRole("columnheader", { name: "Head" })).toBeTruthy();
    expect(screen.getByRole("columnheader", { name: "Tail" })).toBeTruthy();
    expect(screen.getByText("1–10 / 12 triples")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Trang sau" }));
    expect(await screen.findByText("11–12 / 12 triples")).toBeTruthy();
    expect(screen.getByText("Phòng ban 12")).toBeTruthy();
    fireEvent.change(relationship, { target: { value: "1" } });
    const employee = await screen.findByRole("cell", { name: "Nguyễn Văn An SRC_00001" });
    expect(employee.firstChild?.textContent).toBe("Nguyễn Văn An");
    expect(employee.querySelector("small code")?.textContent).toBe("SRC_00001");
    expect(screen.getByText("SALARY_BAND_02")).toBeTruthy();
    fireEvent.change(relationship, { target: { value: "0" } });
    expect(await screen.findByText("1–10 / 12 triples")).toBeTruthy();
  });

  it("khai báo dữ liệu, duyệt bảng quan hệ rồi xem bản phát hành", async () => {
    render(<App />);
    fireEvent.click(await screen.findByRole("button", { name: /Lưu cấu hình/ }));
    const [, configure] = calls().find(([url]) => url === "/api/two-key/configure")!;
    expect(JSON.parse(String(configure?.body))).toMatchObject({ revision: 0, dataset: "4242" });
    expect((configure?.headers as Record<string, string>)["X-Mach-Role"]).toBe("steward");

    fireEvent.click(await screen.findByRole("button", { name: /Duyệt bảng quan hệ/ }));
    const canvas = await screen.findByTestId("company-canvas");
    expect(canvas.textContent).toContain("ANO_1");
    expect(calls().some(([url]) => url.startsWith("/api/two-key/graph?corpus=15&exposure=none"))).toBe(true);
    expect(calls().some(([url]) => url === "/api/two-key/build")).toBe(false);
  });

  it("hiện ba mức đo, cổng phát hành và ghi kết quả kiểm toán", async () => {
    current = project({ revision: 3, configuration, policy: { approved: true }, graph: graphEntry });
    render(<App />);
    expect(await screen.findByText("68 / 600")).toBeTruthy();
    expect(screen.getByText(/Cờ schema ≤ 0 \(hiện 2\.209\)/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /Ghi kết quả kiểm toán/ }));
    await screen.findByText(/Đã ghi kết quả kiểm toán/);
    const [, audit] = calls().find(([url]) => url === "/api/two-key/audit")!;
    expect(JSON.parse(String(audit?.body))).toEqual({ revision: 3 });
  });

  it("ước lượng lỗi gán nhãn của bản nháp và giữ bản 00 cho phân tích độ nhạy", async () => {
    current = project({ revision: 3, configuration, policy: { approved: true }, graph: graphEntry });
    render(<App />);
    expect(await screen.findByText("Ước lượng lỗi gán nhãn của bản nháp")).toBeTruthy();
    expect(screen.getByText(/Wilson 95% 14,4% – 35,4%/)).toBeTruthy();
    expect(screen.getAllByText("Gán nhãn đúng").length).toBe(2);
    expect(screen.getAllByText("Gán nhầm 15%").length).toBe(2);
  });

  it("đối chiếu với bản gán nhãn đúng sau khi sửa nhãn và phát hành", async () => {
    const version = "c".repeat(64);
    current = project({
      revision: 8, configuration, policy: { approved: true }, graph: graphEntry, audit: { status: "ready", metrics: cell },
      proposal: { solution: "A", proposal_id: "pA", label: "" }, approval: { proposal_id: "pA", role: "steward", revision: 6 },
      reaudit: { status: "ready", version, solution: "A", metrics: repaired, release_sha256: "r", pdf_status: "not_requested" },
      publication: { version, release_sha256: "r" },
    });
    render(<App />);
    expect(await screen.findByText("Đối chiếu với bản gán nhãn đúng (00)")).toBeTruthy();
    expect(screen.getByText("Đã phát hành dữ liệu.")).toBeTruthy();
    expect(screen.queryByText(version.slice(0, 12))).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: /Xem đồ thị bản gán nhãn đúng/ }));
    await waitFor(() => expect(calls().some(([url]) => url === "/api/two-key/graph?corpus=00&exposure=none&target=ANO_1")).toBe(true));
  });

  it("đánh dấu giải pháp làm tăng rủi ro và chỉ Steward được duyệt", async () => {
    current = project({ revision: 4, configuration, policy: { approved: true }, graph: graphEntry, audit: { status: "ready", metrics: cell } });
    render(<App />);
    expect(await screen.findByText("Tăng rủi ro")).toBeTruthy();
    expect(screen.getByText("Về 0 vi phạm")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Đề xuất A" }));
    expect(await screen.findByRole("button", { name: /Duyệt giải pháp A/ })).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Vai trò mô phỏng"), { target: { value: "auditor" } });
    await waitFor(() => expect(calls().some(([url, init]) => url === "/api/two-key/project"
      && (init?.headers as Record<string, string>)["X-Mach-Role"] === "auditor")).toBe(true));
    expect((screen.getByRole("button", { name: /Duyệt giải pháp A/ }) as HTMLButtonElement).disabled).toBe(true);
  });
});

describe("companyScene và tệp đối chiếu", () => {
  it("đặt cầu nối giữa mã đã masking và node tên, tô cạnh bị chuyển", () => {
    const scene = companyScene(view, "15");
    expect([...scene.frame.anchors].sort()).toEqual(["COND", "PRJ"]);
    expect(scene.candidates.sort()).toEqual(["Lan", "Minh"]);
    expect(scene.frame.colors[0]).toBe(palette.added);
    expect(scene.frame.colors[1]).toBe(palette.sensitive);
    expect(scene.frame.tints?.get("PRJ")).toBe(palette.anchor);
    expect(scene.model.positions["2"]["ANO_1"].x).toBeLessThan(scene.model.positions["2"]["PRJ"].x);
    expect(scene.model.positions["2"]["PRJ"].x).toBeLessThan(scene.model.positions["2"]["Lan"].x);
    expect(scene.bridges.find((bridge) => bridge.id === "PRJ")).toMatchObject({ viaMisfiled: true, named: 2 });
  });

  it("chỉ nhận tệp đúng seed, corpus, bản phát hành và mã đang xem", () => {
    const expected = { seed: 4242, variant: "standard", corpus: "15", sha256: "g15", target: "ANO_1" };
    const file = { dataset: "company_minh_hoa", seed: 4242, variant: "standard", corpus: "15", graph_sha256: "g15",
                   target: "ANO_1", identified_key: "Lan" };
    expect(readRevealFile(JSON.stringify(file), expected)).toEqual({ target: "ANO_1", identified: "Lan" });
    expect(() => readRevealFile(JSON.stringify({ ...file, target: "ANO_2" }), expected)).toThrow(/ANO_2/);
    expect(() => readRevealFile(JSON.stringify({ ...file, graph_sha256: "other" }), expected)).toThrow(/bản phát hành khác/);
    expect(() => readRevealFile("không phải json", expected)).toThrow(/JSON/);
  });
});

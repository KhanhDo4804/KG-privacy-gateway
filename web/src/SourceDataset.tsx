import { useEffect, useState } from "react";
import { Database, FileJson2, Search, Table2 } from "lucide-react";
import Header from "./Header";
import DatasetNavigation, { sourceOverviewId } from "./DatasetNavigation";
import { count } from "./companyModel";
import type { SourceCollection, SourceProfile } from "./sourceProfile";
import "./sourceDataset.css";

function sampleFor(collection: SourceCollection) {
  const fields = collection.groups.flatMap((group) => group.fields);
  const sample = collection.shape === "tuple" ? fields.map((field) => field.example)
    : Object.fromEntries(fields.map((field) => [field.key, field.example]));
  return JSON.stringify(sample, null, 2);
}

function CollectionView({ collection }: { collection: SourceCollection }) {
  const [query, setQuery] = useState("");
  const term = query.trim().toLocaleLowerCase("vi");
  const groups = collection.groups.map((group) => ({ ...group,
    fields: group.fields.filter((field) => `${field.key} ${field.label}`.toLocaleLowerCase("vi").includes(term)),
  })).filter((group) => group.fields.length);
  const fields = collection.groups.reduce((total, group) => total + group.fields.length, 0);

  return (
    <section className="source-collection" aria-label={collection.label}>
      <div className="source-collection-heading">
        <h2>{collection.label} <code>{collection.key}</code></h2>
        <p>{collection.description}</p>
        <p className="source-collection-count">{count(collection.records)} bản ghi · {fields} {collection.shape === "tuple" ? "vị trí" : "trường"}</p>
      </div>
      <div className="source-collection-grid">
        <div className="source-fields-panel">
          <div className="source-panel-head">
            <h3><Table2 size={17} aria-hidden="true" /> Danh mục trường</h3>
            <label className="source-search"><Search size={16} aria-hidden="true" />
              <input type="search" aria-label="Tìm trường" placeholder="Tìm trường" value={query} onChange={(event) => setQuery(event.target.value)} />
            </label>
          </div>
          {groups.length ? <div className="source-table-wrap">
            <table className="source-fields">
              <thead><tr><th scope="col">Trường</th><th scope="col">Ý nghĩa</th></tr></thead>
              {groups.map((group) => <tbody key={group.label}>
                <tr className="source-group"><th scope="rowgroup" colSpan={2}>{group.label}</th></tr>
                {group.fields.map((field) => <tr key={field.key}>
                  <th scope="row">{field.label}<code>{collection.shape === "tuple" ? `[${field.key}]` : field.key}</code></th>
                  <td>{field.description}{field.nullable && <small>Có thể để trống</small>}</td>
                </tr>)}
              </tbody>)}
            </table>
          </div> : <p className="source-empty" role="status">Không tìm thấy trường phù hợp.</p>}
        </div>
        <aside className="source-sample">
          <div className="source-panel-head"><h3><FileJson2 size={18} aria-hidden="true" /> Ví dụ một bản ghi</h3></div>
          <p>Giá trị tự tạo để minh họa cấu trúc dữ liệu.</p>
          <pre tabIndex={0} aria-label="Bản ghi JSON minh họa"><code>{sampleFor(collection)}</code></pre>
        </aside>
      </div>
    </section>
  );
}

export default function SourceDataset({ profile }: { profile: SourceProfile }) {
  const [selected, setSelected] = useState<string>();
  const current = profile.collections.find((collection) => collection.key === selected) ?? profile.collections[0];
  useEffect(() => { document.title = `${profile.name} · Dữ liệu đầu vào · Gateway`; }, [profile.name]);

  return (
    <>
      <Header flow="business" />
      <main className="source-dataset">
        <div className="source-layout">
          <DatasetNavigation />
          <div className="source-overview">
            <section id={sourceOverviewId} className="source-hero" aria-label="Tổng quan dữ liệu đầu vào" tabIndex={-1}>
              <p className="source-hero-tag"><Database size={16} aria-hidden="true" /> Dữ liệu đầu vào</p>
              <h1>{profile.name}</h1>
              <p className="source-hero-description">{profile.description}</p>
            </section>
            <dl className="source-metrics" aria-label="Quy mô dữ liệu đầu vào">
              {profile.metrics.map(({ label, value }) => <div key={label}><dt>{label}</dt><dd>{count(value)}</dd></div>)}
            </dl>
            <section className="source-browser" aria-labelledby="source-browser-title">
              <h2 id="source-browser-title">Cấu trúc dữ liệu</h2>
              <div className="source-collections" role="group" aria-label="Các tập bản ghi">
                {profile.collections.map((collection) => <button key={collection.key} type="button"
                  aria-pressed={current?.key === collection.key} onClick={() => setSelected(collection.key)}>
                  {collection.label}<span>{count(collection.records)}</span>
                </button>)}
              </div>
              {current && <CollectionView key={`${profile.name}:${current.key}`} collection={current} />}
            </section>
          </div>
        </div>
      </main>
    </>
  );
}

import { useEffect } from "react";
import Auditoring from "./Auditoring";
import FullMaskAuditoring from "./FullMaskAuditoring";
import DatasetNavigation, { anonymizationModes, auditoringPages, overMaskingModes, sourceTriplesPage } from "./DatasetNavigation";
import Header from "./Header";
import OverMasking from "./OverMasking";
import SourceDataset from "./SourceDataset";
import SourceTripleBuilder from "./SourceTripleBuilder";
import { minhHoaSource } from "./minhHoaSource";

export default function DatasetWorkspace({ dataset, view }: { dataset: string | null; view: string | null }) {
  const page = auditoringPages.find(({ id }) => id === view)
    ?? overMaskingModes.find(({ id }) => id === view)
    ?? anonymizationModes.find(({ id }) => id === dataset)
    ?? (view === sourceTriplesPage.id ? sourceTriplesPage : undefined);
  useEffect(() => {
    if (page) document.title = `${"title" in page ? page.title : page.label} · Gateway`;
  }, [page]);

  if (!page) return <SourceDataset profile={minhHoaSource} />;

  return (
    <>
      <Header flow="business" />
      <main className="source-dataset">
        <div className="source-layout">
          <DatasetNavigation page={page.id} />
          <section className="source-overview" aria-labelledby="dataset-workspace-title">
            <h1 id="dataset-workspace-title">{"title" in page ? page.title : page.label}</h1>
            {page.id === "auditoring" ? <Auditoring />
              : page.id === "auditoring-full" ? <FullMaskAuditoring />
              : page.id === sourceTriplesPage.id ? <SourceTripleBuilder />
              : page.id === "over-masking-two-key" ? <OverMasking />
              : page.id === "over-masking-full" ? <OverMasking full />
              : <SourceTripleBuilder key={page.id} variant={page.id} />}
          </section>
        </div>
      </main>
    </>
  );
}

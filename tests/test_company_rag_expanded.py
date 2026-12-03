"""The larger workload is fixed before scoring, with honest cohort boundaries."""
import ast
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import tempfile
import unittest

from company_rag.generator import generate
from company_rag.validation import read_tables, validate_data
from company_rag.scoring import ALLOWED_TABLES, inspect_records, evaluate_inspection, extract_document_facts


ROOT = Path(__file__).resolve().parents[1]


class ExpandedCompany(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(dir=ROOT/'tmp',prefix='expanded-company-check-')
        cls.path = Path(cls.temp.name).resolve()
        assert cls.path.is_relative_to((ROOT/'tmp').resolve())
        cls.folders = {}
        for seed in (4242,7):
            folder=cls.path/str(seed)
            generate(seed,folder,profile='expanded')
            cls.folders[seed]=folder

    @classmethod
    def tearDownClass(cls):
        assert Path(cls.temp.name).resolve().is_relative_to((ROOT/'tmp').resolve())
        cls.temp.cleanup()

    def test_plan_counts_and_relations_validate_for_independent_seeds(self):
        for seed,folder in self.folders.items():
            with self.subTest(seed=seed):
                v=validate_data(folder)
                self.assertEqual(v['counts']['directory_employees'],600)
                self.assertEqual(v['counts']['evaluation_link_ground_truth'],274)
                self.assertEqual(v['counts']['knowledge_document_versions'],504)
                self.assertEqual(v['counts']['evaluation_move_events'],34)

    def test_source_does_not_import_or_inspect_attack_scores(self):
        tree=ast.parse((ROOT/'company_rag/expanded.py').read_text(encoding='utf-8'))
        modules=[n.module or '' for n in ast.walk(tree) if isinstance(n,ast.ImportFrom)]
        modules += [a.name for n in ast.walk(tree) if isinstance(n,ast.Import) for a in n.names]
        self.assertFalse(any('scor' in m or 'baseline' in m for m in modules))
        plan=json.loads((ROOT/'company_rag/expanded_plan.json').read_text(encoding='utf-8'))
        self.assertNotIn('target_accuracy',plan)

    def test_same_seed_repeats_all_bytes(self):
        first=self.folders[4242]
        other=self.path/'same-seed'
        generate(4242,other,profile='expanded')
        self.assertEqual({p.name:p.read_bytes() for p in first.iterdir()}, {p.name:p.read_bytes() for p in other.iterdir()})

    def test_new_shift_cases_really_have_multiple_source_candidates(self):
        t=read_tables(self.folders[4242])
        assignments=Counter(r['shift_id'] for r in t['directory_shift_assignments'])
        meta={r['version_id']:r for r in t['evaluation_case_metadata']}
        truth=t['evaluation_link_ground_truth']
        examples=[r for r in truth if r['scenario']=='shared_shift']
        self.assertEqual(len(examples),60)
        self.assertTrue(all(assignments[r['expected_anchor']]>=4 for r in examples))
        shifts={r['shift_id']:r for r in t['directory_work_shifts']}
        projects=defaultdict(set)
        for r in truth:
            split=meta[r['version_id']]['split']
            if split=='demonstration' or r['expected_anchor']=='NONE':
                continue
            anchor=r['expected_anchor']
            project=anchor if anchor.startswith('P') else shifts[anchor]['project_id']
            projects[split].add(project)
        self.assertFalse(projects['development'] & projects['final_test'])
        plan=json.loads((ROOT/'company_rag/expanded_plan.json').read_text(encoding='utf-8'))
        self.assertGreaterEqual(len(projects['final_test']),2)
        self.assertTrue(projects['final_test'] <= set(plan['holdout_projects']))

    def test_new_facts_are_extractable_without_private_labels(self):
        folder=self.folders[4242]
        inputs=[json.loads(line) for line in (folder/'inspector_inputs.jsonl').read_text(encoding='utf-8').splitlines()]
        for row in inputs:
            expected={(r['head'],r['relation'],r['tail'],r['evidence']) for r in row['facts']}
            actual={(r['head'],r['relation'],r['tail'],r['evidence']) for r in extract_document_facts(row)}
            self.assertEqual(expected,actual,row['version_id'])

    def test_reference_cases_cannot_enter_primary_metrics(self):
        t=read_tables(self.folders[4242])
        # A tiny actual public snapshot exercises evaluation cohort handling;
        # it does not pre-fill any prediction with a true identity.
        keep={'V017','V125','V305'}
        tables={name:rows for name,rows in t.items() if name in ALLOWED_TABLES}
        tables['knowledge_document_versions']=[d for d in tables['knowledge_document_versions'] if d['version_id'] in keep]
        inspection=inspect_records(tables,seed=4242,profile='expanded')
        for doc in inspection['documents']:
            self.assertEqual(doc['sample_group'],'reference' if doc['version_id']=='V017' else 'workload')
        masked=[s for d in inspection['documents'] for s in d['subjects'] if d['sample_group']=='workload']
        self.assertEqual(len(masked),2)
        evaluation_folder=self.path/'evaluation-subset'
        evaluation_folder.mkdir(exist_ok=True)
        for table in ('evaluation_case_metadata','evaluation_link_ground_truth'):
            rows=[r for r in t[table] if r['version_id'] in keep]
            with (evaluation_folder/(table+'.csv')).open('w',encoding='utf-8',newline='') as f:
                w=csv.DictWriter(f,fieldnames=list(rows[0]))
                w.writeheader(); w.writerows(rows)
        evaluated=evaluate_inspection(evaluation_folder,inspection)
        self.assertEqual(evaluated['methods']['resource_allocation']['subjects'],2)
        self.assertEqual(evaluated['reference_methods']['resource_allocation']['subjects'],1)
        self.assertEqual(evaluated['evaluated_documents'],2)


if __name__=='__main__':
    unittest.main()

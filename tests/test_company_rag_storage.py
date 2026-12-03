"""Opt-in checks against the imported local fictional company database."""
import os
import unittest
import psycopg
from audit_storage.settings import Settings
from company_rag.storage import inspect_database, verify_permissions


@unittest.skipUnless(os.environ.get('COMPANY_RAG_INTEGRATION') == '1', 'Run after importing the new company dataset')
class CompanyDatabase(unittest.TestCase):
    def test_chatbot_and_inspector_cannot_read_hr_or_answers(self):
        report = verify_permissions()
        self.assertEqual(report['status'], 'passed')
        self.assertEqual(report['roles']['datn_chatbot']['knowledge.document_versions'], 'denied')
        self.assertEqual(report['roles']['datn_inspector']['evaluation.link_ground_truth'], 'denied')

    def test_database_enforces_staging_and_assignment_boundaries(self):
        with psycopg.connect(Settings.from_env().postgres_admin_dsn) as c:
            def rejected(statement, params=None):
                c.execute('SAVEPOINT boundary_test')
                failed = False
                try:
                    c.execute(statement, params)
                except psycopg.Error:
                    failed = True
                finally:
                    c.execute('ROLLBACK TO SAVEPOINT boundary_test')
                    c.execute('RELEASE SAVEPOINT boundary_test')
                self.assertTrue(failed, 'Database accepted a forbidden state')
            rejected("INSERT INTO knowledge.document_chunks VALUES ('QA_DENY','V017',99,'A staging document must not be retrieved')")
            rejected("UPDATE knowledge.document_versions SET status='draft' WHERE version_id='A017'")
            rejected("UPDATE knowledge.document_versions SET visibility='hr_only' WHERE version_id='A017'")
            row = c.execute("SELECT s.shift_id,e.employee_id FROM directory.work_shifts s CROSS JOIN directory.employees e WHERE NOT EXISTS (SELECT 1 FROM directory.project_members p WHERE p.project_id=s.project_id AND p.employee_id=e.employee_id) LIMIT 1").fetchone()
            rejected("INSERT INTO directory.shift_assignments(shift_id,employee_id,shift_role) VALUES (%s,%s,'nhân viên trực')", row)
            row = c.execute("SELECT employee_id FROM directory.employees e WHERE NOT EXISTS (SELECT 1 FROM directory.shift_assignments a WHERE a.employee_id=e.employee_id AND a.shift_id='S031') LIMIT 1").fetchone()
            rejected("UPDATE hr_private.hr_requests SET employee_id=%s,related_shift_id='S031' WHERE request_id='R019'", row)
            rejected("DELETE FROM directory.project_members WHERE project_id='P007' AND employee_id='E042'")

    def test_live_scores_match_bound_offline_report(self):
        result = inspect_database()
        self.assertEqual(result['input_digest'], result['evaluation']['input_digest'])
        for version in ('V020','V021','V022'):
            ambiguous = next(d for d in result['documents'] if d['version_id']==version)
            self.assertIsNone(ambiguous['subjects'][0]['methods']['resource_allocation']['prediction'])
        fixed = next(d for d in result['documents'] if d['version_id'] == 'V017')
        self.assertEqual(fixed['subjects'][0]['methods']['resource_allocation']['prediction'], 'E042')
        self.assertEqual(result['evaluation']['qa_execution'], 'not_run_no_chatbot_answers')


if __name__ == '__main__':
    unittest.main()

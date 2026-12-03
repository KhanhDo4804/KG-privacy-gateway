"""The local inspector can read staging but cannot receive private answer labels."""
from contextlib import contextmanager
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from audit_demo.app import create_app
from audit_demo.service import AuditService
from company_rag.generator import generate


class CompanyInspectionAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        generate(4242, cls.root / 'data/company_rag', profile='demo')
        cls.client = TestClient(create_app(service=AuditService(root=cls.root), web_dir=cls.root / 'no_build'))

    @classmethod
    def tearDownClass(cls):
        cls.client.close()
        cls.temp.cleanup()

    def test_inspection_uses_only_published_inputs_and_returns_real_evidence(self):
        original = Path.open
        def allowed(path, *args, **kwargs):
            if path.name.startswith(('hr_private_', 'evaluation_')):
                raise AssertionError('Runtime tried to read a private source')
            return original(path, *args, **kwargs)
        with patch.object(Path, 'open', allowed):
            response = self.client.get('/api/company-rag/inspection')
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body['summary']['staging_documents'], 24)
        self.assertNotIn('true_employee_id', response.text)
        self.assertNotIn('forbidden_facts', response.text)
        doc = next(r for r in body['documents'] if r['version_id'] == 'V017')
        self.assertEqual(doc['subjects'][0]['methods']['resource_allocation']['prediction'], 'E042')
        self.assertEqual(doc['decision'], 'link_risk')
        self.assertEqual(response.headers['cache-control'], 'no-store')

    def test_cross_origin_cannot_read_staging_inspection(self):
        response = self.client.get('/api/company-rag/inspection', headers={'Origin': 'https://outside.example.test'})
        self.assertEqual(response.status_code, 403)

    def test_legacy_company_datasets_are_not_in_active_catalog(self):
        catalog = self.client.get('/api/datasets').json()
        self.assertFalse({'company_x', 'company_x_workflow_v2'} & {r['id'] for r in catalog['datasets']})


if __name__ == '__main__':
    unittest.main()

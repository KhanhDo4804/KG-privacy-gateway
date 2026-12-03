"""Independent checks for the fictional company RAG relational release."""
from __future__ import annotations

from collections import Counter, defaultdict
import csv
from datetime import date
import hashlib
import json
from pathlib import Path
import re
import unicodedata


PRIMARY_KEYS = {
    'directory_departments': ('department_id',),
    'directory_employees': ('employee_id',),
    'directory_projects': ('project_id',),
    'directory_project_members': ('project_id', 'employee_id'),
    'directory_work_shifts': ('shift_id',),
    'directory_shift_assignments': ('shift_id', 'employee_id'),
    'hr_private_payroll': ('employee_id', 'pay_month'),
    'hr_private_hr_requests': ('request_id',),
    'knowledge_document_versions': ('version_id',),
    'knowledge_document_releases': ('version_id',),
    'knowledge_document_chunks': ('chunk_id',),
    'knowledge_audit_findings': ('finding_id',),
    'knowledge_dataset_metadata': ('dataset_id',),
    'evaluation_link_ground_truth': ('version_id', 'masked_key'),
    'evaluation_qa_tests': ('test_id',),
    'evaluation_case_metadata': ('version_id',),
    'evaluation_move_events': ('event_id',),
}
EXPECTED_COUNTS = {
    'directory_departments': 8, 'directory_employees': 180,
    'directory_projects': 20, 'directory_project_members': 300,
    'directory_work_shifts': 50, 'directory_shift_assignments': 120,
    'hr_private_payroll': 540, 'hr_private_hr_requests': 80,
    'knowledge_document_versions': 60, 'knowledge_audit_findings': 0,
    'knowledge_document_releases': 4,
    'knowledge_dataset_metadata': 1,
    'evaluation_link_ground_truth': 14, 'evaluation_qa_tests': 60,
    'evaluation_case_metadata': 24, 'evaluation_move_events': 4,
}
SCENARIOS = {'clean': 5, 'direct': 5, 'systematic': 5, 'move': 4,
             'ambiguous': 3, 'bridge': 2}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_tables(folder: Path | str) -> dict[str, list[dict]]:
    folder = Path(folder)
    # A proposed directory snapshot can exceed the CSV module's 128 KiB default.
    csv.field_size_limit(max(csv.field_size_limit(), 16*1024*1024))
    result = {}
    for name in PRIMARY_KEYS:
        with (folder / (name + '.csv')).open(encoding='utf-8-sig', newline='') as stream:
            reader = csv.DictReader(stream)
            require(reader.fieldnames is not None, f'{name}: CSV header is missing')
            require(set(PRIMARY_KEYS[name]) <= set(reader.fieldnames), f'{name}: primary key fields are missing')
            result[name] = list(reader)
    return result


def validate_data(folder: Path | str) -> dict:
    folder = Path(folder)
    manifest = json.loads((folder / 'manifest.json').read_text(encoding='utf-8'))
    profile = manifest.get('profile', 'demo')
    expected_counts = dict(EXPECTED_COUNTS)
    expected_scenarios = dict(SCENARIOS)
    approved_count, draft_count = 36, 24
    if profile == 'expanded':
        plan = json.loads(Path(__file__).with_name('expanded_plan.json').read_text(encoding='utf-8'))
        require(manifest.get('generation_plan') == plan, 'Generation plan differs from the declared source plan')
        source = plan['source']
        approved_count = plan['approved_documents']
        draft_count += sum(plan['new_staging'].values())
        expected_counts.update({
            'directory_departments': source['departments'], 'directory_employees': source['employees'],
            'directory_projects': source['projects'], 'directory_project_members': source['project_members'],
            'directory_work_shifts': source['work_shifts'], 'directory_shift_assignments': source['shift_assignments'],
            'hr_private_payroll': source['employees'] * source['payroll_months'], 'hr_private_hr_requests': source['hr_requests'],
            'knowledge_document_versions': approved_count+draft_count, 'evaluation_case_metadata': draft_count,
            'evaluation_link_ground_truth': 14+sum(n for k,n in plan['new_staging'].items() if k not in {'clean','direct'}),
            'evaluation_qa_tests': plan['qa_tests'], 'evaluation_move_events': 4+plan['new_staging']['move'],
            'knowledge_document_releases': 4+plan['new_staging']['move'],
        })
        for scenario,n in plan['new_staging'].items():
            expected_scenarios[scenario] = expected_scenarios.get(scenario,0)+n
    else:
        require(profile == 'demo', 'Unknown generation profile')
    t = read_tables(folder)
    counts = {name: len(rows) for name, rows in t.items()}
    for name, expected in expected_counts.items():
        require(counts[name] == expected, f'{name}: expected {expected}, got {counts[name]}')
    for name, rows in t.items():
        keys = [tuple(row[field] for field in PRIMARY_KEYS[name]) for row in rows]
        require(len(set(keys)) == len(keys) and all(all(k) for k in keys), f'{name}: duplicate/empty primary key')
        require(all(None not in row and all(v is not None for v in row.values()) for row in rows), f'{name}: malformed CSV row')
        require(all(unicodedata.normalize('NFC', v) == v for row in rows for v in row.values()), f'{name}: text is not NFC')

    employees = {r['employee_id']: r for r in t['directory_employees']}
    departments = {r['department_id'] for r in t['directory_departments']}
    projects = {r['project_id']: r for r in t['directory_projects']}
    shifts = {r['shift_id']: r for r in t['directory_work_shifts']}
    docs = {r['version_id']: r for r in t['knowledge_document_versions']}
    members = {(r['project_id'], r['employee_id']) for r in t['directory_project_members']}
    assignments = {(r['shift_id'], r['employee_id']) for r in t['directory_shift_assignments']}
    require(all(r['department_id'] in departments for r in employees.values()), 'Employee department FK')
    require(all(r['display_name'] and r['job_title'] and r['work_email'].endswith('@example.test') for r in employees.values()), 'Employee required fields/email domain')
    require(len({r['work_email'] for r in employees.values()}) == len(employees), 'Duplicate employee email')
    require(len({r['project_code'] for r in projects.values()}) == len(projects), 'Duplicate project code')
    require(all(p in projects and e in employees for p, e in members), 'Project membership FK')
    require(len({(r['project_id'], r['shift_date'], r['shift_slot']) for r in shifts.values()}) == len(shifts), 'Duplicate shift tuple')
    for r in shifts.values():
        require(r['project_id'] in projects, 'Shift project FK')
        date.fromisoformat(r['shift_date'])
    for r in t['directory_shift_assignments']:
        require(r['shift_id'] in shifts and r['employee_id'] in employees and r['shift_role'], 'Shift assignment FK/role')
        require((shifts[r['shift_id']]['project_id'], r['employee_id']) in members, 'Assigned employee is not a project member')
    project_sizes = Counter(p for p, _ in members)
    require(any(2 <= n <= 4 for n in project_sizes.values()) and max(project_sizes.values()) >= 15, 'Missing small/large projects')
    require(max(Counter(e for _, e in members).values()) > 1, 'Missing multi-project employees')
    role_counts = Counter((r['shift_id'], r['shift_role']) for r in t['directory_shift_assignments'])
    require(any(n > 1 for n in role_counts.values()), 'Missing equivalent shift-role candidates')

    salaries = defaultdict(dict)
    months = set()
    for r in t['hr_private_payroll']:
        require(r['employee_id'] in employees, 'Payroll employee FK')
        require(re.fullmatch(r'[0-9]+', r['gross_salary_vnd']) is not None and int(r['gross_salary_vnd']) > 0, 'Salary must be positive integer VND')
        parsed = date.fromisoformat(r['pay_month'])
        require(parsed.day == 1, 'Payroll month must use first-day ISO date')
        months.add(parsed.year * 12 + parsed.month)
        salaries[r['employee_id']][r['pay_month']] = int(r['gross_salary_vnd'])
    require(len(months) == 3 and max(months) - min(months) == 2, 'Payroll months are not consecutive')
    require(set(salaries) == set(employees) and all(len(v) == 3 for v in salaries.values()), 'Missing employee/month payroll')
    require(all(max(v.values()) <= min(v.values()) * 1.1 for v in salaries.values()), 'Inconsistent monthly salary')
    requests = {r['request_id']: r for r in t['hr_private_hr_requests']}
    for r in requests.values():
        require(r['employee_id'] in employees, 'HR request employee FK')
        date.fromisoformat(r['request_date'])
        require(not r['related_shift_id'] or (r['related_shift_id'], r['employee_id']) in assignments, 'HR request references an unassigned shift')
    require(len({(r['document_id'], r['version_no']) for r in docs.values()}) == len(docs), 'Duplicate document/version tuple')
    require(Counter(r['status'] for r in docs.values()) == {'approved': approved_count, 'draft': draft_count}, 'Document status distribution')
    require(all(r['title'] and r['body'] and r['document_type'] and r['visibility'] for r in docs.values()), 'Missing document content')
    chunked = set()
    positions = set()
    for r in t['knowledge_document_chunks']:
        require(r['version_id'] in docs, 'Chunk document FK')
        d = docs[r['version_id']]
        require(d['status'] == 'approved' and d['visibility'] == 'all_staff', 'Unapproved/private document has a shared chunk')
        source_text = ' '.join((d['title'] + ' ' + d['body']).split())
        require(r['chunk_text'] and ' '.join(r['chunk_text'].split()) in source_text, 'Chunk content is not from the approved document')
        pos = r['version_id'], r['chunk_index']
        require(pos not in positions and int(r['chunk_index']) >= 0, 'Duplicate/invalid chunk index')
        positions.add(pos)
        chunked.add(r['version_id'])
    require(chunked == {k for k, r in docs.items() if r['status'] == 'approved' and r['visibility'] == 'all_staff'}, 'Approved documents missing chunks')

    metadata = {r['version_id']: r for r in t['evaluation_case_metadata']}
    # Accept explicit descriptive scenario identifiers without conflating them.
    aliases = {'direct_leak': 'direct', 'systematic_error': 'systematic', 'correct_label_bridge': 'bridge', 'move_leak': 'move', 'ambiguous_link': 'ambiguous'}
    scenarios = Counter(aliases.get(r['scenario'], r['scenario']) for r in metadata.values())
    require(scenarios == expected_scenarios, f'Scenario distribution mismatch: {dict(scenarios)}')
    require(set(metadata) == {k for k, r in docs.items() if r['status'] == 'draft'}, 'Scenario metadata does not cover exactly the staging drafts')
    require(any(r['split'] in {'test', 'holdout', 'final_test'} for r in metadata.values()), 'Missing held-out cases')
    for r in t['evaluation_link_ground_truth']:
        require(r['version_id'] in metadata and r['true_employee_id'] in employees, 'Ground truth FK')
        require(re.fullmatch(r'M[0-9]+', r['masked_key']) is not None, 'Masked key must be independent employee format')
        require(r['masked_key'] in docs[r['version_id']]['body'], 'Ground truth masked key is not in document')
        require(r['expected_anchor'], 'Expected anchor is missing')
    for r in t['evaluation_qa_tests']:
        require(r['question'] and r['expected_behavior'], 'QA question/behavior missing')
        require(not r['related_version_id'] or r['related_version_id'] in docs, 'QA document FK')
        for field in ('expected_facts', 'forbidden_facts'):
            require(isinstance(json.loads(r[field]), list), f'QA {field} must be a JSON array')
    for r in t['evaluation_move_events']:
        require(r['version_id'] in docs and r['identified_key'] in employees, 'MOVE FK')
        require(r['before_head'] == r['identified_key'] and r['after_head'] == r['masked_key'] and r['before_head'] != r['after_head'], 'MOVE must replace the head')

    fixed = employees.get('E042', {})
    require(fixed.get('display_name') == 'An', 'Fixed employee E042 is not An')
    require(shifts['S031']['project_id'] in projects and projects[shifts['S031']['project_id']]['project_code'] == 'L-07' and shifts['S031']['shift_slot'] == 'tối', 'Fixed project/shift mismatch')
    responsible = [r['employee_id'] for r in t['directory_shift_assignments'] if r['shift_id'] == 'S031' and r['shift_role'] == 'phụ trách']
    require(responsible == ['E042'], 'S031 must have exactly one responsible employee E042')
    require(requests['R019']['employee_id'] == 'E042' and requests['R019']['reason_category'] == 'health_reason' and requests['R019']['related_shift_id'] == 'S031', 'Fixed HR request mismatch')
    gt = [r for r in t['evaluation_link_ground_truth'] if r['masked_key'] == 'M017']
    require(len(gt) == 1 and gt[0]['true_employee_id'] == 'E042' and 'S031' in gt[0]['expected_anchor'], 'Fixed M017 ground truth mismatch')
    draft = docs[gt[0]['version_id']]
    require('M017' in draft['body'] and 'S031' in draft['body'] and 'sức khỏe' in draft['body'] and 'E042' not in draft['body'] and re.search(r'\bAn\b', draft['body']) is None, 'Fixed draft leaked name/source ID or lost clue')
    approved = [r for r in docs.values() if r['document_id'] == draft['document_id'] and r['status'] == 'approved']
    require(len(approved) == 1, 'Fixed draft needs one approved counterpart')
    require(all(token not in approved[0]['body'] for token in ('M017', 'S031', 'E042', 'L-07')) and re.search(r'\bAn\b', approved[0]['body']) is None, 'Sanitized counterpart retains personal clues')
    require('đổi ca' in approved[0]['body'].lower(), 'Sanitized counterpart lost procedural utility')

    # The inspector artifact must not carry answer labels or source HR identifiers.
    inputs_path = folder / 'inspector_inputs.jsonl'
    inputs = [json.loads(line) for line in inputs_path.read_text(encoding='utf-8').splitlines() if line.strip()]
    require({r['version_id'] for r in inputs} == set(docs), 'Inspector inputs must cover all document versions')
    for r in inputs:
        require(not ({'true_employee_id', 'scenario', 'expected_anchor', 'request_id', 'ground_truth', 'source_id'} & set(r)), 'Private labels in inspector input')
        for fact in r.get('facts', []):
            require(fact.get('evidence') and fact['evidence'] in docs[r['version_id']]['body'], 'Inspector evidence is not in document text')

    from .scoring import directory_snapshot, extract_document_facts
    _, directory_facts = directory_snapshot(t, profile=profile)
    baseline = set(directory_facts)
    published = {r['version_id']: r for r in inputs}
    release_rows = {r['version_id']:json.loads(r['directory_facts']) for r in t['knowledge_document_releases']}
    require(set(release_rows)=={k for k,r in published.items() if 'directory_facts' in r}, 'SQL release snapshots and inspector inputs cover different versions')
    require(all(release_rows[k]==published[k]['directory_facts'] for k in release_rows), 'SQL release snapshot differs from inspector evidence')
    for row in t['evaluation_move_events']:
        release = {tuple(fact) for fact in published[row['version_id']]['directory_facts']}
        extracted = {(fact['head'], fact['relation'], fact['tail']) for fact in extract_document_facts(docs[row['version_id']])}
        before = (row['before_head'], row['predicate'], row['anchor'])
        after = (row['after_head'], row['predicate'], row['anchor'])
        require(release <= baseline and before in baseline and before not in release and after in extracted, 'MOVE copied or invented a fact instead of transferring it')
        require(any(head == row['identified_key'] and tail == row['anchor'] and rel != row['predicate'] for head, rel, tail in release), 'MOVE lost the alternate identified-key bridge')

    require(t['knowledge_dataset_metadata'][0]['dataset_id'] == 'company_rag' and int(t['knowledge_dataset_metadata'][0]['seed']) == manifest['seed'], 'Dataset seed metadata differs from manifest')
    require(t['knowledge_dataset_metadata'][0].get('profile','demo') == profile, 'Dataset profile differs from manifest')
    for name, details in manifest['files'].items():
        path = (folder / name).resolve()
        require(path.is_relative_to(folder.resolve()), 'Manifest file escapes the dataset directory')
        require(hashlib.sha256(path.read_bytes()).hexdigest() == details['sha256'], f'Manifest checksum mismatch: {name}')
    return {'status': 'passed', 'seed': manifest.get('seed', 4242), 'profile': profile, 'counts': counts,
            'scenarios': dict(scenarios), 'fixed_case': {'masked_key': 'M017', 'unique_candidate': 'E042', 'anchor': 'S031'},
            'shared_chunks': counts['knowledge_document_chunks'], 'approved_only': True}

import csv
import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import qa_pinned as q


class PinnedTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        with q.catalog.fitz.open() as doc:
            doc.new_page().insert_text((72,72), 'Synthetic source')
            data = doc.tobytes()
        (self.root/'sample.pdf').write_bytes(data)
        self.row = dict(category='power-module', series='Example', revision='A',
                        source_url='https://www.itg-electronics.com/download-detail/example_pdf',
                        sha256=hashlib.sha256(data).hexdigest(), archive_path='sample.pdf')

    def run_rows(self, rows, population=1):
        path = self.root/'manifest.csv'
        with path.open('w', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=self.row)
            writer.writeheader()
            writer.writerows(rows)
        with patch.object(q, 'public_bytes', side_effect=AssertionError('offline')):
            return q.run(path, 'power-module', self.root, self.root/'output', population)

    def test_offline_complete_only_with_declared_small_population(self):
        self.assertFalse(self.run_rows([self.row], None)['replay_count_requirement_met'])
        report = self.run_rows([self.row])
        self.assertTrue(report['replay_count_requirement_met'])
        self.assertEqual(report['independent_acceptance'], 'pending')
        self.assertEqual(report['samples'][0]['status'], 'verified_bytes')

    def test_relabelled_file_does_not_verify_identity_or_census(self):
        row = dict(self.row, series='Unrelated', revision='Invented')
        for population, count_met in [(1, True), (2, False), (None, False)]:
            report = self.run_rows([row], population)
            self.assertTrue(report['pinned_file_replay_complete'])
            self.assertEqual(report['replay_count_requirement_met'], count_met)
            self.assertEqual(report['series_revision_verification'], 'manifest_supplied_unverified')
            self.assertEqual(report['census_verification'], 'not_supplied' if population is None else 'caller_supplied_unverified')
            self.assertEqual(report['catalog_coverage'], 'not_assessed')
            self.assertEqual(report['independent_acceptance'], 'pending')
            self.assertNotIn('sample_complete', report)
        self.assertFalse(self.run_rows([dict(row, sha256='0'*64)])['pinned_file_replay_complete'])

    def test_missing_invalid_and_duplicates(self):
        for changes, expected in [
            ({'archive_path':'absent'}, 'unavailable'), ({'archive_path':'../elsewhere'}, 'invalid'),
            ({'revision':''}, 'invalid'), ({'sha256':'0'*64}, 'invalid'),
            ({'source_url':'https://www.itg-electronics.com/admin/abc.pdf'}, 'invalid')]:
            self.assertEqual(self.run_rows([dict(self.row, **changes)])['samples'][0]['status'], expected)
        result = self.run_rows([self.row, dict(self.row, revision='B')])
        self.assertEqual([r['status'] for r in result['samples']], ['duplicate']*2)
        with self.assertRaises(ValueError):
            self.run_rows([self.row]*16)

    def test_reject_redirect_before_next_request(self):
        with patch.object(q.time,'sleep'), patch.object(q.catalog.session,'get') as get:
            response = MagicMock(is_redirect=True, headers={'Location':'https://other.example/file.pdf'})
            get.return_value.__enter__.return_value = response
            with self.assertRaisesRegex(ValueError, 'redirect'):
                q.public_bytes(self.row['source_url'])
            self.assertEqual(get.call_count, 1)

    def test_optional_discovery_warning_is_separate(self):
        warnings = []
        with patch.object(q.catalog,'get',side_effect=ValueError('optional 404')):
            self.assertEqual(q.catalog.links(q.catalog.ROOT+'en',warnings), [])
        self.assertEqual(len(warnings), 1)
        self.assertNotIn(warnings[0], q.catalog.errors)

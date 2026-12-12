import hashlib
import os
import unittest
from pathlib import Path

import fitz

import app
import converter


class ReviewTests(unittest.TestCase):
    def test_duplicate_and_conflicting_exact_identifiers(self):
        header = 'Electrical Specification:\nPart Number Irate(A) DCR(Ω)\n'
        pages = [(1, header + 'AB12-1 2 3'), (2, header + 'AB12-1 2 3\nAB12-10 4 5'),
                 (3, header + 'AB12-1 3 3')]
        review = converter.electrical_review(pages, 'AB12')
        self.assertEqual([s['rows'] for s in review['sections']], [['AB12-1 2 3'], ['AB12-10 4 5']])
        self.assertEqual(len(review['issues']), 1)

    def test_chart_or_other_table_is_excluded(self):
        block = 'Part Number Operating Current (A) Output terminal(AWG)\nAB12-1 15 #10'
        for prefix in ['Chart:\n', 'Electrical Characteristics:\n3. Schematic:\n']:
            self.assertFalse(converter.electrical_review([(1, prefix + block)], 'AB12')['sections'])
        self.assertFalse(converter.electrical_review([(1, 'Electrical Characteristics:\n' + block.replace('Output terminal(AWG)', 'Width'))], 'AB12')['sections'])

    def test_review_submission_stops_before_conversion(self):
        result = app.dispatch('/api/convert', {'cfg': {'review_only': True}})
        self.assertTrue(result['errors'])
        self.assertEqual(result['records'], [])

    @unittest.skipUnless(os.getenv('ITG_REVIEW_PDFS'), 'set ITG_REVIEW_PDFS to the diagnostic PDF directory')
    def test_original_pdf_extraction(self):
        cases = [('c20200-17.pdf','45ad2692336d5c6ea9639ceba711ab6b881c5b2524ee921cd67124c52ab59ce8',[13,11]),
                 ('F3772Z015S-001.pdf','ee3f4947ba3432e250d4a35ffa28187003172109f14df90d715e34f92d8471d8',[3])]
        for name,digest,counts in cases:
            path = Path(os.environ['ITG_REVIEW_PDFS']) / name
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)
            with fitz.open(path) as doc:
                result = app.extracted(doc,'\n'.join(p.get_text(sort=True) for p in doc),name)
            self.assertTrue(result['cfg']['review_only'])
            submission=app.dispatch('/api/convert',dict(cfg=result['cfg'],rows=result['rows'],mapping=result['mapping']))
            self.assertFalse(submission['records'])
            cfg=dict(result['cfg'])
            del cfg['review_only']
            request=dict(cfg=cfg,rows='edited',mapping=[])
            self.assertEqual(app.dispatch('/api/convert',request)['errors'],
                             ['Source electrical fields require confirmed catalog mapping.'])
            self.assertFalse(app.dispatch('/api/convert-manual',dict(request,confirm_manual=True))['records'])
            sections = result['electrical_review']['sections']
            for section in sections:
                cols=section['columns']
                self.assertEqual(cols[0],'ITG Part Number')
                self.assertCountEqual(' '.join(cols).split(),section['raw_header'].split())
                self.assertTrue(all(len(r.split())==len(cols) for r in section['rows']))
                if name=='c20200-17.pdf':
                    self.assertEqual(cols[1:4],['L(mH)Min. @1KHz','Irate(A) Max.','DCR(Ω) Max.'])
            self.assertEqual([len(s['rows']) for s in sections], counts)
            self.assertEqual([s['page'] for s in sections], list(range(1,len(counts)+1)))
            self.assertFalse(result['electrical_review']['issues'])
            self.assertEqual((result['rows'],result['mapping']), ('',[]))

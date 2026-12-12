import base64
import os
import unittest
from pathlib import Path

import app
import converter as c


class HeightReviewTests(unittest.TestCase):
    def test_unrelated_equal_max_does_not_create_a_review(self):
        class Page:
            def get_text(self, kind=None):
                return [] if kind=='words' else 'Mechanical Dimensions'
        class Table:
            def extract(self):
                return [['Width'], ['Max.'], ['28']]
        self.assertFalse(c.mechanical_table_references(Page(), [Table()]))
        self.assertFalse(c.dimension_review_errors([], [['X1-A','28'],['X1-B','25']], [c.PN,c.SKIP]))

    def test_exact_part_set_and_source_value(self):
        review=[dict(column=1,axis='Q',parts={'X1-A':'12','X1-B':'10'})]
        mapping=[c.PN,'height_mm_max']
        for rows in ([['X1-A','12']], [['X1-A','12'],['X1-A','12']],
                     [['X1-A','10'],['X1-B','12']], [['X1-A','12'],['X1-B','']]):
            self.assertTrue(c.dimension_review_errors(review,rows,mapping))
        self.assertFalse(c.dimension_review_errors(review,[['X1-B','10.0'],['X1-A','12']],mapping))

    @unittest.skipUnless(os.getenv('ITG_HEIGHT_PDFS'),'set ITG_HEIGHT_PDFS to the diagnostic source directory')
    def test_source_extract_and_convert(self):
        cases={'L301307-452K.pdf': ['28','27','26','25','25','25'],
               'L301308-542K.pdf': ['32','32','31','31','30.5','30.5']}
        for name,expected in cases.items():
            source=(Path(os.environ['ITG_HEIGHT_PDFS'])/name).read_bytes()
            data=app.dispatch('/api/extract',dict(pdf=base64.b64encode(source).decode(),filename=name))
            cfg=data['cfg']
            cfg.update(lang='all',cat='toroidal-inductor',construction='DIP',height=expected[0])
            request=dict(cfg=cfg,rows=data['rows'],mapping=data['mapping'])
            receipt=cfg.pop('source_receipt')
            self.assertFalse(app.dispatch('/api/convert',request)['records'])
            cfg['source_receipt']=receipt[:-4]+'AAAA'
            self.assertFalse(app.dispatch('/api/convert',request)['records'])
            cfg['source_receipt']=receipt
            review=cfg.pop('dimension_review')
            blocked=app.dispatch('/api/convert',request)
            self.assertEqual(blocked['records'],[])
            self.assertIn('Confirm Dim.',blocked['errors'][0])
            request['mapping'][review[0]['column']]='height_mm_max'
            result=app.dispatch('/api/convert',request)
            self.assertFalse(result['errors'])
            self.assertEqual(result,app.dispatch('/api/convert',request))
            manual=dict(request,cfg=dict(cfg))
            del manual['cfg']['source_receipt']
            self.assertFalse(app.dispatch('/api/convert-manual',manual)['records'])
            self.assertEqual(result,app.dispatch('/api/convert-manual',dict(manual,confirm_manual=True)))
            for lang in c.LANGS:
                children=[r for r in result['records'] if r[0]==lang and r[1]!='parent']
                self.assertEqual([r[c.H.index('height_mm_max')] for r in children],expected)
                self.assertTrue(all(len(r)==91 for r in children))

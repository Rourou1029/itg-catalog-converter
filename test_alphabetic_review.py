import base64
import unittest

import fitz

import app


class AlphabeticReviewTests(unittest.TestCase):
    def extract(self, prefix):
        with fitz.open() as doc:
            page = doc.new_page()
            page.insert_text((40, 40), 'ZX Series')
            for y, frequency in [(80, '2 kHz'), (180, '80 kHz')]:
                for x in [30, 140, 250, 360, 470]:
                    page.draw_line((x, y), (x, y+50))
                for line in [y, y+25, y+50]:
                    page.draw_line((30, line), (470, line))
                for index, value in enumerate(['Part Number', 'Rated Current', 'L '+frequency, 'DCR']):
                    page.insert_text((34+110*index, y+15), value)
                page.insert_text((34, y+40), prefix+str(y)+'-001')
            return app.dispatch('/api/extract', dict(filename='sample.pdf',
                                pdf=base64.b64encode(doc.tobytes()).decode()))

    def test_review_keeps_table_conditions_and_blocks_export(self):
        result = self.extract('ZX')
        self.assertEqual(result['cfg']['series'], 'ZX')
        self.assertEqual(result['cfg']['source_status'], 'review_only')
        first, second = result['electrical_review']['sections']
        self.assertEqual(first['cells'], [['ZX80-001']])
        self.assertEqual(second['cells'], [['ZX180-001']])
        self.assertIn('2 kHz', first['context'][0])
        self.assertNotIn('80 kHz', first['context'][0])
        self.assertIn('80 kHz', second['context'][0])
        self.assertFalse(result['mapping'])
        cfg = dict(result['cfg'], review_only=False)
        self.assertFalse(app.dispatch('/api/convert', dict(cfg=cfg, rows='edited', mapping=[]))['records'])

    def test_unrelated_prefix_is_not_evidence(self):
        self.assertFalse(self.extract('ABC')['electrical_review']['sections'])

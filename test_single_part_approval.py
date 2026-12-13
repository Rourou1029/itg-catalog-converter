import base64
import unittest

import fitz
import app


class SinglePartApprovalTests(unittest.TestCase):
    def extract(self, missing=False):
        with fitz.open() as doc:
            p = doc.new_page()
            lines = ['SPECIFICATION FOR APPROVAL', 'PART NO Z99-ABC DATE 2030',
                     'CONFIGURATIONS & DIMENSIONS', 'ELECTRICAL CHARACTERISTICS',
                     'TEST CONDITION', '200KHZ/2V L 123 nH +/- 5%',
                     'Ta=30C DCR 2 mOhm +/- 6%', '200KHZ/2V Isat=4A L@Isat 88 nH (Typ.)',
                     '200KHZ/2V Irms=3A L@Irms 97 nH (Typ.)',
                     'Isat: drop at defined test current', 'Irms: coil temperature rise',
                     'Operating temperature']
            for i, line in enumerate(lines):
                if missing and 'L@Irms' in line:
                    continue
                y = 40 + i*22
                p.insert_text((30,y), line)
                if i == 3:
                    p.insert_text((345,y), 'SCHEMATIC DIAGRAM')
            doc.new_page().insert_text((30,50), 'TEST DATA: 200KHZ/2V Irms=3A L@Irms 777 nH (Typ.)')
            return app.dispatch('/api/extract', dict(filename='other.pdf',pdf=base64.b64encode(doc.tobytes()).decode()))

    def test_scopes_approval_and_preserves_conditions(self):
        data = self.extract()
        self.assertEqual(data['cfg']['source_status'], 'review_only')
        section, = data['electrical_review']['sections']
        self.assertEqual(section['cells'][-1], ['Z99-ABC','L@Irms','200KHZ/2V Irms=3A','97 nH','(Typ.)'])
        self.assertFalse(data['mapping'])
        cfg = dict(data['cfg'], review_only=False)
        self.assertFalse(app.dispatch('/api/convert', dict(cfg=cfg,rows='edited',mapping=[]))['records'])

    def test_missing_row_cannot_come_from_measurements(self):
        data = self.extract(missing=True)
        self.assertEqual(data['cfg']['source_status'], 'unsupported_pdf')
        self.assertFalse(data['rows'])

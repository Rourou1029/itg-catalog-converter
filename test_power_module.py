import base64
import unittest

import fitz
import app


class PowerModuleTests(unittest.TestCase):
    def fixture(self, title):
        with fitz.open() as doc:
            page=doc.new_page()
            page.insert_text((20,30),title)
            page.insert_text((20,65),'Electrical Characteristics')
            page.insert_text((20,85),'Conditions: Ta = 25 C')
            values=[['Parameter','Symbol','Condition','Min','Typ','Max','Units'],
                    ['Input voltage','VIN','operating','3','5','8','V'],
                    ['Peak current','Ipk','short pulse','','','4','A'],
                    ['Continuous','Icont','per phase','','1','','A']]
            for r in range(5): page.draw_line((20,110+24*r),(580,110+24*r))
            for col in range(8): page.draw_line((20+80*col,110),(20+80*col,206))
            for r,row in enumerate(values):
                for col,value in enumerate(row):
                    page.insert_text((23+80*col,125+24*r),value,fontsize=8)
            page.insert_text((20,240),'Note: Continuous current depends on cooling.')
            return base64.b64encode(doc.tobytes()).decode()

    def test_separate_source_cells_and_notes(self):
        result=app.dispatch('/api/extract',dict(pdf=self.fixture('Synthetic DC power module'),filename='sample.pdf'))
        section,=result['electrical_review']['sections']
        self.assertEqual(section['cells'][1],['Peak current','Ipk','short pulse','','','4','A'])
        self.assertEqual(section['cells'][2],['Continuous','Icont','per phase','','1','','A'])
        self.assertIn('Note: Continuous current depends on cooling.',section['context'])
        self.assertEqual(section['page'],1)
        self.assertTrue(section['source_page'].startswith('data:image/png;base64,'))
        self.assertFalse(result['mapping'])
        cfg=dict(result['cfg'],review_only=False)
        self.assertFalse(app.dispatch('/api/convert',dict(cfg=cfg,rows='edited',mapping=[]))['records'])

    def test_table_signature_alone_cannot_classify_family(self):
        result=app.dispatch('/api/extract',dict(pdf=self.fixture('Example instrument'),filename='other.pdf'))
        self.assertEqual(result['cfg']['source_status'],'unsupported_pdf')

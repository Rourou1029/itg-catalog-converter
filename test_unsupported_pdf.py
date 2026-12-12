import base64
import unittest

import fitz
import app


class UnsupportedPDFTests(unittest.TestCase):
    def test_voltage_regulation_never_prefills_inductance_tolerance(self):
        for value in ('0.5','1'):
            text=f'SYN12 Series\nElectrical Characteristics:\nOutput voltage regulation ±{value}%'
            with self.subTest(value=value), fitz.open() as doc:
                doc.new_page().insert_text((50,50),text)
                result=app.extracted(doc,text,'synthetic.pdf')
                self.assertEqual(result['text'],text)
                self.assertEqual(result['cfg']['source_status'],'unsupported_pdf')
                self.assertEqual(result['cfg']['tolerance'],'')
                self.assertFalse(result['cfg']['asymmetric_source'])
                self.assertTrue(result['errors'])

    def test_unmapped_text_fallback_retains_rows_for_review(self):
        text='SYN12 Series\nElectrical Characteristics:\nSYN12-1 12 30 45\nNotes: Voltage regulation ±1%'
        with fitz.open() as doc:
            doc.new_page().insert_text((50,50),text)
            result=app.extracted(doc,text,'fallback.pdf')
        self.assertIn('SYN12-1',result['rows'])
        self.assertFalse(result['mapping'])
        self.assertTrue(result['cfg']['review_only'])
        self.assertEqual(result['cfg']['tolerance'],'')

    def test_empty_and_text_only_pdf_stay_blocked(self):
        for text in ('', 'Example synthetic series: the model uses a wiring diagram.'):
            with self.subTest(text=text), fitz.open() as doc:
                page=doc.new_page()
                if text: page.insert_text((50,50),text)
                source=base64.b64encode(doc.tobytes()).decode()
                result=app.dispatch('/api/extract',dict(pdf=source,filename='fixture.pdf'))
                self.assertEqual(result['text'].strip(),text)
                self.assertEqual(result['cfg']['source_status'],'unsupported_pdf')
                self.assertTrue(result['cfg']['review_only'])
                self.assertEqual(result['errors'],[app.UNSUPPORTED_PDF])
                self.assertFalse(result['mapping'])
                cfg=dict(result['cfg'],source_status='ready',review_only=False)
                request=dict(cfg=cfg,rows='SYNTH-1\t12',mapping=[app.c.PN,'Inductance (uH)'])
                denied=app.dispatch('/api/convert',request)
                self.assertEqual(denied['errors'],[app.UNSUPPORTED_PDF])
                self.assertFalse(denied['records'])
                self.assertFalse(app.dispatch('/api/convert-manual',dict(request,confirm_manual=True))['records'])

import csv, tempfile, unittest, io, base64
from pathlib import Path
from PIL import Image,ImageDraw
import converter as c
import app

class ConverterTests(unittest.TestCase):
    def setUp(self):
        text=(c.ROOT/'example.txt').read_text(encoding='utf-8')
        self.cfg=c.discover(text)
        self.cfg.update(lang='all',cat='power-bead',filename='AFA41405B.pdf',features='Example features',detailed_desc='Example features',summary_desc='',image_filename=c.image_filename('AFA41405B','B.0'))
        self.rows=c.extract_rows(text,self.cfg['series'])
        self.mapping=[c.PN,'Inductance (nH)',c.SKIP,'DCR (mOhm)','isat2amps_25c_drop_20','isat4amps_75c_drop_20','isat6amps_100c_drop_20','irmsamps_dt40c']
    def test_languages_and_description(self):
        rows,w=c.make_records(self.cfg,self.rows,self.mapping)
        self.assertEqual(len(rows),60)
        self.assertTrue(all(len(r)==91 and r[7]=='' for r in rows))
        self.assertEqual({r[0] for r in rows},set(c.LANGS))
        self.assertEqual(rows[0][12],'40.0nH-220.0nH, 15%, 0.23mOhm, 85.0A-42.0A Max. SMD Power Bead')
        self.assertEqual(rows[1][12],'40.0nH, 15%, 0.23mOhm, 85.0A Max SMD Power Bead')
        self.assertTrue(all(r[14]==c.image_url(self.cfg['image_filename']) if r[1]=='parent' else not r[14] for r in rows))
        self.assertTrue(all(r[c.H.index(k)]=='' for r in rows for k in c.BLANK))
        self.assertTrue(all(r[12]==r[c.H.index(c.DESC)] for r in rows))
    def test_asymmetric(self):
        self.assertEqual(c.tol('+30%/-20%'),'')
        self.cfg['tolerance']=''; self.cfg['asymmetric_source']=True
        with self.assertRaises(ValueError): c.make_records(self.cfg,self.rows,self.mapping)
        self.cfg['tolerance']='15';c.make_records(self.cfg,self.rows,self.mapping)
    def test_cmc(self):
        self.cfg.update(series='EXAMPLE',cat='common-mode-chokes',construction='DIP',tolerance='35',lang='en',image_filename='')
        rows,_=c.make_records(self.cfg,[['EXAMPLE-1','7','6.9','15.5']],[c.PN,'Inductance (mH)','DCR (mOhm)','Current (rated A)'])
        self.assertEqual(rows[1][12],'7.0mH, 35%, 6.9mOhm, 15.5A Max DIP Common Mode Choke')
    def test_bg_and_zip(self):
        im=Image.new('RGB',(100,100),'white');d=ImageDraw.Draw(im);d.rectangle((15,15,84,84),fill='gray');d.rectangle((30,30,60,60),fill='white')
        cut=app._remove_bg(im);self.assertEqual(cut.size,(70,70));self.assertEqual(cut.getpixel((30,30))[3],255)
        b=io.BytesIO();canvas=Image.new('RGBA',(400,300));canvas.alpha_composite(cut,(100,100));canvas.save(b,format='PNG')
        self.assertTrue(c.zip_pngs([{'filename':'TEST.png','data':base64.b64encode(b.getvalue()).decode()}]))
        with self.assertRaises(ValueError): c.zip_pngs([{'filename':'../TEST.png','data':base64.b64encode(b.getvalue()).decode()}])
    def test_csv(self):
        rows,_=c.make_records(self.cfg,self.rows,self.mapping)
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'x.csv';c.write_csv(p,rows)
            with p.open(encoding='utf-8-sig',newline='') as f:self.assertEqual(list(csv.reader(f)),c.HEAD+rows)
    def test_missing_image(self):
        import fitz
        with fitz.open() as doc: self.assertFalse(app.extract_product_image(doc)[0])

if __name__=='__main__': unittest.main(verbosity=2)

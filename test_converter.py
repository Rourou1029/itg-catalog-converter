import csv
import tempfile
import unittest
from pathlib import Path
import converter as c

class ConverterTests(unittest.TestCase):
    def setUp(self):
        self.text=(c.ROOT/'example.txt').read_text(encoding='utf-8')
        self.cfg=c.discover(self.text)
        self.cfg.update(lang='en',cat='power-bead',ptype='Power Bead',filename='Original Datasheet Rev B.0.pdf',features='Example features')
        self.rows=c.extract_rows(self.text,self.cfg['series'])
    def test_afa(self):
        for lang in c.LANGS:
            self.cfg['lang']=lang
            rows,warnings=c.make_records(self.cfg,self.rows,c.AFA_MAP)
            self.assertEqual(len(rows),10)
            self.assertTrue(all(len(r)==91 and r[0]==lang and r[6]=='afa41405b' and r[7]=='' and r[17]==self.cfg['filename'] for r in rows))
            self.assertEqual(rows[0][12], '')
            self.assertEqual(rows[0][c.H.index(c.DESC)], '')
            self.assertEqual(rows[0][13], 'Example features')
            self.assertEqual(rows[1][4], 'afa41405b-40l')
            self.assertEqual(rows[1][2], 'afa41405b')
            self.assertEqual(rows[1][12], '40.0nH, 15%, 0.23mOhm, 85.0A Max SMD Power Bead')
            self.assertEqual(rows[-1][12], '220.0nH, 15%, 0.23mOhm, 42.0A Max SMD Power Bead')
            for r in rows:
                self.assertEqual(r[12],r[c.H.index(c.DESC)])
                self.assertTrue(all(r[c.H.index(k)]=='' for k in c.BLANK))
                self.assertEqual(r[14],'')
            self.assertEqual(rows[1][c.H.index(c.L)],'0.04')
            self.assertEqual(rows[1][c.H.index(c.T)],'15%')
    def test_images(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); (p/'sub').mkdir();(p/'sub'/'AFA41405B.PNG').touch();(p/'afa41405b-40l.png').touch();(p/'AFA41405B-45L.jpg').touch();(p/'sub'/'afa41405b-45l.png').touch();(p/'AFA41405B-50L-extra.png').touch()
            self.cfg['image_folder']=d
            rows,w=c.make_records(self.cfg,self.rows,c.AFA_MAP)
            self.assertEqual(rows[0][14],'AFA41405B.PNG')
            self.assertEqual(rows[1][14],'afa41405b-40l.png')
            self.assertEqual(rows[2][14],'')
            self.assertIn('ambiguous image match',' '.join(w))
            self.assertEqual(rows[3][14],'AFA41405B.PNG')
            (p/'sub'/'AFA41405B.PNG').unlink()
            rows,w=c.make_records(self.cfg,self.rows,c.AFA_MAP)
            self.assertEqual(rows[0][14],'');self.assertEqual(rows[3][14],'');self.assertIn('no exact part or series image found',' '.join(w))
    def test_asymmetric(self):
        for val in ['+30%/-20%','-20% / +30%','+30%','20–30%','＋３０％／－２０％']:
            self.assertEqual(c.tol(val),'')
        self.assertEqual(c.tol('±15%'),'15');self.assertEqual(c.tol('+/- 15%'),'15')
        self.cfg['tolerance']='+30%/-20%'
        rows,w=c.make_records(self.cfg,self.rows,c.AFA_MAP)
        self.assertTrue(all(r[c.H.index(c.T)]=='' for r in rows));self.assertIn('asymmetric',' '.join(w));self.assertNotIn('%',rows[1][12])
        self.cfg['tolerance']='15'
        rows,w=c.make_records(self.cfg,[self.rows[0]+['+30%/-20%'],self.rows[1]+['±20%']],c.AFA_MAP+[c.T])
        self.assertEqual(rows[1][c.H.index(c.T)],'');self.assertEqual(rows[2][c.H.index(c.T)],'20%')
        self.assertTrue(c.asymmetric_source('Tolerance +30% / -20%'))
        self.assertEqual(c.discover(self.text+'\nTolerance +30%/-20%')['tolerance'],'')
    def test_csv(self):
        rows,_=c.make_records(self.cfg,self.rows,c.AFA_MAP)
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'x.csv';c.write_csv(p,rows)
            self.assertEqual(p.read_bytes()[:3],b'\xef\xbb\xbf')
            with p.open(encoding='utf-8-sig',newline='') as f:self.assertEqual(list(csv.reader(f)),c.HEAD+rows)
    def test_cmc_description(self):
        self.cfg.update(series='EXAMPLE',cat='common-mode-chokes',ptype='',construction='DIP',tolerance='35')
        rows,_=c.make_records(self.cfg,[['EXAMPLE-1','7','6.9','15.5']],[c.PN,'Inductance (mH)','DCR (mOhm)','Current (rated A)'])
        self.assertEqual(rows[1][12],'7.0mH, 35%, 6.9mOhm, 15.5A Max DIP Common Mode Choke')
if __name__=='__main__':unittest.main(verbosity=2)

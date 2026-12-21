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

class CurrentDefinitionTests(unittest.TestCase):
    NOTES = """Notes:
4. Isat1,Isat2 & Isat3: DC current that will cause inductance to drop approximately by 20%.
5. Irms: DC current for an approximate temperature rise of 40°C without core loss, Derating is necessary for AC currents."""
    HEADERS = ['ITG Part Number','OCL 1 (nH) ± 15%','L @ Isat1 2 (nH) Min.','DCR 3 (mΩ) Typ. ± 10%','Isat1 (A) @25℃','Isat2 4 (A) @75°C','Isat3 4 (A) @100°C','Irms 5 (A) @25°C']
    EXPECTED = ['isat2amps_25c_drop_20','isat4amps_75c_drop_20','isat6amps_100c_drop_20','irmsamps_dt40c']
    def test_l101423a_notes(self):
        sat,rise=c.current_definitions(self.NOTES+'\n'+('footer text '*100))
        self.assertEqual([c.current_target(h,sat,rise)[0] for h in self.HEADERS[4:]],self.EXPECTED)
    def test_split_notes_and_conditions(self):
        text=self.NOTES.replace('approximately by 20%.','approximately\nby 20\n%.').replace('temperature rise of 40°C','temperature\n rise of\n 40Ԩ')
        sat,rise=c.current_definitions(text)
        self.assertEqual([c.current_target(h,sat,rise)[0] for h in self.HEADERS[4:]],self.EXPECTED)
    def test_no_guessing_and_conflict(self):
        sat,rise=c.current_definitions('Features: 20% roll off. Notes: 25°C test condition.')
        self.assertEqual([c.current_target(h,sat,rise)[0] for h in self.HEADERS[4:]],[c.SKIP]*4)
        sat,rise=c.current_definitions(self.NOTES,self.NOTES.replace('20%.','30%.').replace('40°C','35°C'))
        self.assertEqual([c.current_target(h,sat,rise)[0] for h in self.HEADERS[4:]],[c.SKIP]*4)
    def test_table_mapping_and_rated_current(self):
        from types import SimpleNamespace
        rows=[self.HEADERS,['L101423A-100L','100','72','0.170','80','70','66','70'],['L101423A-150L','150','105','0.170','52','45','43','70']]
        page=SimpleNamespace(get_text=lambda *a,**k: 'Electrical Characteristics\n'+self.NOTES,find_tables=lambda:SimpleNamespace(tables=[SimpleNamespace(extract=lambda:rows)]))
        cfg={'series':'L101423A','length':'6.50','width':'6.50','height':'10','rev':'B.0','lang':'en','cat':'power-bead','construction':'SMD','filename':'L101423A.pdf','summary_desc':'','detailed_desc':'Features','image_filename':''}
        vals,mapping,headers=c.pdf_table_specs([page],self.NOTES,cfg)
        self.assertEqual(mapping[4:8],self.EXPECTED)
        records,_=c.make_records(cfg,vals,mapping)
        self.assertEqual([records[1][c.H.index(k)] for k in self.EXPECTED],['80','70','66','70'])
        self.assertEqual([records[2][c.H.index(k)] for k in self.EXPECTED],['52','45','43','70'])
        self.assertEqual(records[0][12],'100.0nH-150.0nH, 15%, 0.17mOhm, 70.0A-52.0A Max. SMD Power Bead')

class VariantTableTests(unittest.TestCase):
    def test_split_and_combined_ocl_tolerance(self):
        for rows,mapping,header in [
            ([['SL2820A-R05LHF','50.00',', 15%'],['SL2820C-R15MHF','150.00',', 20%']],[c.PN,'Inductance (nH)',c.SKIP],['Part Number','OCL (nH) ± 15% or 20%','']),
            ([['SL2820A-R05LHF','50.00, 15%'],['SL2820C-R15MHF','150.00, 20%']],[c.PN,'Inductance (nH)'],['Part Number','OCL (nH) ± 15% or 20%'])]:
            rows,mapping,header=c.split_ocl_tolerance(rows,mapping,header)
            self.assertEqual(mapping,[c.PN,'Inductance (nH)',c.T])
            self.assertEqual([r[1:] for r in rows],[['50.00','15'],['150.00','20']])
    def test_variants_and_chart_fallback(self):
        for v in ['A','B','C','']:
            self.assertTrue(c.series_part('SL2820'+v+'-R05LHF','SL2820'))
        self.assertFalse(c.series_part('SL2820x-R05LHF','SL2820'))
        text='Electrical Characteristics of SL2820 Series:\nSL2820A-R05LHF 50.00 , 15% 0.25 90.00 86.00 77.00 75.00 43.00\nMechanical Dimension\nInductance Characteristics\nSL2820A-R25MHF 300.0'
        self.assertEqual(c.electrical_text_rows(text,'SL2820'),[['SL2820A-R05LHF','50.00','15%','0.25','90.00','86.00','77.00','75.00','43.00']])
        self.assertEqual(c.electrical_text_rows('SL2820A-R25MHF 300.0','SL2820'),[])
    def test_ambiguous_row_tolerance_not_guessed(self):
        rows,mapping,header=c.split_ocl_tolerance([['SL2820A-R05LHF','50.00','+30%/-20%']],[c.PN,'Inductance (nH)',c.SKIP],['Part Number','OCL',''])
        self.assertEqual(mapping[-1],c.SKIP)

class HeaderAndDimensionTests(unittest.TestCase):
    def test_compact_header_footnotes(self):
        from types import SimpleNamespace as NS
        page=NS(get_text=lambda *a:{'blocks':[{'lines':[{'spans':[{'text':'Isat1','flags':16,'bbox':(10,10,30,20)},{'text':'4','flags':17,'bbox':(30,9,34,16)}]}]}]})
        table=NS(rows=[NS(cells=[(0,8,40,40)])])
        h=c.header_without_footnote(page,table,0,'Isat14 (A) @25°C')
        self.assertEqual(h,'Isat1 (A) @25°C')
        self.assertEqual(c.current_target(h,{'1':{20}},set())[0],'isat2amps_25c_drop_20')
    def test_raised_isat_ordinal_needs_corroborating_table_and_notes(self):
        sat,_=c.current_definitions(CurrentDefinitionTests.NOTES)
        raw=CurrentDefinitionTests.HEADERS[:]
        clean=raw[:]
        clean[4]='Isat (A) @25℃'
        clean[5]='Isat2 (A) @75°C'
        clean[6]='Isat3 (A) @100°C'
        self.assertEqual(c.recover_isat_label(4,raw,clean,sat),raw[4])
        self.assertEqual(c.current_target(raw[4],sat,set())[0],'isat2amps_25c_drop_20')
        self.assertEqual(c.recover_isat_label(4,raw,clean,{'1':{20}}),clean[4])
        raw[2]='Other reference'
        self.assertEqual(c.recover_isat_label(4,raw,clean,sat),clean[4])

    def test_features_alignment_preserves_words(self):
        text='Features of Example Series:\n    • First line\n    • Second line\n    • Third line\n2. Electrical Characteristics'
        self.assertEqual(c.extract_features(text),'• First line\n• Second line\n• Third line')

    def test_referenced_dimensions(self):
        from types import SimpleNamespace as NS
        text='Features of EXAMPLE Series:\n• Food Print 12.80 x 8.60/8.30mm max footprint.\n• Low profile 8.50/10.50mm max height.\n2. Electrical Characteristics'
        table=NS(extract=lambda:[['Type','EXAMPLE Series'],['A','See table above'],['B','12.00 Max.'],['C','See table above'],['D','12.50 ± 0.30']])
        rows=[['8.60','8.50'],['8.30','10.50']]
        mapping=[c.SKIP,c.SKIP];cfg={}
        c.referenced_dimensions(text,[table],rows,mapping,['Dim. A (mm) Max.','Dim. C (mm) Max.'],cfg)
        self.assertEqual(mapping,['dimension_wmm_max','height_mm_max'])
        self.assertEqual(cfg,{'length':'12.8','width':'8.6','height':'10.5'})

class DimensionFallbackTests(unittest.TestCase):
    def test_dimensions_without_mechanical_table(self):
        text='Features of SQ10 Series:\n• Food Print 12.80 x 8.60/8.30mm max footprint.\n• Low profile 8.50/10.50mm max height.\n2. Electrical Characteristics'
        rows=[['8.60','8.50'],['8.30','10.50']]
        headers=['Dim. A\n(mm)\nMax.','Dim. C\n(mm)\nMax.']
        mapping=[c.SKIP,c.SKIP];cfg={}
        c.referenced_dimensions(text,[],rows,mapping,headers,cfg)
        self.assertEqual(mapping,['dimension_wmm_max','height_mm_max'])
        self.assertEqual(cfg,{'length':'12.8','width':'8.6','height':'10.5'})
        bad={};m=[c.SKIP,c.SKIP]
        c.referenced_dimensions(text,[],[['8.30','8.50']],m,headers,bad)
        self.assertEqual(m,[c.SKIP,c.SKIP])
        self.assertFalse(bad)
    def test_no_synthetic_dcr_column(self):
        from types import SimpleNamespace as NS
        header=['ITG Part Number','OCL (uH) ±20%','DCR (mΩ) Typ. ±10%']
        data=[['SQ10A-R33MHF','0.33','1.30']]
        table=NS(extract=lambda:[header]+data)
        page=NS(get_text=lambda *a,**k:'Electrical Characteristics',find_tables=lambda:NS(tables=[table]))
        rows,mapping,headers=c.pdf_table_specs([page],'Electrical Characteristics',{'series':'SQ10'})
        self.assertEqual(rows,data)
        self.assertEqual(mapping,[c.PN,'Inductance (uH)','DCR (mOhm)'])
        self.assertEqual(headers,header)

class TypicalDCRTests(unittest.TestCase):
    def test_limits_and_unknown_never_serve_as_typical(self):
        header=['ITG Part Number','DCR (mΩ) Max.','DCR (mΩ) Typ.','DCR (mΩ)']
        typical, review=c.dcr_columns(None,[header],header,1,len(header))
        self.assertEqual(typical,{2:'DCR (mOhm)'})
        self.assertEqual(set(review),{1,3})
        header=['ITG Part Number','DCR 1 (Ω) Nominal','DCR 2 (Ω) Typical']
        typical, review=c.dcr_columns(None,[header],header,1,len(header))
        self.assertEqual(typical,{})
        self.assertEqual(set(review),{1,2})

    def test_manual_alias_and_dcr_unit_targets_are_same_destination(self):
        cfg=dict(lang='en',cat='power-bead',series='DEMO100',construction='SMD',
                 filename='DEMO100.pdf',length='10',width='5',height='4',
                 rev='A.1',tolerance='15',summary_desc='',detailed_desc='Features')
        keys=[c.PN,'Inductance (nH)',c.D,'irmsamps_dt40c']
        row=['DEMO100-1','100','0.23','79']
        rec,_=c.make_records(cfg,[row],keys)
        self.assertEqual(rec[1][c.H.index(c.D)],'0.23')
        with self.assertRaisesRegex(ValueError,'Duplicate target'):
            c.make_records(cfg,[row+['0.24']],keys+['DCR (mOhm)'])

    def test_typical_subcolumn_in_merged_group(self):
        from types import SimpleNamespace as NS
        cells=[['ITG Part Number','DCR (mΩ)',''],['','Max.','Typ.'],['X-100','0.25','0.23']]
        bounds=[(0,0,10,5),(10,0,20,5),(20,0,30,5)]
        table=NS(rows=[NS(cells=[bounds[0],(10,0,30,5),None]),NS(cells=bounds),NS(cells=bounds)])
        header=['ITG Part Number','DCR (mΩ) Max.','Typ.']
        self.assertEqual(c.dcr_columns(table,cells,header,2,3)[0],{2:'DCR (mOhm)'})

    def test_manual_descriptions_exclude_dimensions_but_export_dimensions(self):
        cfg=dict(lang='en',cat='power-bead',series='AFA41405A',construction='SMD',
                 filename='AFA41405A.pdf',length='10.20',width='4.60',height='10',
                 rev='A.1',tolerance='',detailed_desc='Features',summary_desc='')
        rows=[['AFA41405A-100L','100','15','0.23','79']]
        mapping=[c.PN,'Inductance (nH)',c.T,'DCR (mOhm)','irmsamps_dt40c']
        derived=c.derive_preview(cfg,rows,mapping,manual=True)
        changed=c.derive_preview({**cfg,'width':'6.1'},rows,mapping,manual=True)
        self.assertEqual(derived['summary_desc'],changed['summary_desc'])
        records,_=c.make_records(cfg,rows,mapping,manual=True)
        for record in records:
            self.assertEqual(record[12],record[c.H.index(c.DESC)])
            self.assertIn('0.23mOhm',record[12])
            self.assertNotIn(' mm',record[12])
            self.assertEqual(record[c.H.index('dimension_wmm_max')],'4.6')
        self.assertEqual(records[1][c.H.index(c.D)],'0.23')
        rows[0][3]=''
        results,_=c.make_records(cfg,rows,mapping,manual=True)
        self.assertEqual(results[1][c.H.index(c.D)],'')

class SeriesToleranceRangeTests(unittest.TestCase):
    def setUp(self):
        self.cfg=dict(lang='en',cat='power-bead',series='DEMO100',construction='SMD',
                      filename='DEMO100.pdf',length='10.2',width='4.6',height='10',
                      rev='A.1',tolerance='10-15',summary_desc='',detailed_desc='Demo features')
        self.mapping=[c.PN,'Inductance (nH)',c.T,'DCR (mOhm)','irmsamps_dt40c']
        self.parts=[['DEMO100-1','100','10','0.23','79'],['DEMO100-2','150','','0.23','72']]

    def test_unsigned_ascending_series_range_only(self):
        for s in ('10-15','10%~15%','10 – 15','10％～15％'):
            self.assertEqual(c.series_tolerance_range(s),'10%-15%')
        for s in ('+10/-15%','10--15','15-10','10-10','10-15-20','-10-15','±10-15'):
            self.assertEqual(c.series_tolerance_range(s),'')
        with self.assertRaises(ValueError): c.manual_value(c.T,'10-15')

    def test_range_only_on_series_in_both_modes(self):
        for manual in (True,False):
            preview=c.derive_preview(self.cfg,self.parts,self.mapping,manual=manual)
            self.assertIn('10%-15%',preview['summary_desc'])
            rec,warnings=c.make_records(self.cfg,self.parts,self.mapping,manual=manual)
            self.assertEqual(preview['summary_desc'],rec[0][12])
            self.assertIn('10%-15%',rec[0][c.H.index(c.DESC)])
            self.assertEqual([r[c.H.index(c.T)] for r in rec],['','10%',''])
            self.assertTrue(all('10%-15%' not in r[c.H.index(c.DESC)] for r in rec[1:]))
            self.assertTrue(warnings)
            self.assertFalse(c.required_field_errors({**self.cfg,'summary_desc':preview['summary_desc']}))

    def test_ignore_part_tolerance_keeps_manual_series_span(self):
        mapping=[c.PN,'Inductance (nH)']
        parts=[['DEMO100-1','100']]
        preview=c.derive_preview(self.cfg,parts,mapping,manual=True)
        r=app.dispatch('/api/convert',dict(cfg={**self.cfg,'summary_desc':preview['summary_desc']},
                     rows='DEMO100-1\t100',mapping=mapping,manual=True,confirm_manual=True))
        self.assertFalse(r['errors'])
        self.assertIn('10%-15%',r['records'][0][12])
        self.assertFalse(r['records'][1][c.H.index(c.T)])

class AutomotiveElectricalReleaseTests(unittest.TestCase):
    def test_prefixed_current_table_only_maps_with_notes(self):
        from types import SimpleNamespace as NS
        heads=['ITG Part Number','Inductance 1 (uH) ± 20%','DCR (mΩ) Typ.',
               'DCR (mΩ) Max.','Saturation\nCurrent\nIsat 3 (A)\nTyp. @25℃',
               'Heat Rating\nCurrent\nIrms 4 (A)\nTyp. @25℃','L @ Isat (uH) Min.']
        cells=[heads,['DEMO123-R10','0.10','1.30','1.60','35.00','34.00','0.07']]
        txt='Electrical Characteristics\nNotes:\n3. Isat: inductance drop 30% (Ta=25℃).\n4. Irms: approximate temperature rise of 40℃.'
        page=NS(get_text=lambda *args,**kw:txt,find_tables=lambda:NS(tables=[NS(extract=lambda:cells)]))
        rows,mapping,headers=c.pdf_table_specs([page],txt,{'series':'DEMO123'})
        self.assertEqual(mapping,[c.PN,'Inductance (uH)','DCR (mOhm)',c.SKIP,
                                  'isat10amps_25c_drop_30','irmsamps_dt40c',c.SKIP])
        self.assertIn('ΔL 30%',headers[4])
        self.assertIn('ΔT 40°C',headers[5])
        self.assertEqual(c.current_target(heads[4],{},set())[0],c.SKIP)
        self.assertEqual(c.current_target(heads[5],{},set())[0],c.SKIP)

    def test_dcr_typ_ambiguous_and_explicit_limit_are_separate(self):
        heads=['Part Number','D.C. Resistance (mΩ) Typ.','DCR (mΩ) Max.','DCR (mΩ)']
        targets,review=c.dcr_columns(None,[heads],heads,1,len(heads))
        self.assertEqual(targets,{1:'DCR (mOhm)'})
        self.assertEqual(review,{2:'DCR Max/Min source; Typ unavailable',3:'DCR Typ not confirmed'})

    def test_merged_dcr_max_retains_limit_classification(self):
        from types import SimpleNamespace as NS
        cells=[['','DCR (mΩ)',''],['','Typ.','Max.'],['DEMO123-A','1','2']]
        table=NS(rows=[NS(cells=[None,(10,0,30,10),None]),
                       NS(cells=[None,(10,10,20,20),(20,10,30,20)]),
                       NS(cells=[None,(10,20,20,30),(20,20,30,30)])])
        targets,review=c.dcr_columns(table,cells,['Part Number','DCR (mΩ) Typ.','Max.'],2,3)
        self.assertEqual(targets,{1:'DCR (mOhm)'})
        self.assertEqual(review,{2:'DCR Max/Min source; Typ unavailable'})

    def test_automotive_qualification_is_evidence_based_and_idempotent(self):
        base='0.1uH, 20%, 1.3mOhm, 34.0A Max. SMD Molded Inductor'
        f='• AEC-Q200 compliant .'
        expected=base.replace(' SMD',' Automotive SMD')+', AEC-Q200'
        self.assertEqual(c.automotive_series_short(base,f),expected)
        self.assertEqual(c.automotive_series_short(expected,f),expected)
        self.assertEqual(c.automotive_series_short(base,'Not AEC-Q200 qualified'),base)
        self.assertEqual(c.automotive_series_short(base,'Automotive grade'),base.replace(' SMD',' Automotive SMD'))
        self.assertEqual(c.automotive_series_short(base,'Ideal for automotive applications.'),base)

if __name__=='__main__': unittest.main(verbosity=2)

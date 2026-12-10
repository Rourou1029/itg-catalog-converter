import csv, re, json
from pathlib import Path
from decimal import Decimal

ROOT=Path(__file__).resolve().parent
with (ROOT/'template.csv').open(encoding='utf-8-sig',newline='') as f: HEAD=list(csv.reader(f))[:2]
H=HEAD[1]; N=len(H)
LANGS='en de it jp tw cn'.split()
CATS=dict(zip('power-module power-bead molded-inductor common-mode-chokes pfc-chokes resonant-inductor transformer flat-wire-inductor drum-inductor toroidal-inductor rod-chokes ferrite-bead emi-filter small-signal-inductor boost-storage-inductor reactor wireless-charging-coil power-cube'.split(), ['Power Module','Power Bead','Molded Inductor','Common Mode Choke','PFC Choke','Resonant Inductor','Transformer','Flat Wire Inductor','Drum Inductor','Toroidal Inductor','Rod Choke','Ferrite Bead','EMI Filter','Small Signal Inductor','Boost & Storage Inductor','Reactor','Wireless Charging Coil','Power Cube']))
BLANK={'quantity_per_reel','test_freqmhz','application','note','special_note'}
SKIP='(ignore)'; PN='Part Number'; L='inductance_l_uH'; D='dcr25c_mw'; T='inductance_tolerance'; DESC='description'
FIELDS=[SKIP,PN,'Inductance (nH)','Inductance (uH)','Inductance (mH)','DCR (Ohm)','DCR (mOhm)','Current (rated A)']+[x for x in H[19:] if x not in BLANK|{DESC,'construction','pdf_document_name'}]
AFA_MAP=[PN,'Inductance (nH)',SKIP,D,'isat2amps_25c_drop_20','isat4amps_75c_drop_20','isat6amps_100c_drop_20','irmsamps_dt40c']
NUM=r'\d+(?:\.\d+)?'

def numeric(s):
    s=str(s).strip().replace(',','')
    if not re.fullmatch(r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)',s): raise ValueError('Invalid numeric value: '+s)
    n=Decimal(s)
    if n<0: raise ValueError('Negative specification: '+s)
    return n

def fmt(v):
    return format(v.normalize(),'f') if v else '0'

def disp(v):
    s=fmt(v); return s if '.' in s else s+'.0'

def tol(s):
    # A single symmetric percentage only; non-symmetric or ambiguous values are blank.
    s=str(s).strip().translate(str.maketrans('＋－／％−','+-/%-'))
    s=re.sub(r'^\s*(?:±|\+\s*/\s*-)\s*','',s).strip()
    if re.fullmatch(r'\d+(?:\.\d+)?\s*%?',s): return s.rstrip('%').strip()
    return ''

def asymmetric_source(text):
    # Detect explicit unequal (or separately signed) positive/negative percentage pairs.
    t=text.translate(str.maketrans('＋－／％−','+-/%-'))
    n=r'\d+(?:\.\d+)?'
    return bool(re.search(r'(?:\+\s*'+n+r'\s*%?\s*[/,~;]?\s*-\s*'+n+r'\s*%|-\s*'+n+r'\s*%?\s*[/,~;]?\s*\+\s*'+n+r'\s*%)',t))

IMAGE_EXTS={'.png','.jpg','.jpeg','.webp','.gif','.bmp','.tif','.tiff'}

def image_index(folder):
    if not folder: return {}
    root=Path(folder)
    if not root.is_dir(): raise ValueError('Image folder not found: '+str(root))
    index={}
    # Recursive, case-insensitive exact stem comparison; no fuzzy matches.
    for p in sorted(root.rglob('*'),key=lambda p:str(p).casefold()):
        if p.is_file() and p.suffix.lower() in IMAGE_EXTS:
            index.setdefault(p.stem.casefold(),[]).append(p)
    return index

def match_image(name,series,index,warnings):
    for key in dict.fromkeys((name.casefold(),series.casefold())):
        matches=index.get(key,[])
        if len(matches)>1:
            warnings.append(name+': ambiguous image match; left blank: '+', '.join(str(p) for p in matches))
            return ''
        if len(matches)==1: return matches[0].name
    warnings.append(name+': no exact part or series image found; left blank.')
    return '' 

def read_pdf(path):
    try: import fitz
    except ImportError: raise RuntimeError('Install PyMuPDF: python -m pip install -r requirements.txt')
    with fitz.open(path) as doc:
        return '\n'.join(p.get_text('text',sort=True) for p in doc)

def discover(text):
    s=re.search(r'(?im)^\s*([A-Z][A-Z0-9-]*\d[A-Z0-9-]*)\s+Series\b',text)
    series=s.group(1) if s else ''
    rev=re.search(r'(?i)Revision\s+([A-Z0-9]+(?:\.[A-Z0-9]+)?)',text)
    con='SMD' if re.search(r'\bSMD\b',text,re.I) and not re.search(r'\bDIP\b',text,re.I) else 'DIP' if re.search(r'\bDIP\b|through[- ]hole',text,re.I) and not re.search(r'\bSMD\b',text,re.I) else ''
    ft=re.search(r'(?i)foot\s*print\s*[:=]?\s*('+NUM+r')\s*[x×]\s*('+NUM+r')\s*mm',text)
    ht=re.search(r'(?i)('+NUM+r')\s*mm\s*(?:max\.?\s*)?height',text)
    ts=set(re.findall(r'(?:±|\+/-)\s*('+NUM+r')\s*%',text))
    return dict(series=series,rev=rev.group(1) if rev else '',construction=con,length=ft.group(1) if ft else '',width=ft.group(2) if ft else '',height=ht.group(1) if ht else '',tolerance=next(iter(ts)) if len(ts)==1 and not asymmetric_source(text) else '')

def extract_rows(text, series):
    out=[]
    # Strict contiguous rows only: no joining arbitrary lines or guessing missing cells.
    for line in text.splitlines():
        line=line.strip().strip('|').replace('|',' ')
        p=line.split()
        if len(p)<2 or not re.fullmatch(r'[A-Za-z][A-Za-z0-9._/-]*\d[A-Za-z0-9._/-]*',p[0]): continue
        if series and not p[0].upper().startswith(series.upper()): continue
        if p[0].lower()==series.lower(): continue
        if not all(re.fullmatch(r'[±+\-]?(?:\d+(?:\.\d*)?|\.\d+)%?|[-—]',x) for x in p[1:]): continue
        if p not in out: out.append(p)
    return out

def parse_grid(text):
    rows=[]
    for line in text.splitlines():
        if not line.strip(): continue
        rows.append([x.strip() for x in line.split('\t')] if '\t' in line else line.split())
    if not rows: raise ValueError('No table rows. Paste tab-separated data or enter rows manually.')
    width=max(map(len,rows))
    if any(len(r)!=width for r in rows): raise ValueError('Inconsistent column count. Use tabs for empty cells; review the source table.')
    return rows

def setval(r,k,v): r[H.index(k)]=str(v)

def rating(data):
    vals=[numeric(v) for k,v in data.items() if v!='' and (re.match(r'isat\d+amps_25c_',k) or k=='isat16amps_25drop_40' or k.startswith('irmsamps_'))]
    if vals:return min(vals)
    return numeric(data['Current (rated A)']) if data.get('Current (rated A)','') else None

def lunit(v): return ('mH',Decimal(1000)) if v>=1000 else ('nH',Decimal('0.001')) if v<1 else ('uH',Decimal(1))
def description(ds,construction,ptype):
    def ran(vals,unit='',scale=Decimal(1)):
        if not vals:return ''
        a,b=min(vals)/scale,max(vals)/scale
        return disp(a)+unit if a==b else disp(a)+unit+' - '+disp(b)+unit
    parts=[]
    ls=[numeric(x[L]) for x in ds if x.get(L,'')!='']
    if ls:
        unit,scale=lunit(min(ls)); parts.append(ran(ls,unit,scale))
    ts=sorted({numeric(x[T]) for x in ds if x.get(T,'')!=''})
    if ts: parts.append(' / '.join(fmt(t)+'%' for t in ts))
    dcr=[numeric(x[D]) for x in ds if x.get(D,'')!='']
    if dcr: parts.append(ran(dcr,'mOhm'))
    amps=[rating(x) for x in ds]; amps=[x for x in amps if x is not None]
    tail=' '.join(x for x in [ran(amps,'A')+' Max' if amps else '',construction,ptype] if x)
    if tail:parts.append(tail)
    return ', '.join(parts)

def slug(s):
    return re.sub(r'[^a-z0-9-]+','-',s.lower()).strip('-')

def make_records(cfg,grid,mapping):
    if cfg['lang'] not in LANGS or cfg['cat'] not in CATS or cfg['construction'] not in ('DIP','SMD'): raise ValueError('Choose language, category and construction.')
    if not cfg['series'].strip() or not cfg['filename'].strip() or not cfg['filename'].lower().endswith('.pdf'): raise ValueError('Series and original PDF filename (including .pdf) are required.')
    if len(mapping)!=len(grid[0]) or mapping.count(PN)!=1: raise ValueError('Map exactly one Part Number column and all source columns.')
    mapped=[x for x in mapping if x!=SKIP]
    canonical=[L if x.startswith('Inductance (') else D if x.startswith('DCR (') else x for x in mapped]
    if len(canonical)!=len(set(canonical)): raise ValueError('Duplicate target fields in mapping.')
    base={k:fmt(numeric(cfg[j])) for k,j in [('dimension_lmm_max','length'),('dimension_wmm_max','width'),('height_mm_max','height')] if cfg[j].strip()}
    warnings=[]
    raw_tol=cfg['tolerance'].strip()
    if raw_tol:
        base[T]=tol(raw_tol)
        if not base[T]:warnings.append('Series tolerance is asymmetric or ambiguous; left blank for manual review: '+raw_tol)
    elif cfg.get('asymmetric_source'):warnings.append('Source contains a separately signed tolerance; verify manually. Tolerance left blank unless explicitly mapped or confirmed.')
    if cfg['rev'].strip():base['rev_no']=cfg['rev'].strip()
    ds=[]; names=set()
    for line in grid:
        data=base.copy()
        for key,value in zip(mapping,line):
            if key==T and value in ('','-','—'):
                data[T]='';continue
            if key==SKIP or value in ('','-','—'):continue
            if key==PN: data[key]=value; continue
            if key==T:
                data[key]=tol(value)
                if not data[key]:warnings.append(f'{line[mapping.index(PN)]}: asymmetric or ambiguous tolerance {value}; left blank for manual review.')
                continue
            if key.startswith('Inductance ('):
                data[L]=fmt(numeric(value)*{'Inductance (nH)':Decimal('.001'),'Inductance (uH)':Decimal(1),'Inductance (mH)':Decimal(1000)}[key]);continue
            if key.startswith('DCR ('):
                data[D]=fmt(numeric(value)*(1000 if key=='DCR (Ohm)' else 1));continue
            if key in ('rev_no','marking_color','magnetics_type','keyword','picture','turns_ratio','smd_case_size'):data[key]=value;continue
            data[key]=fmt(numeric(value))
        name=data.get(PN,'')
        if not name or name.casefold() in names:raise ValueError('Missing or duplicate part number: '+name)
        names.add(name.casefold())
        missing=[k for k in (L,T,D) if not data.get(k,'')]
        if rating(data) is None:missing.append('Isat @25°C / Irms / rated current')
        if missing:warnings.append(name+': missing '+', '.join(missing))
        ds.append(data)
    images=image_index(cfg.get('image_folder',''))
    has_images=bool(cfg.get('image_folder') or cfg.get('image_names'))
    if cfg.get('image_names'):
        for name in cfg['image_names']:
            p=Path(name.replace('\\','/'))
            if p.suffix.lower() in IMAGE_EXTS: images.setdefault(p.stem.casefold(),[]).append(p)
    if not has_images:warnings.append('No image folder selected; all list image filenames will be blank.')
    if not all(cfg[x] for x in ('length','width','height')):warnings.append('One or more common dimensions blank; check datasheet.')
    parent=slug(cfg['series']);ptype=cfg['ptype'].strip() or CATS[cfg['cat']]
    result=[]
    for i,data in enumerate([base]+ds):
        r=['']*N; name=cfg['series'] if i==0 else data[PN]
        r[:8]=[cfg['lang'],'parent' if i==0 else 'child','' if i==0 else parent,name,slug(name),cfg['cat'],parent,'']
        d='' if i==0 else description([data],cfg['construction'],ptype)
        r[12]=d;r[17]=cfg['filename'];r[13]=cfg['features'] if i==0 else ''
        if has_images:r[14]=match_image(name,cfg['series'],images,warnings)
        for k,v in data.items():
            if k in H[19:] and k not in BLANK:setval(r,k,v+'%' if k==T and v else v)
        setval(r,'construction',cfg['construction']);setval(r,DESC,d)
        result.append(r)
    if len({r[4] for r in result})!=len(result):raise ValueError('Duplicate generated URL slugs; review part numbers/series.')
    return result,warnings

def write_csv(path,records):
    with open(path,'w',encoding='utf-8-sig',newline='') as f:csv.writer(f).writerows(HEAD+records)

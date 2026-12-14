import csv, re, io, base64
from pathlib import Path
from decimal import Decimal
from datetime import datetime
from zoneinfo import ZoneInfo
from urllib.parse import quote
from zipfile import ZipFile, ZIP_DEFLATED

ROOT=Path(__file__).resolve().parent
with (ROOT/'template.csv').open(encoding='utf-8-sig',newline='') as f:
    HEAD=list(csv.reader(f))[:2]
H=HEAD[1]; N=len(H)
LANGS='en de it jp tw cn'.split()
LANGS_PLUS=LANGS+['all']
CATS=dict(zip('power-module power-bead molded-inductor common-mode-chokes pfc-chokes resonant-inductor transformer flat-wire-inductor drum-inductor toroidal-inductor rod-chokes ferrite-bead emi-filter small-signal-inductor boost-storage-inductor reactor wireless-charging-coil power-cube'.split(), ['Power Module','Power Bead','Molded Inductor','Common Mode Choke','PFC Choke','Resonant Inductor','Transformer','Flat Wire Inductor','Drum Inductor','Toroidal Inductor','Rod Choke','Ferrite Bead','EMI Filter','Small Signal Inductor','Boost & Storage Inductor','Reactor','Wireless Charging Coil','Power Cube']))
BLANK={'quantity_per_reel','test_freqmhz','application','note','special_note'}
SKIP='(ignore)'; PN='Part Number'; L='inductance_l_uH'; D='dcr25c_mw'; T='inductance_tolerance'; DESC='description'
FIELDS=list(dict.fromkeys([SKIP,PN,'Inductance (nH)','Inductance (uH)','Inductance (mH)','DCR (Ohm)','DCR (mOhm)','Current (rated A)','dcr25c_mwtolerance']+[x for x in H[19:] if x not in BLANK|{DESC,'construction','pdf_document_name'}]))
NUM=r'\d+(?:\.\d+)?'
IMAGE_BASE_URL='https://www.itg-electronics.com/upload/catalog_import_multiphoto_pic/'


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
    s=str(s).strip().translate(str.maketrans('＋－／％−','+-/%-'))
    s=re.sub(r'^\s*(?:±|\+\s*/\s*-)\s*','',s).strip()
    if re.fullmatch(r'\d+(?:\.\d+)?\s*%?',s): return s.rstrip('%').strip()
    return ''


def asymmetric_source(text):
    t=text.translate(str.maketrans('＋－／％−','+-/%-'))
    n=r'\d+(?:\.\d+)?'
    return bool(re.search(r'(?:\+\s*'+n+r'\s*%?\s*[/,~;]?\s*-\s*'+n+r'\s*%|-\s*'+n+r'\s*%?\s*[/,~;]?\s*\+\s*'+n+r'\s*%)',t))


def discover(text):
    s=re.search(r'(?im)^\s*([A-Z][A-Z0-9-]*\d[A-Z0-9-]*)\s+Series\b',text)
    series=s.group(1) if s else ''
    rev=re.search(r'(?i)Revision\s+([A-Z0-9]+(?:\.[A-Z0-9]+)?)',text)
    con='SMD' if re.search(r'\bSMD\b',text,re.I) and not re.search(r'\bDIP\b',text,re.I) else 'DIP' if re.search(r'\bDIP\b|through[- ]hole',text,re.I) and not re.search(r'\bSMD\b',text,re.I) else ''
    ft=re.search(r'(?i)foot\s*print\s*[:=]?\s*('+NUM+r')\s*[x×]\s*('+NUM+r')\s*mm',text)
    if not ft: ft=re.search(r'(?i)('+NUM+r')\s*[x×]\s*('+NUM+r')\s*mm\s*foot\s*print',text)
    ht=re.search(r'(?i)('+NUM+r')\s*mm\s*(?:max\.?\s*)?height',text)
    if not ht:
        ht=re.search(r'(?i)\bmaximum\s+height\s+of\s+('+NUM+r')\s*mm\b',text)
    ts=set(re.findall(r'(?:±|\+/-)\s*('+NUM+r')\s*%',text))
    return dict(series=series,rev=rev.group(1) if rev else '',construction=con,length=ft.group(1) if ft else '',width=ft.group(2) if ft else '',height=ht.group(1) if ht else '',tolerance=next(iter(ts)) if len(ts)==1 and not asymmetric_source(text) else '')


def extract_features(text):
    m=re.search(r'(?is)Features?\s+of\s+[^\n:]+:?\s*(.*?)\n\s*(?:2\.\s*)?Electrical\s+Characteristics?',text)
    if m:
        # The PDF sorter uses leading spaces to encode horizontal position.
        return '\n'.join(line.lstrip() for line in m.group(1).strip().splitlines())
    return ''


def parse_grid(text):
    rows=[]
    for line in text.splitlines():
        if not line.strip(): continue
        rows.append([x.strip() for x in line.split('\t')] if '\t' in line else line.split())
    if not rows: raise ValueError('No table rows. Paste tab-separated data or enter rows manually.')
    width=max(map(len,rows))
    if any(len(r)!=width for r in rows): raise ValueError('Inconsistent column count. Use tabs for empty cells; review the source table.')
    return rows


def extract_rows(text, series):
    out=[]
    for line in text.splitlines():
        line=line.strip().strip('|').replace('|',' ')
        p=line.split()
        if len(p)<2 or not re.fullmatch(r'[A-Za-z][A-Za-z0-9._/-]*\d[A-Za-z0-9._/-]*',p[0]): continue
        if series and not p[0].upper().startswith(series.upper()): continue
        if p[0].lower()==series.lower(): continue
        if not all(re.fullmatch(r'[±+\-]?(?:\d+(?:\.\d*)?|\.\d+)%?|[-—]',x) for x in p[1:]): continue
        if p not in out: out.append(p)
    return out


def current_definitions(*texts):
    """Resolve explicit current definitions, per Isat label; never assume defaults."""
    import unicodedata
    sat={}; rise=set()
    label=r'Isat\s*\d*'
    group=rf'({label}(?:\s*(?:[,;&/、]|and)\s*{label})*)'
    # Bound each definition to its own note, not the next test condition.
    end=r'\n\s*\d+\s*[.)]\s*|\b(?:Isat\s*\d*|Irms\s*\d*)\s*[:：]'
    for text in texts:
        text=unicodedata.normalize('NFKC',text).replace('Ԩ','°C')
        sections=re.split(r'(?i)\bNotes?\s*[:：]',text)
        for section in sections[1:] or sections:
            for m in re.finditer(rf'(?is)\b{group}\s*[:：]\s*',section):
                body=re.split(end,section[m.end():m.end()+600],maxsplit=1,flags=re.I)[0]
                if not re.search(r'(?i)\binductance\b',body): continue
                drops=re.findall(r'(?i)(?:drop|decreas\w*|reduc\w*|roll[ -]?off)\s*(?:(?:approximately|approx\.?|about|by|of|to)\s*)*(\d+)\s*%',body)
                drops+=re.findall(r'(?i)(\d+)\s*%\s*(?:inductance\s*)?(?:drop|decreas\w*|reduc\w*|roll[ -]?off)',body)
                if not drops: continue
                for k in re.findall(r'(?i)Isat\s*(\d*)',m.group(1)):
                    sat.setdefault(k,set()).update(int(x) for x in drops if 0<int(x)<100)
            for m in re.finditer(r'(?is)\bIrms\s*\d*\s*[:：]\s*',section):
                body=re.split(end,section[m.end():m.end()+600],maxsplit=1,flags=re.I)[0]
                for v in re.findall(r'(?i)temperature\s+rise\s*(?:\(\s*[Δ△∆]\s*T\s*\)\s*)?(?:(?:of|approximately|approx\.?|about|by|at)\s*)*(\d+)\s*(?:°\s*C|C\b|℃|Ԩ|(?=\s*without\b))',body):
                    if 0<int(v)<200: rise.add(int(v))
    return sat,rise


def current_target(header,sat,rise):
    import unicodedata
    norm=unicodedata.normalize('NFKC',header).replace('Ԩ','°C')
    m=re.match(r'(?i)\s*Isat\s*(\d*)',norm)
    if m:
        # A generic Isat definition may apply, but never override a conflict.
        vals=sat.get(m.group(1),set()) | sat.get('',set())
        temp=re.search(r'@\s*(\d+)\s*°?\s*C\b',norm,re.I)
        if len(vals)==1 and temp:
            drop=next(iter(vals)); t=temp.group(1)
            suffix=f'_{t}c_drop_{drop}'
            matches=[k for k in FIELDS if k.startswith('isat') and k.endswith(suffix)]
            if t=='25' and drop==40 and 'isat16amps_25drop_40' in FIELDS: matches.append('isat16amps_25drop_40')
            if len(matches)==1: return matches[0],f'Notes: ΔL {drop}%'
    elif re.match(r'(?i)\s*Irms',norm) and len(rise)==1:
        dt=next(iter(rise)); keys=[k for k in (f'irmsamps_dt{dt}c',f'irmsamps_dt{dt}') if k in FIELDS]
        if len(keys)==1: return keys[0],f'Notes: ΔT {dt}°C'
    return SKIP,'Notes: verify manually / 請確認定義'


def series_part(name, series):
    # Accept explicit A/B/C or other alphanumeric variants in the electrical table.
    return bool(series and re.fullmatch(re.escape(series)+r'[A-Z0-9]*-[A-Za-z0-9][A-Za-z0-9._/-]*',name))


def source_column_headers(page, section):
    """Resolve header words by position above the first complete source row."""
    from collections import Counter
    words=page.get_text('words')
    first=section['rows'][0].split()
    anchors=[]
    for word in words:
        if word[4]!=first[0]: continue
        line=sorted((w for w in words if abs(w[1]-word[1])<2),key=lambda w:w[0])
        if [w[4] for w in line]==first: anchors.append(line)
    if len(anchors)!=1: return []
    line=anchors[0]
    centers=[(w[0]+w[2])/2 for w in line]
    expected=Counter(section['header'].split())
    above=sorted((w for w in words if w[3]<=min(v[1] for v in line)),key=lambda w:w[1],reverse=True)
    selected=above[:sum(expected.values())]
    if Counter(w[4] for w in selected)!=expected: return []
    columns=[[] for _ in centers]
    for w in sorted(selected,key=lambda w:(round(w[1]),w[0])):
        col=min(range(len(centers)),key=lambda i:abs(centers[i]-(w[0]+w[2])/2))
        columns[col].append(w[4])
    headers=[' '.join(tokens) for tokens in columns]
    if not all(headers) or not re.fullmatch(r'(?i)(?:ITG )?Part Number',headers[0]): return []
    if any(len(row.split())!=len(headers) for row in section['rows']): return []
    return headers


def electrical_review(pages, series):
    """Collect unmapped source rows only inside explicitly labeled electrical tables."""
    sections=[]
    seen={}
    issues=[]
    for page_number,text in pages:
        heading=r'(?im)^\s*(?:\d+\.\s*)?Electrical\s+(?:Specifications?|Characteristics?)\s*:\s*$'
        for section in re.split(heading,text)[1:]:
            section=re.split(r'(?im)^\s*(?:Notes?\s*:|\d+\.\s+[A-Za-z]|(?:Mechanical|Schematic|Chart)\b)',section,1)[0]
            lines=[line.strip() for line in section.splitlines() if line.strip()]
            start=next((i for i,line in enumerate(lines) if series_part(line.split()[0],series)),None)
            if not start: continue
            header='\n'.join(lines[:start])
            signature=' '.join(header.split())
            if not re.search(r'(?i)\bpart\s+number\b',signature): continue
            choke=re.search(r'(?i)\bIrate\s*\(A\)',signature) and re.search(r'(?i)\bDCR\s*\(',signature)
            line_filter=re.search(r'(?i)Operating Current\s*\(A\)',signature) and re.search(r'(?i)Output terminal\s*\(AWG\)',signature)
            if not (choke or line_filter): continue
            rows=[]
            for line in lines[start:]:
                cells=line.split()
                if not series_part(cells[0],series): break
                if len(cells)<2: break
                pn=cells[0]
                identity=(signature,tuple(cells[1:]))
                if pn in seen:
                    if seen[pn]!=identity:
                        issues.append(f'{pn}: conflicting source rows on page {page_number}')
                    continue
                seen[pn]=identity
                rows.append(line)
            if rows: sections.append(dict(page=page_number,header=header,rows=rows))
    return dict(sections=sections,issues=issues)


def electrical_text_rows(text, series):
    # Never scan chart pages or treat axis labels as electrical specifications.
    m=re.search(r'(?is)\bElectrical\s+Characteristics?\b(.*?)(?=\bMechanical\s+Dimensions?\b|\bInductance\s+Characteristics?\b|\bNotes?\s*:|\Z)',text)
    if not m: return []
    rows=extract_rows(re.sub(r',\s*(?=\d+(?:\.\d+)?\s*%)',' ',m.group(1)),series)
    return [r for r in rows if len(r)>=4 and series_part(r[0],series)]


def split_ocl_tolerance(rows, mapping, header):
    """Separate row-specific symmetric OCL tolerance, preserving ambiguous values for review."""
    i=next((j for j,k in enumerate(mapping) if k.startswith('Inductance (')),None)
    if i is None or T in mapping: return rows,mapping,header
    pct=r'\s*,?\s*(?:±|\+\s*/\s*-)?\s*('+NUM+r')\s*%\s*'
    if i+1<len(mapping) and mapping[i+1]==SKIP and not header[i+1].strip():
        vals=[re.fullmatch(pct,r[i+1]) for r in rows]
        if any(vals) and all(m or not r[i+1].strip() for m,r in zip(vals,rows)):
            mapping[i+1]=T; header[i+1]='OCL Tolerance (%)'
            for m,r in zip(vals,rows): r[i+1]=m.group(1) if m else ''
            return rows,mapping,header
    combined=[re.fullmatch(r'\s*('+NUM+r')\s*[,;]\s*(?:±|\+\s*/\s*-)?\s*('+NUM+r')\s*%\s*',r[i]) for r in rows]
    if any(combined) and all(m or re.fullmatch(NUM,r[i]) for m,r in zip(combined,rows)):
        header.append('OCL Tolerance (%)'); mapping.append(T)
        for m,r in zip(combined,rows):
            if m: r[i]=m.group(1)
            r.append(m.group(2) if m else '')
    return rows,mapping,header


def header_without_footnote(page, table, col, header):
    """Strip only numeric superscripts actually present in the PDF header."""
    try:
        cell=table.rows[0].cells[col]
        if not cell: return header
        import fitz
        box=fitz.Rect(cell)
        box.y0-=3
        spans=[sp for block in page.get_text('dict')['blocks'] for line in block.get('lines',[]) for sp in line['spans']]
        for sp in spans:
            label=sp['text'].strip()
            if sp['flags'] & 1 or not re.fullmatch(r'(?i)(?:OCL|DCR|Isat\s*\d*|Irms\s*\d*)',label): continue
            rect=fitz.Rect(sp['bbox'])
            if not box.contains(fitz.Point((rect.x0+rect.x1)/2,(rect.y0+rect.y1)/2)): continue
            for fn in spans:
                fr=fitz.Rect(fn['bbox']); digit=fn['text'].strip()
                if fn['flags'] & 1 and re.fullmatch(r'\d+',digit) and abs(fr.x0-rect.x1)<3 and abs(fr.y0-rect.y0)<6:
                    return re.sub(r'^\s*'+re.escape(label)+r'\s*'+re.escape(digit)+r'(?=\s|\(|$)',label,header,count=1,flags=re.I)
    except (AttributeError,KeyError,IndexError,TypeError,ValueError):
        pass
    return header



def recover_isat_label(col, headers, cleaned, sat):
    """Restore a raised ordinal only if corroborated by the table and Notes."""
    heading = re.compile(r'^\s*Isat\s*(\d*)\s*\(A\)\s*@\s*(\d+)\s*(?:°?\s*C|℃|Ԩ)\s*$', re.I)
    candidate = heading.fullmatch(headers[col])
    stripped = heading.fullmatch(cleaned[col])
    if not candidate or not stripped or not candidate[1] or stripped[1] or candidate[2] != stripped[2]:
        return cleaned[col]
    # A separate "L @ IsatN" column explicitly names the same ordinal.
    if not any(re.match(rf'^\s*L\s*@\s*Isat\s*{candidate[1]}\b', h, re.I) for h in headers):
        return cleaned[col]
    group = []
    for i, h in enumerate(cleaned):
        if re.match(r'^\s*Isat\b|^\s*Isat\d', h, re.I):
            m = heading.fullmatch(headers[i] if i == col else h)
            if not m or not m[1]:
                return cleaned[col]
            group.append((m[1], m[2]))
    if (len(group) < 2 or [i for i, _ in group] != [str(n) for n in range(1, len(group) + 1)]
            or len({t for _, t in group}) != len(group)
            or not all(sat.get(i) for i, _ in group)):
        return cleaned[col]
    return headers[col]


def referenced_dimensions(text, tables, rows, mapping, headers, cfg):
    """Resolve per-part dimensions from explicit Features and electrical table values.

    Do not depend on mechanical table detection: PDF engines can split or omit it.
    Only map A/C when both value sets agree with the declared footprint and height.
    """
    indexes={}
    for i,h in enumerate(headers):
        h=re.sub(r'\s+',' ',h).strip()
        m=re.fullmatch(r'(?i)Dim\.?\s*([AC])\s*\(\s*mm\s*\)\s*Max\.?',h)
        if m:
            key=m.group(1).upper()
            if key in indexes: return
            indexes[key]=i
    if set(indexes)!={'A','C'}: return
    # Only search before the electrical section, not chart labels or pad drawings.
    features=re.split(r'(?i)\bElectrical\s+Characteristics?\b',text,maxsplit=1)[0]
    f=re.search(r'(?i)foo[td]\s*print\s*[:=]?\s*('+NUM+r')\s*[x×]\s*('+NUM+r'(?:\s*/\s*'+NUM+r')*)\s*mm',features)
    h=re.search(r'(?i)('+NUM+r'(?:\s*/\s*'+NUM+r')*)\s*mm\s*(?:max\.?\s*)?height',features)
    if not f or not h: return
    try:
        length=numeric(f.group(1)); widths={numeric(x) for x in f.group(2).split('/')}; heights={numeric(x) for x in h.group(1).split('/')}
        row_widths={numeric(r[indexes['A']]) for r in rows}; row_heights={numeric(r[indexes['C']]) for r in rows}
        if row_widths!=widths or row_heights!=heights or length<=0 or min(widths|heights)<=0: return
        mapping[indexes['A']]='dimension_wmm_max'; mapping[indexes['C']]='height_mm_max'
        cfg.update(length=fmt(length),width=fmt(max(widths)),height=fmt(max(heights)))
    except (ValueError,IndexError):
        return


def mechanical_table_references(page, tables):
    """Identify dimension letters whose mechanical table explicitly refers to the table above."""
    references=set()
    if not re.search(r'(?i)Mechanical\s+Dimensions?', page.get_text()):
        return references
    words=page.get_text('words')
    for table in tables:
        cells=table.extract()
        for row_index,row in enumerate(cells):
            for col,value in enumerate(row):
                if not re.fullmatch(r'(?i)See\s+table\s+above',value or '') or row_index<1:
                    continue
                if not re.fullmatch(r'(?i)Max\.?',cells[row_index-1][col] or ''):
                    continue
                if row_index>=2:
                    label=(cells[row_index-2][col] or '').strip()
                else:
                    # Some PDFs put the header immediately outside the table border.
                    box=table.rows[0].cells[col]
                    if not box: continue
                    x0,y0,x1,_=box
                    labels=[w[4] for w in words if x0<(w[0]+w[2])/2<x1 and 0<=y0-w[3]<=4]
                    label=labels[0] if len(labels)==1 else ''
                if re.fullmatch(r'[A-Z]\d*',label):
                    references.add(label)
    return references


def dimension_review_errors(review, rows, mapping):
    if not review: return []
    if mapping.count(PN)!=1: return ['Confirm one part number column for dimension review.']
    pn_col=mapping.index(PN)
    for entry in review:
        col=entry['column']
        message='Confirm Dim. '+entry['axis']+' against the mechanical drawing and map each part to its catalog dimension.'
        if col>=len(mapping) or mapping[col] not in ('height_mm_max','dimension_lmm_max','dimension_wmm_max') or mapping.count(mapping[col])!=1:
            return [message]
        expected=entry['parts']
        if len(rows)!=len(expected): return [message]
        matched=set()
        for row in rows:
            if max(col,pn_col)>=len(row): return [message]
            pn=row[pn_col]
            if pn in matched or pn not in expected: return [message]
            try:
                if numeric(row[col])!=numeric(expected[pn]) or numeric(row[col])<=0: return [message]
            except ValueError:
                return [message]
            matched.add(pn)
    return []


def pdf_table_specs(doc, text, cfg):
    specs=[]; mechanics=[]
    part_re=re.compile(r'[A-Za-z][A-Za-z0-9._/-]*\d[A-Za-z0-9._/-]*')
    series=cfg.get('series','')
    # Try both visual reading order and original PDF content order.
    raw_text='\n'.join(p.get_text('text',sort=False) for p in doc)
    sat,rise=current_definitions(text, raw_text)
    for page in doc:
        page_text=page.get_text()
        if not re.search(r'(?i)Electrical\s+Characteristics?|Mechanical\s+Dimension',page_text):
            continue
        try:
            tables=page.find_tables().tables
        except Exception:
            tables=[]
        references=mechanical_table_references(page,tables)
        for table in tables:
            cells=[[str(x or '').strip() for x in row] for row in table.extract()]
            if not cells: continue
            if len(cells)>=3 and len(cells[0])>=3 and cells[0][:3]==['A','B','C'] and all(re.fullmatch(r'Max\.?',x,re.I) for x in cells[1][:3]):
                if all(re.fullmatch(NUM,x) for x in cells[2][:3]): mechanics.append(cells[2][:3])
            start=next((i for i,row in enumerate(cells) if row and row[0] and series_part(row[0],series)),None)
            if start is None or not start: continue
            width=max(len(r) for r in cells)
            header=[' '.join(row[j] for row in cells[:start] if j < len(row) and row[j]) for j in range(width)]
            if not re.search(r'(?i)part\s*(?:number|no)',header[0]): continue
            mapping=[PN]; local_tol=''; has_ocl=False
            cleaned=[header_without_footnote(page,table,col,h) for col,h in enumerate(header)]
            for col,h in enumerate(header[1:],1):
                clean=cleaned[col]
                norm=clean.replace('µ','u').replace('μ','u').replace('Ω','Ω').replace('℃','°C').replace('Ԩ','°C')
                target=SKIP
                if re.search(r'(?i)\bOCL\d*\b|^\s*Inductance\b',norm) and not re.search(r'(?i)@\s*Isat|@\s*Irms',norm):
                    u=re.search(r'(?i)\b(nH|uH|mH)\b',norm)
                    if u:
                        unit={'nh':'nH','uh':'uH','mh':'mH'}[u.group(1).lower()];target=f'Inductance ({unit})';has_ocl=True
                        ts=re.findall(r'(?:±|\+\s*/\s*-)\s*('+NUM+r')\s*%',norm)
                        if len(set(ts))==1 and len(re.findall(r'\d+(?:\.\d+)?\s*%',norm))==1 and not asymmetric_source(norm): local_tol=ts[0]
                elif re.match(r'(?i)\s*DCR\d*\b',norm):
                    if re.search(r'(?i)m(?:Ω|ohm)',norm): target='DCR (mOhm)'
                    elif re.search(r'(?i)Ω|ohm',norm): target='DCR (Ohm)'
                elif re.match(r'(?i)\s*(?:Isat|Irms)',norm):
                    target,evidence=current_target(norm,sat,rise)
                    if target==SKIP:
                        restored=recover_isat_label(col,header,cleaned,sat)
                        if restored!=clean:
                            target,evidence=current_target(restored,sat,rise)
                    header[len(mapping)]=h+' · '+evidence
                mapping.append(target)
            if not has_ocl: continue
            rows=[]
            for row in cells[start:]:
                rr=row+['']*(width-len(row))
                if rr and rr[0] and series_part(rr[0],series):
                    rows.append(rr[:width])
            if not rows: continue
            referenced_dimensions(text,tables,rows,mapping,header,cfg)
            if not all(k in mapping for k in ('dimension_wmm_max','height_mm_max')):
                referenced_dimensions(raw_text,tables,rows,mapping,header,cfg)
            rows,mapping,header=split_ocl_tolerance(rows,mapping,header)
            if T in mapping: local_tol=''
            review=[]
            for col,label in enumerate(header):
                axis=re.fullmatch(r'(?i)Dim\.?\s*([A-Z]\d*)\s*\(mm\)\s*Max\.?',label)
                if not axis or axis[1].upper() not in references or mapping[col]!=SKIP: continue
                parts={row[0]:row[col] for row in rows}
                if len(set(parts.values()))>1:
                    review.append(dict(column=col,axis=axis[1].upper(),parts=parts))
                    header[col]+=' · Referenced dimension: confirm axis / 請依機構圖核對逐料號尺寸'
            specs.append((rows,mapping,header,local_tol,review))
    rows=[]; mapping=[]; headers=[]
    if len(specs)==1:
        rows,mapping,headers,local_tol,review=specs[0]
        if review: cfg['dimension_review']=review
        cfg['tolerance']=local_tol
    elif specs:
        # Multiple electrical tables require manual selection.
        pass
    if len(mechanics)==1 and cfg.get('length') and cfg.get('width'):
        a,b,h=mechanics[0]
        try:
            if sorted(map(numeric,(a,b)))==sorted(map(numeric,(cfg['length'],cfg['width']))):
                cfg['height']=h
                cfg['length']=a; cfg['width']=b
        except Exception:
            pass
    return rows,mapping,headers


def setval(r,k,v):
    r[H.index(k)]=str(v)


def rating(data):
    vals=[numeric(v) for k,v in data.items() if v!='' and (re.match(r'isat\d+amps_25c_',k) or k=='isat16amps_25drop_40' or k.startswith('irmsamps_') or k=='Current (rated A)')]
    if vals:return min(vals)
    return None


def lunit(v):
    return ('mH',Decimal(1000)) if v>=1000 else ('nH',Decimal('0.001')) if v<1 else ('uH',Decimal(1))


def range_text(vals, unit='', scale=Decimal(1), descending=False):
    vals=[v for v in vals if v is not None]
    if not vals: return ''
    a,b=min(vals),max(vals)
    if a==b: return disp(a/scale)+unit
    lo,hi=(b,a) if descending else (a,b)
    return disp(lo/scale)+unit+'-'+disp(hi/scale)+unit


def child_description(data, construction, ptype):
    parts=[]
    if data.get(L,''):
        lv=numeric(data[L]); unit,scale=lunit(lv); parts.append(disp(lv/scale)+unit)
    if data.get(T,''): parts.append(data[T]+'%')
    if data.get(D,''): parts.append(disp(numeric(data[D]))+'mOhm')
    amp=rating(data)
    tail=' '.join(x for x in ([disp(amp)+'A Max'] if amp is not None else [])+[construction,ptype] if x)
    if tail: parts.append(tail)
    return ', '.join(parts)


def series_description(ds, construction, ptype):
    parts=[]
    ls=[numeric(x[L]) for x in ds if x.get(L,'')!='']
    if ls:
        unit,scale=lunit(min(ls))
        if min(ls)<1<=max(ls)<1000: unit,scale='uH',Decimal(1)
        parts.append(range_text(ls,unit,scale))
    ts=sorted({numeric(x[T]) for x in ds if x.get(T,'')!=''})
    if ts:
        if len(ts)==1: parts.append(fmt(ts[0])+'%')
        else: parts.append(fmt(min(ts))+'%-'+fmt(max(ts))+'%')
    dcr=[numeric(x[D]) for x in ds if x.get(D,'')!='']
    if dcr:
        if len(set(dcr))==1: parts.append(disp(dcr[0])+'mOhm')
        else: parts.append(range_text(dcr,'mOhm'))
    amps=[rating(x) for x in ds]; amps=[x for x in amps if x is not None]
    tail=' '.join(x for x in ([range_text(amps,'A',descending=True)+' Max.'] if amps else [])+[construction,ptype] if x)
    if tail: parts.append(tail)
    return ', '.join(parts)


def slug(s):
    return re.sub(r'[^a-z0-9-]+','-',s.lower()).strip('-')


def image_filename(series, rev, ext='png', dt=None):
    dt=dt or datetime.now(ZoneInfo('Asia/Taipei'))
    rev=(rev or '').strip().replace('.','_')
    if not re.fullmatch(r'[A-Za-z0-9_-]+',series or '') or not re.fullmatch(r'[A-Za-z0-9_-]+',rev): return ''
    return f'{series}_Series_REV_{rev}_{dt:%y%m%d}.{ext.lower()}'


def image_url(filename):
    return IMAGE_BASE_URL+quote(filename,safe='') if filename else ''


def required_field_errors(cfg):
    errors=[]
    for key,label in [('lang','Language'),('cat','Product category'),('construction','Construction'),('series','Series'),('filename','Original PDF'),('length','Length'),('width','Width'),('height','Height'),('rev','Revision'),('summary_desc','內頁簡述 description'),('detailed_desc','Detailed Description')]:
        if not str(cfg.get(key,'')).strip(): errors.append(label+' is required.')
    if cfg.get('tolerance') and not tol(cfg['tolerance']):
        errors.append('Tolerance must be a single confirmed percentage.')
    for key in ('length','width','height'):
        try:
            if numeric(cfg.get(key,''))<=0: errors.append(key+' must be positive.')
        except ValueError: errors.append(key+' must be positive.')
    return errors


def derive_preview(cfg, grid, mapping):
    base={k:fmt(numeric(cfg[j])) for k,j in [('dimension_lmm_max','length'),('dimension_wmm_max','width'),('height_mm_max','height')] if str(cfg.get(j,'')).strip()}
    if cfg.get('tolerance'):
        tt=tol(cfg['tolerance'])
        if tt: base[T]=tt
    ds=[]
    for line in grid:
        data=base.copy()
        for key,value in zip(mapping,line):
            if key==SKIP or value in ('','-','—'): continue
            if key==PN: data[key]=value; continue
            if key==T:
                data[key]=tol(value)
                continue
            if key=='dcr25c_mwtolerance':
                data[key]=tol(value)
                continue
            if key.startswith('Inductance ('):
                data[L]=fmt(numeric(value)*{'Inductance (nH)':Decimal('.001'),'Inductance (uH)':Decimal(1),'Inductance (mH)':Decimal(1000)}[key]); continue
            if key.startswith('DCR ('):
                data[D]=fmt(numeric(value)*(1000 if key=='DCR (Ohm)' else 1)); continue
            data[key]=fmt(numeric(value)) if re.fullmatch(r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)',str(value).replace(',','')) else value
        if data.get(PN): ds.append(data)
    ptype=CATS.get(cfg.get('cat',''),'')
    summary=series_description(ds,cfg.get('construction',''),ptype)
    detailed=cfg.get('features','')
    return {'summary_desc': summary, 'detailed_desc': detailed, 'count': len(ds)}


def make_records(cfg,grid,mapping):
    if cfg['lang'] not in LANGS_PLUS or cfg['cat'] not in CATS or cfg['construction'] not in ('DIP','SMD'):
        raise ValueError('Choose language, category and construction.')
    if not cfg['series'].strip() or not cfg['filename'].strip() or not cfg['filename'].lower().endswith('.pdf'):
        raise ValueError('Series and original PDF filename (including .pdf) are required.')
    if len(mapping)!=len(grid[0]) or mapping.count(PN)!=1: raise ValueError('Map exactly one Part Number column and all source columns.')
    mapped=[x for x in mapping if x!=SKIP]
    canonical=[L if x.startswith('Inductance (') else D if x.startswith('DCR (') else x for x in mapped]
    if len(canonical)!=len(set(canonical)): raise ValueError('Duplicate target fields in mapping.')
    base={k:fmt(numeric(cfg[j])) for k,j in [('dimension_lmm_max','length'),('dimension_wmm_max','width'),('height_mm_max','height')] if cfg[j].strip()}
    warnings=[]
    raw_tol=cfg['tolerance'].strip()
    series_asym = (bool(raw_tol) and asymmetric_source(raw_tol)) or (
        not raw_tol and bool(cfg.get('asymmetric_source')) and T not in mapping
    )
    if raw_tol:
        base[T]=tol(raw_tol)
        if not base[T]:warnings.append('Series tolerance is asymmetric or ambiguous; left blank for manual review: '+raw_tol)
    elif cfg.get('asymmetric_source'):
        warnings.append('Source contains a separately signed tolerance; verify manually. Tolerance left blank unless explicitly mapped or confirmed.')
    if cfg['rev'].strip(): base['rev_no']=cfg['rev'].strip()
    ds=[]; names=set()
    for line in grid:
        data=base.copy()
        row_asym = series_asym
        for key,value in zip(mapping,line):
            if key==T and value in ('','-','—'):
                data[T]=''; continue
            if key==SKIP or value in ('','-','—'): continue
            if key==PN: data[key]=value; continue
            if key=='dcr25c_mwtolerance':
                t=tol(value)
                if t: data[key]=t+'%'
                else: warnings.append(f'{line[mapping.index(PN)]}: ambiguous DCR tolerance {value}; left blank.')
                continue
            if key==T:
                data[key]=tol(value)
                row_asym = asymmetric_source(value)
                if not data[key]:warnings.append(f'{line[mapping.index(PN)]}: asymmetric or ambiguous tolerance {value}; left blank for manual review.')
                continue
            if key.startswith('Inductance ('):
                data[L]=fmt(numeric(value)*{'Inductance (nH)':Decimal('.001'),'Inductance (uH)':Decimal(1),'Inductance (mH)':Decimal(1000)}[key]);continue
            if key.startswith('DCR ('):
                data[D]=fmt(numeric(value)*(1000 if key=='DCR (Ohm)' else 1));continue
            if key in ('rev_no','marking_color','magnetics_type','keyword','picture','turns_ratio','smd_case_size'):data[key]=value;continue
            data[key]=fmt(numeric(value))
        name=data.get(PN,'')
        if not name or name.casefold() in names: raise ValueError('Missing or duplicate part number: '+name)
        names.add(name.casefold())
        missing=[k for k in (L,D) if not data.get(k,'')]
        if not data.get(T,'') and not row_asym: missing.append(T)
        if rating(data) is None: missing.append('Isat @25°C / Irms / rated current')
        if missing: raise ValueError(name+': missing required '+', '.join(missing))
        ds.append(data)
    if not ds: raise ValueError('No valid product rows parsed.')
    ptype=CATS[cfg['cat']]
    parent_summary=cfg.get('summary_desc','').strip() or series_description(ds,cfg['construction'],ptype)
    parent_detailed=cfg.get('detailed_desc','').strip() or cfg.get('features','').strip()
    result=[]
    langs=LANGS if cfg['lang']=='all' else [cfg['lang']]
    parent=slug(cfg['series'])
    img_name=cfg.get('image_filename','').strip()
    for lang in langs:
        # parent
        r=['']*N
        r[:8]=[lang,'parent','',cfg['series'],parent,cfg['cat'],parent,'']
        r[12]=parent_summary; r[13]=parent_detailed; r[17]=cfg['filename']
        if img_name: r[14]=image_url(img_name)
        for k,v in base.items():
            if k in H[19:] and k not in BLANK: setval(r,k,v+'%' if k==T and v else v)
        setval(r,'construction',cfg['construction']); setval(r,DESC,parent_summary)
        result.append(r)
        # children
        for data in ds:
            rr=['']*N; name=data[PN]
            rr[:8]=[lang,'child',parent,name,slug(name),cfg['cat'],parent,'']
            desc=child_description(data,cfg['construction'],ptype)
            rr[12]=desc; rr[17]=cfg['filename']
            for k,v in data.items():
                if k in H[19:] and k not in BLANK: setval(rr,k,v+'%' if k==T and v else v)
            setval(rr,'construction',cfg['construction']); setval(rr,DESC,desc)
            result.append(rr)
    if len({r[0]+'|'+r[4] for r in result})!=len(result): raise ValueError('Duplicate generated language/URL slugs; review part numbers/series.')
    return result,warnings


def projected_dims(length,width,height):
    Ld,Wd,Hd=map(float,[length,width,height])
    return (Ld+0.55*Wd, Hd+0.45*Wd)


def zip_pngs(items):
    from PIL import Image
    if len(items)>200: raise ValueError('Maximum 200 images per ZIP.')
    seen=set()
    buf=io.BytesIO()
    with ZipFile(buf,'w',ZIP_DEFLATED) as z:
        for it in items:
            name=str(it['filename'])
            if not re.fullmatch(r'[A-Za-z0-9_-]+\.png',name) or name.casefold() in seen: raise ValueError('Invalid or duplicate image filename.')
            seen.add(name.casefold())
            raw=base64.b64decode(it['data'].split(',')[-1],validate=True)
            if len(raw)>=5*1024*1024: raise ValueError('PNG exceeds size limit.')
            with Image.open(io.BytesIO(raw)) as im:
                if im.format!='PNG' or im.size!=(400,300) or im.mode!='RGBA': raise ValueError('Expected 400×300 RGBA PNG.')
                im.verify()
            with Image.open(io.BytesIO(raw)) as im:
                if not im.getchannel('A').getbbox(): raise ValueError('No visible product in '+name)
            z.writestr(name, raw)
    return base64.b64encode(buf.getvalue()).decode('ascii')


def write_csv(path,records):
    with open(path,'w',encoding='utf-8-sig',newline='') as f:csv.writer(f).writerows(HEAD+records)

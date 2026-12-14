import base64, json, re, io, hmac, secrets
from pathlib import Path
from wsgiref.simple_server import make_server
from PIL import Image
import converter as c
ROOT=Path(__file__).resolve().parent
MAX_REQUEST=60*1024*1024


# A restart invalidates outstanding reviews. Re-extract to get a fresh receipt.
_REVIEW_KEY=secrets.token_bytes(32)
UNSUPPORTED_PDF='No supported electrical table could be mapped. 請核對原始 PDF；自動轉換已阻止。'


def extraction_receipt(cfg):
    payload=json.dumps([cfg['filename'],cfg['series'],cfg.get('dimension_review',[]),cfg.get('source_status','ready')],
                       separators=(',',':')).encode()
    tag=hmac.digest(_REVIEW_KEY,payload,'sha256')
    return base64.b64encode(tag+payload).decode('ascii')


def verified_source_review(cfg):
    message='Re-extract the original PDF to restore its source review / 請重新擷取原始 PDF。'
    try:
        raw=base64.b64decode(cfg.get('source_receipt',''),validate=True)
        tag,payload=raw[:32],raw[32:]
        if not hmac.compare_digest(tag,hmac.digest(_REVIEW_KEY,payload,'sha256')):
            raise ValueError
        filename,series,dimensions,source_status=json.loads(payload)
        if filename!=cfg.get('filename') or (series and series!=cfg.get('series')):
            raise ValueError
        if source_status not in ('ready','review_only','unsupported_pdf'): raise ValueError
        return dimensions,source_status
    except (TypeError,ValueError):
        raise ValueError(message) from None


def _data_url(png_bytes):
    return 'data:image/png;base64,'+base64.b64encode(png_bytes).decode('ascii')


def _pil_from_xref(doc, xref):
    import fitz
    pix=fitz.Pixmap(doc, xref)
    if pix.alpha:
        mode='RGBA'; data=pix.samples
    else:
        if pix.n>=4:
            pix=fitz.Pixmap(fitz.csRGB, pix)
        mode='RGB'; data=pix.samples
    return Image.frombytes(mode, [pix.width, pix.height], data)


def _remove_bg(img, *, crop=True):
    # Only remove border-connected background; preserve the white part marking.
    from collections import deque
    img=img.convert('RGBA'); w,h=img.size
    if w*h>4_000_000: raise ValueError('Image exceeds 4 megapixels.')
    px=img.load(); corners=[px[0,0],px[w-1,0],px[0,h-1],px[w-1,h-1]]
    if any(a<255 for r,g,b,a in corners):
        box=img.getchannel('A').getbbox()
        if not box: raise ValueError('No visible product image; upload a replacement.')
        return img.crop(box) if crop else img
    bg=tuple(sorted(v[i] for v in corners)[2] for i in range(3))
    if min(bg)<220 or max(bg)-min(bg)>25:
        raise ValueError('Non-white or ambiguous background. Please provide a transparent PNG.')
    q=deque(); seen=bytearray(w*h)
    def visit(x,y):
        i=y*w+x
        if seen[i]:return
        seen[i]=1
        r,g,b,a=px[x,y]
        if a==0 or max(abs(r-bg[0]),abs(g-bg[1]),abs(b-bg[2]))<=22:
            px[x,y]=(r,g,b,0); q.append((x,y))
    for x in range(w): visit(x,0); visit(x,h-1)
    for y in range(h): visit(0,y); visit(w-1,y)
    while q:
        x,y=q.popleft()
        if x:visit(x-1,y)
        if x+1<w:visit(x+1,y)
        if y:visit(x,y-1)
        if y+1<h:visit(x,y+1)
    box=img.getbbox()
    if not box:raise ValueError('No visible product image.')
    return img.crop(box) if crop else img


def _png(img):
    out=io.BytesIO();img.save(out,format='PNG');return out.getvalue()


def extract_product_image(doc):
    if not len(doc): return None,'No PDF image; upload manually.'
    page=doc[0]
    # Limit to Features region, exclude repeat logos and footer. Do not guess if ambiguous.
    top=page.search_for('Features'); bottom=page.search_for('Electrical Characteristic')
    if not top or not bottom: return None,'Product photo region not identified; upload manually.'
    y0=min(r.y0 for r in top); y1=min(r.y0 for r in bottom)
    repeated={im[0] for p in list(doc)[1:] for im in p.get_images(full=True)}
    candidates=set()
    for im in page.get_images(full=True):
        xref=im[0]
        if xref in repeated: continue
        for rect in page.get_image_rects(xref):
            if rect.y0>=y0-10 and rect.y1<=y1+10 and rect.width*rect.height>=1800:
                candidates.add(xref)
    if len(candidates)!=1: return None,'No unique embedded product image; please upload manually.'
    try:return _png(_remove_bg(_pil_from_xref(doc,next(iter(candidates))))),''
    except Exception:return None,'Image background could not be processed safely; upload a transparent PNG.'


def power_module_sections(doc, text):
    """Keep source cells and their page context together for human review."""
    import fitz
    if not len(doc) or not re.search(r'(?i)\bpower\s+(?:block\s+)?module\b',text):
        return []
    sections=[]
    schemas={
        ('parameter','symbol','condition','min','typ','max','units'):'Electrical Characteristics',
        ('part number','vin','vout','module size l x w x h (mm)','configuration'):'Order Number Examples',
        ('type','vin typical (v)','suggested fsw','typical application','module size l x w x h (mm)'):'Typical Application',
    }
    for page in doc:
        content=page.get_text()
        if not re.search(r'(?i)electrical\s+characteristics|order\s+number\s+examples|typical\s+application',content):
            continue
        page_sections=[]
        boxes=[]
        try:
            tables=page.find_tables().tables
        except (RuntimeError,ValueError):
            continue
        for table in tables:
            cells=table.extract()
            if len(cells)<2: continue
            columns=[(cell or '').strip() for cell in cells[0]]
            signature=tuple(' '.join(cell.lower().split()) for cell in columns)
            title=schemas.get(signature)
            if not title: continue
            boxes.append(fitz.Rect(table.bbox))
            page_sections.append(dict(page=page.number+1,title=title,columns=columns,
                                      cells=[[cell or '' for cell in row] for row in cells[1:]]))
        if page_sections:
            # Source page preserves merged cells, subscripts, Notes, and two-column feature prose.
            scale=1200/max(page.rect.width,page.rect.height)
            pix=page.get_pixmap(matrix=fitz.Matrix(scale,scale),alpha=False)
            page_sections[0]['context']=[
                block[4].strip() for block in page.get_text('blocks')
                if block[6]==0 and block[4].strip() and
                not any(box.contains(fitz.Rect(block[:4]).tl) for box in boxes)
            ]
            page_sections[0]['source_page']=_data_url(pix.tobytes('png'))
            sections.extend(page_sections)
    return sections if any(part['title']=='Electrical Characteristics' for part in sections) else []


def alphabetic_series_review(doc):
    """Review ruled PN tables by source region when the series title has no digits."""
    import fitz
    if not len(doc):
        return '', []
    titles = re.findall(r'(?m)^\s*([A-Z]{1,8})[ \t]+Series[ \t]*$', doc[0].get_text(sort=True))
    if len(set(titles)) != 1:
        return '', []
    series = titles[0]
    pn = re.compile(r'^' + re.escape(series) + r'(?=[A-Z0-9-]*[0-9])[A-Z0-9]+-[A-Z0-9]+$')
    sections = []
    for page in doc:
        if not page.search_for('Part Number'):
            continue
        for table in page.find_tables().tables:
            cells = table.extract()
            heads = [i for i, row in enumerate(cells) if (row[0] or '').strip() == 'Part Number']
            if len(heads) != 1:
                continue
            parts = []
            for row in cells[heads[0]+1:]:
                words = (row[0] or '').split()
                if not words or not pn.fullmatch(words[0]):
                    break
                parts.append([words[0]])
            else:
                if not parts:
                    continue
                box = fitz.Rect(table.bbox)
                source = page.get_text(clip=box, sort=True)
                header = source.partition(parts[0][0])[0]
                if not all(re.search(term, header, re.I) for term in
                           (r'\bRated\b', r'\bCurrent\b', r'\bDCR\b', r'\b(?:kHz|MHz|Hz)\b|\d(?:kHz|MHz|Hz)\b')):
                    continue
                # A rendered region preserves split headers and asymmetric tolerance annotations.
                image = page.get_pixmap(matrix=fitz.Matrix(2, 2), clip=box, alpha=False)
                sections.append(dict(title='Part Number', page=page.number+1, columns=['Part Number'],
                                     cells=parts, context=[source], source_page=_data_url(image.tobytes('png')),
                                     source_region=list(box)))
    return series, sections


def single_part_approval_review(doc):
    """Read specification rows from page one of a single-part approval form."""
    import fitz
    if not len(doc):
        return None
    page = doc[0]
    if not page.search_for('SPECIFICATION FOR APPROVAL'):
        return None
    text = page.get_text(sort=True)
    if not re.search(r'(?im)^\s*PART NO\b', text) or not page.search_for('CONFIGURATIONS & DIMENSIONS'):
        return None
    if not (page.search_for('L@Isat') or page.search_for('L@Irms')):
        return None
    # Claim the form before the generic parser sees later sample measurements.
    review = {'sections': [], 'issues': []}
    parts = re.findall(r'(?im)^\s*PART NO[ \t]+([A-Z0-9][A-Z0-9-]*)[ \t]+DATE\b', text)
    if len(parts) != 1:
        return review
    electrical = page.search_for('ELECTRICAL CHARACTERISTICS')
    schematic = page.search_for('SCHEMATIC DIAGRAM')
    end = page.search_for('Operating temperature')
    if not (len(electrical) == len(schematic) == len(end) == 1):
        return review
    box = fitz.Rect(0, electrical[0].y1, schematic[0].x0, end[0].y0)
    if box.is_empty:
        return review
    block = page.get_text(clip=box, sort=True)
    lines = [' '.join(line.split()) for line in block.splitlines()]
    cells = []
    for label in ('L', 'DCR', 'L@Isat', 'L@Irms'):
        unit = r'[µμm]?(?:[ΩΩ]|Ohm)' if label == 'DCR' else r'[pnuµμm]?H'
        pattern = r'(.+?) ' + label + r' (\d+(?:\.\d+)? ' + unit + r') (.+)'
        matches = [m for line in lines if (m := re.fullmatch(pattern, line))]
        if len(matches) != 1:
            return review
        condition, value, qualifier = matches[0].groups()
        cells.append([parts[0], label, condition, value, qualifier])
    if not all(re.search(key, block, re.I) for key in (r'Isat\s*:', r'Irms\s*:')):
        return review
    pix = page.get_pixmap(matrix=fitz.Matrix(1.5, 1.5), alpha=False)
    review['sections'].append(dict(page=1, title='Electrical Characteristics',
        columns=['Part No', 'Parameter', 'Test condition', 'Value', 'Qualifier'],
        cells=cells, context=[block], source_page=_data_url(pix.tobytes('png'))))
    review['issues'].append('請核對首頁 Notes 的 Isat 環境溫度、Irms 溫升限定及機構軸向。額定電流與尺寸須確認後才能匯出。')
    return review


def extracted(doc, text, filename):
    cfg=c.discover(text)
    cfg.update(filename=filename,features=c.extract_features(text),cat='power-bead' if cfg['series'] in ('AFA41405B','FB13A') else '',asymmetric_source=c.asymmetric_source(text))
    approval = single_part_approval_review(doc)
    if approval is not None:
        rows, mapping, headers = [], [], []
        cfg.update(series='', length='', width='', height='', dimension_review=[])
        review = approval
    else:
        rows,mapping,headers=c.pdf_table_specs(doc,text,cfg)
        review={'sections':[],'issues':[]}
    if approval is None and not rows:
        pages=((page.number+1,page.get_text(sort=True)) for page in doc) if len(doc) else [(None,text)]
        review=c.electrical_review(pages,cfg['series'])
        for section in review['sections']:
            if section['page'] is None: continue
            columns=c.source_column_headers(doc[section['page']-1],section)
            if columns:
                section['raw_header']=section['header']
                section['header']=' | '.join(columns)
                section['columns']=columns
    if approval is None and not rows and not review['sections']:
        review['sections']=power_module_sections(doc,text)
    if approval is None and not rows and not review['sections']:
        series, sections = alphabetic_series_review(doc)
        if sections:
            review['sections'] = sections
            cfg.update(series=series, length='', width='', height='')
    if approval is None and not rows and not review['sections']:
        rows=c.electrical_text_rows(text,cfg['series'])
        mapping=[]; headers=[]
    source_status='ready'
    if review['sections']:
        source_status='review_only'
    elif len(doc) and not (rows and mapping):
        source_status='unsupported_pdf'
    if source_status!='ready':
        # A percentage elsewhere in a datasheet does not establish OCL tolerance.
        cfg.update(tolerance='',asymmetric_source=False)
    cfg['source_status']=source_status
    cfg['review_only']=source_status!='ready'
    if len(doc): cfg['source_receipt']=extraction_receipt(cfg)
    preview=c.derive_preview({**cfg,'construction':cfg.get('construction','') or 'SMD','cat':cfg.get('cat','') or 'power-bead'}, rows, mapping) if rows and mapping else {'summary_desc':'','detailed_desc':cfg['features']}
    cfg.update(summary_desc=preview.get('summary_desc',''), detailed_desc=preview.get('detailed_desc',''))
    img_bytes,img_warning=extract_product_image(doc)
    cfg['image_filename']=c.image_filename(cfg['series'],cfg.get('rev',''),ext='png') if cfg.get('series') else ''
    cfg['image_url']=c.image_url(cfg['image_filename'])
    return dict(cfg=cfg,text=text,errors=[UNSUPPORTED_PDF] if source_status=='unsupported_pdf' else [],electrical_review=review,rows='\n'.join('\t'.join(r) for r in rows),mapping=mapping,headers=headers,image=_data_url(img_bytes) if img_bytes else '',image_warning=img_warning)


def class_workbook(series):
    from openpyxl import Workbook
    from openpyxl.cell import WriteOnlyCell

    book = Workbook(write_only=True)
    sheet = book.create_sheet('工作表1')
    sheet.append(['三層式分類範本\n二層式請刪除D欄，併重新組裝合規檢查功能\n※ 此表由愛貝斯協助透過友善格式轉換'])
    sheet.append(['*語系', '*類別名稱', '*自訂網址\n(唯一值不可重複)\n請依規範填寫', '*類別層級\n(共3層)', '主類別對應網址\n(第一層類別無需填寫)\n如果類別只有一層，此欄位無需填寫', '次類別對應網址\n(第一、二層類別無需填寫)\n如果類別只有二層，此欄位無需填寫', 'SEO標題', 'SEO描述語', 'SEO關鍵字', 'SEO其他設定', '詳細說明', '類別列表圖片名稱\n(圖片檔名，含副檔名)', '系列相簿圖片名稱\n(請填寫該類別自訂網址.副檔名，多張換行分隔)', '排序\n(數字越大越排前)', '對應檔案名稱\n(下載專區的檔名，含副檔名)', '連結方式\n(0下載/1檢視/2外連，預設0)', '外部連結網址\n(連結方式=2時必填)', '列表簡述\n(類別列表頁顯示的簡短介紹)', '系列對應標籤\n(多值請換行分開，需先在標籤管理建立)', '狀態\n(0=關閉;1=開啟)\n※僅供參考，類別匯入不讀此欄'])
    for item in series:
        row = item['record']
        if len(row) != c.N or row[1] != 'parent' or row[0] not in c.LANGS:
            raise ValueError('Expected a reviewed series record')
        image = item['image_filename']
        if not image or image != Path(image).name or not image.lower().endswith('.png'):
            raise ValueError('Expected a series PNG filename')
        detailed = row[13]
        if isinstance(detailed, str):
            detailed = detailed.replace('\r\n', '\n').replace('\r', '\n').replace('\n', '<br>')
        values = [row[0], row[3], row[4], 2, row[5], '', '', '', row[3], '',
                  detailed, image, image, '', row[17], 1, '', row[12],
                  row[c.H.index('construction')], '']
        cells = []
        for value in values:
            cell = WriteOnlyCell(sheet, value=value)
            if isinstance(value, str):
                cell.data_type = 's'
            cells.append(cell)
        sheet.append(cells)
    out = io.BytesIO()
    book.save(out)
    return base64.b64encode(out.getvalue()).decode()


def dispatch(path,data):
    if path=='/api/image':
        raw=base64.b64decode(data['image'].split(',')[-1],validate=True)
        if len(raw)>=5*1024*1024: raise ValueError('Image must be below 5 MB.')
        with Image.open(io.BytesIO(raw)) as img:
            if img.format not in ('PNG','JPEG','WEBP') or img.width>2000 or img.width*img.height>4_000_000: raise ValueError('Use PNG/JPG/WebP, width ≤ 2000px, ≤ 4 megapixels.')
            return {'image':_data_url(_png(_remove_bg(img, crop=data.get('preserve_frame') is not True)))}
    if path=='/api/extract':
        import fitz
        raw=base64.b64decode(data['pdf'],validate=True)
        if len(raw)>25*1024*1024: raise ValueError('PDF exceeds 25 MB.')
        name=Path(str(data['filename']).replace('\\','/')).name
        if not name.lower().endswith('.pdf'): raise ValueError('PDF required.')
        with fitz.open(stream=raw,filetype='pdf') as doc:
            if len(doc)>100: raise ValueError('Maximum 100 pages per PDF.')
            if doc.needs_pass: raise ValueError('Encrypted PDF is not supported.')
            text='\n'.join(p.get_text('text',sort=True) for p in doc)
            return extracted(doc, text, name)
    if path=='/api/parse':
        import fitz
        text=str(data['text'])
        with fitz.open() as doc:
            return extracted(doc,text,str(data.get('filename','')))
    if path=='/api/derive':
        cfg=dict(data['cfg'])
        rows=c.parse_grid(data['rows']); mapping=data['mapping']
        return c.derive_preview(cfg,rows,mapping)
    if path in ('/api/convert','/api/convert-manual'):
        source_status='review_only' if data['cfg'].get('review_only') else 'ready'
        if path=='/api/convert-manual':
            if data.get('confirm_manual') is not True or data['cfg'].get('source_receipt') or data['cfg'].get('dimension_review'):
                return dict(errors=['Explicit manual-source confirmation is required.'],records=[],warnings=[])
            dimensions=[]
        else:
            try:
                dimensions,source_status=verified_source_review(data['cfg'])
            except ValueError as error:
                return dict(errors=[str(error)],records=[],warnings=[])
        if source_status=='unsupported_pdf':
            return dict(errors=[UNSUPPORTED_PDF],records=[],warnings=[])
        if source_status=='review_only':
            return dict(errors=['Source electrical fields require confirmed catalog mapping.'],records=[],warnings=[])
        cfg={k:str(data['cfg'].get(k,'')) for k in ('lang','cat','construction','series','filename','tolerance','rev','length','width','height','features','summary_desc','detailed_desc','image_filename')}
        cfg['asymmetric_source']=bool(data['cfg'].get('asymmetric_source'))
        if cfg['image_filename'] and cfg['image_filename']!=c.image_filename(cfg['series'],cfg['rev']): raise ValueError('Image filename must match the current series and revision.')
        rows=c.parse_grid(data['rows']); mapping=data['mapping']
        errors=c.required_field_errors(cfg)+c.dimension_review_errors(dimensions,rows,mapping)
        if errors: return dict(errors=errors, records=[], warnings=[])
        records,warnings=c.make_records(cfg,rows,mapping)
        for r in records:
            for v in r:
                if str(v).lstrip().startswith(('=','+','-','@','\t','\r')): raise ValueError('Potential spreadsheet formula in output; review source: '+str(v)[:80])
        return dict(records=records,warnings=warnings,errors=[])
    if path=='/api/class-export':
        return {'xlsx_b64':class_workbook(data['series'])}
    if path=='/api/zipimages':
        return {'zip_b64': c.zip_pngs(data.get('items',[]))}
    raise ValueError('Unknown operation')


def application(env,start):
    path=env.get('PATH_INFO','/'); method=env.get('REQUEST_METHOD','GET'); status='200 OK'; content_type='application/json; charset=utf-8'
    try:
        if path=='/healthz' and method=='GET':
            body=b'{"status":"ok","version":"3.0.4"}'
        elif path=='/' and method=='GET':
            content_type='text/html; charset=utf-8'; body=(ROOT/'index.html').read_bytes()
        elif path=='/api/config' and method=='GET':
            body=json.dumps(dict(langs=c.LANGS,cats=c.CATS,fields=c.FIELDS,headers=c.HEAD,image_base_url=c.IMAGE_BASE_URL),ensure_ascii=False).encode()
        elif path in ('/api/image','/api/extract','/api/parse','/api/convert','/api/convert-manual','/api/derive','/api/zipimages','/api/class-export') and method=='POST':
            n=int(env.get('CONTENT_LENGTH') or 0)
            if n<0 or n>MAX_REQUEST: raise ValueError('Request too large.')
            if 'application/json' not in env.get('CONTENT_TYPE',''): raise ValueError('JSON required.')
            data=json.loads(env['wsgi.input'].read(n)) if n else {}
            body=json.dumps(dispatch(path,data),ensure_ascii=False).encode()
        else:
            status='404 Not Found'; body=b'{"error":"Not found"}'
    except Exception as e:
        status='400 Bad Request'; body=json.dumps({'error':str(e)},ensure_ascii=False).encode()
    start(status,[('Content-Type',content_type),('Content-Length',str(len(body))),('Cache-Control','no-store'),('X-Content-Type-Options','nosniff'),('X-Frame-Options','DENY'),('Referrer-Policy','no-referrer')]); return [body]

if __name__=='__main__':
    import webbrowser, threading
    print('ITG Web Converter: http://127.0.0.1:8765')
    threading.Timer(0.8,lambda:webbrowser.open('http://127.0.0.1:8765')).start()
    with make_server('127.0.0.1',8765,application) as server: server.serve_forever()

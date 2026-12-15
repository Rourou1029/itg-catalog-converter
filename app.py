import base64, json, re, io
from pathlib import Path
from wsgiref.simple_server import make_server
from PIL import Image
import converter as c
ROOT=Path(__file__).resolve().parent
MAX_REQUEST=60*1024*1024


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


def extracted(doc, text, filename):
    cfg=c.discover(text)
    cfg.update(filename=filename,features=c.extract_features(text),cat='power-bead' if cfg['series'] in ('AFA41405B','FB13A') else '',asymmetric_source=c.asymmetric_source(text))
    rows,mapping,headers=c.pdf_table_specs(doc,text,cfg)
    if not rows:
        rows=c.electrical_text_rows(text,cfg['series'])
        mapping=[]; headers=[]
    preview=c.derive_preview({**cfg,'construction':cfg.get('construction','') or 'SMD','cat':cfg.get('cat','') or 'power-bead'}, rows, mapping) if rows and mapping else {'summary_desc':'','detailed_desc':cfg['features']}
    cfg.update(summary_desc=preview.get('summary_desc',''), detailed_desc=preview.get('detailed_desc',''))
    img_bytes,img_warning=extract_product_image(doc)
    cfg['image_filename']=c.image_filename(cfg['series'],cfg.get('rev',''),ext='png') if cfg.get('series') else ''
    cfg['image_url']=c.image_url(cfg['image_filename'])
    return dict(cfg=cfg,text=text,rows='\n'.join('\t'.join(r) for r in rows),mapping=mapping,headers=headers,image=_data_url(img_bytes) if img_bytes else '',image_warning=img_warning)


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
        if not isinstance(image, str) or (image and (image != Path(image).name or not image.lower().endswith('.png'))):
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
        return c.derive_preview(cfg,rows,mapping,manual=data.get('manual') is True)
    if path=='/api/convert':
        cfg={k:str(data['cfg'].get(k,'')) for k in ('lang','cat','construction','series','filename','tolerance','rev','length','width','height','features','summary_desc','detailed_desc','image_filename')}
        cfg['asymmetric_source']=bool(data['cfg'].get('asymmetric_source'))
        if cfg['image_filename'] and cfg['image_filename']!=c.image_filename(cfg['series'],cfg['rev']): raise ValueError('Image filename must match the current series and revision.')
        rows=c.parse_grid(data['rows']); mapping=data['mapping']
        manual=data.get('manual') is True
        if manual and data.get('confirm_manual') is not True:
            return dict(errors=['Confirm the manual entries before exporting.'],records=[],warnings=[])
        if manual and c.T not in mapping: cfg['tolerance']=''
        errors=c.required_field_errors(cfg)
        if errors: return dict(errors=errors, records=[], warnings=[])
        records,warnings=c.make_records(cfg,rows,mapping,manual=manual)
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
            body=b'{"status":"ok","version":"3.0.10"}'
        elif path=='/' and method=='GET':
            content_type='text/html; charset=utf-8'; body=(ROOT/'index.html').read_bytes()
        elif path=='/api/config' and method=='GET':
            body=json.dumps(dict(langs=c.LANGS,cats=c.CATS,fields=c.FIELDS,headers=c.HEAD,image_base_url=c.IMAGE_BASE_URL,manual_profiles=c.MANUAL_PROFILES),ensure_ascii=False).encode()
        elif path in ('/api/image','/api/extract','/api/parse','/api/convert','/api/derive','/api/zipimages','/api/class-export') and method=='POST':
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

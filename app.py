import base64, json, re, traceback
from pathlib import Path
from wsgiref.simple_server import make_server
import converter as c
ROOT=Path(__file__).resolve().parent
MAX_REQUEST=40*1024*1024

def extracted(text, filename):
    cfg=c.discover(text)
    f=re.search(r'(?is)Features?\s+of\s+[^\n:]+:?\s*(.*?)\n\s*(?:2\.\s*)?Electrical\s+Characteristics?',text)
    cfg.update(filename=filename,features=f.group(1).strip() if f else '',cat='power-bead' if cfg['series']=='AFA41405B' else '',ptype='',asymmetric_source=c.asymmetric_source(text))
    rows=c.extract_rows(text,cfg['series'])
    mapping=c.AFA_MAP if cfg['series']=='AFA41405B' and rows and all(len(r)==8 for r in rows) and re.search(r'L\s*@\s*Isat1',text,re.I) and re.search(r'\bOCL\b',text) and re.search(r'\bIrms\b',text) else []
    return dict(cfg=cfg,text=text,rows='\n'.join('\t'.join(r) for r in rows),mapping=mapping)

def dispatch(path,data):
    if path=='/api/example': return extracted((ROOT/'example.txt').read_text(encoding='utf-8'),'DEMO_ONLY_AFA41405B.pdf')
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
            result=extracted(text,name)
            rows,mapping=c.pdf_table_specs(doc,text,result['cfg'])
            if rows:
                result.update(rows='\n'.join('\t'.join(r) for r in rows),mapping=mapping)
        return result
    if path=='/api/parse': return extracted(str(data['text']),str(data.get('filename','')))
    if path=='/api/convert':
        cfg={k:str(data['cfg'].get(k,'')) for k in ('lang','cat','construction','series','filename','tolerance','rev','length','width','height','ptype','features')}
        cfg['asymmetric_source']=bool(data['cfg'].get('asymmetric_source'))
        cfg['image_names']=[str(x) for x in data.get('images',[])][:50000]
        rows=c.parse_grid(data['rows']); mapping=data['mapping']
        if any(k not in c.FIELDS for k in mapping): raise ValueError('Unknown mapping field.')
        records,warnings=c.make_records(cfg,rows,mapping)
        # Prevent formula execution when CSV opened by spreadsheet software; reject rather than silently mutate catalog data.
        for r in records:
            for v in r:
                if v.lstrip().startswith(('=','+','-','@','\t','\r')): raise ValueError('Potential spreadsheet formula in output; review source: '+v[:80])
        return dict(records=records,warnings=warnings)
    raise ValueError('Unknown operation')

def application(env,start):
    path=env.get('PATH_INFO','/'); method=env.get('REQUEST_METHOD','GET'); status='200 OK'; content_type='application/json; charset=utf-8'
    try:
        if path=='/healthz' and method=='GET':
            body=b'{"status":"ok"}'
        elif path=='/' and method=='GET':
            content_type='text/html; charset=utf-8'; body=(ROOT/'index.html').read_bytes()
        elif path=='/api/config' and method=='GET':body=json.dumps(dict(langs=c.LANGS,cats=c.CATS,fields=c.FIELDS,headers=c.HEAD),ensure_ascii=False).encode()
        elif path in ('/api/example','/api/extract','/api/parse','/api/convert') and method=='POST':
            n=int(env.get('CONTENT_LENGTH') or 0)
            if n<0 or n>MAX_REQUEST: raise ValueError('Request too large.')
            if 'application/json' not in env.get('CONTENT_TYPE',''): raise ValueError('JSON required.')
            data=json.loads(env['wsgi.input'].read(n)) if n else {}
            body=json.dumps(dispatch(path,data),ensure_ascii=False).encode()
        else: status='404 Not Found';body=b'{"error":"Not found"}'
    except Exception as e:
        status='400 Bad Request';body=json.dumps({'error':str(e)},ensure_ascii=False).encode()
    start(status,[('Content-Type',content_type),('Content-Length',str(len(body))),('Cache-Control','no-store'),('X-Content-Type-Options','nosniff'),('X-Frame-Options','DENY'),('Referrer-Policy','no-referrer')]);return [body]

if __name__=='__main__':
    import webbrowser, threading
    print('ITG Web Converter: http://127.0.0.1:8765')
    threading.Timer(0.8,lambda:webbrowser.open('http://127.0.0.1:8765')).start()
    with make_server('127.0.0.1',8765,application) as server: server.serve_forever()

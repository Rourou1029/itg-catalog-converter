"""Read-only public catalog sampling and diagnostic audit. No deploys."""
import base64, csv, hashlib, io, json, random, re, time, os
from collections import deque
from pathlib import Path
from urllib.parse import urljoin,urlsplit,urlunsplit
import requests
from bs4 import BeautifulSoup
import converter as c
import app
import fitz
from PIL import Image
ROOT='https://www.itg-electronics.com/'
OUT=Path('qa_results')
SEED=20261211; TARGET=12
session=requests.Session();session.headers['User-Agent']='ITG-Catalog-Validation/3.1 (public datasheet QA)'
errors=[]; cache={}; results=[]; seen_hash=set()
def allowed(u):
    p=urlsplit(u)
    return p.scheme=='https' and p.hostname in ('www.itg-electronics.com','itg-electronics.com')
def get(u,limit=25*1024*1024):
    if not allowed(u): raise ValueError('offsite URL')
    if u in cache:return cache[u]
    time.sleep(.35)
    with session.get(u,timeout=(8,20),stream=True,allow_redirects=False) as r:
        if r.is_redirect:
            dest=urljoin(u,r.headers['Location'])
            if dest==u or not allowed(dest):raise ValueError('invalid redirect')
            # only a single redirect
            with session.get(dest,timeout=(8,20),stream=True,allow_redirects=False) as s:
                s.raise_for_status(); data=read_limited(s,limit)
        else:
            r.raise_for_status();data=read_limited(r,limit)
    if not data.startswith(b'%PDF'):cache[u]=data
    return data
def read_limited(r,limit):
    b=bytearray()
    for chunk in r.iter_content(65536):
        b.extend(chunk)
        if len(b)>limit:raise ValueError('download too large')
    return bytes(b)
def links(u, warnings=None):
    failures=errors if warnings is None else warnings
    try:
        soup=BeautifulSoup(get(u,4*1024*1024),'html.parser')
        out=[]
        for a in soup.select('a[href]'):
            v=urljoin(u,a['href']);p=urlsplit(v);v=urlunsplit((p.scheme,p.netloc,p.path,p.query,''))
            if allowed(v):out.append((v,' '.join(a.stripped_strings)))
        return out
    except requests.HTTPError as e:
        if e.response.status_code in (401,403,429): raise
        failures.append({'url':u,'error':str(e)});return []
    except Exception as e:
        failures.append({'url':u,'error':str(e)});return []
def category_seeds(cat,label,home):
    norm=lambda x:re.sub(r'[^a-z0-9]','',x.lower())
    return sorted({u for u,t in home if cat in urlsplit(u).path.lower().split('/') or norm(t)==norm(label)})
def audit(raw,url,cat):
    sha=hashlib.sha256(raw).hexdigest()
    if sha in seen_hash:return None
    seen_hash.add(sha)
    row=dict(category=cat,url=url,sha256=sha,series='',status='FAIL',parts=0,source_parts=0,columns=0,output_rows=0,image=False,issues=[],verification='Automated diagnostics only; independent field and image review required')
    try:
        j=app.dispatch('/api/extract',{'pdf':base64.b64encode(raw).decode(),'filename':urlsplit(url).path.rsplit('/',1)[-1]})
        cfg=j['cfg']; row['series']=cfg.get('series','');row['image']=bool(j.get('image'))
        grid=c.parse_grid(j['rows']) if j.get('rows','').strip() else []
        row['parts']=len(grid);row['columns']=len(j.get('mapping',[]))
        # Independently use PDF layout text for product number completeness in electrical section.
        with fitz.open(stream=raw,filetype='pdf') as doc:
            text='\n'.join(p.get_text(sort=True) for p in doc)
        sections=re.findall(r'(?is)Electrical\s+Characteristics?\b(.*?)(?=Mechanical\s+Dimensions?\b|Inductance\s+Characteristics?\b|Notes?\s*:|\Z)',text)
        prefix=re.escape(row['series'])
        expected=set(re.findall(r'(?m)^\s*('+prefix+r'[A-Z0-9]*-[A-Za-z0-9][A-Za-z0-9._/-]*)\b','\n'.join(sections))) if prefix else set()
        actual={r[0] for r in grid if r}
        row['source_parts']=len(expected)
        if not expected:row['issues'].append('No independent part-number reference extracted')
        elif actual!=expected:row['issues'].append('Part number mismatch: missing '+str(sorted(expected-actual))+' extra '+str(sorted(actual-expected)))
        if not j.get('headers') or not j.get('mapping'):row['issues'].append('Structured mapping unavailable')
        if not all(cfg.get(k) for k in ('length','width','height')):row['issues'].append('Missing dimensions')
        if not row['image']:row['issues'].append('Product image unavailable')
        else:
            with Image.open(io.BytesIO(base64.b64decode(j['image'].split(',')[-1]))) as im:
                row['image_mode']=im.mode;row['image_size']=list(im.size)
        cfg.update(lang='all',cat=cat)
        if grid and j.get('mapping'):
            cfg.update(c.derive_preview(cfg,grid,j['mapping']))
        response=app.dispatch('/api/convert',{'cfg':cfg,'rows':j['rows'],'mapping':j['mapping']})
        records=response.get('records',[]);row['output_rows']=len(records)
        if response.get('errors'):row['issues']+=response['errors']
        if len(records)!=6*(1+len(grid)) or any(len(r)!=91 for r in records):row['issues'].append('CSV shape/count mismatch')
        if response.get('warnings'):row['issues']+=response['warnings']
        row['status']='PARTIAL' if row['issues'] else 'REVIEW_REQUIRED'
        row['cfg']={k:cfg.get(k) for k in ('length','width','height','tolerance','rev','construction')}
        row['headers']=j.get('headers',[]);row['mapping']=j.get('mapping',[])
        if records:
            with (OUT/(sha[:12]+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:csv.writer(f).writerows(c.HEAD+records)
    except Exception as e:row['issues'].append(type(e).__name__+': '+str(e)[:500])
    return row
def save(summary):
    (OUT/'results.json.tmp').write_text(json.dumps({'seed':SEED,'target_per_category':TARGET,'categories':summary,'results':results,'errors':errors,'release_gate':'BLOCKED: independent source-value/image review not completed'},ensure_ascii=False,indent=2),encoding='utf-8')
    (OUT/'results.json.tmp').replace(OUT/'results.json')
    fields=['category','url','series','status','parts','source_parts','columns','output_rows','image','issues','verification','sha256']
    with (OUT/'results.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader()
        for row in results:w.writerow({**row,'issues':' | '.join(row['issues'])})
def run_category(cat):
    global OUT
    errors.clear(); results.clear(); cache.clear(); seen_hash.clear()
    OUT=Path('qa_results')/cat
    OUT.mkdir(parents=True,exist_ok=True)
    state={'state':'running','tested':0,'target':TARGET,'coverage_complete':False}
    summary={cat:state}
    save(summary)
    try:
        sample(cat,state,summary)
    except Exception as exc:
        state['state']='failed'
        errors.append({'category':cat,'error':str(exc)})
        raise
    finally:
        save(summary)


def sample(cat,state,summary):
    state['discovery_warnings']=[]
    home=links(ROOT)+links(urljoin(ROOT,'en'),state['discovery_warnings'])
    label=c.CATS[cat]
    seeds=category_seeds(cat,label,home); pending=deque(seeds); visited=set();pdfs=set()
    # bounded, category-local discovery; no guessed URLs, no login, no API mutation.
    while pending and len(visited)<100:
        u=pending.popleft()
        if u in visited:continue
        visited.add(u)
        for v,t in links(u):
            if urlsplit(v).path.lower().endswith('.pdf'):
                pdfs.add(v)
            elif cat in urlsplit(v).path.lower().split('/') and v not in visited and not re.search(r'(?i)\.(jpg|png|webp|zip|js|css)$',urlsplit(v).path):
                pending.append(v)
    choices=sorted(pdfs);random.Random(f'{SEED}:{cat}').shuffle(choices)
    state.update(seeds=seeds,pages_visited=len(visited),pdf_links_found=len(pdfs))
    save(summary)
    count=0
    for u in choices:
        if count>=TARGET:break
        try:
            raw=get(u)
            if not raw.startswith(b'%PDF'):raise ValueError('Not a PDF')
            r=audit(raw,u,cat)
            if r:
                results.append(r);count+=1
        except requests.HTTPError as exc:
            if exc.response.status_code in (401,403,429): raise
            errors.append({'url':u,'category':cat,'error':str(exc)})
        except Exception as exc:
            errors.append({'url':u,'category':cat,'error':str(exc)})
        state['tested']=count
        save(summary)
    state['state']='finished' if count and not errors and not pending else 'incomplete'
    print(cat,state,flush=True)


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--category',required=True,choices=tuple(c.CATS))
    run_category(parser.parse_args().category)

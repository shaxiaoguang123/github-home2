"""Actual HTTP integration tests against a temporary Uvicorn server and SQLite DB."""
import os, sys, tempfile, subprocess, time, io, json, zipfile
from pathlib import Path
import httpx, pytest
from PIL import Image, ImageDraw, ImageFont
from reportlab.pdfgen import canvas
ROOT=Path(__file__).resolve().parents[1]
@pytest.fixture(scope='module')
def env():
    with tempfile.TemporaryDirectory() as tmp:
        with open(Path(tmp)/'server.log','w+') as log:
            p=subprocess.Popen([sys.executable,'-m','uvicorn','backend.main:app','--host','127.0.0.1','--port','8767'],cwd=ROOT,env={**os.environ,'WORKSPACE_DATA':tmp+'/data'},stdout=log,stderr=log)
            try:
                base='http://127.0.0.1:8767'; client=httpx.Client(base_url=base,timeout=120); guest=httpx.Client(base_url=base,timeout=120)
                for _ in range(80):
                    try:
                        if guest.get('/api/health').status_code==200:break
                    except httpx.HTTPError: pass
                    time.sleep(.15)
                else: raise RuntimeError('server unavailable')
                yield client,guest,Path(tmp)
            finally:
                p.terminate();p.wait(timeout=10)
                if p.returncode not in (0,-15):log.seek(0);print(log.read())
def save(c,kind,title,**kw):
    r=c.post('/api/entries',json={'kind':kind,'title':title,**kw});assert r.status_code==200,r.text;return r.json()
def test_01_auth(env):
    c,g,_=env; assert g.get('/api/entries').status_code==401; assert g.get('/api/auth/status').json()['initialized'] is False
    x=c.post('/api/auth/setup',json={'username':'test-only','password':'synthetic-isolated-test-pass'});assert x.status_code==200,x.text;c.headers['X-CSRF-Token']=x.json()['csrf'];assert c.get('/api/auth/status').json()['authenticated']
    assert g.post('/api/auth/setup',json={'username':'other','password':'synthetic-isolated-test-pass'}).status_code==409
    assert c.post('/api/entries',headers={'X-CSRF-Token':'invalid'},json={'kind':'note','title':'blocked'}).status_code==403
    assert c.post('/api/entries',headers={'Origin':'https://example.invalid'},json={'kind':'note','title':'blocked'}).status_code==403
    assert g.post('/api/auth/login',json={'username':'test-only','password':'badpassword'}).status_code==401

def test_02_categories_and_content(env):
    c,g,_=env; cats=c.get('/api/categories').json();assert len([x for x in cats if x['parent'] is None])==8
    x=c.post('/api/categories',json={'name':'Smart pointers','parent':cats[0]['id']}).json();assert x['parent']==cats[0]['id'];assert c.put('/api/categories/'+str(cats[0]['id']),json={'parent':x['id']}).status_code==422
    q=save(c,'question','C++ RAII 资源管理',category=x['id'],body='# RAII\n\n资源与生命周期。',tags=['C++','内存'],extra={'answer':'构造获取，析构释放'},private={'notes':'PRIVATE_MARKER'}); assert q['category']==x['id'];assert c.delete('/api/categories/'+str(x['id'])).status_code==409
    for term in ['C++','资源','资','RAII','内存','C++ RAII']:
        assert q['id'] in [i['id'] for i in c.get('/api/entries',params={'q':term}).json()],term
    q['body']='第二版';r=c.put('/api/entries/'+str(q['id']),json=q);assert r.status_code==200
    rev=c.get(f"/api/entries/{q['id']}/revisions").json()[0];assert c.post(f"/api/entries/{q['id']}/revisions/{rev['id']}").json()['body'].startswith('# RAII')
    assert c.get(f"/api/entries/{q['id']}/export").text.startswith('# C++')
    assert g.get(f"/api/public/entries/{q['id']}").status_code==404
    note=save(c,'note','Temporary');assert c.delete(f"/api/entries/{note['id']}").status_code==200;assert any(n['id']==note['id'] for n in c.get('/api/trash').json());assert c.post(f"/api/trash/{note['id']}/restore").status_code==200

def test_03_public_privacy(env):
    c,g,_=env; pub=save(c,'article','公开知识测试',body='公开正文',visibility='public',status='published',private={'notes':'PRIVATE_MARKER'},extra={'source':'SECRET_EXTRA'})
    d=g.get(f"/api/public/entries/{pub['id']}").json();assert d['body']=='公开正文';assert 'private' not in d and 'extra' not in d
    assert len(g.get('/api/public/entries',params={'q':'公开'}).json())==1
    site=c.get('/api/public/settings').json();site['modules']['article']=False;assert c.put('/api/settings',json=site).status_code==200;assert g.get(f"/api/public/entries/{pub['id']}").status_code==404;assert g.get('/api/public/entries',params={'q':'公开'}).json()==[]
    site['modules']['article']=True;c.put('/api/settings',json=site)
    md=g.post('/api/render',json={'text':'# Heading\n\n| A | B |\n|---|---|\n| 1 | 2 |\n\n<script>alert(1)</script>\n\n![tracking](https://example.invalid/x)\n\n[unsafe](javascript:alert(1))'}).json()['html'];assert '<table>' in md and '<script>' not in md and '<img' not in md and 'href="javascript:' not in md

def test_04_review_practice(env):
    c,g,_=env; p=c.post('/api/practice',json={'mode':'ordered','count':1}).json(); s=c.get(f"/api/practice/{p['id']}").json();qid=s['question']['id'];assert s['position']==0
    assert c.put(f"/api/practice/{p['id']}/draft",json={'position':0,'text':'unsaved recall','revealed':True}).status_code==200; assert c.get(f"/api/practice/{p['id']}").json()['answers']['draft']['text']=='unsaved recall'
    r=c.post(f"/api/practice/{p['id']}/answer",json={'position':0,'rating':1,'text':'forgot'});assert r.status_code==200,r.text;assert r.json()['algorithm'] in ('fsrs','fallback') and r.json()['due'];assert c.post(f"/api/practice/{p['id']}/answer",json={'position':0,'rating':1,'text':'duplicate'}).status_code==409
    assert c.get('/api/reviews?mode=wrong').json()[0]['id']==qid;assert c.get('/api/practice').json() is None
    assert c.put(f'/api/reviews/{qid}/flags',json={'favorite':True}).status_code==200;assert c.get('/api/reviews?mode=favorite').json()[0]['id']==qid
    assert c.get('/api/analytics').json()['review_count']==1

def wait_job(c,path,typ):
    r=c.post('/api/import',files={'file':(path.name,path.read_bytes(),typ)});assert r.status_code==200,r.text;jid=r.json()['id']
    for _ in range(160):
        job=c.get(f'/api/import/{jid}').json()
        if job['status'] in ('ready','failed','cancelled'):break
        time.sleep(.2)
    assert job['status']=='ready',job;return job

def test_05_actual_ocr(env):
    c,g,t=env;pdf=t/'native.pdf'; p=canvas.Canvas(str(pdf));p.drawString(50,700,'1. Explain RAII resource ownership.');p.showPage();p.drawString(50,700,'2. Explain C++ smart pointers.');p.showPage();p.save();j=wait_job(c,pdf,'application/pdf');assert len(j['pages'])==2 and all(p['method']=='text' for p in j['pages']) and 'RAII' in j['pages'][0]['text']
    img=Image.new('RGB',(1200,400),'white');draw=ImageDraw.Draw(img);font=ImageFont.truetype('/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',46);draw.text((50,40),'1. 什么是 RAII？',fill='black',font=font);draw.text((50,145),'Answer: C++ 资源管理',fill='black',font=font);png=t/'mixed.png';img.save(png);scan=t/'scan.pdf';img.save(scan,'PDF',resolution=150)
    for path,mime in [(png,'image/png'),(scan,'application/pdf')]:
        job=wait_job(c,path,mime); page=job['pages'][0];assert page['method']=='ocr' and 'RAII' in page['text'] and page['blocks'];assert any('\u4e00'<=a<='\u9fff' for a in page['text']);print('Actual OCR',path.name,repr(page['text']));assert g.get('/api/files/'+str(job['file'])).status_code==401
    # Reproduce the previously failing browser fixture (different page aspect ratio).
    img2=Image.new('RGB',(1200,380),'white'); draw2=ImageDraw.Draw(img2)
    draw2.text((50,50),'1. 什么是 RAII？',font=font,fill='black')
    draw2.text((50,145),'Answer: C++ 资源管理',font=font,fill='black')
    scan2=t/'scan-regression.pdf'; img2.save(scan2,'PDF',resolution=150)
    page2=wait_job(c,scan2,'application/pdf')['pages'][0]
    assert page2['method']=='ocr' and 'RAII' in page2['text'] and page2['blocks'],page2
    print('Actual OCR regression scan',repr(page2['text']))
    duplicate=c.post('/api/import',files={'file':('duplicate.png',png.read_bytes(),'image/png')}).json();assert duplicate['duplicate']; assert c.post('/api/import',files={'file':('invalid.bin',b'\xff\x00\x89','application/octet-stream')}).status_code==415
    jid=duplicate['id']; res=c.post(f'/api/import/{jid}/confirm',json={'drafts':[{'kind':'question','title':'OCR test','body':'Corrected text','answer':'RAII','page':1}], 'pages':['Corrected']});assert res.status_code==200,res.text;assert c.post(f'/api/import/{jid}/confirm',json={'drafts':[{'title':'Duplicate'}]}).status_code==409;assert c.get(f'/api/import/{jid}').json()['pages'][0]['original']!='Corrected'

def test_06_tasks_timer_backup(env):
    c,g,t=env; goal=save(c,'goal','Study C++');plan=save(c,'plan','This week',extra={'parent':goal['id']}); task=save(c,'task','Review',extra={'parent':plan['id'],'done':False});task['extra']['done']=True;assert c.put('/api/entries/'+str(task['id']),json=task).status_code==200
    assert c.post('/api/study',json={'action':'start'}).status_code==200;time.sleep(1.1);assert c.post('/api/study',json={'action':'pause'}).status_code==200;assert c.post('/api/study',json={'action':'resume'}).status_code==200;assert c.post('/api/study',json={'action':'stop'}).status_code==200
    stat=c.get('/api/analytics').json();assert stat['done']==1 and stat['seconds']>=1 and stat['counts']['goal']==1; assert c.get('/api/entries?kind=goal').json()[0]['progress']=={'total':1,'done':1}
    b=c.get('/api/backup');assert b.status_code==200
    archive=t/'backup.zip';archive.write_bytes(b.content)
    from scripts.restore import restore
    restored=t/'restore-target';restored.mkdir();(restored/'old.txt').write_text('preserve')
    previous=restore(archive,restored,True);assert (previous/'old.txt').read_text()=='preserve';assert (restored/'workspace.sqlite3').is_file();assert len(list((restored/'uploads').iterdir()))>=3
    with zipfile.ZipFile(io.BytesIO(b.content)) as z:
        assert {'manifest.json','workspace.sqlite3'}<=set(z.namelist());assert len(z.namelist())>=5
        import sqlite3
        dest=t/'restored.sqlite3';dest.write_bytes(z.read('workspace.sqlite3'))
        with sqlite3.connect(dest) as db: assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok';assert db.execute('SELECT count(*) FROM entries').fetchone()[0]>=6

def test_07_performance_1000(env):
    c,g,t=env; import sqlite3
    # Explicit synthetic data; no fake stats. Insert in transaction to benchmark real FTS.
    with sqlite3.connect(t/'data/workspace.sqlite3') as db:
        db.executemany("INSERT INTO entries(kind,title,body,created,updated) VALUES('question',?,?,datetime('now'),datetime('now'))",[(f'合成测试题 {i}',f'Linux C++ TCP 资源管理 sample {i}') for i in range(1000)])
    begin=time.perf_counter();r=c.get('/api/entries',params={'kind':'question','q':'TCP','limit':100});elapsed=(time.perf_counter()-begin)*1000;assert r.status_code==200 and len(r.json())==100;print(f'1000 synthetic questions, 100-result HTTP FTS query: {elapsed:.1f} ms')

def test_08_batch_and_merge(env):
    c,g,_=env; old=c.post('/api/categories',json={'name':'Merge old'}).json(); new=c.post('/api/categories',json={'name':'Merge target'}).json(); a=save(c,'note','Merge fixture',category=old['id']);assert c.post(f"/api/categories/{old['id']}/merge",json={'target':new['id']}).status_code==200;assert c.get('/api/entries',params={'kind':'note','category':new['id']}).json()[0]['id']==a['id'];assert c.post('/api/entries/batch',json={'ids':[a['id']],'patch':{'tags':['batch'],'status':'archived'}}).status_code==200;assert c.get('/api/entries',params={'kind':'note','q':'batch'}).json()[0]['status']=='archived'

def test_09_logout(env):
    c,g,_=env;assert c.post('/api/auth/logout').status_code==200;assert c.get('/api/entries').status_code==401

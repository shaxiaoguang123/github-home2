from __future__ import annotations
import contextlib, datetime as dt, hashlib, io, json, math, os, re, secrets, sqlite3, threading, time, zipfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from fastapi import FastAPI, HTTPException, Request, Response, UploadFile, File
from fastapi.responses import HTMLResponse, FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, InvalidHashError
from pydantic import BaseModel, Field
from markdown_it import MarkdownIt
from sqlalchemy import create_engine, event
from sqlalchemy.pool import NullPool
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

ROOT=Path(__file__).resolve().parents[1]
DATA=Path(os.getenv('WORKSPACE_DATA',str(ROOT/'data'))).resolve(); DATA.mkdir(parents=True,exist_ok=True)
UPLOAD=DATA/'uploads'; UPLOAD.mkdir(exist_ok=True)
DB=DATA/'workspace.sqlite3'; ENGINE=create_engine('sqlite:///'+str(DB),poolclass=NullPool); HASH=PasswordHasher(); POOL=ThreadPoolExecutor(max_workers=1); LIMIT=30*1024*1024
KINDS={'project':'项目','article':'博客','note':'技术笔记','question':'八股','algorithm':'算法笔记','interview':'面试总结','goal':'长期计划','plan':'短期计划','task':'学习任务','reflection':'每日复盘','page':'自定义页面'}
PUBLIC={'project','article','note','question','algorithm','interview','goal','plan','page'}
CATEGORIES=['C++ 开发','Linux 系统开发','计算机网络','操作系统','数据结构与算法','ROS2 与机器人','大模型与 AI Agent','嵌入式开发']
SUBCATEGORIES=[['基础语法','面向对象','指针与引用','内存管理','RAII','智能指针','STL','模板与泛型','多线程与并发','C++ 标准','编译与链接','CMake','调试与优化'],['Linux 基础','Shell','文件系统','进程与线程','IPC','系统调用','信号','I/O 模型','epoll','网络编程','调试与性能'],['OSI 与 TCP/IP','TCP 与 UDP','HTTP','HTTPS','TLS','DNS','Socket','拥塞控制','流量控制','网络故障排查'],['进程与线程','调度算法','虚拟内存','分页与分段','锁与同步','死锁','文件系统','内核态与用户态','I/O','缓存与内存模型'],['数组','链表','栈与队列','哈希表','树','图','排序','二分查找','递归与回溯','动态规划','贪心算法','复杂度'],['ROS2 基础','Node','Topic','Service','Action','DDS','QoS','TF2','Launch','colcon','ament','URDF','Gazebo','RViz','机器人通信','生命周期节点'],['Transformer','LLM 基础','RAG','Embedding','向量检索','Function Calling','Agent','MCP','模型推理','模型部署','上下文管理','多智能体协作'],['MCU','ARM','中断','寄存器','RTOS','FreeRTOS','UART','SPI','I2C','CAN','DMA','驱动开发','嵌入式调试','内存与实时性']]
DEFAULT={'name':'Margin / 边记','intro':'把学习过程，写成可以反复阅读的知识。','about':'','theme':'system','accent':'#2f7a63','motion':'standard','timezone':'UTC','modules':{k:k in {'project','article','note'} for k in PUBLIC}}
from backend.schema import SCHEMA
def now(): return dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')
def dump(v): return json.dumps(v,ensure_ascii=False,separators=(',',':'))
def load(v): return json.loads(v)
@contextlib.contextmanager
def conn():
    pooled=ENGINE.raw_connection(); c=pooled.driver_connection; c.row_factory=sqlite3.Row
    c.execute('PRAGMA foreign_keys=ON'); c.execute('PRAGMA busy_timeout=15000')
    try:
        yield c; c.commit()
    except Exception:
        c.rollback(); raise
    finally: pooled.close()
def init():
    from alembic.config import Config
    from alembic import command
    config=Config(str(ROOT/'backend/alembic.ini')); config.set_main_option('script_location',str(ROOT/'backend/migrations')); config.set_main_option('sqlalchemy.url','sqlite:///'+str(DB))
    command.upgrade(config,'head')
    with conn() as c:
        c.execute('PRAGMA journal_mode=WAL')
        c.execute("INSERT OR IGNORE INTO settings VALUES('site',?)",(dump(DEFAULT),))
        if not c.execute('SELECT 1 FROM categories LIMIT 1').fetchone():
            for name,children in zip(CATEGORIES,SUBCATEGORIES):
                cid=c.execute('INSERT INTO categories(name) VALUES(?)',(name,)).lastrowid
                c.executemany('INSERT INTO categories(name,parent) VALUES(?,?)',[(child,cid) for child in children])
        c.execute("UPDATE imports SET status='failed',error='Interrupted; retry required' WHERE status IN ('queued','running')")
init()
app=FastAPI(title='Margin Workspace',version='0.1.0')
def deny(code=403,msg='Permission denied'): raise HTTPException(code,msg)
def token_hash(s): return hashlib.sha256(s.encode()).hexdigest()
def session(r):
    t=r.cookies.get('margin_session','')
    with conn() as c: return c.execute('SELECT * FROM sessions WHERE token=? AND expires>?',(token_hash(t),time.time())).fetchone() if t else None
def auth(r,write=False):
    s=session(r)
    if not s: deny(401,'Please sign in')
    if write and not secrets.compare_digest(r.headers.get('x-csrf-token',''),s['csrf']): deny(403,'Invalid CSRF token')
    return s
@app.middleware('http')
async def security(r,call_next):
    if r.method not in ('GET','HEAD','OPTIONS'):
        origin=r.headers.get('origin'); expected=f'{r.url.scheme}://{r.headers.get("host","")}'
        if origin and origin!=expected: return Response('Invalid origin',403)
    response=await call_next(r)
    if r.url.path.startswith('/api/'): response.headers['Cache-Control']='no-store'
    response.headers['X-Content-Type-Options']='nosniff'; response.headers['Referrer-Policy']='no-referrer'; response.headers['X-Frame-Options']='SAMEORIGIN' if re.fullmatch(r'/api/files/\d+',r.url.path) else 'DENY'
    return response
class Credentials(BaseModel):
    username:str=Field(min_length=1,max_length=80); password:str=Field(min_length=8,max_length=200)
@app.get('/api/auth/status')
def status(r:Request):
    s=session(r)
    with conn() as c: exists=bool(c.execute('SELECT 1 FROM admin').fetchone())
    return {'initialized':exists,'authenticated':bool(s),'csrf':s['csrf'] if s else None}
def sign_in(c,res):
    token=secrets.token_urlsafe(32); csrf=secrets.token_urlsafe(32)
    c.execute('DELETE FROM sessions WHERE expires<?',(time.time(),)); c.execute('INSERT INTO sessions VALUES(?,?,?)',(token_hash(token),csrf,time.time()+86400*7))
    res.set_cookie('margin_session',token,httponly=True,samesite='strict',secure=os.getenv('HTTPS_COOKIE')=='1',max_age=86400*7); return {'authenticated':True,'csrf':csrf}
@app.post('/api/auth/setup')
def setup(v:Credentials,res:Response):
    with conn() as c:
        c.execute('BEGIN IMMEDIATE')
        if c.execute('SELECT 1 FROM admin').fetchone(): deny(409,'Already initialized')
        c.execute('INSERT INTO admin VALUES(1,?,?)',(v.username,HASH.hash(v.password))); return sign_in(c,res)
@app.post('/api/auth/login')
def login(v:Credentials,r:Request,res:Response):
    ip=r.client.host if r.client else 'local'; failed=False
    with conn() as c:
        f=c.execute('SELECT * FROM failures WHERE ip=?',(ip,)).fetchone()
        if f and f['count']>=5 and f['until']>time.time(): deny(429,'Try again later')
        u=c.execute('SELECT * FROM admin').fetchone()
        try: ok=u and u['username']==v.username and HASH.verify(u['password'],v.password)
        except (VerifyMismatchError,InvalidHashError): ok=False
        if not ok:
            count=(f['count'] if f and f['until']>time.time() else 0)+1
            c.execute('INSERT OR REPLACE INTO failures VALUES(?,?,?)',(ip,count,time.time()+300)); failed=True
        else:
            c.execute('DELETE FROM failures WHERE ip=?',(ip,)); return sign_in(c,res)
    if failed: deny(401,'Invalid credentials')
@app.post('/api/auth/logout')
def logout(r:Request,res:Response):
    s=auth(r,True)
    with conn() as c: c.execute('DELETE FROM sessions WHERE token=?',(s['token'],))
    res.delete_cookie('margin_session'); return {'ok':True}
@app.post('/api/auth/password')
def change_password(r:Request,v:Credentials):
    auth(r,True)
    with conn() as c:
        c.execute('UPDATE admin SET username=?,password=? WHERE id=1',(v.username,HASH.hash(v.password))); c.execute('DELETE FROM sessions')
    return {'ok':True}
def settings(c):
    old=load(c.execute("SELECT value FROM settings WHERE key='site'").fetchone()[0]); return {**DEFAULT,**old,'modules':{**DEFAULT['modules'],**old.get('modules',{})}}
@app.get('/api/public/settings')
def public_settings():
    with conn() as c: return settings(c)
@app.put('/api/settings')
def save_settings(r:Request,v:dict):
    auth(r,True)
    with conn() as c:
        old=settings(c)
        for k in ('name','intro','about','theme','accent','motion','timezone'):
            if k in v and isinstance(v[k],str): old[k]=v[k][:20000]
        if not re.fullmatch('#[0-9a-fA-F]{6}',old['accent']): deny(422,'Invalid accent')
        try: ZoneInfo(old['timezone'])
        except (ZoneInfoNotFoundError,ValueError): deny(422,'Invalid IANA timezone')
        if old['theme'] not in ('light','dark','system') or old['motion'] not in ('standard','enhanced','reduced'): deny(422,'Invalid theme/motion')
        if 'modules' in v: old['modules']={k:bool(v['modules'].get(k,False)) for k in PUBLIC}
        c.execute("UPDATE settings SET value=? WHERE key='site'",(dump(old),)); audit(c,'settings','site'); return old

def audit(c,a,e): c.execute('INSERT INTO audit(action,entity,created) VALUES(?,?,?)',(a,str(e),now()))
def row_entry(row,public=False):
    d=dict(row); d['extra']=load(d['extra']); d['private']=load(d['private']); d['tags']=[x for x in d['tags'].split(',') if x]
    if public:
        # Explicit whitelist; attachments, notes, mastery, source and all arbitrary metadata stay private.
        return {k:d[k] for k in ('id','kind','title','body','tags','created','updated','pinned')}
    return d
def get_entry(c,id):
    row=c.execute('SELECT * FROM entries WHERE id=? AND deleted=0',(id,)).fetchone()
    if not row: deny(404,'Not found')
    return row
class Entry(BaseModel):
    kind:str; title:str=Field(min_length=1,max_length=500); body:str=Field(default='',max_length=500000); category:int|None=None; tags:list[str]=Field(default_factory=list,max_length=50); visibility:str='private'; status:str='draft'; extra:dict=Field(default_factory=dict); private:dict=Field(default_factory=dict); pinned:bool=False
    def checked(self):
        if self.kind not in KINDS or self.visibility not in ('private','public') or self.status not in ('draft','published','archived'): deny(422,'Invalid type or status')
        if len(dump(self.extra))+len(dump(self.private))>500000: deny(413,'Metadata too large')
        return self

def put_entry(c,v,id=None):
    v.checked(); t=now(); values=(v.kind,v.title,v.body,v.category,','.join(x.replace(',','')[:100] for x in v.tags),v.visibility,v.status,dump(v.extra),dump(v.private),int(v.pinned),t)
    if v.category and not c.execute('SELECT 1 FROM categories WHERE id=?',(v.category,)).fetchone(): deny(422,'Unknown category')
    if v.kind in ('goal','plan','task') and v.extra.get('parent'):
        parent=v.extra['parent']; seen={id} if id else set()
        while parent:
            if not isinstance(parent,int) or parent in seen: deny(422,'Invalid plan hierarchy')
            seen.add(parent); p=get_entry(c,parent)
            if p['kind'] not in ('goal','plan'): deny(422,'Parent must be a plan or goal')
            parent=load(p['extra']).get('parent')
    if id:
        old=get_entry(c,id);
        if old['kind']!=v.kind: deny(422,'Entry kind cannot change')
        c.execute('INSERT INTO revisions(entry,snapshot,created) VALUES(?,?,?)',(id,dump(row_entry(old)),t)); c.execute('UPDATE entries SET kind=?,title=?,body=?,category=?,tags=?,visibility=?,status=?,extra=?,private=?,pinned=?,updated=? WHERE id=?',(*values,id))
    else: id=c.execute('INSERT INTO entries(kind,title,body,category,tags,visibility,status,extra,private,pinned,updated,created) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(*values,t)).lastrowid
    if v.kind=='question': c.execute('INSERT OR IGNORE INTO reviews(entry,due) VALUES(?,?)',(id,t))
    audit(c,'save',id); return row_entry(get_entry(c,id))
def query_entries(c,kind,q,public,category=None,limit=100,offset=0):
    where=['e.deleted=0']; args=[]
    if kind: where.append('e.kind=?'); args.append(kind)
    if category: where.append('e.category IN (WITH RECURSIVE tree(id) AS (SELECT ? UNION SELECT c.id FROM categories c JOIN tree t ON c.parent=t.id) SELECT id FROM tree)'); args.append(category)
    if public:
        enabled=[k for k,b in settings(c)['modules'].items() if b and k in PUBLIC]
        if not enabled: return []
        where+=['e.visibility=\'public\'','e.status=\'published\'','e.kind IN ('+','.join('?' for _ in enabled)+')']; args+=enabled
    if q:
        if len(q)>=3:
            match='e.id IN (SELECT rowid FROM entry_fts WHERE entry_fts MATCH ?)'; args.append('"'+q.replace('"','""')+'"')
            if not public: match='('+match+' OR instr(lower(e.extra),lower(?))>0 OR instr(lower(e.private),lower(?))>0)'; args += [q,q]
            where.append(match)
        else:
            cols=['title','body','tags']+([] if public else ['extra','private']); where.append('('+' OR '.join(f'instr(lower(e.{col}),lower(?))>0' for col in cols)+')'); args += [q]*len(cols)
    rows=c.execute('SELECT e.* FROM entries e WHERE '+' AND '.join(where)+' ORDER BY pinned DESC,updated DESC,id DESC LIMIT ? OFFSET ?',(*args,min(max(limit,1),500),max(offset,0))).fetchall()
    return [row_entry(x,public) for x in rows]
@app.get('/api/public/entries')
def public_entries(kind:str='',q:str='',limit:int=100,offset:int=0):
    with conn() as c: return query_entries(c,kind,q[:200],True,limit=limit,offset=offset)
@app.get('/api/public/entries/{id}')
def public_detail(id:int):
    with conn() as c:
        x=get_entry(c,id)
        if x['kind'] not in PUBLIC or not settings(c)['modules'].get(x['kind']) or x['status']!='published' or x['visibility']!='public': deny(404,'Not found')
        return row_entry(x,True)
@app.get('/api/entries')
def entries(r:Request,kind:str='',q:str='',category:int|None=None,limit:int=100,offset:int=0):
    auth(r)
    with conn() as c:
        rows=query_entries(c,kind,q[:200],False,category,limit,offset)
        for x in rows:
            rev=c.execute('SELECT * FROM reviews WHERE entry=?',(x['id'],)).fetchone(); x['review']=dict(rev) if rev else None
            if x['kind'] in ('goal','plan'):
                planned=[row_entry(i) for i in c.execute("SELECT * FROM entries WHERE deleted=0 AND kind IN ('goal','plan','task')")]
                descendants={x['id']}; changed=True
                while changed:
                    before=len(descendants); descendants.update(i['id'] for i in planned if i['extra'].get('parent') in descendants); changed=len(descendants)>before
                children=[i for i in planned if i['kind']=='task' and i['id'] in descendants]; x['progress']={'total':len(children),'done':sum(bool(i['extra'].get('done')) for i in children)}
        return rows
@app.post('/api/entries')
def create(r:Request,v:Entry):
    auth(r,True)
    with conn() as c: return put_entry(c,v)
@app.put('/api/entries/{id}')
def update(r:Request,id:int,v:Entry):
    auth(r,True)
    with conn() as c: return put_entry(c,v,id)
@app.delete('/api/entries/{id}')
def remove(r:Request,id:int):
    auth(r,True)
    with conn() as c:
        get_entry(c,id)
        for p in c.execute('SELECT items,position FROM practice WHERE finished IS NULL'):
            if id in load(p['items'])[p['position']:]: deny(409,'Finish the active practice session before deleting its questions')
        c.execute('UPDATE entries SET deleted=1,updated=? WHERE id=?',(now(),id)); audit(c,'trash',id)
    return {'ok':True}
@app.post('/api/entries/batch')
def batch(r:Request,v:dict):
    auth(r,True); ids=v.get('ids',[]); patch=v.get('patch',{})
    if not isinstance(ids,list) or not 1<=len(ids)<=500 or not isinstance(patch,dict): deny(422,'Invalid batch')
    allowed={'category','tags','visibility','status','pinned'}
    if not set(patch)<=allowed: deny(422,'Unsupported batch fields')
    with conn() as c:
        c.execute('BEGIN IMMEDIATE')
        for id in dict.fromkeys(ids):
            old=row_entry(get_entry(c,int(id))); put_entry(c,Entry(**{**old,**patch}),int(id))
    return {'updated':len(set(ids))}
@app.post('/api/entries/{id}/duplicate')
def duplicate_entry(r:Request,id:int):
    auth(r,True)
    with conn() as c:
        x=row_entry(get_entry(c,id)); return put_entry(c,Entry(**{**x,'title':x['title']+' (副本)','visibility':'private','status':'draft'}))
@app.get('/api/trash')
def trash(r:Request):
    auth(r)
    with conn() as c: return [row_entry(x) for x in c.execute('SELECT * FROM entries WHERE deleted=1')]
@app.post('/api/trash/{id}/restore')
def restore_entry(r:Request,id:int):
    auth(r,True)
    with conn() as c: c.execute('UPDATE entries SET deleted=0,updated=? WHERE id=?',(now(),id)); audit(c,'restore',id)
    return {'ok':True}
@app.get('/api/entries/{id}/revisions')
def revisions(r:Request,id:int):
    auth(r)
    with conn() as c: return [dict(x) for x in c.execute('SELECT * FROM revisions WHERE entry=? ORDER BY id DESC',(id,))]
@app.post('/api/entries/{id}/revisions/{rev}')
def restore_revision(r:Request,id:int,rev:int):
    auth(r,True)
    with conn() as c:
        x=c.execute('SELECT snapshot FROM revisions WHERE entry=? AND id=?',(id,rev)).fetchone()
        if not x: deny(404)
        return put_entry(c,Entry(**load(x[0])),id)
@app.get('/api/categories')
def categories(r:Request):
    auth(r)
    with conn() as c: return [dict(x) for x in c.execute('SELECT * FROM categories ORDER BY sort,id')]
@app.post('/api/categories')
def create_cat(r:Request,v:dict):
    auth(r,True); name=str(v.get('name','')).strip()[:120]; parent=v.get('parent')
    if not name: deny(422,'Name required')
    with conn() as c:
        if parent and not c.execute('SELECT 1 FROM categories WHERE id=?',(parent,)).fetchone(): deny(422)
        id=c.execute('INSERT INTO categories(name,parent) VALUES(?,?)',(name,parent)).lastrowid; return {'id':id,'name':name,'parent':parent}
@app.put('/api/categories/{id}')
def edit_cat(r:Request,id:int,v:dict):
    auth(r,True)
    with conn() as c:
        x=c.execute('SELECT * FROM categories WHERE id=?',(id,)).fetchone()
        if not x: deny(404)
        p=v.get('parent',x['parent']); name=str(v.get('name',x['name'])).strip()[:120]; seen={id}; cur=p
        while cur:
            if cur in seen: deny(422,'Cycle')
            seen.add(cur); a=c.execute('SELECT parent FROM categories WHERE id=?',(cur,)).fetchone()
            if not a: deny(422,'Unknown parent')
            cur=a[0]
        if not name: deny(422)
        c.execute('UPDATE categories SET parent=?,name=?,sort=? WHERE id=?',(p,name,int(v.get('sort',x['sort'])),id)); return {'ok':True}
@app.post('/api/categories/{id}/merge')
def merge_category(r:Request,id:int,v:dict):
    auth(r,True); target=int(v.get('target',0))
    with conn() as c:
        c.execute('BEGIN IMMEDIATE')
        if target==id or not c.execute('SELECT 1 FROM categories WHERE id=?',(target,)).fetchone() or not c.execute('SELECT 1 FROM categories WHERE id=?',(id,)).fetchone(): deny(422,'Invalid merge target')
        parent=target
        while parent:
            if parent==id: deny(422,'Cannot merge into a descendant')
            parent=c.execute('SELECT parent FROM categories WHERE id=?',(parent,)).fetchone()[0]
        c.execute('UPDATE entries SET category=? WHERE category=?',(target,id));c.execute('UPDATE categories SET parent=? WHERE parent=?',(target,id));c.execute('DELETE FROM categories WHERE id=?',(id,));audit(c,'merge-category',id)
        return {'ok':True}
@app.delete('/api/categories/{id}')
def delete_cat(r:Request,id:int):
    auth(r,True)
    with conn() as c:
        if c.execute('SELECT 1 FROM categories WHERE parent=?',(id,)).fetchone() or c.execute('SELECT 1 FROM entries WHERE category=?',(id,)).fetchone(): deny(409,'Move child categories and content first')
        c.execute('DELETE FROM categories WHERE id=?',(id,)); return {'ok':True}
@app.post('/api/render')
def markdown(v:dict):
    md=MarkdownIt('commonmark',{'html':False,'linkify':False}).enable('table')
    md.renderer.rules['image']=lambda tokens,idx,options,env: '[图片：已阻止外部资源]'
    return {'html':md.render(str(v.get('text',''))[:500000])}
@app.get('/api/entries/{id}/export')
def export(r:Request,id:int):
    auth(r)
    with conn() as c: x=get_entry(c,id); return Response('# '+x['title']+'\n\n'+x['body'],media_type='text/markdown',headers={'Content-Disposition':f'attachment; filename=entry-{id}.md'})

# Review scheduling: use actual FSRS when installed; explicit deterministic fallback otherwise.
def schedule(state,rating):
    try:
        from fsrs import Scheduler,Card,Rating
    except ImportError:
        days=(0.01,1,3,7)[rating-1]*(max(1,state.get('reps',0)) if rating>=3 else 1)
        return (dt.datetime.now(dt.timezone.utc)+dt.timedelta(days=days)).isoformat(),{'reps':state.get('reps',0)+1,'algorithm':'fallback'}
    card=Card.from_json(state['card']) if state.get('card') else Card()
    card,_=Scheduler(enable_fuzzing=False).review_card(card,Rating(rating)); return card.due.isoformat(),{'card':card.to_json(),'algorithm':'fsrs'}
def feedback(c,id,rating):
    if rating not in (1,2,3,4): deny(422,'Invalid rating')
    e=get_entry(c,id)
    if e['kind']!='question': deny(422)
    x=c.execute('SELECT * FROM reviews WHERE entry=?',(id,)).fetchone(); previous=load(x['state']); due,state=schedule(previous,rating)
    c.execute('UPDATE reviews SET due=?,state=?,mastery=?,wrong=? WHERE entry=?',(due,dump(state),rating,int(rating<=2),id)); c.execute('INSERT INTO review_logs(entry,rating,created,previous,new) VALUES(?,?,?,?,?)',(id,rating,now(),dump(previous),dump(state))); return {'due':due,'algorithm':state['algorithm']}
@app.post('/api/reviews/{id}')
def review(r:Request,id:int,v:dict):
    auth(r,True)
    with conn() as c: return feedback(c,id,int(v['rating']))
@app.put('/api/reviews/{id}/flags')
def flags(r:Request,id:int,v:dict):
    auth(r,True)
    with conn() as c:
        get_entry(c,id)
        for k in ('favorite','wrong','paused'):
            if k in v: c.execute(f'UPDATE reviews SET {k}=? WHERE entry=?',(int(bool(v[k])),id))
    return {'ok':True}
@app.get('/api/reviews')
def review_list(r:Request,mode:str='due'):
    auth(r)
    with conn() as c:
        condition={'due':'r.due<=? AND r.paused=0','wrong':'r.wrong=1','favorite':'r.favorite=1'}.get(mode,'1=1'); args=(now(),) if mode=='due' else ()
        return [{**row_entry(x), 'review':dict(c.execute('SELECT * FROM reviews WHERE entry=?',(x['id'],)).fetchone())} for x in c.execute('SELECT e.* FROM entries e JOIN reviews r ON e.id=r.entry WHERE e.deleted=0 AND '+condition+' ORDER BY r.due',args)]
@app.post('/api/practice')
def practice(r:Request,v:dict):
    auth(r,True)
    with conn() as c:
        c.execute('BEGIN IMMEDIATE')
        existing=c.execute('SELECT id FROM practice WHERE finished IS NULL ORDER BY id DESC LIMIT 1').fetchone()
        if existing: return {'id':existing['id']}
        args=[]; filt="e.kind='question' AND e.deleted=0 AND r.paused=0"
        if v.get('category'): filt+=' AND e.category=?'; args.append(v['category'])
        if v.get('mode')=='due': filt+=' AND r.due<=?'; args.append(now())
        if v.get('mode')=='wrong': filt+=' AND r.wrong=1'
        if v.get('mode')=='favorite': filt+=' AND r.favorite=1'
        order='e.id' if v.get('mode')=='ordered' else 'random()'; ids=[x[0] for x in c.execute('SELECT e.id FROM entries e JOIN reviews r ON r.entry=e.id WHERE '+filt+' ORDER BY '+order+' LIMIT ?',(*args,min(max(int(v.get('count',10)),1),200)))]
        if not ids: deny(422,'No matching questions')
        id=c.execute('INSERT INTO practice(items,created) VALUES(?,?)',(dump(ids),now())).lastrowid; return {'id':id}
@app.get('/api/practice')
def active_practice(r:Request):
    auth(r)
    with conn() as c:
        x=c.execute('SELECT * FROM practice WHERE finished IS NULL ORDER BY id DESC LIMIT 1').fetchone(); return {'id':x['id']} if x else None
@app.get('/api/practice/{id}')
def practice_detail(r:Request,id:int):
    auth(r)
    with conn() as c:
        x=c.execute('SELECT * FROM practice WHERE id=?',(id,)).fetchone()
        if not x: deny(404)
        d=dict(x); d['items']=load(x['items']); d['answers']=load(x['answers']); d['question']=row_entry(get_entry(c,d['items'][d['position']])) if d['position']<len(d['items']) else None; return d
@app.put('/api/practice/{id}/draft')
def practice_draft(r:Request,id:int,v:dict):
    auth(r,True)
    with conn() as c:
        c.execute('BEGIN IMMEDIATE'); x=c.execute('SELECT * FROM practice WHERE id=?',(id,)).fetchone()
        if not x or x['finished'] or int(v.get('position',-1))!=x['position']: deny(409,'Stale session')
        items=load(x['items']); answers=load(x['answers']); answers['draft']={'question':items[x['position']],'text':str(v.get('text',''))[:50000],'revealed':bool(v.get('revealed'))};c.execute('UPDATE practice SET answers=? WHERE id=?',(dump(answers),id))
    return {'ok':True}
@app.post('/api/practice/{id}/answer')
def answer(r:Request,id:int,v:dict):
    auth(r,True)
    with conn() as c:
        c.execute('BEGIN IMMEDIATE'); x=c.execute('SELECT * FROM practice WHERE id=?',(id,)).fetchone()
        if not x or x['finished']: deny(409,'Session ended')
        if int(v.get('position',-1))!=x['position']: deny(409,'Stale answer')
        items=load(x['items']); answers=load(x['answers']); q=items[x['position']]; result=feedback(c,q,int(v['rating'])); answers.pop('draft',None); answers[str(q)]={'text':str(v.get('text',''))[:50000],'rating':v['rating'],'time':now()}; pos=x['position']+1
        c.execute('UPDATE practice SET answers=?,position=?,finished=? WHERE id=?',(dump(answers),pos,now() if pos==len(items) else None,id)); return result
@app.get('/api/study')
def study(r:Request):
    auth(r)
    with conn() as c: return [dict(x) for x in c.execute('SELECT * FROM study ORDER BY id DESC LIMIT 100')]
@app.post('/api/study')
def study_action(r:Request,v:dict):
    auth(r,True); action=v.get('action'); t=now()
    with conn() as c:
        c.execute('BEGIN IMMEDIATE'); x=c.execute('SELECT * FROM study WHERE end IS NULL ORDER BY id DESC LIMIT 1').fetchone()
        if action=='start' and not x: return {'id':c.execute('INSERT INTO study(start,active_since,category) VALUES(?,?,?)',(t,t,v.get('category'))).lastrowid}
        if not x: deny(409,'No active timer')
        seconds=x['seconds']+(max(0,int((dt.datetime.fromisoformat(t)-dt.datetime.fromisoformat(x['active_since'])).total_seconds())) if x['active_since'] else 0)
        if action=='pause': c.execute('UPDATE study SET seconds=?,active_since=NULL WHERE id=?',(seconds,x['id']))
        elif action=='resume' and not x['active_since']: c.execute('UPDATE study SET active_since=? WHERE id=?',(t,x['id']))
        elif action=='stop': c.execute('UPDATE study SET seconds=?,active_since=NULL,end=? WHERE id=?',(seconds,t,x['id']))
        else: deny(409,'Invalid timer transition')
        return {'ok':True}
@app.get('/api/analytics')
def analytics(r:Request):
    auth(r)
    with conn() as c:
        counts={x[0]:x[1] for x in c.execute('SELECT kind,count(*) FROM entries WHERE deleted=0 GROUP BY kind')}; tasks=[row_entry(x) for x in c.execute("SELECT * FROM entries WHERE kind='task' AND deleted=0")]; due=c.execute('SELECT count(*) FROM reviews r JOIN entries e ON e.id=r.entry WHERE e.deleted=0 AND r.paused=0 AND r.due<=?',(now(),)).fetchone()[0]
        tz=ZoneInfo(settings(c)['timezone']); days={}
        def bucket(stamp):
            return dt.datetime.fromisoformat(stamp).astimezone(tz).date().isoformat()
        for x in c.execute('SELECT created FROM review_logs'):
            days.setdefault(bucket(x['created']),{'reviews':0,'seconds':0})['reviews']+=1
        for x in c.execute('SELECT start,seconds FROM study WHERE end IS NOT NULL'):
            days.setdefault(bucket(x['start']),{'reviews':0,'seconds':0})['seconds']+=x['seconds']
        today=dt.datetime.now(tz).date().isoformat()

        return {'today':today,'counts':counts,'due':due,'tasks':tasks,'done':sum(x['extra'].get('done',False) for x in tasks),'mastered':c.execute('SELECT count(*) FROM reviews r JOIN entries e ON e.id=r.entry WHERE r.mastery>=3 AND e.deleted=0').fetchone()[0],'days':days,'seconds':sum(x['seconds'] for x in days.values()),'review_count':sum(x['reviews'] for x in days.values())}

# All original documents are private, addressed by immutable hash, never served statically.
def identify(data):
    from PIL import Image
    if data.startswith(b'%PDF-'): return 'pdf'
    try:
        with Image.open(io.BytesIO(data)) as im:
            if im.width*im.height>30_000_000: deny(413,'Image too large')
            fmt=im.format; im.verify()
        if fmt in ('PNG','JPEG','WEBP'): return {'PNG':'png','JPEG':'jpg','WEBP':'webp'}[fmt]
    except HTTPException: raise
    except Exception: pass
    try:
        t=data.decode('utf-8-sig')
        if '\x00' in t: deny(415,'Unsupported file')
        return 'txt'
    except UnicodeError: deny(415,'Unsupported file')
def ocr_image(im,dpi=None):
    import pytesseract
    d=pytesseract.image_to_data(im,lang='chi_sim+eng',output_type=pytesseract.Output.DICT,config=f'--dpi {dpi}' if dpi else '',timeout=90); blocks=[]
    for i,t in enumerate(d['text']):
        if t.strip(): blocks.append({'text':t,'confidence':float(d['conf'][i]),'box':[d[k][i] for k in ('left','top','width','height')],'line':(d['block_num'][i],d['par_num'][i],d['line_num'][i])})
    lines={}
    for b in blocks: lines.setdefault(b['line'],[]).append(b['text'])
    return '\n'.join(' '.join(x) for x in lines.values()),blocks

def extract_job(id):
    try:
        with conn() as c:
            job=c.execute('SELECT j.*,f.sha,f.ext FROM imports j JOIN files f ON f.id=j.file WHERE j.id=?',(id,)).fetchone()
            if job['status']!='queued': return
            c.execute("UPDATE imports SET status='running',error=NULL,pages='[]' WHERE id=?",(id,))
        path=UPLOAD/(job['sha']+'.'+job['ext']); pages=[]
        from PIL import Image
        if job['ext']=='pdf':
            from pypdf import PdfReader
            import pypdfium2 as pdfium
            reader=PdfReader(path)
            if len(reader.pages)>100: raise ValueError('PDF exceeds 100 pages')
            pdf=None
            for i,p in enumerate(reader.pages):
                text=(p.extract_text() or '').strip(); blocks=[]; method='text'
                if len(text)<15:
                    if pdf is None: pdf=pdfium.PdfDocument(str(path))
                    # 300 DPI improves small technical text; bound raster memory.
                    with contextlib.closing(pdf[i]) as page:
                        width,height=page.get_size()
                        if not all(math.isfinite(v) and v>0 for v in (width,height)):
                            raise ValueError('Invalid PDF page size')
                        scale=min(300/72, math.sqrt(24_000_000/(width*height)), 8192/max(width,height))
                        with contextlib.closing(page.render(scale=scale)) as bitmap:
                            text,blocks=ocr_image(bitmap.to_pil(),dpi=max(1,round(scale*72)))
                    method='ocr'
                pages.append({'page':i+1,'text':text,'original':text,'blocks':blocks,'method':method})
                with conn() as c:
                    if c.execute('SELECT status FROM imports WHERE id=?',(id,)).fetchone()[0]=='cancelled': return
                    c.execute('UPDATE imports SET pages=? WHERE id=?',(dump(pages),id))
        elif job['ext']=='txt':
            t=path.read_text(encoding='utf-8-sig'); pages=[{'page':1,'text':t,'original':t,'blocks':[],'method':'text'}]
        else:
            with Image.open(path) as im: t,b=ocr_image(im.convert('RGB'))
            pages=[{'page':1,'text':t,'original':t,'blocks':b,'method':'ocr'}]
        with conn() as c: c.execute("UPDATE imports SET status='ready',pages=? WHERE id=? AND status='running'",(dump(pages),id))
    except Exception as ex:
        with conn() as c: c.execute("UPDATE imports SET status='failed',error=? WHERE id=? AND status='running'",(str(ex)[:300],id))
@app.post('/api/import')
async def upload(r:Request,file:UploadFile=File(...)):
    auth(r,True); data=await file.read(LIMIT+1)
    if not data or len(data)>LIMIT: deny(413,'File size limit: 30 MB')
    ext=identify(data); sha=hashlib.sha256(data).hexdigest()
    with conn() as c:
        c.execute('BEGIN IMMEDIATE'); x=c.execute('SELECT id FROM files WHERE sha=?',(sha,)).fetchone()
        if x:
            j=c.execute('SELECT id FROM imports WHERE file=? ORDER BY id DESC LIMIT 1',(x['id'],)).fetchone(); return {'id':j['id'],'duplicate':True}
        path=UPLOAD/(sha+'.'+ext); path.write_bytes(data); fid=c.execute('INSERT INTO files(name,sha,ext,size,created) VALUES(?,?,?,?,?)',(Path(file.filename or 'upload').name[:200],sha,ext,len(data),now())).lastrowid; id=c.execute("INSERT INTO imports(file,status,created) VALUES(?,'queued',?)",(fid,now())).lastrowid
    POOL.submit(extract_job,id); return {'id':id,'duplicate':False}
@app.get('/api/import')
def jobs(r:Request):
    auth(r)
    with conn() as c: return [dict(x) for x in c.execute('SELECT j.id,j.status,j.error,j.created,j.confirmed,f.name,f.id AS file FROM imports j JOIN files f ON f.id=j.file ORDER BY j.id DESC')]
@app.get('/api/import/{id}')
def job_detail(r:Request,id:int):
    auth(r)
    with conn() as c:
        x=c.execute('SELECT j.*,f.name FROM imports j JOIN files f ON j.file=f.id WHERE j.id=?',(id,)).fetchone()
        if not x: deny(404)
        d=dict(x); d['pages']=load(d['pages']);
        for page in d['pages']:
            conf=[b['confidence'] for b in page['blocks'] if b['confidence']>=0]; page['confidence']=round(sum(conf)/len(conf),1) if conf else None
        return d
@app.post('/api/import/{id}/action')
def job_action(r:Request,id:int,v:dict):
    auth(r,True); a=v.get('action')
    with conn() as c:
        x=c.execute('SELECT * FROM imports WHERE id=?',(id,)).fetchone()
        if not x: deny(404)
        if a=='cancel' and x['status'] in ('running','queued'): c.execute("UPDATE imports SET status='cancelled' WHERE id=?",(id,))
        elif a=='retry' and x['status'] in ('failed','cancelled'): c.execute("UPDATE imports SET status='queued' WHERE id=?",(id,))
        else: deny(409,'Invalid state')
    if a=='retry': POOL.submit(extract_job,id)
    return {'ok':True}
@app.post('/api/import/{id}/confirm')
def confirm(r:Request,id:int,v:dict):
    auth(r,True)
    with conn() as c:
        c.execute('BEGIN IMMEDIATE'); x=c.execute('SELECT * FROM imports WHERE id=?',(id,)).fetchone()
        if not x or x['status']!='ready' or x['confirmed']: deny(409,'Already confirmed or not ready')
        drafts=v.get('drafts',[])
        if not 1<=len(drafts)<=500: deny(422,'Draft count invalid')
        ids=[]
        for d in drafts:
            item=Entry(kind='question' if d.get('kind')=='question' else 'note',title=d['title'],body=d.get('body',''),category=d.get('category'),tags=d.get('tags',[]),private={'source_file':x['file'],'page':d.get('page')},extra={'answer':d.get('answer','')}); ids.append(put_entry(c,item)['id'])
        original=load(x['pages']); corrections=v.get('pages',[])
        for i,p in enumerate(original):
            if i<len(corrections): p['text']=str(corrections[i])[:500000]
        c.execute('UPDATE imports SET confirmed=1,pages=? WHERE id=?',(dump(original),id)); return {'ids':ids}
@app.get('/api/files')
def files(r:Request):
    auth(r)
    with conn() as c: return [dict(x) for x in c.execute('SELECT id,name,ext,size,created FROM files ORDER BY id DESC')]
@app.get('/api/files/{id}')
def get_file(r:Request,id:int):
    auth(r)
    with conn() as c:
        x=c.execute('SELECT * FROM files WHERE id=?',(id,)).fetchone()
        if not x: deny(404)
        mime={'pdf':'application/pdf','png':'image/png','jpg':'image/jpeg','webp':'image/webp','txt':'text/plain'}[x['ext']]
        return FileResponse(UPLOAD/(x['sha']+'.'+x['ext']),media_type=mime,filename=x['name'],content_disposition_type='inline')
@app.get('/api/audit')
def logs(r:Request):
    auth(r)
    with conn() as c: return [dict(x) for x in c.execute('SELECT * FROM audit ORDER BY id DESC LIMIT 100')]
@app.get('/api/backup')
def backup(r:Request):
    auth(r); import tempfile
    output=io.BytesIO()
    with tempfile.TemporaryDirectory() as tmp:
        target=Path(tmp)/'workspace.sqlite3'; dst=sqlite3.connect(target)
        with conn() as c: c.backup(dst)
        dst.close()
        with zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED) as z:
            z.write(target,'workspace.sqlite3'); z.writestr('manifest.json',dump({'version':1,'created':now()}))
            for p in UPLOAD.iterdir():
                if p.is_file() and re.fullmatch('[0-9a-f]{64}\\.(pdf|png|jpg|webp|txt)',p.name): z.write(p,'uploads/'+p.name)
    output.seek(0); return StreamingResponse(output,media_type='application/zip',headers={'Content-Disposition':'attachment; filename=margin-backup.zip'})
@app.get('/api/health')
def health():
    with conn() as c: return {'ok':c.execute('SELECT 1').fetchone()[0]==1,'schema':c.execute('PRAGMA user_version').fetchone()[0]}
# Production front-end build, with offline development assets fallback.
FRONT=ROOT/'frontend'; DIST=FRONT/'dist'; STATIC=DIST if (DIST/'index.html').exists() else FRONT
app.mount('/assets',StaticFiles(directory=STATIC/'assets' if (STATIC/'assets').exists() else FRONT/'src'),name='assets')
if (FRONT/'public/vendor').exists(): app.mount('/vendor',StaticFiles(directory=FRONT/'public/vendor'),name='vendor')
@app.get('/{path:path}',include_in_schema=False)
def index(path:str):
    if path.startswith('api/'): deny(404)
    return FileResponse(DIST/'index.html' if STATIC==DIST else FRONT/'offline.html')

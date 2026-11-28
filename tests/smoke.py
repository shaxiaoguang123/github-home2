"""Isolated real-service smoke test: browser, database and OCR; no test doubles."""
import os, sys, tempfile, subprocess, time, json, io
from pathlib import Path
import httpx
from playwright.sync_api import sync_playwright, expect
from PIL import Image,ImageDraw,ImageFont
from reportlab.pdfgen import canvas
ROOT=Path(__file__).resolve().parents[1]
ARTIFACT=Path(os.getenv('WORKSPACE_SCREENSHOTS',str(ROOT/'docs/testing/screenshots'))); ARTIFACT.mkdir(parents=True,exist_ok=True)
PORT=int(os.getenv('TEST_PORT','8766')); base=f'http://127.0.0.1:{PORT}'
with tempfile.TemporaryDirectory() as tmp:
    log=open(Path(tmp)/'server.log','w+'); p=subprocess.Popen([sys.executable,'-m','uvicorn','backend.main:app','--host','127.0.0.1','--port',str(PORT)],cwd=ROOT,env={**os.environ,'WORKSPACE_DATA':tmp+'/data'},stdout=log,stderr=log)
    try:
        for _ in range(60):
            try:
                if httpx.get(base+'/api/health').status_code==200: break
            except Exception: pass
            time.sleep(.2)
        else: raise RuntimeError('Server failed to start')
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH') or ('/usr/bin/chromium' if Path('/usr/bin/chromium').exists() else None),headless=True,args=['--no-sandbox']); print('Chromium',browser.version,flush=True)
            ctx=browser.new_context(viewport={'width':1440,'height':900}); ctx.set_default_timeout(45000); expect.set_options(timeout=15000); page=ctx.new_page(); errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto(base); expect(page.locator('.hero-copy')).to_be_visible();page.wait_for_timeout(1300);page.screenshot(path=ARTIFACT/'home-light.png',full_page=True)
            page.get_by_role('link',name='进入学习工作台').click();expect(page.get_by_text('初始化管理员')).to_be_visible();page.screenshot(path=ARTIFACT/'login-light.png')
            page.get_by_label('用户名').fill('test-admin');page.get_by_label('密码',exact=True).fill('Only-for-isolated-test-2026!');page.get_by_role('button',name='创建并登录').click();expect(page.locator('.dashboard-banner')).to_be_visible();page.wait_for_timeout(500)
            page.screenshot(path=ARTIFACT/'dashboard-empty.png',full_page=True)
            page.locator('.sidebar a[href="#/w/question"]').click();expect(page.locator('.library')).to_be_visible();page.get_by_role('button',name='+ 新建',exact=True).first.click();expect(page.get_by_role('dialog',name='编辑内容')).to_be_visible();page.get_by_label('标题',exact=True).fill('C++ RAII 与资源管理（测试）');page.get_by_label('Markdown 正文').fill('# RAII\n\n资源在构造时获取。\n\n| A | B |\n|---|---|\n| 1 | 2 |\n\n```cpp\nstd::unique_ptr<int> p;\n```');page.get_by_label('标准答案').fill('通过对象生命周期管理资源。');page.get_by_label('面试口述版').fill('构造获取、析构释放。');page.get_by_label('私人学习笔记').fill('PRIVATE_TEST_MARKER');page.get_by_label('分类',exact=True).select_option('1');page.get_by_label('标签（逗号分隔）').fill('C++,RAII');expect(page.locator('.markdown-preview table')).to_be_visible();page.locator('.editor-fields').evaluate('(el) => { el.scrollTop = 0; }');page.wait_for_timeout(350);page.screenshot(path=ARTIFACT/'editor-light.png');page.get_by_role('button',name='保存内容').click();expect(page.locator('.detail-pane h2')).to_have_text('C++ RAII 与资源管理（测试）');page.reload();expect(page.locator('.detail-pane h2')).to_have_text('C++ RAII 与资源管理（测试）');print('PASS browser setup, Markdown create, preview, persistence',flush=True)
            page.wait_for_function("getComputedStyle(document.querySelector('.work-content')).opacity === '1'");page.screenshot(path=ARTIFACT/'questions-light.png',full_page=True);page.get_by_label('搜索内容').fill('C++');expect(page.locator('.entry-row')).to_have_count(1);page.get_by_label('搜索内容').fill('资源');expect(page.locator('.entry-row')).to_have_count(1);page.keyboard.press('Control+k');page.locator('#command-search').fill('RAII');expect(page.locator('.command-row')).to_have_count(1);page.screenshot(path=ARTIFACT/'search-light.png');page.keyboard.press('Escape')
            page.locator('.sidebar a[href="#/w/practice"]').click();expect(page.get_by_role('button',name='开始刷题')).to_be_visible();page.get_by_role('button',name='开始刷题').click();expect(page.get_by_role('button',name='查看答案 · Space')).to_be_visible();assert page.get_by_text('通过对象生命周期管理资源。',exact=True).count()==0;page.get_by_label('我的回答（Markdown）').fill('我忘记了');page.get_by_role('button',name='查看答案 · Space').click();expect(page.get_by_text('通过对象生命周期管理资源。',exact=True)).to_be_visible();page.screenshot(path=ARTIFACT/'practice-light.png',full_page=True);page.get_by_role('button',name='完全忘记',exact=True).click();expect(page.get_by_text('本轮已完成')).to_be_visible();page.locator('.sidebar a[href="#/w/wrong"]').click();expect(page.locator('.entry-row')).to_have_count(1);print('PASS browser search, active recall, review feedback, wrong book',flush=True)
            # API calls in the same authenticated browser, then separate anonymous context.
            status=ctx.request.get(base+'/api/auth/status').json();headers={'X-CSRF-Token':status['csrf']}; api=ctx.request
            q=api.get(base+'/api/entries?kind=question').json()[0];assert q['review']['wrong']==1;assert q['review']['due'];
            pub=api.post(base+'/api/entries',headers=headers,data={'kind':'article','title':'公开示例（合成测试）','body':'# 公开内容\n\n这是自动生成的测试文章。','visibility':'public','status':'published','private':{'notes':'PRIVATE_TEST_MARKER'}}).json();
            assert api.post(base+'/api/entries',data={'kind':'note','title':'CSRF blocked'}).status==403
            guest=browser.new_context(viewport={'width':1440,'height':900});gp=guest.new_page();gp.goto(base);expect(gp.get_by_text('公开示例（合成测试）')).to_be_visible();assert guest.request.get(base+'/api/entries').status==401;assert guest.request.get(base+'/api/public/entries/'+str(q['id'])).status==404;assert 'PRIVATE_TEST_MARKER' not in guest.request.get(base+'/api/public/entries/'+str(pub['id'])).text();
            site=api.get(base+'/api/public/settings').json();site['modules']['article']=False;assert api.put(base+'/api/settings',headers=headers,data=site).ok;assert guest.request.get(base+'/api/public/entries/'+str(pub['id'])).status==404;assert not guest.request.get(base+'/api/public/entries?q=公开').json();site['modules']['article']=True;api.put(base+'/api/settings',headers=headers,data=site);print('PASS guest context, CSRF, public whitelist and module gating',flush=True)
            # True extraction and OCR: generated, explicitly synthetic inputs.
            folder=Path(tmp); pdf=folder/'native.pdf';c=canvas.Canvas(str(pdf));c.drawString(60,750,'1. Explain RAII resource ownership.');c.drawString(60,725,'Answer: Acquire in constructor, release in destructor.');c.showPage();c.save()
            img=Image.new('RGB',(1200,380),'white');d=ImageDraw.Draw(img);fontfile='/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc';font=ImageFont.truetype(fontfile,46);d.text((50,50),'1. 什么是 RAII？',font=font,fill='black');d.text((50,145),'Answer: C++ 资源管理',font=font,fill='black');im=folder/'mixed.png';img.save(im);scan=folder/'scan.pdf';img.save(scan,'PDF',resolution=150)
            def upload_and_wait(path,mime):
                r=api.post(base+'/api/import',headers=headers,multipart={'file':{'name':path.name,'mimeType':mime,'buffer':path.read_bytes()}});assert r.ok,r.text(); jid=r.json()['id']
                deadline=time.monotonic()+180
                while time.monotonic()<deadline:
                    j=api.get(base+'/api/import/'+str(jid)).json()
                    if j['status'] in ('ready','failed','cancelled'):break
                    time.sleep(.25)
                assert j['status']=='ready',j;return j
            native=upload_and_wait(pdf,'application/pdf');assert native['pages'][0]['method']=='text' and 'RAII' in native['pages'][0]['text'];print('PASS native PDF',flush=True)
            image=upload_and_wait(im,'image/png');assert image['pages'][0]['method']=='ocr' and 'RAII' in image['pages'][0]['text'] and image['pages'][0]['blocks'];print('PASS actual mixed Chinese/English OCR:',image['pages'][0]['text'],flush=True)
            scanned=upload_and_wait(scan,'application/pdf');assert scanned['pages'][0]['method']=='ocr' and 'RAII' in scanned['pages'][0]['text'],scanned['pages'][0];print('PASS scanned PDF actual OCR',flush=True)
            assert guest.request.get(base+'/api/files/'+str(image['file'])).status==401
            dup=api.post(base+'/api/import',headers=headers,multipart={'file':{'name':'duplicate.png','mimeType':'image/png','buffer':im.read_bytes()}}).json();assert dup['duplicate'] and dup['id']==image['id']
            page.locator('.sidebar a[href="#/w/import"]').click();expect(page.get_by_text('mixed.png',exact=True)).to_be_visible();page.get_by_text('mixed.png',exact=True).click();expect(page.get_by_role('button',name='生成导入预览')).to_be_visible();page.screenshot(path=ARTIFACT/'ocr-light.png',full_page=True);page.get_by_role('button',name='生成导入预览').click();expect(page.get_by_role('button',name='确认入库（私有）')).to_be_visible();page.get_by_role('button',name='确认入库（私有）').click();expect(page.get_by_text('此任务已确认入库。')).to_be_visible();assert api.post(base+'/api/import/'+str(image['id'])+'/confirm',headers=headers,data={'drafts':[{'title':'duplicate'}]}).status==409;print('PASS import correction/preview/confirmation, private files, duplicate guard',flush=True)
            # Backup and study time.
            assert api.post(base+'/api/study',headers=headers,data={'action':'start'}).ok;time.sleep(1.2);assert api.post(base+'/api/study',headers=headers,data={'action':'pause'}).ok;assert api.post(base+'/api/study',headers=headers,data={'action':'resume'}).ok;assert api.post(base+'/api/study',headers=headers,data={'action':'stop'}).ok
            assert api.get(base+'/api/analytics').json()['review_count']==1
            backup=api.get(base+'/api/backup');assert backup.ok;import zipfile
            with zipfile.ZipFile(io.BytesIO(backup.body())) as z:assert 'workspace.sqlite3' in z.namelist() and 'manifest.json' in z.namelist() and len(z.namelist())>=5
            print('PASS study transitions, real statistics, backup archive',flush=True)
            # Actual visual snapshots, desktop/tablet/mobile and dark mode.
            for w,h in [(1920,1080),(1440,900),(1366,768),(768,1024),(390,844)]:
                page.set_viewport_size({'width':w,'height':h});page.goto(base+'/#/w/dashboard');expect(page.locator('.dashboard-banner')).to_be_visible();page.wait_for_timeout(400);assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth+2'),f'dashboard overflow {w}';page.screenshot(path=ARTIFACT/f'dashboard-{w}-light.png',full_page=True)
                gp.set_viewport_size({'width':w,'height':h});gp.goto(base+'/#/home');expect(gp.locator('.hero')).to_be_visible();gp.wait_for_timeout(1200);assert gp.evaluate('document.documentElement.scrollWidth <= window.innerWidth+2'),f'home overflow {w}';gp.screenshot(path=ARTIFACT/f'home-{w}-light.png',full_page=True)
            page.set_viewport_size({'width':1440,'height':900});page.locator('.sidebar button',has_text='深色主题').click();page.wait_for_timeout(400);page.screenshot(path=ARTIFACT/'dashboard-dark.png',full_page=True);page.goto(base+'/#/w/question');expect(page.locator('.library')).to_be_visible();page.wait_for_timeout(350);page.screenshot(path=ARTIFACT/'questions-dark.png',full_page=True);page.set_viewport_size({'width':390,'height':844});page.wait_for_timeout(350);assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth+2');page.screenshot(path=ARTIFACT/'questions-mobile-dark.png',full_page=True)
            gp.set_viewport_size({'width':1440,'height':900});gp.get_by_role('button',name='切换主题').click();gp.wait_for_timeout(350);gp.screenshot(path=ARTIFACT/'home-dark.png',full_page=True)
            assert not errors,errors;print('PASS 5 viewport pairs, dark mode, no page errors',flush=True)
            # logout through UI, check private API.
            page.set_viewport_size({'width':1440,'height':900});page.locator('.sidebar button',has_text='退出登录').click();expect(page.locator('.hero')).to_be_visible();assert ctx.request.get(base+'/api/entries').status==401;print('PASS logout and session invalidation',flush=True)
            browser.close()
        print('ALL SMOKE CHECKS PASSED',flush=True)
    finally:
        p.terminate();p.wait(timeout=10);log.close()

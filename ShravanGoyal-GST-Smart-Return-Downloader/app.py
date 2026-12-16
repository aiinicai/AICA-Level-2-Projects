"""Read-only GST return download assistant. No CAPTCHA bypass."""
import csv, re, threading, queue, time, json
from pathlib import Path
from datetime import datetime
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from openpyxl import load_workbook, Workbook

ROOT=Path.home()/ 'Downloads'/'GST_Returns'
HEAD=['Client Name','GSTIN','User ID','Password','Financial Year','From','To','Return Type']
def jobs(path):
    w=load_workbook(path,read_only=True,data_only=True)
    try:
        rows=iter(w['Clients'].values)
        if list(next(rows))[:8]!=HEAD: raise ValueError('Invalid Clients headers')
        for n,r in enumerate(rows,2):
            if not any(r): continue
            name,gstin,user,pwd,fy,start,end,kind=[str(x or '').strip() for x in r[:8]]
            if not re.fullmatch(r'[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9A-Z]Z[0-9A-Z]',gstin): raise ValueError(f'Row {n}: invalid GSTIN format')
            a,b=[datetime.strptime(x,'%Y-%m') for x in (start,end)]
            if not re.fullmatch(r'20\d\d-\d\d',fy): raise ValueError(f'Row {n}: invalid FY')
            y=int(fy[:4]); assert fy[-2:]==str(y+1)[-2:]
            if not datetime(y,4,1)<=a<=b<=datetime(y+1,3,1): raise ValueError(f'Row {n}: period outside FY')
            if kind not in ('GSTR-1','GSTR-3B','Both') or not name: raise ValueError(f'Row {n}: invalid type/name')
            periods=[]
            while a<=b:
                periods.append(a.strftime('%Y-%m')); a=datetime(a.year+(a.month==12),a.month%12+1,1)
            yield name,gstin,user,pwd,fy,periods,kind
    finally: w.close()

def wait_login(page,g,stop,events):
    deadline=time.monotonic()+300
    last=0
    while time.monotonic()<deadline and not stop.is_set():
        check_rejection(page)
        body=page.locator('body').inner_text(timeout=5000).upper()
        if g in body and not page.locator('input[type=password]:visible').count():
            events.put('Login verified: expected GSTIN found.')
            return
        if time.monotonic()-last>10:
            events.put('Waiting for login verification / expected GSTIN...')
            last=time.monotonic()
        page.wait_for_timeout(500)
    raise RuntimeError('Login not verified for expected GSTIN')


def norm(text):
    return re.sub(r'\s+','',text).replace('–','-').replace('—','-').upper()


def choose(page,index,pattern,events):
    deadline=time.monotonic()+30
    last=[]
    while time.monotonic()<deadline:
        check_rejection(page)
        matches=[]; last=[]
        controls=page.locator('select:visible').all()
        for i,control in enumerate(controls):
            if not control.is_enabled(): continue
            options=control.locator('option').evaluate_all("os => os.map(o => ({label:o.textContent.trim(),value:o.value,disabled:o.disabled}))")
            last.append([o['label'] for o in options])
            for option in options:
                if not option['disabled'] and re.fullmatch(pattern,norm(option['label']),re.I):
                    matches.append((i,control,option))
        preferred=[m for m in matches if m[0]==index]
        if len(preferred)==1 or len(matches)==1:
            _,control,option=(preferred or matches)[0]
            control.select_option(value=option['value'],timeout=5000)
            if control.input_value()!=option['value']:
                raise RuntimeError('Dropdown selection not retained')
            events.put('Selected: '+option['label'])
            page.wait_for_timeout(700)
            return
        page.wait_for_timeout(350)
    events.put('Visible dropdown options: '+str(last))
    raise RuntimeError('Dropdown option unavailable or ambiguous: '+pattern)


def fill_login(page,user,pwd,events):
    if not user or not pwd: raise RuntimeError('Excel User ID or Password is empty')
    password=page.locator('input[type=password]:visible').first
    password.wait_for(timeout=30000)
    username=page.locator('input#username:visible, input[name=username]:visible, input[autocomplete=username]:visible').first
    if not username.count():
        username=page.get_by_role('textbox',name=re.compile('user.?name|user.?id',re.I)).first
    if not username.count():
        username=page.locator('input[type=text]:visible').first
    username.fill(user); password.fill(pwd)
    if username.input_value()!=user or password.input_value()!=pwd:
        raise RuntimeError('Login field verification failed')
    events.put('User ID and password filled. Complete CAPTCHA and click LOGIN.')


def action(page,pattern,timeout=20000):
    deadline=time.monotonic()+timeout/1000
    while time.monotonic()<deadline:
        for role in ('button','link'):
            loc=page.get_by_role(role,name=re.compile(pattern,re.I))
            visible=[x for x in loc.all() if x.is_visible() and x.is_enabled()]
            if len(visible)==1: return visible[0]
        page.wait_for_timeout(250)
    raise RuntimeError('Control unavailable: '+pattern)


class PortalRejected(RuntimeError):
    pass

def check_rejection(page):
    body=page.locator('body').inner_text(timeout=5000)
    if 'session is expired' in body.lower() and 'access denied' in body.lower():
        raise PortalRejected('Portal shows Access Denied / session expired. Login again and re-run; do not open portal pages by direct address.')
    if 'requested URL was rejected' in body or 'access denied' in body.lower():
        m=re.search(r'Support ID\s*(?:is)?\s*:\s*(\d+)',body,re.I)
        raise PortalRejected('Portal rejected access. Stop and contact GST helpdesk. Support ID: '+(m.group(1) if m else 'not shown'))

CONTROLS='button, a, input[type=button], input[type=submit], [role=button]'
JS_LABELS="els=>els.map(e=>({t:(e.innerText||e.value||e.getAttribute('aria-label')||'').replace(/\\s+/g,' ').trim(),v:!!(e.offsetWidth||e.offsetHeight)&&getComputedStyle(e).visibility!=='hidden',d:!!e.disabled||e.getAttribute('aria-disabled')==='true'||e.classList.contains('disabled')}))"

def find_control(page,pattern,timeout=20000):
    """First visible, enabled button/link whose text matches pattern (partial matches allowed via regex)."""
    rx=re.compile(pattern,re.I)
    deadline=time.monotonic()+timeout/1000
    loc=page.locator(CONTROLS)
    while time.monotonic()<deadline:
        check_rejection(page)
        for i,x in enumerate(loc.evaluate_all(JS_LABELS)):
            if x['v'] and not x['d'] and rx.search(x['t']): return loc.nth(i)
        page.wait_for_timeout(300)
    raise RuntimeError('Control unavailable: '+pattern)

def dump(page,root,tag,events):
    """Save screenshot + visible button labels for troubleshooting. Contains client data: never upload."""
    try:
        d=root/'diagnostics'; d.mkdir(exist_ok=True)
        stem=re.sub(r'[^A-Za-z0-9_-]+','_',tag)[:80]
        page.screenshot(path=str(d/(stem+'.png')))
        labels=[x['t'] for x in page.locator(CONTROLS).evaluate_all(JS_LABELS) if x['v'] and x['t']]
        (d/(stem+'.txt')).write_text(page.url+'\n\nVisible buttons/links:\n'+'\n'.join(labels),encoding='utf-8')
        events.put('Diagnostics saved: '+str(d/stem)+'.png/.txt')
    except Exception as e:
        events.put('Diagnostics failed: '+str(e)[:100])

def on_filed_page(page):
    heading=page.get_by_text('View Filed Returns',exact=True)
    return page.locator('select:visible').count()>=3 and any(x.is_visible() for x in heading.all())

def wait_on_filed_page(page,seconds):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        check_rejection(page)
        if on_filed_page(page): return True
        page.wait_for_timeout(500)
    return False

def open_filed_returns(page,events=None):
    say=(events.put if events else (lambda m:None))
    check_rejection(page)
    if on_filed_page(page): return
    say('Page now: '+page.url)
    # 1) Same as the recorded SOP: BACK button on the return summary page.
    try:
        say('Trying BACK button')
        find_control(page,r'^BACK$',4000).click()
        if wait_on_filed_page(page,15): return
        say('BACK did not open Filed Returns; now at '+page.url)
    except PortalRejected: raise
    except Exception: pass
    # 2) Browser back.
    try:
        page.go_back(timeout=15000)
        if wait_on_filed_page(page,10): return
    except PortalRejected: raise
    except Exception: pass
    # 3) Dashboard link in the top menu (same start point as the first, working run).
    try:
        say('Trying Dashboard menu link')
        d=[x for x in page.get_by_text('Dashboard',exact=True).all() if x.is_visible()]
        if d: d[0].click(); page.wait_for_timeout(2500); check_rejection(page)
    except PortalRejected: raise
    except Exception: pass
    # 4) Portal menu: Services > Returns > View Filed Returns. (Never open portal URLs directly: the portal answers Access Denied.)
    for label in ('Services','Returns'):
        loc=page.get_by_text(label,exact=True)
        visible=[x for x in loc.all() if x.is_visible()]
        if not visible: raise RuntimeError('Menu not visible: '+label)
        visible[0].hover()
        page.wait_for_timeout(400)
        if label=='Services' and not any(x.is_visible() for x in page.get_by_text('Returns',exact=True).all()):
            visible[0].click()
        if label=='Returns':
            target=page.get_by_text('View Filed Returns',exact=True)
            if not any(x.is_visible() for x in target.all()): visible[0].click()
    target=page.get_by_text('View Filed Returns',exact=True)
    target.first.wait_for(timeout=10000)
    target.first.click()
    page.wait_for_timeout(1200)
    check_rejection(page)
    page.locator('select:visible').nth(2).wait_for(timeout=25000)

def download_return(page,g,fy,p,k,dest,events):
    import calendar
    month=calendar.month_name[int(p[-2:])]
    events.put(f'{p} {k}: opening View Filed Returns')
    open_filed_returns(page,events)
    events.put('Filed Returns page opened; visible dropdowns: '+str(page.locator('select:visible').count()))
    if g not in page.locator('body').inner_text().upper():
        raise RuntimeError('GSTIN not visible on filed returns page')
    events.put('Selecting Financial Year: '+fy); choose(page,0,re.escape(norm(fy)),events)
    events.put('Selecting filing period: Monthly'); choose(page,1,'Monthly',events)
    events.put('Selecting month: '+month); choose(page,2,month,events)
    events.put('Selecting return type: '+k)
    choose(page,3,r'GSTR-?1(?:\s*/\s*IFF(?:\s*/\s*GSTR-?1A)?)?' if k=='GSTR-1' else r'GSTR-?3B',events)
    events.put('Clicking SEARCH'); action(page,r'^SEARCH$').click()
    row=page.locator('tr').filter(has_text=re.compile(re.escape(fy))).filter(has_text=re.compile(r'\b'+month+r'\b',re.I))
    row=row.filter(has_text=re.compile(r'GSTR-?1(?:/IFF)?\b' if k=='GSTR-1' else r'GSTR-?3B\b',re.I))
    try: row.first.wait_for(timeout=20000)
    except Exception:
        if re.search(r'no (?:records?|returns?|data) (?:found|available)',page.locator('body').inner_text(),re.I): return None
        raise RuntimeError('No verified matching filed return row')
    if row.count()!=1: raise RuntimeError('Multiple matching returns; manual review required')
    events.put('Matching filed return found; opening View')
    view=row.get_by_text('View',exact=True); view.click(timeout=15000)
    if k=='GSTR-1':
        # SOP: View on a filed GSTR-1 opens the Summary page directly; there is no intermediate button.
        # If some portal version shows a summary button first, click it; otherwise go straight to download.
        events.put('Waiting for GSTR-1 Summary page / DOWNLOAD (PDF)')
        deadline=time.monotonic()+45
        button=None
        while time.monotonic()<deadline and button is None:
            try: button=find_control(page,r'^DOWNLOAD\s*\(?\s*PDF\s*\)?$',3000)
            except RuntimeError:
                try: find_control(page,r'^(?:PROCEED TO FILE/SUMMARY|VIEW SUMMARY|SUMMARY|VIEW GSTR-?1 SUMMARY)$',1000).click()
                except RuntimeError: pass
        if button is None: raise RuntimeError('GSTR-1 DOWNLOAD (PDF) button not found')
    else:
        events.put('Waiting for GSTR-3B page; closing summary pop-up if shown')
        page.wait_for_timeout(1500)
        try: find_control(page,r'^CLOSE$',6000).click(timeout=5000); page.wait_for_timeout(500)
        except Exception: page.keyboard.press('Escape')
        button=find_control(page,r'^DOWNLOAD\s+FILED\s+GSTR-?3B$',30000)
    button.scroll_into_view_if_needed(timeout=5000)
    events.put('Clicking download')
    with page.expect_download(timeout=60000) as info: button.click(timeout=15000)
    d=info.value
    filename=Path(d.suggested_filename).name
    token=p[-2:]+p[:4]; key='GSTR1' if k=='GSTR-1' else 'GSTR3B'
    expected=key+'_'+g+'_'+token+'.pdf'
    up=filename.upper().replace('-','')
    if not (g in up and token in up and key in up and up.endswith('.PDF')):
        raise RuntimeError('Unexpected download filename, not saved: '+filename)
    f=dest/expected; d.save_as(f)
    with f.open('rb') as h: valid=h.read(5)==b'%PDF-'
    if not valid: f.unlink(); raise RuntimeError('Downloaded file is not PDF')
    return f


def run(path,demo,events,stop):
    root=ROOT/('DEMO' if demo else 'LIVE')/datetime.now().strftime('%Y%m%d_%H%M%S_%f'); root.mkdir(parents=True)
    report=root/'run_log.csv'
    tally={}
    def log(g,p,k,s,f=''):
        key='DOWNLOADED' if s.startswith('DOWNLOADED') else 'NOT FOUND' if s=='NOT FOUND' else 'DEMO' if s=='DEMO' else 'FAILED'
        tally[key]=tally.get(key,0)+1
        with report.open('a',newline='',encoding='utf-8') as h: csv.writer(h).writerow([g,p,k,s,f])
        events.put(f'{g} {p} {k}: {s}')
    with report.open('w',newline='') as h: csv.writer(h).writerow(['GSTIN','Period','Return','Status','File'])
    try:
        batch=list(jobs(path))
        if not demo:
            from playwright.sync_api import sync_playwright
            pw=sync_playwright().start(); browser=pw.chromium.launch(headless=False)
        try:
            for name,g,user,pwd,fy,periods,kind in batch:
                if stop.is_set(): break
                ctx=None
                if not demo:
                    ctx=browser.new_context(accept_downloads=True); page=ctx.new_page()
                    page.goto('https://services.gst.gov.in/services/login',timeout=60000)
                    try: fill_login(page,user,pwd,events)
                    except Exception:
                        events.put('Automatic login fields unavailable; enter credentials manually for this client.')
                    events.put('Complete login/CAPTCHA/OTP in separate browser. Verify GSTIN before downloading.')
                try:
                    if not demo:
                        try: wait_login(page,g,stop,events)
                        except PortalRejected as e:
                            events.put(str(e)); stop.set(); break
                        except Exception as e:
                            events.put('Login verification failed: '+str(e).splitlines()[0][:180])
                            for p in periods:
                                for k in (['GSTR-1','GSTR-3B'] if kind=='Both' else [kind]): log(g,p,k,'LOGIN NOT VERIFIED')
                            continue
                    for p in periods:
                        for k in (['GSTR-1','GSTR-3B'] if kind=='Both' else [kind]):
                            if stop.is_set(): break
                            dest=root/g/fy/k/p; dest.mkdir(parents=True,exist_ok=True)
                            if demo:
                                w=Workbook(); w.active.append(['DEMO ONLY - not a filed return',g,p,k]); f=dest/'DEMO.xlsx'; w.save(f); log(g,p,k,'DEMO',str(f)); continue
                            f=None; done=False
                            for attempt in (1,2):
                                try:
                                    if page.is_closed():
                                        alive=[x for x in ctx.pages if not x.is_closed()]
                                        page=alive[-1] if alive else ctx.new_page()
                                        events.put('Browser tab was closed; continuing in a new tab with the same login session.')
                                    f=download_return(page,g,fy,p,k,dest,events)
                                    log(g,p,k,'DOWNLOADED PDF' if f else 'NOT FOUND',str(f or '')); done=True
                                except PortalRejected as e:
                                    log(g,p,k,str(e)); stop.set(); done=True
                                except Exception as e:
                                    if attempt==1 and not stop.is_set():
                                        events.put('Step failed ('+str(e).splitlines()[0][:120]+'); retrying once.')
                                        if not page.is_closed(): dump(page,root,f'{g}_{p}_{k}_try1',events)
                                        continue
                                    log(g,p,k,'FAILED: '+str(e).splitlines()[0][:180])
                                    if not page.is_closed(): dump(page,root,f'{g}_{p}_{k}',events)
                                    try: check_rejection(page)
                                    except PortalRejected as rejection:
                                        events.put(str(rejection)); stop.set()
                                    except Exception: pass
                                    done=True
                                if done: break
                            if stop.is_set(): break
                finally:
                    if ctx: ctx.close()
        finally:
            if not demo: browser.close(); pw.stop()
    except Exception as e: events.put('Error: '+type(e).__name__+' (check input or browser setup)')
    finally:
        events.put('SUMMARY: '+(', '.join(f'{k}={v}' for k,v in tally.items()) or 'nothing processed')+'. Details: run_log.csv')
        events.put('Finished. Output: '+str(root)); events.put(None)

def main():
    win=tk.Tk(); win.title('GST Smart Return Downloader V5'); win.geometry('850x480')
    path=tk.StringVar(); demo=tk.BooleanVar(value=True); events=queue.Queue(); stop=threading.Event()
    ttk.Label(win,text='GST Smart Return Downloader',font=('Arial',18,'bold')).pack(pady=12)
    ttk.Entry(win,textvariable=path,width=95).pack(padx=12,fill='x')
    ttk.Button(win,text='Browse Excel',command=lambda:path.set(filedialog.askopenfilename(filetypes=[('Excel','*.xlsx')]))).pack(pady=5)
    ttk.Checkbutton(win,text='Demo mode (no GST login; synthetic files only)',variable=demo).pack()
    ttk.Label(win,text='Live V5: automatic filed PDF download; CAPTCHA and OTP are manual.').pack(pady=5)
    output=tk.Text(win,height=15,wrap='word'); output.pack(fill='both',expand=True,padx=12)
    def start():
        if not Path(path.get()).is_file(): messagebox.showerror('Input','Select Excel file'); return
        if not demo.get() and not messagebox.askyesno('Authorization','Confirm you have permission for all listed GST accounts.'): return
        stop.clear(); go.config(state='disabled'); threading.Thread(target=run,args=(path.get(),demo.get(),events,stop),daemon=True).start()
    go=ttk.Button(win,text='Start',command=start); go.pack(side='left',padx=15,pady=10)
    ttk.Button(win,text='Stop',command=stop.set).pack(side='left')
    def poll():
        while not events.empty():
            msg=events.get()
            if msg is None: go.config(state='normal')
            else: output.insert('end',msg+'\n'); output.see('end')
        win.after(200,poll)
    poll(); win.mainloop()
if __name__=='__main__': main()

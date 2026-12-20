import tkinter as tk
from tkinter import ttk,filedialog,messagebox,simpledialog
from PIL import ImageTk
from core.document_coverage import render_pages,rebuild_visual_pdf,rebuild_office,office_text
from core.image_review import ocr_image
from core.engine import Mapping,digest

def office(parent):
    p=filedialog.askopenfilename(filetypes=[('Office','*.docx *.pptx'),("All files","*.*")]);
    if not p:return
    try: lines=office_text(p)
    except Exception:messagebox.showerror('Blocked','Unsupported Office content');return
    w=tk.Toplevel(parent);w.title('Private text-only reconstruction');t=tk.Text(w,height=15);t.pack();t.insert('1.0','\n'.join(lines));t.config(state='disabled');ttk.Label(w,text='Enter confidential literals below, one per line. Layout and non-text content omitted.').pack();m=tk.Text(w,height=6);m.pack();m.insert('1.0',parent.manual.get('1.0','end-1c'))
    def save():
        from pathlib import Path
        from core.engine import run_batch
        from core.review import manifest
        q=filedialog.askdirectory(title='Select local review root')
        if not q:return
        try:
            mapping=parent.mapping
            for line in lines:mapping.discover(line)
            for x in (parent.manual.get('1.0','end')+'\n'+m.get('1.0','end')).splitlines():mapping.add(x.strip())
            result=run_batch([Path(p)],q,mapping)
            parent.result=result;parent.expected=manifest(result);parent.files=[p]
            parent.status.config(text='Office review required: '+result.name)
            messagebox.showinfo('Review','Text-only output staged; use Review outputs',parent=w);w.destroy()
        except Exception:messagebox.showerror('Blocked','Reconstruction failed',parent=w)
    ttk.Button(w,text='Rebuild local review copy',command=save).pack()

def visual(parent):
    p=filedialog.askopenfilename(filetypes=[('PDF','*.pdf'),("All files","*.*")]);
    if not p:return
    pw=simpledialog.askstring('PDF password','Blank if none',show='*');
    if pw is None:return
    try: h=digest(__import__('pathlib').Path(p));pages=render_pages(p,pw)
    except Exception:messagebox.showerror('Blocked','PDF cannot be rendered');return
    w=tk.Toplevel(parent);w.title('Private visual PDF masking — synthetic only');c=tk.Canvas(w);c.pack();bar=ttk.Frame(w);bar.pack();i=0;regions={};reviewed=set();start=[];size=(1,1)
    def show():
        nonlocal size
        im=pages[i];s=min(1,1000/im.width,650/im.height);size=(max(1,int(im.width*s)),max(1,int(im.height*s)));c.config(width=size[0],height=size[1]);c.image=ImageTk.PhotoImage(im.resize(size));c.delete('all');c.create_image(0,0,anchor='nw',image=c.image)
        for x,y,u,v in regions.get(i,[]):c.create_rectangle(x*size[0]/im.width,y*size[1]/im.height,u*size[0]/im.width,v*size[1]/im.height,fill='black')
        label.config(text=f'Page {i+1}/{len(pages)} | Reviewed {len(reviewed)}')
    def move(n):
        nonlocal i
        i=max(0,min(len(pages)-1,i+n));show()
    def up(e):
        if not start:return
        x,u=sorted([start[0],e.x]);y,v=sorted([start[1],e.y]);start.clear();x=max(0,x);y=max(0,y);u=min(size[0],u);v=min(size[1],v)
        if x<u and y<v:
            im=pages[i];regions.setdefault(i,[]).append((x*im.width/size[0],y*im.height/size[1],u*im.width/size[0],v*im.height/size[1]));reviewed.discard(i);show()
    def save():
        q=filedialog.askdirectory(title='Select local review root');
        if not q:return
        try:
            if digest(__import__('pathlib').Path(p))!=h:raise ValueError()
            from core.visual_session import stage_visual
            result,expected=stage_visual(p,q,h,regions,reviewed,pw)
            parent.adopt_visual(result,expected);messagebox.showinfo('Review','Image-only PDF staged; use Review outputs')
        except Exception:messagebox.showerror('Blocked','Review incomplete or output failed')
    def mark():reviewed.add(i);show()
    def undo():
        if regions.get(i):regions[i].pop();reviewed.discard(i);show()
    def clear():regions.pop(i,None);reviewed.discard(i);show()
    def ocr():
        try:messagebox.showinfo('Private OCR — unverified',ocr_image(pages[i]))
        except Exception:messagebox.showerror('OCR','Local OCR failed. Check Tesseract installation and English language data.')
    c.bind('<ButtonPress-1>',lambda e:start.__setitem__(slice(None),[e.x,e.y]));c.bind('<ButtonRelease-1>',up)
    label=ttk.Label(bar);label.pack(side='left')
    for name,cmd in [('Previous',lambda:move(-1)),('Next',lambda:move(1)),('Undo last mask',undo),('Clear masks',clear),('Mark page reviewed',mark),('OCR',ocr),('Save review PDF',save)]:ttk.Button(bar,text=name,command=cmd).pack(side='left')
    show()

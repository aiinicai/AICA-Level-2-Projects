import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from PIL import ImageTk
from core.image_review import read_image,redact_image,ocr_image

def open_review(parent):
    path=filedialog.askopenfilename(filetypes=[('Images','*.png *.jpg *.jpeg *.bmp *.tif *.tiff'),("All files","*.*")])
    if not path:return
    from core.engine import digest
    from pathlib import Path
    from core.visual_session import stage_visual
    try:h=digest(Path(path));im=read_image(path)
    except Exception:messagebox.showerror('Blocked','Image cannot be opened');return
    win=tk.Toplevel(parent);win.title('Private image review — synthetic only')
    scale=min(1,1000/im.width,650/im.height);size=(max(1,int(im.width*scale)),max(1,int(im.height*scale)))
    photo=ImageTk.PhotoImage(im.resize(size));c=tk.Canvas(win,width=size[0],height=size[1]);c.pack();c.image=photo;c.create_image(0,0,anchor='nw',image=photo)
    boxes=[];start=[]
    def down(e):start[:]=[e.x,e.y]
    def up(e):
        if not start:return
        x,u=sorted([start[0],e.x]);y,v=sorted([start[1],e.y]);start.clear()
        x=max(0,x);y=max(0,y);u=min(size[0],u);v=min(size[1],v)
        if x>=u or y>=v:return
        boxes.append((x*im.width/size[0],y*im.height/size[1],u*im.width/size[0],v*im.height/size[1]));c.create_rectangle(x,y,u,v,fill='black',tags='mask')
    c.bind('<ButtonPress-1>',down);c.bind('<ButtonRelease-1>',up)
    def save():
        if not messagebox.askyesno('Review','Confirm selected masks. Output still requires full local review.',parent=win):return
        p=filedialog.askdirectory(title='Select local review root')
        if not p:return
        try:
            result,expected=stage_visual(path,p,h,boxes)
            parent.adopt_visual(result,expected);messagebox.showinfo('Local review','PNG staged; use Review outputs',parent=win)
        except Exception:messagebox.showerror('Blocked','Output not created or destination exists',parent=win)
    def ocr():
        try:value=ocr_image(im)
        except Exception:messagebox.showerror('OCR','Local OCR unavailable or failed. Check Tesseract installation and English language data.',parent=win);return
        w=tk.Toplevel(win);w.title('Private OCR text — not verified');t=tk.Text(w);t.pack();t.insert('1.0',value)
    def undo():
        if boxes:boxes.pop();c.delete('mask');
        for x,y,u,v in boxes:c.create_rectangle(x*size[0]/im.width,y*size[1]/im.height,u*size[0]/im.width,v*size[1]/im.height,fill='black',tags='mask')
    ttk.Button(win,text='Undo last mask',command=undo).pack(side='left')
    ttk.Button(win,text='Clear masks',command=lambda:(boxes.clear(),c.delete('mask'))).pack(side='left');ttk.Button(win,text='Save masked PNG',command=save).pack(side='left');ttk.Button(win,text='Local OCR preview',command=ocr).pack(side='left')

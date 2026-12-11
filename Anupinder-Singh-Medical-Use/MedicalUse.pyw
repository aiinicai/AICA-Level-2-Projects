import calendar
from collections import Counter
from datetime import date, datetime, timedelta
from decimal import Decimal
import os
from pathlib import Path
import sys
import subprocess
import tkinter as tk
from tkinter import ttk, messagebox as msg, filedialog, simpledialog
sys.path.insert(0,str(Path(__file__).resolve().parent))
from clinic_store import Clinic, TODAY
from openpyxl import Workbook, load_workbook
from reportlab.pdfgen import canvas

PATIENT_HEADERS = ("Name", "Mobile", "Date of birth", "Gender", "Locality", "City", "Referral source", "Privacy notice / processing basis")

DARK_GREY = "#555555"
TEXT = "#292929"
LIGHT = "#F7F7F7"
BORDER = "#DEDEDE"
TODAY_LABEL = lambda: date.today().strftime("%d-%m-%Y")


def iso(value):
    return datetime.strptime(value,"%d-%m-%Y").date().isoformat() if value else ""


def show(value):
    if isinstance(value,str) and len(value)>=10 and value[4:5]=="-" and value[7:8]=="-":
        return value[8:10]+"-"+value[5:7]+"-"+value[:4]+value[10:16].replace("T"," ")
    return "" if value is None else str(value)


def clock(value):
    return datetime.strptime(value,"%H:%M").strftime("%I:%M %p").lstrip("0") if value else ""


def token_label(day, token):
    return f"{show(day)} / {token:03d}" if token is not None else ""


def table_value(column,value,row):
    if column in ("slot","arrival"):
        return clock(value)
    if column=="token":
        return token_label(row["day"],value)
    return value


def rupees(paise):
    return f"₹{Decimal(paise)/100:,.2f}"


class Window:
    def __init__(self, root, clinic):
        self.root, self.clinic = root, clinic
        self.role = ""
        self.timer = None
        self.dialog = None
        self.sidebar = None
        self.seen_revision = clinic.revision()
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(".",font=("Segoe UI",10),foreground=TEXT,background=LIGHT)
        style.configure("TButton",padding=(9,6),background=BORDER)
        style.configure("Accent.TButton",background=DARK_GREY,foreground="white")
        style.configure("Treeview",background="white",fieldbackground="white",rowheight=31)
        style.configure("Treeview.Heading",background=BORDER,padding=7)
        style.map("Treeview", background=[("selected", "#666666")], foreground=[("selected", "white")])
        style.map("TButton", background=[("pressed", "#C8C8C8"), ("active", "#EEEEEE")])
        style.map("Accent.TButton", background=[("pressed", "#404040"), ("active", "#666666")])
        style.configure("TEntry", fieldbackground="white", selectbackground="#666666", selectforeground="white")
        style.configure("TCombobox", fieldbackground="white", selectbackground="#666666", selectforeground="white")
        style.map("TCombobox", fieldbackground=[("readonly", "white")])
        root.option_add("*Listbox.selectBackground", "#666666")
        root.option_add("*Listbox.selectForeground", "white")
        root.title("Medical Use")
        root.geometry(f"{min(1300,root.winfo_screenwidth()-70)}x{min(780,root.winfo_screenheight()-115)}+28+28")
        root.iconbitmap(str(Path(__file__).with_name("MedicalUse.ico")))
        root.bind_all("<KeyPress>",self.activity,add="+")
        root.bind_all("<ButtonPress>",self.activity,add="+")
        self.login()
        self.root.after(1500, self.refresh_shared)

    def refresh_shared(self):
        try:
            revision = self.clinic.revision()
            if revision == self.seen_revision or self.dialog:
                return
            if not self.role:
                if self.setting_up and not self.clinic.first_run():
                    self.login()
            elif not self.clinic.session_active():
                self.login()
            elif self.module in ("Today", "Queue"):
                if self.table is not None and self.table.selection():
                    return
                self.render()
            self.seen_revision = revision
        except (OSError, PermissionError):
            pass
        finally:
            self.root.after(1500, self.refresh_shared)

    def new_window(self):
        subprocess.Popen([os.environ["MEDICAL_USE_LAUNCHER"]], close_fds=True)

    def activity(self, _event=None):
        if self.timer:
            self.root.after_cancel(self.timer)
        self.timer = self.root.after(300000,self.login) if self.role else None

    def safe(self, command):
        def execute(*args):
            try:
                return command(*args)
            except (ValueError, PermissionError, OSError) as error:
                msg.showerror("Medical Use",str(error),parent=self.dialog or self.root)
            except Exception:
                msg.showerror("Medical Use","The operation could not be completed. Check the selected record or file.",parent=self.dialog or self.root)
        return execute

    def button(self, frame, text, command, accent=False):
        ttk.Button(frame,text=text,command=self.safe(command),style="Accent.TButton" if accent else "TButton").pack(side="left",padx=(0,6),pady=4)

    def bar(self):
        frame=ttk.Frame(self.panel)
        frame.pack(fill="x")
        return frame

    def label(self, frame, text, size=10):
        ttk.Label(frame,text=text,font=("Segoe UI Semibold" if size>10 else "Segoe UI",size)).pack(anchor="w",pady=(0,9))

    def clear(self, frame):
        for widget in frame.winfo_children():
            widget.destroy()

    def date_field(self,parent,variable,width=13):
        field=ttk.Frame(parent)
        ttk.Entry(field,textvariable=variable,width=width).pack(side="left",fill="x",expand=True)

        def open_calendar():
            selected=date.today()
            try:
                selected=datetime.strptime(variable.get(),"%d-%m-%Y").date()
            except ValueError:
                pass
            host=field.winfo_toplevel()
            popup=tk.Toplevel(host)
            popup.title("Choose date")
            popup.transient(host)
            popup.resizable(False,False)
            x=min(field.winfo_rootx(),host.winfo_screenwidth()-360)
            y=min(field.winfo_rooty()+field.winfo_height(),host.winfo_screenheight()-310)
            popup.geometry(f"+{x}+{y}")
            panel=ttk.Frame(popup,padding=8)
            panel.pack()
            months=tuple(calendar.month_name)[1:]
            month=tk.StringVar(value=months[selected.month-1])
            year=tk.StringVar(value=str(selected.year))
            maximum=max(date.today().year+30,selected.year)
            month_box=ttk.Combobox(panel,values=months,textvariable=month,width=13,state="readonly")
            year_box=ttk.Combobox(panel,values=tuple(range(1900,maximum+1)),textvariable=year,width=7,state="readonly")
            month_box.grid(row=0,column=1)
            year_box.grid(row=0,column=2)
            grid=ttk.Frame(panel)
            grid.grid(row=1,column=0,columnspan=4)

            def close():
                popup.destroy()
                if host is self.dialog and host.winfo_exists():
                    host.grab_set()

            def choose(day):
                variable.set(day.strftime("%d-%m-%Y"))
                close()

            def draw(_event=None):
                self.clear(grid)
                for column,label in enumerate(("Mo","Tu","We","Th","Fr","Sa","Su")):
                    ttk.Label(grid,text=label,anchor="center",width=4).grid(row=0,column=column)
                number=months.index(month.get())+1
                for row,week in enumerate(calendar.monthcalendar(int(year.get()),number),1):
                    for column,day in enumerate(week):
                        if day:
                            actual=date(int(year.get()),number,day)
                            ttk.Button(grid,text=str(day),width=3,command=lambda actual=actual:choose(actual)).grid(row=row,column=column)

            def shift(delta):
                new_year,new_month=divmod(12*int(year.get())+months.index(month.get())+delta,12)
                if 1900<=new_year<=maximum:
                    year.set(str(new_year))
                    month.set(months[new_month])
                    draw()

            ttk.Button(panel,text="<",width=3,command=lambda:shift(-1)).grid(row=0,column=0)
            ttk.Button(panel,text=">",width=3,command=lambda:shift(1)).grid(row=0,column=3)
            month_box.bind("<<ComboboxSelected>>",draw)
            year_box.bind("<<ComboboxSelected>>",draw)
            popup.protocol("WM_DELETE_WINDOW",close)
            popup.bind("<Escape>",lambda _event:close())
            draw()
            popup.grab_set()

        ttk.Button(field,text="Calendar",command=open_calendar).pack(side="left",padx=(3,0))
        return field

    def form(self, title, fields, action, initial=(), secrets=(), refresh=True):
        dialog=self.dialog=tk.Toplevel(self.root)
        dialog.title(title)
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.geometry(f"480x{min(100+len(fields)*60,self.root.winfo_screenheight()-135)}")
        surface=tk.Canvas(dialog,bg=LIGHT,highlightthickness=0)
        surface.pack(side="left",fill="both",expand=True)
        scrollbar=ttk.Scrollbar(dialog,command=surface.yview)
        scrollbar.pack(side="right",fill="y")
        surface.configure(yscrollcommand=scrollbar.set)
        form=ttk.Frame(surface,padding=15)
        item=surface.create_window(0,0,window=form,anchor="nw")
        surface.bind("<Configure>",lambda event:surface.itemconfigure(item,width=event.width))
        form.bind("<Configure>",lambda _event:surface.configure(scrollregion=surface.bbox("all")))
        dialog.bind("<MouseWheel>",lambda event:surface.yview_scroll(-event.delta//120,"units"))
        values=[]
        for index,field in enumerate(fields):
            label,options=field if isinstance(field,tuple) else (field,None)
            ttk.Label(form,text=label).pack(anchor="w")
            value=initial[index] if index<len(initial) else options[0] if options else ""
            var=tk.StringVar(value=value or "")
            values.append(var)
            if "DD-MM-YYYY" in label:
                widget=self.date_field(form,var)
            elif callable(options):
                widget=ttk.Combobox(form,textvariable=var,state="normal")
                def suggest(_event=None, field=widget, variable=var, lookup=options):
                    field.configure(values=lookup(variable.get().strip()))
                widget.configure(postcommand=suggest)
                widget.bind("<KeyRelease>",suggest)
            elif options:
                widget=ttk.Combobox(form,textvariable=var,values=options,state="readonly")
            else:
                widget=ttk.Entry(form,textvariable=var,show="•" if index in secrets else "")
            widget.pack(fill="x",pady=(4,10))
            if index==0:
                widget.focus_set()
        def close():
            self.dialog=None
            dialog.destroy()
        def save():
            action(*(var.get() if index in secrets else var.get().strip() for index,var in enumerate(values)))
            close()
            if refresh and self.role:
                self.render()
        dialog.protocol("WM_DELETE_WINDOW",close)
        dialog.bind("<Return>",lambda _event:self.safe(save)())
        self.button(form,"Save",save,True)

    def login(self):
        self.root.unbind("<Return>")
        self.clinic.actor=None
        self.role=""
        self.clinic.actor=None
        self.activity()
        if self.dialog:
            self.dialog.destroy()
            self.dialog=None
        self.clear(self.root)
        banner=tk.Frame(self.root,bg=LIGHT,width=280)
        banner.pack(side="left",fill="y")
        banner.pack_propagate(False)
        tk.Label(banner,text="Medical Use",fg=TEXT,bg=LIGHT,font=("Segoe UI Semibold",31)).pack(anchor="w",padx=30,pady=(65,0))
        tk.Label(banner,text="Your Entire Clinic. One Platform.",fg=TEXT,bg=LIGHT,font=("Segoe UI",10)).pack(anchor="w",padx=30,pady=8)
        frame=ttk.Frame(self.root,padding=45)
        frame.pack(fill="both",expand=True)
        self.root.title("Medical Use")
        first=self.clinic.first_run()
        self.setting_up=first
        self.label(frame,"Set up your clinic" if first else "Sign in",25)
        self.label(frame,"Create a Doctor account with a passphrase of at least 14 characters." if first else "Enter your Medical Use credentials.")
        variables=[]
        for index,label in enumerate(("Username","Password","Confirm password") if first else ("Username","Password")):
            variable=tk.StringVar()
            variables.append(variable)
            self.label(frame,label)
            entry=ttk.Entry(frame,textvariable=variable,show="•" if index else "",width=35)
            entry.pack(anchor="w",pady=(0,12))
            if not index:
                entry.focus_set()
        def sign():
            name,password,*confirmation=(var.get() for var in variables)
            if first:
                if password!=confirmation[0]:
                    raise ValueError("The passwords differ.")
                self.clinic.new_user(name,password,owner=True)
            role,temporary=self.clinic.login(name,password)
            if temporary:
                self.form("Change temporary password",("New passphrase",),
                          lambda new:(self.clinic.password(password,new),self.root.after_idle(lambda:self.enter(role))),
                          secrets=(0,),refresh=False)
            else:
                self.enter(role)
        self.button(frame,"Create Doctor account" if first else "Sign in",sign,True)
        if first:
            self.button(frame,"Restore backup",lambda:self.restore(True))
        self.root.bind("<Return>",lambda _event:self.safe(sign)())

    def enter(self, role):
        self.root.unbind("<Return>")
        self.clear(self.root)
        self.role=role
        self.root.title(f"Medical Use - {role}")
        self.activity()
        header=ttk.Frame(self.root,padding=8)
        header.pack(fill="x")
        self.button(header,"☰",self.toggle)
        ttk.Label(header,text=f"Medical Use   /   {role}",font=("Segoe UI Semibold",15)).pack(side="left",padx=9)
        right=ttk.Frame(header)
        right.pack(side="right")
        if os.environ.get("MEDICAL_USE_LAUNCHER"):
            self.button(right,"New window",self.new_window)
        self.button(right,"Refresh",self.render)
        self.button(right,"Change password",lambda:self.form("Change password",("Current password","New passphrase"),self.clinic.password,secrets=(0,1)))
        self.button(right,"Log Out",self.login)
        self.workspace=ttk.Frame(self.root)
        self.workspace.pack(fill="both",expand=True)
        self.sidebar=tk.Frame(self.workspace,bg=LIGHT,width=195)
        self.sidebar.pack(side="left",fill="y")
        self.sidebar.pack_propagate(False)
        modules=["Today","Patients","Upcoming Appointments","Billing","Follow-ups","Reports"]
        if role=="Doctor":
            modules+=["Analytics","Expenses","Accounts","Settings","Audit","Backup"]
        nav=tk.Canvas(self.sidebar,bg=LIGHT,width=177,highlightthickness=0)
        scroll=ttk.Scrollbar(self.sidebar,command=nav.yview)
        scroll.pack(side="right",fill="y")
        nav.pack(side="left",fill="both",expand=True)
        nav.configure(yscrollcommand=scroll.set)
        links=tk.Frame(nav,bg=LIGHT)
        nav.create_window(0,0,window=links,width=177,anchor="nw")
        links.bind("<Configure>",lambda _event:nav.configure(scrollregion=nav.bbox("all")))
        for module in modules:
            tk.Button(links,text="Clinic Analytics" if module=="Analytics" else module,relief="flat",anchor="w",
                      bg=LIGHT,fg=TEXT,activebackground=BORDER,activeforeground=TEXT,padx=13,pady=5,
                      font=("Segoe UI",10),command=self.safe(lambda module=module:self.open(module))).pack(fill="x")
        self.panel=ttk.Frame(self.workspace,padding=(17,13))
        self.panel.pack(side="left",fill="both",expand=True)
        self.open("Today")

    def toggle(self):
        if self.sidebar.winfo_manager():
            self.sidebar.pack_forget()
        else:
            self.sidebar.pack(side="left",fill="y",before=self.panel)

    def open(self, module):
        self.module=module
        self.search=""
        self.page=0
        today=date.today()
        if module=="Upcoming Appointments":
            start,end=today+timedelta(days=1),today+timedelta(days=60)
        else:
            start=today.replace(day=1) if module in ("Analytics","Expenses") else today-timedelta(days=30)
            end=today+timedelta(days=60) if module in ("Follow-ups","Reports") else today
        self.start,self.end=start.strftime("%d-%m-%Y"),end.strftime("%d-%m-%Y")
        self.render()

    def render(self):
        self.clear(self.panel)
        self.table=None
        self.label(self.panel,{"Today":"Today at the clinic","Queue":"Live patient queue","Analytics":"Clinic Analytics",
                              "Backup":"Backup and recovery"}.get(self.module,self.module),23)
        custom={"Today":self.dashboard,"Analytics":self.analytics,"Backup":self.backups,
                "Settings":self.settings,"Reports":self.reports}
        custom.get(self.module,self.listing)()

    def grid(self, columns, rows, parent=None, dashboard=False):
        area=ttk.Frame(parent or self.panel)
        area.pack(fill="both",expand=True,pady=(8,0))
        self.table=ttk.Treeview(area,columns=list(range(len(columns))),show="headings",selectmode="browse")
        self.rows=rows
        horizontal=ttk.Scrollbar(area,orient="horizontal",command=self.table.xview)
        vertical=ttk.Scrollbar(area,command=self.table.yview)
        vertical.pack(side="right",fill="y")
        horizontal.pack(side="bottom",fill="x")
        self.table.configure(yscrollcommand=vertical.set,xscrollcommand=horizontal.set)
        self.table.pack(fill="both",expand=True)
        def sort(index, descending):
            def key(item):
                value=rows[int(item)][index]
                if value is None:
                    return (True,"")
                return (False,value.casefold() if isinstance(value,str) else value)
            items=self.table.get_children("")
            present=[item for item in items if rows[int(item)][index] is not None]
            empty=[item for item in items if rows[int(item)][index] is None]
            for position,item in enumerate(sorted(present,key=key,reverse=descending)+empty):
                self.table.move(item,"",position)
            self.table.heading(index,command=lambda:sort(index,not descending))
        for index,key in enumerate(columns):
            labels={"id":"Patient ID" if self.module=="Patients" else "ID","appointment_id":"Appointment ID",
                    "patient_id":"Patient ID","bill_id":"Bill ID","slot":"Time","token":"Token number"}
            self.table.heading(index,text=labels.get(key,key.replace("_paise","").replace("_"," ").title()))
            if dashboard:
                self.table.heading(index,command=lambda index=index:sort(index,False))
            self.table.column(index,width=65 if key=="id" else 124)
        self.table.tag_configure("striped",background="#F5F5F5")
        if dashboard:
            self.table.tag_configure("completed",background="#DFF3E2")
            self.table.tag_configure("booked",background="#E3E3E3")
        for index,row in enumerate(rows):
            tag="striped" if index%2==0 else ""
            if dashboard and row["status"]=="Completed":
                tag="completed"
            elif dashboard and row["status"] in ("Booked", "Confirmed"):
                tag="booked"
            self.table.insert("","end",iid=str(index),values=[rupees(value) if key.endswith("_paise") else show(table_value(key,value,row))
                              for key,value in zip(columns,row)],tags=(tag,))

    def selected(self):
        if self.table is None or not self.table.selection():
            raise ValueError("Select a row first.")
        return self.rows[int(self.table.selection()[0])]

    def cards(self, pairs):
        frame=self.bar()
        for index,(label,value) in enumerate(pairs):
            row,column=divmod(index,4)
            frame.grid_columnconfigure(column,weight=1,uniform="card")
            card=tk.Frame(frame,bg="white",highlightbackground=BORDER,highlightthickness=1)
            card.grid(row=row,column=column,sticky="nsew",padx=(0,7),pady=(0,7))
            tk.Label(card,text=value,bg="white",fg=TEXT,font=("Segoe UI Semibold",18)).pack(anchor="w",padx=9,pady=(7,0))
            tk.Label(card,text=label,bg="white",fg=TEXT,font=("Segoe UI",9)).pack(anchor="w",padx=9,pady=(0,8))

    def filters(self, dates, search):
        row=self.bar()
        start,end,query=(tk.StringVar(value=value) for value in (self.start,self.end,self.search))
        if dates:
            for name,value in (("From",start),("To",end)):
                ttk.Label(row,text=name).pack(side="left",padx=(0,4))
                self.date_field(row,value,width=11).pack(side="left",padx=(0,9))
        if search:
            ttk.Entry(row,textvariable=query,width=20).pack(side="left",padx=(0,7))
        def apply():
            if dates and (not iso(start.get()) or not iso(end.get()) or iso(start.get())>iso(end.get())):
                raise ValueError("Enter a valid date range in DD-MM-YYYY format.")
            if self.module=="Upcoming Appointments" and iso(start.get())<=TODAY():
                raise ValueError("Upcoming appointments start tomorrow.")
            self.start,self.end,self.search=start.get(),end.get(),query.get()
            self.page=0
            self.render()
        self.button(row,"Apply" if dates else "Search",apply)

    def dashboard(self):
        counts=Counter()
        for status,source,visits,checked_in in self.clinic.rows("Today")[1]:
            counts[status]+=visits
            if source=="Booked":
                counts["Booked appointments"]+=visits
            counts["Checked in"]+=checked_in
        self.cards([(key,counts[key]) for key in ("Checked in","Booked appointments","Waiting","In Consultation","Completed","Cancelled","No-show")])
        bar=self.bar()
        for label,action in (("Search patients",lambda:self.open("Patients")),
                             ("Check in",lambda:self.set_status("Waiting")),("Refresh",self.render),
                             ("Token PDF",self.token),("Delete appointment",self.delete_appointment)):
            self.button(bar,label,action)
        if self.role=="Doctor":
            doctor_bar=self.bar()
            self.button(doctor_bar,"Complete",self.complete)
            choices=("All","Checked in","Booked","Completed")
            state=tk.StringVar(value=getattr(self,"today_filter","All"))
            ttk.Label(doctor_bar,text="Show").pack(side="left",padx=6)
            choice=ttk.Combobox(doctor_bar,values=choices,textvariable=state,state="readonly",width=13)
            choice.pack(side="left")
            def change(_event):
                self.today_filter=state.get()
                self.render()
            choice.bind("<<ComboboxSelected>>",change)
            columns,rows=self.clinic.rows("Doctor Today")
            filters={"Checked in":lambda row: bool(row["arrival"]),
                     "Booked":lambda row: row["status"] in ("Booked","Confirmed"),
                     "Completed":lambda row: row["status"]=="Completed"}
            if state.get() in filters:
                rows=list(filter(filters[state.get()],rows))
            self.grid(columns,rows,dashboard=True)
        else:
            self.grid(*self.clinic.rows("Queue"), dashboard=True)

    def listing(self):
        module=self.module
        appointment_view=module=="Upcoming Appointments"
        billing_view=module in ("Billing","Upcoming Billing")
        if billing_view:
            self.label(self.panel,"Appointments through today" if module=="Billing" else "Appointments from tomorrow")
            target="Upcoming Billing" if module=="Billing" else "Billing"
            self.button(self.bar(),target,lambda:self.open(target))
        search=appointment_view or billing_view or module in ("Patients","Follow-ups")
        dates=appointment_view or module in ("Follow-ups","Expenses")
        if search or dates:
            self.filters(dates,search)
        bar=self.bar()
        actions={
            "Patients":[("Register",self.patient),("Edit",lambda:self.patient(self.selected())),
                        ("Book appointment",lambda:self.visit(self.selected()[0])),("Excel template",self.patient_template),("Import Excel",self.import_patients)],
            "Billing":[("Mark payment received",self.payment),("Receipt PDF",self.receipt),("Issue bill for older visit",self.bill)],
            "Follow-ups":[("Schedule",lambda:self.visit(follow=True)),("Reschedule",self.reschedule)],
            "Expenses":[("Record expense",self.expense)],
            "Accounts":[("Add receptionist",self.account),("Edit access / reset",self.edit_account)],
        }
        if appointment_view:
            actions[module]=[("Book",self.visit),("Status",self.status),("Reschedule",self.reschedule),("Token PDF",self.token)]
        for index,(label,action) in enumerate(actions.get(module,[])):
            self.button(bar,label,action,index==0)
        if appointment_view or module=="Follow-ups":
            self.button(bar,"Delete appointment",self.delete_appointment)
        start,end=iso(self.start),iso(self.end)
        if module=="Upcoming Appointments":
            start=max(start,(date.today()+timedelta(days=1)).isoformat())
        columns,rows=self.clinic.rows("Appointments" if appointment_view else module,self.search,start,end,self.page)
        pagination=ttk.Frame(self.panel)
        pagination.pack(side="bottom",fill="x")
        if self.page:
            self.button(pagination,"Previous",lambda:self.paginate(-1))
        if len(rows)==100:
            self.button(pagination,"Next",lambda:self.paginate(1))
        ttk.Label(pagination,text=f"Page {self.page+1}  ·  {len(rows)} records").pack(side="left")
        self.grid(columns,rows)

    def paginate(self, delta):
        self.page+=delta
        self.render()

    def patient(self, row=None):
        fields=("Name","Mobile","Date of birth (DD-MM-YYYY)",("Gender",("","Female","Male","Other","Prefer not to say")),
                "Locality","City","Referral source","Privacy notice / processing basis")
        def save(*values):
            fields=list(values)
            fields[2]=iso(fields[2])
            return self.clinic.patient(fields,row[0] if row else None)
        self.form("Edit patient" if row else "Register patient",fields,save,tuple(show(value) for value in tuple(row)[1:]) if row else ())

    def patient_template(self):
        path=filedialog.asksaveasfilename(initialfile="Medical Use-Patient-Template.xlsx",defaultextension=".xlsx",
                                          filetypes=[("Excel workbook","*.xlsx")],parent=self.root)
        if not path:
            return
        workbook=Workbook()
        sheet=workbook.active
        sheet.title="Patients"
        sheet.append(PATIENT_HEADERS)
        sheet.freeze_panes="A2"
        from openpyxl.styles import Font, PatternFill
        for column,width in zip("ABCDEFGH",(29,20,20,16,21,21,24,39)):
            sheet.column_dimensions[column].width=width
        sheet.column_dimensions["B"].number_format="@"
        sheet.column_dimensions["C"].number_format="dd-mm-yyyy"
        for cell in sheet[1]:
            cell.font=Font(bold=True,color="FFFFFF")
            cell.fill=PatternFill("solid",fgColor="292929")
        help_sheet=workbook.create_sheet("Instructions")
        help_sheet.append(["Name is required. Leave unused fields blank."])
        help_sheet.append(["Enter dates as DD-MM-YYYY or regular Excel dates."])
        help_sheet.append(["Keep mobile numbers as text to preserve prefixes and leading zeros."])
        help_sheet.append(["Keep the Patients sheet and its column headers."])
        help_sheet.column_dimensions["A"].width=86
        workbook.save(path)

    def import_patients(self):
        path=filedialog.askopenfilename(filetypes=[("Excel workbook","*.xlsx")],parent=self.root)
        if not path:
            return
        workbook=load_workbook(path,read_only=True,data_only=False)
        try:
            if "Patients" not in workbook:
                raise ValueError("Use the Medical Use Excel template with its Patients sheet.")
            rows=workbook["Patients"].iter_rows()
            headings=tuple(cell.value for cell in next(rows,()))
            if headings[:len(PATIENT_HEADERS)]!=PATIENT_HEADERS:
                raise ValueError("Keep the original column headings from the Medical Use template.")
            entries=[]
            for number,row in enumerate(rows,2):
                cells=row[:len(PATIENT_HEADERS)]
                if all(cell.value is None or str(cell.value).strip()=="" for cell in cells):
                    continue
                if any(cell.data_type in ("f","e") for cell in cells):
                    raise ValueError(f"Excel row {number}: replace formulas or errors with values.")
                values=["" if cell.value is None else str(cell.value).strip() for cell in cells]
                birth=cells[2].value
                try:
                    values[2]=birth.date().isoformat() if isinstance(birth,datetime) else (
                        birth.isoformat() if isinstance(birth,date) else iso(values[2]))
                except ValueError as error:
                    raise ValueError(f"Excel row {number}: use DD-MM-YYYY for date of birth.") from error
                entries.append((number,values))
        finally:
            workbook.close()
        if entries and not msg.askyesno("Medical Use",f"Import {len(entries)} patient records?",parent=self.root):
            return
        self.clinic.import_patients(entries)
        self.render()
        msg.showinfo("Medical Use",f"Imported {len(entries)} patients.",parent=self.root)

    def visit(self, patient="", follow=False):
        categories=("New","Returning","Follow-up")
        category="Follow-up" if follow else "New"
        def choices(query):
            return tuple(f"{row[0]} | {row[1]} | {row[2]}" for row in self.clinic.rows("Patients",query)[1])
        def resolve(value):
            first=value.split(" | ",1)[0]
            if first.isdecimal():
                return int(first)
            matches=[row for row in self.clinic.rows("Patients",value)[1] if row[1].casefold()==value.casefold()]
            if len(matches)==1:
                return matches[0][0]
            raise ValueError("Enter the patient ID or select the matching name from the dropdown.")
        person=("Patient name or ID",choices)
        def book(record,day,slot,period,category,fee):
            time=datetime.strptime(f"{slot} {period}","%I:%M %p").strftime("%H:%M")
            self.clinic.visit(resolve(record),iso(day),time,"Booked",category,fee)
        initial=(patient,TODAY_LABEL(),"9:00","AM",category,"")
        self.form("Book appointment",(person,"Date (DD-MM-YYYY)","Time (H:MM)",("AM or PM",("AM","PM")),
                  ("Visit category",categories),"Appointment fee (INR)"),book,initial)

    def complete(self):
        record=self.selected()[0]
        def complete(remarks,days,fee):
            follow_up=self.clinic.complete_visit(record,remarks,days,fee)
            if follow_up:
                day,slot=follow_up
                msg.showinfo("Medical Use",f"Follow-up booked for {show(day)} at {clock(slot)}.",parent=self.root)
        self.form("Complete appointment",("Doctor remarks (optional)","Next visit in days (optional)",
                  "Follow-up fee in INR (blank uses this visit's fee)"),complete)

    def delete_appointment(self):
        record=self.selected()[0]
        if msg.askyesno("Delete appointment","Remove this appointment from the schedule and close any unpaid bill?",
                        parent=self.root):
            self.clinic.delete_appointment(record)
            self.render()

    def reschedule(self):
        record=self.selected()[0]
        row=self.selected()
        time,period=(clock(row["slot"]) or "9:00 AM").split()
        def reschedule(day,slot,period):
            time=datetime.strptime(f"{slot} {period}","%I:%M %p").strftime("%H:%M")
            self.clinic.reschedule(record,iso(day),time)
        self.form("Reschedule appointment",("New date (DD-MM-YYYY)","New time (H:MM)",("AM or PM",("AM","PM"))),
                  reschedule,(show(row["day"]),time,period))

    def set_status(self,status):
        self.clinic.visit_status(self.selected()[0],status)
        self.render()

    def status(self):
        record=self.selected()[0]
        choices=("Confirmed","Waiting","Unavailable","Cancelled","No-show")
        if self.role=="Doctor":
            choices+=("In Consultation",)
        self.form("Update visit",(("Status",choices),"Reason"),lambda target,reason:self.clinic.visit_status(record,target,reason))

    def bill(self):
        self.form("Issue patient bill",("Visit ID","Service","Amount (INR)"),
                  lambda visit,service,total:self.clinic.bill(int(visit),service,total),("","Consultation",""))

    def payment(self):
        row=self.selected()
        if row["due_paise"]<=0:
            raise ValueError("This bill has no outstanding balance.")
        self.form("Mark payment received",(("Payment mode",("Cash","UPI","Card","Bank transfer","Other")),"Amount (INR)","Reference"),
                  lambda mode,total,reference:self.clinic.payment(row[0],mode,total,reference),
                  ("Cash",f"{Decimal(row['due_paise'])/100:.2f}",""))

    def expense(self):
        self.form("Record expense",("Date (DD-MM-YYYY)","Category","Description","Amount (INR)",("Status",("Paid","Unpaid"))),
                  lambda day,category,description,total,status:self.clinic.expense(iso(day),category,description,total,status=="Paid"),(TODAY_LABEL(),))

    def account(self):
        self.form("Create receptionist account",("Username","Temporary passphrase"),self.clinic.new_user,secrets=(1,))

    def edit_account(self):
        row=self.selected()
        if row[2]!="Receptionist":
            raise ValueError("Select a receptionist account.")
        self.form("Receptionist access",(("Access",("Active","Inactive")),"New temporary passphrase (optional)"),
                  lambda status,password:self.clinic.account(row[0],status=="Active",password),
                  ("Active" if row[3] else "Inactive",""),secrets=(1,))

    def settings(self):
        fields=("Clinic name","Address","Doctor name","Registration number")
        profile=self.clinic.profile()
        self.button(self.bar(),"Edit clinic profile",lambda:self.form("Clinic profile",fields,
                    lambda *values:self.clinic.set_settings(dict(zip(fields,values))),[profile.get(key,"") for key in fields]))
        for key in fields:
            self.label(self.panel,f"{key}  ·  {profile.get(key) or 'Not set'}")

    def backups(self):
        self.label(self.panel,"Keep the encrypted backup and its recovery passphrase in separate places.")
        bar=self.bar()
        self.button(bar,"Create encrypted backup",self.backup,True)
        self.button(bar,"Restore encrypted backup",self.restore)

    def backup(self):
        path=filedialog.asksaveasfilename(defaultextension=".clinicbackup",filetypes=[("Encrypted backup","*.clinicbackup")],
                                           initialfile=f"Medical Use-{TODAY()}.clinicbackup",parent=self.root)
        if path:
            self.form("Create backup",("Current Doctor password","Recovery passphrase"),
                      lambda password,recovery:self.clinic.backup(Path(path),password,recovery),secrets=(0,1))

    def restore(self,first=False):
        path=filedialog.askopenfilename(filetypes=[("Encrypted backup","*.clinicbackup")],parent=self.root)
        if not path or not msg.askyesno("Medical Use","Restore this backup and replace the active clinic data?",parent=self.root):
            return
        def save(password,recovery):
            self.clinic.restore(Path(path),password,recovery)
            self.root.after_idle(self.login)
        if first:
            self.form("Restore backup",("Recovery passphrase",),lambda recovery:save("",recovery),secrets=(0,),refresh=False)
        else:
            self.form("Restore backup",("Current Doctor password","Recovery passphrase"),save,secrets=(0,1),refresh=False)

    def token(self):
        row=self.selected()
        if row["token"] is None:
            raise ValueError("This appointment has no token number.")
        self.pdf(f"Appointment token {token_label(row['day'],row['token'])}",
                 [f"Patient: {row['name']}",f"Date: {show(row['day'])}",f"Time: {clock(row['slot'])}"])

    def receipt(self):
        bill=self.selected()[0]
        _,rows=self.clinic.rows("Payments",start=bill)
        if not rows:
            raise ValueError("No payments have been recorded for this bill.")
        options={f"RC-{row[0]:06d} · {show(row[3])} · {rupees(row[5])}":row for row in rows}
        def export(selected):
            record,bill,patient,paid,mode,total,reference=options[selected]
            self.pdf(f"Receipt RC-{record:06d}",[f"Bill: BL-{bill:06d}",f"Patient: {patient}",f"Date: {show(paid)}",
                     f"Payment mode: {mode}",f"Amount: INR {Decimal(total)/100:.2f}",f"Reference: {reference or ''}"])
        self.form("Select receipt",(("Receipt",tuple(options)),),export,refresh=False)

    def confidential(self):
        return msg.askyesno("Medical Use","The exported copy is saved without Medical Use encryption. Continue?",parent=self.dialog or self.root)

    def pdf(self,title,lines):
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.utils import simpleSplit
        if not self.confidential():
            return
        path=filedialog.asksaveasfilename(defaultextension=".pdf",filetypes=[("PDF","*.pdf")],parent=self.dialog or self.root)
        if not path:
            return
        profile=self.clinic.profile()
        page=canvas.Canvas(path,pagesize=A4)
        page.setTitle(title)
        page.setFillColor(TEXT)
        page.setFont("Helvetica-Bold",20)
        page.drawString(42,790,profile.get("Clinic name") or "Medical Use")
        page.setFont("Helvetica",10)
        page.drawString(42,770,profile.get("Address",""))
        page.drawString(42,752,"   ".join(filter(None,[profile.get("Doctor name"),profile.get("Registration number")])))
        page.setFont("Helvetica-Bold",14)
        page.drawString(42,718,title)
        page.setFont("Helvetica",11)
        y=692
        for line in lines:
            for wrapped in simpleSplit(line or " ","Helvetica",11,510):
                if y<45:
                    page.showPage()
                    page.setFont("Helvetica",11)
                    y=790
                page.drawString(42,y,wrapped)
                y-=17
        page.save()
        self.clinic.export_event(title.split()[0])

    def reports(self):
        self.filters(True,True)
        bar=self.bar()
        for module in ("Patients","Appointments","Follow-ups"):
            label="Upcoming appointments" if module=="Appointments" else module
            self.button(bar,label+" Excel",lambda name=module:self.xlsx(name))
        if self.role=="Doctor":
            self.button(bar,"Expenses Excel",lambda:self.xlsx("Expenses"))

    def xlsx(self,module):
        if not self.confidential():
            return
        path=filedialog.asksaveasfilename(defaultextension=".xlsx",filetypes=[("Excel","*.xlsx")],parent=self.root)
        if not path:
            return
        workbook=Workbook(write_only=True)
        sheet=workbook.create_sheet(module)
        page=0
        while True:
            columns,rows=self.clinic.rows(module,self.search,iso(self.start),iso(self.end),page)
            if not page:
                sheet.append(columns)
            for row in rows:
                values=[table_value(key,value,row) for key,value in zip(columns,row)]
                sheet.append([("'" + value) if isinstance(value,str) and value.startswith(("=","+","-","@")) else value for value in values])
            if len(rows)<100:
                break
            page+=1
        workbook.save(path)
        self.clinic.export_event(module + " Excel")

    def analytics(self):
        self.filters(True,False)
        records=self.clinic.analytics(iso(self.start),iso(self.end))
        visits=[row for row in records if row["arrival"]]
        booked=[row for row in records if row["source"]=="Booked"]
        minutes=[(datetime.fromisoformat(row["started"])-datetime.fromisoformat(row["arrival"])).total_seconds()/60
                 for row in visits if row["started"]]
        self.cards([("Checked-in visits",len(visits)),("Unique checked-in patients",len({row["patient"] for row in visits})),
                    ("Booked appointments",len(booked)),("Completed",sum(row["status"]=="Completed" for row in visits)),
                    ("Booked no-show rate",f"{sum(row['status']=='No-show' for row in booked)/len(booked):.0%}" if booked else "—"),
                    ("Returning / follow-up visits",sum(row["category"]!="New" for row in visits)),
                    ("Average recorded wait",f"{sum(minutes)/len(minutes):.0f} min" if minutes else "—")])
        notebook=ttk.Notebook(self.panel)
        notebook.pack(fill="both",expand=True)
        for title,key in (("Visit source","source"),("Patient category","category"),("Referral","referral"),("City","city")):
            frame=ttk.Frame(notebook)
            notebook.add(frame,text=title)
            self.chart(frame,Counter(row[key] or "Not recorded" for row in visits))
        frame=ttk.Frame(notebook)
        notebook.add(frame,text="Traffic heatmap")
        self.heatmap(frame,visits)

    def chart(self,parent,values):
        surface=tk.Canvas(parent,bg="white",highlightthickness=0)
        surface.pack(fill="both",expand=True)
        def draw(event):
            surface.delete("all")
            if not values:
                surface.create_text(13,14,text="No records for this period",anchor="nw",fill=TEXT)
                return
            for index,(label,value) in enumerate(values.most_common(min(12,max(1,event.height//29)))):
                y=12+index*29
                end=145+max(10,event.width-268)*value/max(values.values())
                surface.create_text(12,y+9,text=label,anchor="w",fill=TEXT)
                surface.create_rectangle(145,y,end,y+18,fill=DARK_GREY,width=0)
                surface.create_text(end+8,y+9,text=str(value),anchor="w",fill=TEXT)
        surface.bind("<Configure>",draw)

    def heatmap(self,parent,visits):
        counts=Counter((datetime.fromisoformat(row["arrival"]).weekday(),int(row["arrival"][11:13])) for row in visits)
        surface=tk.Canvas(parent,bg="white",highlightthickness=0)
        surface.pack(fill="both",expand=True)
        info=tk.StringVar(value="Hover over a cell to see checked-in traffic.")
        ttk.Label(parent,textvariable=info).pack(anchor="w",pady=5)
        def draw(event):
            surface.delete("all")
            width=max(12,(event.width-58)//24)
            peak=max(counts.values(),default=1)
            for day,label in enumerate(("Mon","Tue","Wed","Thu","Fri","Sat","Sun")):
                y=24+day*24
                surface.create_text(8,y+9,text=label,anchor="w",fill=TEXT)
                for hour in range(24):
                    x=49+hour*width
                    value=counts[day,hour]
                    fraction=value/peak
                    shade=int(242-150*fraction)
                    colour=f"#{shade:02x}{shade:02x}{shade:02x}"
                    object_id=surface.create_rectangle(x,y,x+width-2,y+20,fill=colour,outline="")
                    if not day and hour%2==0:
                        surface.create_text(x,12,text=f"{hour:02d}",anchor="w",fill=TEXT,font=("Segoe UI",8))
                    surface.tag_bind(object_id,"<Enter>",lambda _,l=label,h=hour,c=value:info.set(f"{l} {h:02d}:00  ·  {c} checked-in visits"))
        surface.bind("<Configure>",draw)


def main():
    root=tk.Tk()
    root.withdraw()
    smoke=len(sys.argv)==3 and sys.argv[1]=="--smoke"
    directory=Path(sys.argv[2]) if smoke else Path(os.environ["LOCALAPPDATA"])/"ClinicOne"
    def get_storage_passphrase():
        if smoke:
            return os.urandom(32).hex()
        text = "Enter your local storage passphrase." if (directory/"key.dat").exists() else (
            "Windows key protection is unavailable. Create a local storage passphrase "
            "of at least 14 characters. Medical Use will require it at startup.")
        return simpledialog.askstring("Medical Use secure storage",text,show="•",parent=root)
    try:
        clinic=Clinic(directory,get_storage_passphrase)
    except Exception:
        if smoke:
            raise
        msg.showerror("Medical Use","The encrypted data could not be unlocked. Check the storage passphrase or restore from an encrypted backup on a fresh installation.",parent=root)
        return
    app=Window(root,clinic)
    root.deiconify()
    if smoke:
        root.update()
        (directory/"startup-ok").write_text("Medical Use GUI initialised",encoding="utf-8")
        root.destroy()
    else:
        root.mainloop()



if __name__=="__main__":
    main()





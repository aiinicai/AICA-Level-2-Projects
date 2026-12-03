from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtGui import QColor, QPainter, QPen, QFont
from PySide6.QtWidgets import (QLabel,QPushButton,QFrame,QVBoxLayout,QHBoxLayout,QTableWidget,QTableWidgetItem,QAbstractItemView,QHeaderView,QLineEdit,QWidget,QToolTip,QSizePolicy,QProgressBar)
from .store import indian_number

def label(text='',name=None,wrap=False):
    w=QLabel(str(text)); w.setTextFormat(Qt.TextFormat.PlainText); w.setWordWrap(wrap)
    if name:w.setObjectName(name)
    return w

def button(text,fn=None,style=None):
    w=QPushButton(text)
    if style:w.setObjectName(style)
    if fn:w.clicked.connect(lambda checked=False:fn())
    return w

def card(title=None,sub=None):
    w=QFrame();w.setObjectName('Card');layout=QVBoxLayout(w);layout.setContentsMargins(17,15,17,15);layout.setSpacing(10)
    if title:layout.addWidget(label(title,'SectionTitle',True))
    if sub:layout.addWidget(label(sub,'Muted',True))
    return w,layout

def heading(layout,eyebrow,title,desc,actions=()):
    line=QHBoxLayout(); left=QVBoxLayout();left.setSpacing(5);left.addWidget(label(eyebrow.upper(),'Eyebrow'));left.addWidget(label(title,'PageTitle',True));left.addWidget(label(desc,'Muted',True));line.addLayout(left,1)
    for w in actions:line.addWidget(w,0,Qt.AlignmentFlag.AlignVCenter)
    layout.addLayout(line)

def kpi(title,value,hint,progress=None):
    w,l=card();l.addWidget(label(title.upper(),'Muted',True));l.addWidget(label(value,'Metric',True));l.addWidget(label(hint,'Muted',True));l.addStretch()
    if progress is not None:
        p=QProgressBar();p.setRange(0,100);p.setValue(progress);p.setTextVisible(False);l.addWidget(p)
    return w

class Table(QWidget):
    def __init__(self,headers,rows,keys=None,search=True):
        super().__init__(); self.table=QTableWidget(len(rows),len(headers)); t=self.table
        l=QVBoxLayout(self);l.setContentsMargins(0,0,0,0);l.setSpacing(8)
        if search:
            self.filter=QLineEdit();self.filter.setPlaceholderText('Search all columns…');self.filter.textChanged.connect(self.apply_filter);l.addWidget(self.filter)
        t.setHorizontalHeaderLabels(headers);t.verticalHeader().hide();t.setAlternatingRowColors(True);t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers);t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows);t.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection);t.setWordWrap(False)
        t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive);t.horizontalHeader().setDefaultSectionSize(135);t.horizontalHeader().setStretchLastSection(True);t.verticalHeader().setDefaultSectionSize(37)
        for i,r in enumerate(rows):
            for j,v in enumerate(r):
                item=QTableWidgetItem();item.setData(Qt.ItemDataRole.DisplayRole,v if isinstance(v,(int,float)) else str(v or ''))
                if keys is not None:item.setData(Qt.ItemDataRole.UserRole,keys[i])
                t.setItem(i,j,item)
        t.resizeColumnsToContents()
        for j in range(len(headers)):t.setColumnWidth(j,max(86,min(340,t.columnWidth(j)+10)))
        t.setSortingEnabled(True);t.setMinimumHeight(min(440,max(155,60+len(rows)*38))); l.addWidget(t)
        t.horizontalHeader().sortIndicatorChanged.connect(lambda *_: self.apply_filter(self.filter.text()) if search else None)
    def apply_filter(self,value):
        t=self.table;needle=value.casefold().strip()
        for i in range(t.rowCount()):t.setRowHidden(i,not any(needle in t.item(i,j).text().casefold() for j in range(t.columnCount()) if t.item(i,j)))
    def selected_key(self):
        items=self.table.selectedItems()
        return items[0].data(Qt.ItemDataRole.UserRole) if items else None

class BarChart(QWidget):
    """Native, local chart. Hover for values; no web engine or chart service."""
    colors=['#24476f','#168c91','#d5ad59','#6a6f9d']
    def __init__(self,groups,series,unit='',stacked=False):
        super().__init__();self.groups=groups;self.series=series;self.unit=unit;self.stacked=stacked;self.rects=[];self.setMouseTracking(True);self.setMinimumHeight(245);self.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Expanding)
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing);w,h=self.width(),self.height();self.rects=[]
        left,top,right,bottom=51,14,w-15,h-56; width=max(1,right-left);height=max(1,bottom-top)
        values=[sum(max(0,v or 0) for v in vals) if self.stacked else max([v or 0 for v in vals]+[0]) for _,vals in self.groups]; mx=max(values+[1]);mx=mx*1.12
        p.setFont(QFont('Segoe UI',9));p.setPen(QColor('#dfe7ef'))
        for i in range(5):
            y=bottom-height*i/4;p.setPen(QPen(QColor('#e3e9ef'),1));p.drawLine(QPointF(left,y),QPointF(right,y));p.setPen(QColor('#65778d'));p.drawText(QRectF(0,y-10,left-6,20),Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter,f'{mx*i/4:,.0f}')
        n=max(1,len(self.groups));span=width/n
        for i,(name,vals) in enumerate(self.groups):
            x=left+i*span;count=max(1,len(vals));bw=max(1,min(46,span*.72/(1 if self.stacked else count)));base=bottom
            for j,v in enumerate(vals):
                if v is None or v<=0:continue
                bh=v/mx*height;xx=x+(span-bw*(1 if self.stacked else count))/2+(0 if self.stacked else j*bw);yy=base-bh if self.stacked else bottom-bh
                rect=QRectF(xx,yy,max(1,bw-2),bh);p.setPen(Qt.PenStyle.NoPen);p.setBrush(QColor(self.colors[j%len(self.colors)]));p.drawRoundedRect(rect,3,3);self.rects.append((rect,f'{name} · {self.series[j]}: {v:,.2f}'.rstrip('0').rstrip('.')+' '+self.unit));base-=bh if self.stacked else 0
            if n<=16 or i%max(1,n//12)==0:
                p.setPen(QColor('#53667c'));p.drawText(QRectF(x,bottom+5,span,20),Qt.AlignmentFlag.AlignCenter,name[:16])
        x=left; y=h-22
        for j,s in enumerate(self.series):
            p.setPen(Qt.PenStyle.NoPen);p.setBrush(QColor(self.colors[j%len(self.colors)]));p.drawRoundedRect(QRectF(x,y,10,10),2,2);p.setPen(QColor('#53667c'));p.drawText(QPointF(x+15,y+10),s);x+=p.fontMetrics().horizontalAdvance(s)+30
        p.end()
    def mouseMoveEvent(self,event):
        for r,t in self.rects:
            if r.contains(event.position()):QToolTip.showText(event.globalPosition().toPoint(),t,self);return
        QToolTip.hideText()

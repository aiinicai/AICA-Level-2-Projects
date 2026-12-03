from PySide6.QtCore import Qt
from pathlib import Path
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QWidget,QMainWindow,QHBoxLayout,QVBoxLayout,QFrame,QScrollArea,QLineEdit,QMessageBox,QStackedWidget,QPushButton,QApplication,QDialog,QPlainTextEdit,QComboBox,QInputDialog)
from .theme import light_surface
from .widgets import label,button,card
from .pages import NAV,TITLES,PAGES,Pending
from .stage3_pages import STAGE3
from .stage4_pages import STAGE4
from .focused_pages import FOCUSED_PAGES
from .professional import CREATOR
from .single_reviewer import LocalSession
PAGES.update(STAGE3);PAGES.update(STAGE4);PAGES.update(FOCUSED_PAGES)

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__();self.setWindowTitle('PeerLens Assurance | Version 1.3.7 — Single Reviewer Edition');self.setMinimumSize(1000,660);self.resize(1440,900)
        self.auth=LocalSession();self.store=self.auth.new_workspace();self.professional_mode=True;self.project_path=None;self.current=None;self.page=None;self.logged_in=True;self.collapsed=False
        self.root=QStackedWidget();light_surface(self.root,'MainStack');self.setCentralWidget(self.root);self.statusBar().showMessage('Local processing • Single reviewer • Application login disabled')
        self.setup_help();self.build_workspace();self.navigate('dashboard',force=True)
    def setup_help(self):
        menu=self.menuBar().addMenu('Help')
        menu.addAction('Local user guide',self.show_guide)
        menu.addAction('About PeerLens Assurance',self.show_about)
    def show_about(self):
        QMessageBox.information(self,'About PeerLens Assurance','PeerLens Assurance 1.3.7 – Single Reviewer Edition\nCreated by: CA SIDDHI PAREKH\nPrecision in Selection. Privacy in Processing.\n\nRule-based local processing. Direct dashboard launch, no application login. Encrypted local assignments. Independent validation required before live use. No ICAI endorsement or legal certification.')
    def show_guide(self):
        dialog=QDialog(self);dialog.setWindowTitle('PeerLens | Local user guide');dialog.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint,True);dialog.setSizeGripEnabled(True);dialog.resize(780,580)
        layout=QVBoxLayout(dialog);view=QPlainTextEdit();view.setReadOnly(True)
        try:view.setPlainText((Path(__file__).resolve().parent.parent/'resources'/'quick_guide.txt').read_text(encoding='utf-8'))
        except OSError:view.setPlainText('Local guide missing. Consult the supplied user manual.')
        layout.addWidget(view,1);layout.addWidget(button('Close',dialog.accept,'Secondary'));dialog.exec()
    def build_workspace(self):
        self.workspace=QWidget();self.workspace.setObjectName('Workspace');outer=QHBoxLayout(self.workspace);outer.setContentsMargins(0,0,0,0);outer.setSpacing(0)
        self.sidebar=QFrame();self.sidebar.setObjectName('Sidebar');self.sidebar.setFixedWidth(245);side=QVBoxLayout(self.sidebar);side.setContentsMargins(12,14,12,12);side.setSpacing(5)
        self.brand=label('◉  PEERLENS','Brand');side.addWidget(self.brand);self.subbrand=label('ASSURANCE ANALYTICS');self.subbrand.setStyleSheet('font-size:10px; letter-spacing:1px;');side.addWidget(self.subbrand);self.credit=label(CREATOR,wrap=True);self.credit.setStyleSheet('color:#D8B66B;font-size:11px;');side.addWidget(self.credit);side.addSpacing(12)
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff);scroll.setStyleSheet('QScrollArea {background:#132642;} QScrollBar:vertical {background:#132642;width:7px;} QScrollBar::handle:vertical {background:#425c7b;}');nav=QWidget();nav.setObjectName('NavBody');nl=QVBoxLayout(nav);nl.setContentsMargins(0,0,0,0);nl.setSpacing(2);self.nav_buttons={};self.group_labels=[]
        for group,items in NAV:
            l=label(group.upper(),'NavGroup');nl.addWidget(l);self.group_labels.append(l)
            for key,title,icon in items:
                btn=button(f'{icon}   {title}',lambda k=key:self.navigate(k));btn.setCheckable(True);btn.setToolTip(title);nl.addWidget(btn);self.nav_buttons[key]=(btn,title,icon)
        nl.addStretch(1);scroll.setWidget(nav);side.addWidget(scroll,1);self.secure=label('●  Local workspace\n    '+'Professional workspace',wrap=True);self.secure.setStyleSheet('color:#79d0b3; padding:8px;');side.addWidget(self.secure);self.collapse=button('‹  Collapse sidebar',self.toggle_sidebar);side.addWidget(self.collapse);outer.addWidget(self.sidebar)
        right=light_surface(QWidget(),'RightWorkspace');r=QVBoxLayout(right);r.setContentsMargins(0,0,0,0);r.setSpacing(0);top=QFrame();top.setObjectName('TopBar');t=QHBoxLayout(top);t.setContentsMargins(22,12,20,12);t.setSpacing(10);titles=QVBoxLayout();titles.setSpacing(3);self.firm=label('','Eyebrow',True);self.breadcrumb=label('Dashboard');titles.addWidget(self.firm);titles.addWidget(self.breadcrumb);t.addLayout(titles,1);t.addWidget(label('●  Local mode','TealPill'));t.addWidget(label('Reviewer: '+self.auth.record()['user'],'GoldPill',True));locked=button('Release status',self.locked,'Secondary');t.addWidget(locked);t.addWidget(button('Exit',self.close,'Secondary'));r.addWidget(top)
        r.addWidget(label('CONFIDENTIAL • Verify applicable ICAI criteria independently. Save or back up your assignment before closing.','DemoBanner',True));self.page_scroll=QScrollArea();self.page_scroll.setObjectName('PageScroll');self.page_scroll.setWidgetResizable(True);light_surface(self.page_scroll.viewport(),'PageViewport');r.addWidget(self.page_scroll,1);outer.addWidget(right,1);self.root.addWidget(self.workspace);self.root.setCurrentWidget(self.workspace);self.collapsed=False
    def toggle_sidebar(self):
        self.collapsed=not self.collapsed;self.sidebar.setFixedWidth(66 if self.collapsed else 245);self.brand.setText('◉' if self.collapsed else '◉  PEERLENS');self.subbrand.setVisible(not self.collapsed);self.credit.setVisible(not self.collapsed);self.secure.setVisible(not self.collapsed)
        for l in self.group_labels:l.setVisible(not self.collapsed)
        for btn,title,icon in self.nav_buttons.values():btn.setText(icon if self.collapsed else f'{icon}   {title}')
        self.collapse.setText('›' if self.collapsed else '‹  Collapse sidebar')
    def locked(self):QMessageBox.information(self,'Professional release status','Professional Edition. Independent regulatory, parser, Windows and security validation must be completed before live data use. No ICAI endorsement.')
    def navigate(self,key,force=False):
        if not self.logged_in:return False
        if self.page is not None and not force and not self.page.leave_ok():
            for k,(b,_,_) in self.nav_buttons.items():b.setChecked(k==self.current)
            return False
        if key not in TITLES:return False
        page=PAGES[key](self) if key in PAGES else Pending(self,key)
        old=self.page_scroll.takeWidget()
        if old:old.deleteLater()
        self.page=page;self.current=key;self.page_scroll.setWidget(page);self.page_scroll.verticalScrollBar().setValue(0)
        self.firm.setText(self.store.project()['pu_name'].upper());self.breadcrumb.setText(TITLES[key]);
        for k,(b,_,_) in self.nav_buttons.items():b.setChecked(k==key)
        return True
    def closeEvent(self,event):
        if self.store is not None:
            answer=QMessageBox.question(self,'Exit PeerLens Assurance','Close the application? Unsaved session changes will be discarded. Save encrypted projects first via Security & Privacy.',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)
            if answer!=QMessageBox.StandardButton.Yes:event.ignore();return
            self.store.db.close();self.store=None
        event.accept()

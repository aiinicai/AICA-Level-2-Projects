"""Windows GUI acceptance script, uses fabricated data only."""
import sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication,QWidget,QDialog,QMessageBox
from PySide6.QtCore import Qt
from peerlens.theme import apply_theme
from peerlens.shell import MainWindow
from peerlens.pages import TITLES
from peerlens.stage3_pages import MappingDialog
app=QApplication([]);apply_theme(app)
with tempfile.TemporaryDirectory() as td:
    w=MainWindow();w.show();app.processEvents();assert w.logged_in and w.current=='dashboard';assert w.store.partners()==[];assert w.store.engine.rows==[];assert not hasattr(w,'login')
    for k in TITLES:assert w.navigate(k,force=True);app.processEvents();print('PASS navigation:',k)
    for i in range(7):w.store.partner_save(dict(name=f'Fabricated partner {i}',membership_no=f'000{i:03}',role='Partner',branch_id='B1',joined_on='2020-04-01',left_on=None,assurance_status='yes'))
    assert w.navigate('partners',force=True);assert w.page.table.table.rowCount()==7
    w.navigate('import',force=True);md=MappingDialog(w.page,'Fabricated mapping test',[['UDIN','Client Name','Signing Date','Document Description','Extra '+('long header '*50)],['00000000QA00000001','Fabricated client','15-07-2022','Tax Audit','']],w.store.engine);assert md.h.value()==1 and md.h.minimum()==md.h.maximum()==1;assert md.widgets['udin'].currentData()==0;assert md.widgets['client'].currentData()==1;md.resize(480,320);md.show();app.processEvents();assert md.confirm_button.isVisible();assert md.rect().contains(md.confirm_button.geometry());assert md.scroll.verticalScrollBar().maximum()>0;assert md.windowFlags() & Qt.WindowType.WindowMaximizeButtonHint;md.p.setCurrentIndex(1);md.b.setCurrentIndex(1);md.confirm_button.click();assert md.result()==QDialog.DialogCode.Accepted;md.deleteLater()
    w.navigate('security',force=True);app.processEvents();assert not hasattr(w.page,'user_table');assert not hasattr(w,'login')
    w.store.db.close();w.store=None;w.hide()
print('PASS direct dashboard launch, all pages, mapping and large partner master.')

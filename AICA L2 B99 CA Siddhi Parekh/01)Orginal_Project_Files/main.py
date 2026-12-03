"""PeerLens Assurance 1.3.7 – Single Reviewer Edition."""
import sys
from pathlib import Path

def main():
    try:
        from PySide6.QtWidgets import QApplication, QSplashScreen, QMessageBox
        from PySide6.QtGui import QIcon,QPixmap,QPainter,QColor,QFont
        from PySide6.QtCore import Qt, QLockFile
        from peerlens.shell import MainWindow
        from peerlens.theme import apply_theme
    except ImportError as exc:
        print('Missing dependency. Run install_dependencies.bat before launching.');print(exc);return 1
    app=QApplication(sys.argv)
    app.setApplicationName('PeerLens Assurance');app.setApplicationVersion('1.3.7');apply_theme(app)
    from peerlens.single_reviewer import data_root
    data_root().mkdir(parents=True,exist_ok=True)
    lock=QLockFile(str(data_root()/'application.lock'))
    if not lock.tryLock(0):
        QMessageBox.warning(None,'PeerLens Assurance','PeerLens is already open in this Windows user profile. Close it before opening another instance.');return 1
    resources=Path(__file__).resolve().parent/'resources'
    app.setWindowIcon(QIcon(str(resources/'PeerLens.ico')))
    pix=QPixmap(720,360);pix.fill(QColor('#142D4F'));paint=QPainter(pix)
    paint.setRenderHint(QPainter.RenderHint.Antialiasing)
    logo=QPixmap(str(resources/'PeerLens.png')).scaled(108,108,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation)
    paint.drawPixmap(306,22,logo);paint.setPen(QColor('#FFFFFF'));paint.setFont(QFont('Georgia',30,QFont.Weight.Bold))
    paint.drawText(0,145,720,60,Qt.AlignmentFlag.AlignCenter,'PEERLENS ASSURANCE')
    paint.setFont(QFont('Segoe UI',13));paint.setPen(QColor('#D8B66B'))
    paint.drawText(0,210,720,40,Qt.AlignmentFlag.AlignCenter,'Precision in Selection. Privacy in Processing.')
    paint.setPen(QColor('#DCE5F1'));paint.drawText(0,260,720,32,Qt.AlignmentFlag.AlignCenter,'Version 1.3.7 | Single Reviewer Edition')
    paint.drawText(0,302,720,32,Qt.AlignmentFlag.AlignCenter,'Created by: CA SIDDHI PAREKH')
    paint.end();splash=QSplashScreen(pix);splash.show();app.processEvents()
    win=MainWindow();win.showMaximized();splash.finish(win);return app.exec()

if __name__=='__main__':sys.exit(main())

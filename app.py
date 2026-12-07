import os, sys, tempfile, functools, math
from collections import OrderedDict
from PySide6.QtCore import Qt, QRectF, QSize, QPointF, QTimer, QUrl
from PySide6.QtGui import QAction, QImage, QPixmap, QPainter, QColor, QPen, QFont, QFontDatabase, QIcon, QDesktopServices
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QFileDialog,QMessageBox,QInputDialog,QScrollArea,QListWidget,QSplitter,QToolBar,QComboBox,QSpinBox,QLineEdit,QAbstractItemView,QMenu,QToolButton,QSizePolicy)
from PySide6.QtPrintSupport import QPrinter,QPrintDialog
import pymupdf as pdf
from version import APP_VERSION
from updater import Updater
from update_core import resource_path

def guarded(fn):
    @functools.wraps(fn)
    def call(self,*a,**kw):
        try: return fn(self,*a,**kw)
        except Exception as e: QMessageBox.warning(self,'Vorgang fehlgeschlagen',str(e))
    return call

STYLE='''
QMainWindow,QWidget#sidebar{background:#fafbfc;color:#243246}
QToolBar{background:#fff;spacing:3px;padding:3px 7px;border:0;border-bottom:1px solid #e5e9ee}
QToolButton{padding:4px 7px;border:0;border-radius:5px;color:#344256;background:transparent}
QToolButton:hover,QPushButton:hover{background:#edf2f7}
QPushButton{padding:6px 9px;text-align:left;border:0;border-radius:5px;background:transparent;color:#475569}
QListWidget{border:0;background:transparent;color:#536175;outline:0;font-size:12px}
QListWidget::item{padding:7px 10px;margin:2px 0;border-radius:5px}
QListWidget::item:selected{background:#e0eeff;color:#185caa}
QListWidget::item:hover{background:#edf2f7}
QScrollArea{background:#e8edf2;border:0}
QStatusBar{background:#fafbfc;color:#778396;border-top:1px solid #e5e9ee;font-size:11px}
QComboBox,QLineEdit,QSpinBox{padding:4px 7px;border:1px solid #e4e9ef;border-radius:5px;color:#344256;background:#fff}
QComboBox::drop-down,QSpinBox::up-button,QSpinBox::down-button{border:0;width:15px}
QSplitter::handle{background:#e5e9ee;width:1px}
QScrollBar:vertical{background:transparent;width:9px;margin:2px}
QScrollBar::handle:vertical{background:#bcc7d2;border-radius:3px;min-height:30px}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0}
QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical{background:transparent}
QMenu{background:white;color:#344256;border:1px solid #e4e9ef;padding:5px}
QMenu::item{padding:6px 22px} QMenu::item:selected{background:#e0eeff}
'''

class Canvas(QWidget):
    def __init__(self,win):
        super().__init__(); self.win=win; self.start=None; self.end=None;self.rects=[];self.cache=OrderedDict();self.hits={};self.edit_page=None;self.cache_bytes=0;self.raster_ratio=None
    def clear_cache(self):
        self.cache.clear();self.cache_bytes=0
    def layout_pages(self):
        self.clear_cache();self.hits={};self.rects=[]
        if not self.win.doc:self.resize(720,650);self.update();return
        sizes=[p.rect for p in self.win.doc];width=max(r.width for r in sizes)*self.win.zoom+48;y=24
        for r in sizes:
            w,h=r.width*self.win.zoom,r.height*self.win.zoom
            self.rects.append(QRectF((width-w)/2,y,w,h));y+=h+20
        self.resize(int(width+1),int(y+4));self.update()
    def page_at(self,point):
        return next((i for i,r in enumerate(self.rects) if r.contains(point)),None)
    def mousePressEvent(self,e):
        if self.win.doc and e.button()==Qt.LeftButton:
            self.edit_page=self.page_at(e.position())
            if self.edit_page is None:return
            self.win.activate(self.edit_page)
            if self.win.mode.currentIndex()==0:return
            self.start=e.position(); self.end=self.start; self.update()
    def mouseMoveEvent(self,e):
        if self.start is not None: self.end=e.position(); self.update()
    def mouseReleaseEvent(self,e):
        if self.start is not None:
            a,b=self.start,e.position(); self.start=None; self.end=None
            r=self.rects[self.edit_page];b=QPointF(max(r.left(),min(r.right(),b.x())),max(r.top(),min(r.bottom(),b.y())))
            self.win.activate(self.edit_page);self.win.edit_area(a-r.topLeft(),b-r.topLeft()); self.update()
    def paintEvent(self,e):
        p=QPainter(self);p.fillRect(e.rect(),QColor('#e8edf2'))
        p.setRenderHint(QPainter.SmoothPixmapTransform,True)
        # Render above the screen's physical density, including fractional
        # Windows scaling. Tiles keep high zoom levels from allocating a
        # full-page bitmap with hundreds of millions of pixels.
        ratio=max(1.0,self.devicePixelRatioF())*1.5
        if self.raster_ratio!=ratio:self.clear_cache();self.raster_ratio=ratio
        if not self.win.doc:
            p.setPen(QColor('#758399'));p.drawText(self.rect(),Qt.AlignCenter,'PDF öffnen oder hierher ziehen\n\nLokal lesen, bearbeiten und zusammenfügen');return
        for i,r in enumerate(self.rects):
            if not r.intersects(QRectF(e.rect())):continue
            p.fillRect(r.translated(0,2).adjusted(-1,-1,1,1),QColor('#d6dde5'));p.fillRect(r,Qt.white)
            visible=r.intersected(QRectF(e.rect()));tile_size=384
            left=max(0,int((visible.left()-r.left())//tile_size));right=int((visible.right()-r.left())//tile_size)
            top=max(0,int((visible.top()-r.top())//tile_size));bottom=int((visible.bottom()-r.top())//tile_size)
            p.save();p.setClipRect(r)
            for row in range(top,bottom+1):
                for col in range(left,right+1):
                    key=(i,col,row)
                    if key not in self.cache:
                        x,y=col*tile_size,row*tile_size
                        clip=pdf.Rect(x/self.win.zoom,y/self.win.zoom,min(x+tile_size,r.width())/self.win.zoom,min(y+tile_size,r.height())/self.win.zoom)
                        if clip.is_empty:continue
                        raster=self.win.doc[i].get_pixmap(matrix=pdf.Matrix(self.win.zoom*ratio,self.win.zoom*ratio),clip=clip,alpha=False)
                        im=QImage(raster.samples,raster.width,raster.height,raster.stride,QImage.Format_RGB888).copy()
                        pix=QPixmap.fromImage(im);pix.setDevicePixelRatio(ratio)
                        cost=pix.width()*pix.height()*4
                        while self.cache and self.cache_bytes+cost>64*1024*1024:
                            _,(_,_,old_cost)=self.cache.popitem(last=False);self.cache_bytes-=old_cost
                        self.cache[key]=(pix,QPointF(raster.x/ratio,raster.y/ratio),cost);self.cache_bytes+=cost
                    self.cache.move_to_end(key);pix,offset,_=self.cache[key];p.drawPixmap(r.topLeft()+offset,pix)
            p.restore()
            for hit in self.hits.get(i,[]):
                hit=hit*self.win.doc[i].rotation_matrix
                p.fillRect(QRectF(r.x()+hit.x0*self.win.zoom,r.y()+hit.y0*self.win.zoom,hit.width*self.win.zoom,hit.height*self.win.zoom),QColor(255,195,30,100))
        if self.start is not None and self.end is not None:
            p.setPen(QPen(QColor('#3284da'),1)); p.setBrush(QColor(50,132,218,35)); p.drawRect(QRectF(self.start,self.end).normalized())

class Window(QMainWindow):
    def __init__(self):
        super().__init__(); self.doc=None; self.path=''; self.index=0; self.zoom=1.25; self.dirty=False; self.history=[]; self.future=[]
        self.setWindowTitle('PDF Werkstatt'); self.resize(1280,900); self.setAcceptDrops(True)
        self.setWindowIcon(QIcon(str(resource_path('assets/app-icon.ico'))))
        self.tools=QToolBar('Datei'); self.tools.setMovable(False);self.tools.setFixedHeight(40); self.addToolBar(self.tools)
        for title,method,key in [('Öffnen',self.open_file,'Ctrl+O'),('Speichern',self.save,'Ctrl+S'),('Drucken',self.print_doc,'Ctrl+P'),('Zurück',self.undo,'Ctrl+Z'),('Wiederholen',self.redo,'Ctrl+Y')]:
            act=QAction(title,self); act.triggered.connect(lambda checked=False,m=method:m()); act.setShortcut(key); self.tools.addAction(act)
        bar=self.tools;bar.addSeparator()
        self.mode=QComboBox(); self.mode.addItems(['Lesen','Text einfügen','Text ersetzen (Bereich)','Markieren (Bereich)','Notiz','Schwärzen (Bereich)','Bild einfügen']); bar.addWidget(self.mode)
        self.mode.setFixedWidth(177)
        self.font=QSpinBox(); self.font.setRange(6,100); self.font.setValue(12); self.font.setSuffix(' pt');self.font.setFixedWidth(68); bar.addWidget(self.font)
        for title,fn in [('−',lambda:self.set_zoom(self.zoom/1.2)),('+',lambda:self.set_zoom(self.zoom*1.2)),('Breite',self.fit_width)]:
            bar.addAction(title,lambda checked=False,f=fn:f())
        spacer=QWidget();spacer.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Preferred);bar.addWidget(spacer)
        self.search=QLineEdit();self.search.setFixedWidth(155); self.search.setPlaceholderText('Suchen …'); self.search.returnPressed.connect(self.find); bar.addWidget(self.search); bar.addAction('Weiter',self.find)
        self.updater=Updater(self)
        menu=QMenu(self)
        for title,fn,key in [('Neues Dokument',self.new,'Ctrl+N'),('Speichern unter …',lambda:self.save(True),'Ctrl+Shift+S'),('Seite drehen',self.rotate,None),('PNG exportieren',self.export_image,None),('Text exportieren',self.export_text,None),('Formularfelder',self.forms,None)]:
            action=menu.addAction(title);action.triggered.connect(lambda checked=False,f=fn:f())
            if key:action.setShortcut(key);self.addAction(action)
        menu.addSeparator()
        menu.addAction('Nach Updates suchen …',lambda:self.updater.check(True))
        menu.addAction('Downloads im Browser öffnen',lambda:QDesktopServices.openUrl(QUrl('https://github.com/RicF123/PDF-Werk/releases/latest')))
        automatic=menu.addAction('Automatisch nach Updates suchen');automatic.setCheckable(True);automatic.setChecked(self.updater.automatic_enabled());automatic.toggled.connect(self.updater.set_automatic)
        menu.addAction('Über PDF-Werk',lambda:QMessageBox.information(self,'PDF-Werk',f'PDF-Werk {APP_VERSION}\n\nUpdates: github.com/RicF123/PDF-Werk/releases'))
        more=QToolButton();more.setText('Mehr');more.setMenu(menu);more.setPopupMode(QToolButton.InstantPopup);bar.addWidget(more)
        splitter=QSplitter(); self.setCentralWidget(splitter)
        side=QWidget();side.setObjectName('sidebar');side.setMinimumWidth(190); lay=QVBoxLayout(side);lay.setContentsMargins(12,18,12,12);lay.setSpacing(3); title=QLabel('PDF Werkstatt'); title.setStyleSheet('font-size:15px;font-weight:600;color:#225fa5;padding:0 4px 16px'); lay.addWidget(title)
        label=QLabel('SEITEN');label.setStyleSheet('font-size:10px;color:#8b97a7;padding:0 10px 6px');lay.addWidget(label)
        self.pages=QListWidget(); self.pages.currentRowChanged.connect(self.go); lay.addWidget(self.pages)
        for title,fn in [('PDFs zusammenfügen',self.merge),('Seite löschen',self.delete),('Leere Seite einfügen',self.blank),('Seiten extrahieren',self.extract)]:
            b=QPushButton(title); b.clicked.connect(lambda checked=False,f=fn:f()); lay.addWidget(b)
        splitter.addWidget(side); self.scroll=QScrollArea(); self.scroll.setAlignment(Qt.AlignHCenter|Qt.AlignTop); self.canvas=Canvas(self); self.scroll.setWidget(self.canvas); splitter.addWidget(self.scroll); splitter.setSizes([205,1075]);self.canvas.resize(720,650)
        self.scroll.verticalScrollBar().valueChanged.connect(self.scrolled)
        self.mode.currentIndexChanged.connect(lambda _:self.update_status())
        self.statusBar().showMessage('Bereit · PDFs bleiben lokal · Strg+O zum Öffnen')
    def dragEnterEvent(self,e):
        if e.mimeData().hasUrls(): e.acceptProposedAction()
    def dropEvent(self,e):
        paths=[u.toLocalFile() for u in e.mimeData().urls() if u.toLocalFile().lower().endswith('.pdf')]
        if paths and self.confirm(): self.load(paths[0])
    def confirm(self):
        if not self.dirty:return True
        ans=QMessageBox.question(self,'Ungespeicherte Änderungen','Änderungen speichern?',QMessageBox.Save|QMessageBox.Discard|QMessageBox.Cancel)
        if ans==QMessageBox.Save:return self.save()
        return ans==QMessageBox.Discard
    def closeEvent(self,e):
        if getattr(self,'_installing_update',False) or self.confirm():
            self.updater.cancel();e.accept()
        else:e.ignore()
    def read(self,path):
        d=pdf.open(path)
        if d.needs_pass:
            password,ok=QInputDialog.getText(self,'Geschütztes PDF','Passwort:',QLineEdit.Password)
            if not ok or not d.authenticate(password):d.close();raise ValueError('PDF konnte nicht entsperrt werden.')
        if not d.page_count:d.close();raise ValueError('Das PDF enthält keine Seiten.')
        return d
    @guarded
    def load(self,path):
        d=self.read(path)
        if self.doc:self.doc.close()
        self.doc=d; self.path=path; self.index=0; self.history=[];self.future=[];self.dirty=False; self.refresh()
    def open_file(self):
        if not self.confirm():return
        p,_=QFileDialog.getOpenFileName(self,'PDF öffnen','','PDF (*.pdf)')
        if p:self.load(p)
    def new(self):
        if not self.confirm():return
        if self.doc:self.doc.close()
        self.doc=pdf.open();self.doc.new_page();self.path='';self.index=0;self.history=[];self.future=[];self.dirty=True;self.refresh()
    def checkpoint(self):
        self.history.append((self.doc.tobytes(),self.index));self.history=self.history[-15:];self.future=[]
    def changed(self):self.dirty=True;self.refresh()
    def restore(self,source,target):
        if self.doc and source:
            target.append((self.doc.tobytes(),self.index));data,self.index=source.pop();self.doc.close();self.doc=pdf.open(stream=data,filetype='pdf');self.changed()
    def undo(self):self.restore(self.history,self.future)
    def redo(self):self.restore(self.future,self.history)
    def refresh(self):
        self.pages.blockSignals(True);self.pages.clear()
        if self.doc:
            self.index=max(0,min(self.index,len(self.doc)-1))
            for i in range(len(self.doc)):self.pages.addItem(f'  {i+1:03}     Seite {i+1}')
            self.pages.setCurrentRow(self.index)
        self.pages.blockSignals(False);self.render();self.go(self.index)
    def activate(self,i):
        self.index=i;self.pages.blockSignals(True);self.pages.setCurrentRow(i);self.pages.blockSignals(False);self.update_status()
    def go(self,i):
        if self.doc and 0<=i<len(self.doc) and self.canvas.rects:
            self.activate(i);self.scroll.verticalScrollBar().setValue(int(self.canvas.rects[i].top()-16))
    def scrolled(self,_=None):
        if not self.doc or not self.canvas.rects:return
        top=self.scroll.verticalScrollBar().value();bottom=top+self.scroll.viewport().height()
        i=max(range(len(self.canvas.rects)),key=lambda n:max(0,min(bottom,self.canvas.rects[n].bottom())-max(top,self.canvas.rects[n].top())))
        self.activate(i)
    def image(self,page,scale):
        pix=page.get_pixmap(matrix=pdf.Matrix(scale,scale),alpha=False)
        return QImage(pix.samples,pix.width,pix.height,pix.stride,QImage.Format_RGB888).copy()
    def render(self):
        if not self.doc:return
        self.canvas.layout_pages();self.update_status()
        self.setWindowTitle(f'{"* " if self.dirty else ""}{os.path.basename(self.path) or "Neues Dokument"} — PDF Werkstatt')
    def update_status(self):
        if self.doc:self.statusBar().showMessage(f'Seite {self.index+1} von {len(self.doc)}     ·     {self.zoom:.0%}     ·     {self.mode.currentText()}')
    def set_zoom(self,z):
        if not self.doc:return
        i=self.index;r=self.canvas.rects[i];fraction=(self.scroll.verticalScrollBar().value()-r.top())/r.height()
        self.zoom=max(.25,min(4,z));self.render();r=self.canvas.rects[i];self.scroll.verticalScrollBar().setValue(int(r.top()+fraction*r.height()))
    def fit_width(self):
        if self.doc:self.set_zoom((self.scroll.viewport().width()-32)/self.doc[self.index].rect.width)
    @guarded
    def save(self,as_new=False):
        if not self.doc:return False
        path=self.path
        if as_new or not path:
            path,_=QFileDialog.getSaveFileName(self,'PDF speichern',path or 'Dokument.pdf','PDF (*.pdf)')
        if not path:return False
        if not path.lower().endswith('.pdf'):path+='.pdf'
        fd,tmp=tempfile.mkstemp(suffix='.pdf',dir=os.path.dirname(os.path.abspath(path)));os.close(fd)
        try:
            self.doc.save(tmp,garbage=4,deflate=True,encryption=pdf.PDF_ENCRYPT_KEEP)
            data=open(tmp,'rb').read();self.doc.close();self.doc=pdf.open(stream=data,filetype='pdf');os.replace(tmp,path)
        finally:
            if os.path.exists(tmp):os.unlink(tmp)
        self.path=path;self.dirty=False;self.render();return True
    @guarded
    def merge(self):
        paths,_=QFileDialog.getOpenFileNames(self,'PDFs in dieser Reihenfolge anhängen','','PDF (*.pdf)')
        if not paths:return
        docs=[]
        try:
            for p in paths:docs.append(self.read(p))
            if self.doc:self.checkpoint()
            else:self.doc=pdf.open();self.index=0
            for d in docs:self.doc.insert_pdf(d)
            self.changed()
        finally:
            for d in docs:d.close()
    @guarded
    def rotate(self):
        if self.doc:self.checkpoint();self.doc[self.index].set_rotation((self.doc[self.index].rotation+90)%360);self.changed()
    @guarded
    def move(self,delta):
        if self.doc and 0<=self.index+delta<len(self.doc):
            self.checkpoint();order=list(range(len(self.doc)));j=self.index+delta;order[self.index],order[j]=order[j],order[self.index];self.doc.select(order);self.index=j;self.changed()
    @guarded
    def delete(self):
        if not self.doc:return
        if len(self.doc)==1:raise ValueError('Mindestens eine Seite muss erhalten bleiben.')
        self.checkpoint();self.doc.delete_page(self.index);self.changed()
    @guarded
    def blank(self):
        if not self.doc:self.new();return
        self.checkpoint();self.doc.new_page(pno=self.index+1);self.index+=1;self.changed()
    @guarded
    def extract(self):
        if not self.doc:return
        text,ok=QInputDialog.getText(self,'Seiten extrahieren','Seiten, z. B. 1-3,5:',text=str(self.index+1))
        if not ok:return
        nums=[]
        for token in text.split(','):
            v=token.strip().split('-');a=int(v[0]);b=int(v[-1])
            if a<1 or b<a or b>len(self.doc):raise ValueError('Ungültiger Seitenbereich.')
            nums.extend(range(a-1,b))
        p,_=QFileDialog.getSaveFileName(self,'Auszug speichern','Auszug.pdf','PDF (*.pdf)')
        if p:
            with pdf.open() as out:
                for n in nums:out.insert_pdf(self.doc,from_page=n,to_page=n)
                out.save(p,garbage=4,deflate=True)
    @guarded
    def edit_area(self,a,b):
        if not self.doc:return
        mode=self.mode.currentIndex()
        if mode==0:return
        page=self.doc[self.index];mat=page.derotation_matrix
        point=pdf.Point(a.x()/self.zoom,a.y()/self.zoom)*mat
        rect=pdf.Rect(min(a.x(),b.x())/self.zoom,min(a.y(),b.y())/self.zoom,max(a.x(),b.x())/self.zoom,max(a.y(),b.y())/self.zoom)*mat
        if mode in (2,3,5,6) and (rect.width<4 or rect.height<4):raise ValueError('Bitte einen Bereich auf der Seite aufziehen.')
        if mode in (1,2,4):
            default=page.get_textbox(rect) if mode==2 else ''
            text,ok=QInputDialog.getMultiLineText(self,'Text bearbeiten','Text:',default)
            if not ok or not text:return
            if mode in (1,2) and any(ord(c)>255 for c in text):raise ValueError('Die Standard-Schrift unterstützt hier nur lateinische Zeichen.')
            if mode==2:
                with pdf.open() as probe:
                    pp=probe.new_page(width=page.mediabox.width,height=page.mediabox.height)
                    if pp.insert_textbox(rect,text,fontsize=self.font.value())<0:raise ValueError('Text passt nicht in den Bereich. Kleinere Schrift oder größeren Bereich wählen.')
            self.checkpoint()
            if mode==1:page.insert_text(point,text,fontsize=self.font.value())
            elif mode==4:page.add_text_annot(point,text)
            else:
                page.add_redact_annot(rect,fill=(1,1,1));page.apply_redactions(images=0,graphics=0);page.insert_textbox(rect,text,fontsize=self.font.value())
        elif mode==3:
            self.checkpoint();page.add_highlight_annot(rect)
        elif mode==5:
            if QMessageBox.question(self,'Bereich schwärzen','Inhalte im Bereich werden entfernt. Fortfahren?')!=QMessageBox.Yes:return
            self.checkpoint();page.add_redact_annot(rect,fill=(0,0,0));page.apply_redactions()
        elif mode==6:
            p,_=QFileDialog.getOpenFileName(self,'Bild wählen','','Bilder (*.png *.jpg *.jpeg)')
            if not p:return
            self.checkpoint();page.insert_image(rect,filename=p)
        self.changed()
    @guarded
    def find(self):
        if not self.doc or not self.search.text():return
        query=self.search.text()
        for offset in range(1,len(self.doc)+1):
            n=(self.index+offset)%len(self.doc);hits=self.doc[n].search_for(query)
            if hits:
                self.go(n);self.pages.setCurrentRow(n)
                self.canvas.hits={n:hits};self.canvas.update();self.statusBar().showMessage(f'{len(hits)} Treffer auf Seite {n+1} · „Weiter“ sucht auf der nächsten Seite');return
        QMessageBox.information(self,'Suche','Keine Treffer gefunden. Gescannte PDFs benötigen OCR.')
    @guarded
    def export_image(self):
        if not self.doc:return
        p,_=QFileDialog.getSaveFileName(self,'Aktuelle Seite als PNG','Seite.png','PNG (*.png)')
        if p:self.doc[self.index].get_pixmap(matrix=pdf.Matrix(2,2)).save(p)
    @guarded
    def export_text(self):
        if not self.doc:return
        p,_=QFileDialog.getSaveFileName(self,'Text exportieren','Dokument.txt','Text (*.txt)')
        if p:
            with open(p,'w',encoding='utf-8') as f:f.write('\n\n'.join(page.get_text() for page in self.doc))
    @guarded
    def forms(self):
        if not self.doc:return
        page=self.doc[self.index];widgets=list(page.widgets() or [])
        if not widgets:QMessageBox.information(self,'Formular','Keine Formularfelder auf dieser Seite.');return
        names=[f'{w.field_name} ({w.field_type_string})' for w in widgets];name,ok=QInputDialog.getItem(self,'Formularfeld','Feld wählen:',names,0,False)
        if not ok:return
        w=widgets[names.index(name)]
        if w.field_type==pdf.PDF_WIDGET_TYPE_TEXT:
            value,ok=QInputDialog.getMultiLineText(self,'Formularfeld',w.field_name,str(w.field_value or ''))
        elif w.field_type==pdf.PDF_WIDGET_TYPE_CHECKBOX:
            value,ok=QInputDialog.getItem(self,'Kontrollkästchen',w.field_name,['Off',w.on_state()],0,False)
        else:raise ValueError('Dieser Feldtyp wird in dieser Version noch nicht unterstützt.')
        if ok:self.checkpoint();w.field_value=value;w.update();self.changed()
    @guarded
    def print_doc(self):
        if not self.doc:return
        printer=QPrinter(QPrinter.HighResolution);dialog=QPrintDialog(printer,self);dialog.setMinMax(1,len(self.doc));dialog.setFromTo(1,len(self.doc))
        if dialog.exec()!=QPrintDialog.Accepted:return
        painter=QPainter()
        if not painter.begin(printer):raise ValueError('Drucker konnte nicht gestartet werden.')
        try:
            start=max(1,printer.fromPage() or 1)-1;end=min(len(self.doc),printer.toPage() or len(self.doc))
            for i in range(start,end):
                if i>start and not printer.newPage():raise ValueError('Druckseite konnte nicht angelegt werden.')
                area=printer.pageRect(QPrinter.DevicePixel);im=self.image(self.doc[i],min(4,printer.resolution()/72));size=im.size();size.scale(area.size().toSize(),Qt.KeepAspectRatio)
                target=QRectF(area.x()+(area.width()-size.width())/2,area.y()+(area.height()-size.height())/2,size.width(),size.height());painter.drawImage(target,im)
        finally:painter.end()

def main():
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app=QApplication(sys.argv)
    app.setOrganizationName('RicF123');app.setApplicationName('PDF-Werk');app.setApplicationVersion(APP_VERSION)
    app.setWindowIcon(QIcon(str(resource_path('assets/app-icon.ico'))))
    if sys.platform=='win32':
        import ctypes
        from ctypes import wintypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('RicF123.PDFWerk')
        kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        kernel.CreateMutexW.argtypes=[ctypes.c_void_p,wintypes.BOOL,wintypes.LPCWSTR];kernel.CreateMutexW.restype=wintypes.HANDLE
        app._installer_mutex=kernel.CreateMutexW(None,False,'PDFWerk.App')
    font_path=os.path.join(os.environ.get('WINDIR','C:/Windows'),'Fonts','segoeui.ttf')
    if os.path.exists(font_path):QFontDatabase.addApplicationFont(font_path)
    app.setFont(QFont('Segoe UI',10))
    app.setStyle('Fusion');app.setStyleSheet(STYLE);w=Window();w.show()
    if len(sys.argv)>2 and sys.argv[1]=='--smoke-test':
        folder=sys.argv[2];w.new();w.doc[0].insert_text((72,72),'Windows EXE test');w.render();app.processEvents();w.grab().save(os.path.join(folder,'exe-ui.png'));w.path=os.path.join(folder,'exe-test.pdf');w.save()
        with open(os.path.join(folder,'exe-test-ok.txt'),'w') as f:f.write('EXE: Qt UI, PDF rendering and saving OK')
        return
    if len(sys.argv)>1:w.load(sys.argv[1])
    QTimer.singleShot(2000,w.updater.automatic_check)
    sys.exit(app.exec())
if __name__=='__main__':main()



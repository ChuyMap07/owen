"""Owen y María en el panel: se elige en Configuración y cambian el nombre, el dibujo, la pestaña y el modelo."""
import os, sys, json, traceback
sys.path.insert(0,os.environ.get("OWEN_PLUGINS","/tmp/qt44/plugins"))
from qgis.core import *
from qgis.gui import QgsMapCanvas, QgsMessageBar, QgsLayerTreeView, QgsLayerTreeMapCanvasBridge
app=QgsApplication([],True); app.initQgis()
from processing.core.Processing import Processing; Processing.initialize()
from qgis.PyQt.QtWidgets import QMainWindow, QToolBar, QDockWidget, QWidget, QVBoxLayout
from qgis.PyQt.QtCore import QTimer, Qt
from qgis.core import QgsLayerTreeModel
import qgis.utils as qu
mw=QMainWindow(); mbar=mw.menuBar(); plugm=mbar.addMenu("&Complementos"); vecm=mbar.addMenu("&Vectorial"); mbar.addMenu("&Web")
tb=QToolBar("Complementos"); mw.addToolBar(tb)
canvas=QgsMapCanvas(); bar=QgsMessageBar(); c=QWidget(); lay=QVBoxLayout(c); lay.addWidget(bar); lay.addWidget(canvas); mw.setCentralWidget(c)
root=QgsProject.instance().layerTreeRoot(); bridge=QgsLayerTreeMapCanvasBridge(root, canvas)
view=QgsLayerTreeView(); ltm=QgsLayerTreeModel(root); view.setModel(ltm)
mw.resize(1400,900); mw.show()
class Iface:
    def __init__(s): s.active=None; s.handlers=[]
    def mainWindow(s): return mw
    def mapCanvas(s): return canvas
    def mapCanvases(s): return [canvas]
    def messageBar(s): return bar
    def layerTreeView(s): return view
    def activeLayer(s): return s.active
    def setActiveLayer(s,l): s.active=l; return True
    def _menu(s, top, name, act):
        for a in top.actions():
            if a.menu() and a.text()==name: a.menu().addAction(act); return
        top.addMenu(name).addAction(act)
    def addPluginToMenu(s,name,act): s._menu(plugm,name,act)
    def addPluginToVectorMenu(s,name,act): s._menu(vecm,name,act)
    def removePluginMenu(s,name,act): pass
    def removePluginVectorMenu(s,name,act): pass
    def addToolBarIcon(s,act): tb.addAction(act)
    def removeToolBarIcon(s,act): tb.removeAction(act)
    def addDockWidget(s,area,d): mw.addDockWidget(area,d)
    def removeDockWidget(s,d): mw.removeDockWidget(d)
    def registerCustomDropHandler(s,h): s.handlers.append(h)
    def unregisterCustomDropHandler(s,h): pass
    def showAttributeTable(s,l,*a): print("  [attr table]", l.name())
    def openLayoutDesigner(s,l): print("  [designer]", l.name())
iface=Iface(); qu.iface=iface
ok=[]
QgsApplication.messageLog().messageReceived.connect(lambda m,t,l: print('LOG',t,m[:300].replace(chr(10),' '),flush=True) if l>=1 else None)
from owen.core import i18n; i18n._STATE["lang"]="es"
from owen.core import settings
from owen.providers.llamacpp import LlamaCppProvider
from owen.ui import chat_view as CV, setup_dialog as SD
from owen.ui.mascot import AvatarMascot, OwlMascot, logo_path
from qgis.PyQt.QtTest import QTest
import tempfile, time
ok=bad=0
def check(name,got,want=True):
    global ok,bad
    if got==want: ok+=1
    else: bad+=1; print("MAL",name,"->",repr(got),"esperado",repr(want))
def pump(n=6):
    for _ in range(n): app.processEvents(); time.sleep(.02)
notices=[]
SD.QMessageBox.information=staticmethod(lambda *a: notices.append(a[-1]))
LlamaCppProvider.status=lambda s:(True,s.label)
CV.StartCard.needed=staticmethod(lambda:False)
settings.set_download_dir(tempfile.mkdtemp()); settings.set_("prewarm","false"); settings.set_("assistant","maria")
def touch(name):
    os.makedirs(settings.models_dir(),exist_ok=True); open(os.path.join(settings.models_dir(),name),"w").close()
def go():
    try:
        with open(settings.installer().bundled_catalog,encoding="utf-8") as fh: cat=json.load(fh)
        official=cat["models"][0]; touch(official["file"]); touch("maria-v1.gguf")
        check("sin su modelo publicado sigue Owen",settings.persona().key,"owen")
        d=SD.SetupDialog(mw); check("y no se ofrece",d.assistants,{}); d.reject()
        ow=__import__("owen").classFactory(iface); ow.initGui(); ow.toggle(True); k=ow.main.dock; tab=ow.main.tab.button
        check("empieza Owen",(k.windowTitle(),tab._text,type(k.owl)),("Owen","Owen",OwlMascot))
        # se publica María
        cat["catalog_version"]+=90; cat["assistants"]=[{"key":"maria","model":"maria-v1"}]
        cat["models"].append(dict(official,id="maria-v1",name="María v1",file="maria-v1.gguf",assistant="maria",tool_api=2,min_plugin="1.0"))
        os.makedirs(settings.data_dir(),exist_ok=True)
        with open(settings.installer().user_catalog,"w",encoding="utf-8") as fh: json.dump(cat,fh)
        settings.set_("assistant","owen")
        d=SD.SetupDialog(mw); check("dos tarjetas",list(d.assistants),["owen","maria"])
        d.assistants["maria"].click(); check("su modelo",d.cb_model.currentData(),"maria-v1")
        d.save(); check("elegida",settings.persona().key,"maria"); check("modelo en uso",settings.model_id(),"maria-v1")
        k.reload_provider(); pump()
        check("chat, pestaña y dibujo",(k.windowTitle(),k._title.text(),tab._text,type(k.owl),type(k.chat.welcome_owl)),
              ("María","<b>María</b>","María",AvatarMascot,AvatarMascot))
        check("herramientas de su modelo",(k.agent.name,k.agent.tool_api),("María",2))
        for state in ("think","listen","sleep","idle"): k.owl.set_state(state); check("dibuja "+state,k.owl.grab().isNull(),False)
        # María animada: cada gesto se ve distinto, en grande y en el tamaño del encabezado
        for size in (128,26):
            m=AvatarMascot(os.path.dirname(logo_path(settings.persona())),size); m._timer.stop(); m._sync=lambda *a: None; m._next_blink=1e12
            def frame(**put):
                m.state,m._react,m._dizzy_until,m._blink_t="idle",None,0.0,None; m._gx.v=m._gy.v=0.0; m._t0,m._seed=time.perf_counter(),0
                for key,v in put.items(): setattr(m,key,v)
                return m.grab().toImage()
            still=frame(); check("capas cargadas %d"%size,[n for n in m.LAYERS if m._layers[n].isNull()],[])
            m._gx.v=1.7; look=m.grab().toImage(); check("sigue el cursor %d"%size,look!=still)
            seen=[still,look,frame(state="think"),frame(state="listen"),frame(state="sleep"),frame(_blink_t=time.perf_counter()-0.1),
                  frame(_react=("done",time.perf_counter()-0.3)),frame(_react=("error",time.perf_counter()-0.5)),frame(_dizzy_until=time.perf_counter()+9)]
            check("gestos distintos %d"%size,all(a!=b for i,a in enumerate(seen) for b in seen[:i]))
        for _ in range(4): QTest.mouseClick(k.owl,Qt.MouseButton.LeftButton)
        check("se marea con varios clics",k.owl._dizzy_until>time.perf_counter())
        k.owl.react("error"); k.owl.grab(); k.owl.react("done"); k.owl.grab()
        k.chat.add_assistant("¡Listo! Owen ya terminó."); check("habla como María",k.chat.text(),"María: ¡Listo! María ya terminó.")
        sent=[]; k._ask_model=lambda *a: sent.append(k.agent.messages[-1]["content"])
        k._send_text("María, descarga la carta F14B24"); check("le quita el saludo",sent,["descarga la carta F14B24"])
        # se borra su modelo: vuelve Owen
        os.remove(os.path.join(settings.models_dir(),"maria-v1.gguf")); k.reload_provider(); pump()
        check("sin su archivo vuelve Owen",(k.windowTitle(),tab._text,type(k.owl),k.agent.name),("Owen","Owen",OwlMascot,"Owen"))
        d=SD.SetupDialog(mw); check("sigue marcada",d.who.key,"maria"); notices.clear(); d.save()
        check("avisa que falta",notices,["Falta descargar el modelo de María. Mientras tanto sigues con Owen."])
        ow.unload()
        print("RESULTADO %d/%d"%(ok,ok+bad))
    except Exception: traceback.print_exc()
    sys.stdout.flush(); os._exit(0)
QTimer.singleShot(300,go); app.exec()

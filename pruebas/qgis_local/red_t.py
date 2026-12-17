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
mod=__import__("owen"); ow=mod.classFactory(iface); ow.initGui()
ok=[]
# CONABIO (2.36.0) sin Internet: el geoportal se simula (GeoJSON en EPSG:4326 como el WFS real) y Marco falso de
# Robustez (2.38.0): sin Internet (urlopen falla) o con el servidor lento (timeout), cada descarga debe terminar con un
# ToolError claro y rápido (sin «Error interno», sin colgarse). time.sleep se anula para no esperar los reintentos.
def go():
    import shutil, time as _t, urllib.request, urllib.error, socket
    from owen.core import settings
    from owen.tools.registry import ToolError
    root="/tmp/red_dl"; shutil.rmtree(root, ignore_errors=True); os.makedirs(root); settings.set_download_dir(root)
    R=ow.get_tools().registry
    real_sleep=_t.sleep
    _t.sleep=lambda s: real_sleep(min(s, 0.01))
    CASES=[("download_inegi_charts",{"codes":["F14B24"]}),
           ("download_smn_data",{"stations":["28001"]}),
           ("download_smn_stations",{}),
           ("download_sgm_charts",{"codes":["G14-C67"]}),
           ("download_marco_geo",{"states":["Colima"]}),
           ("download_census",{"states":["Colima"]}),
           ("download_land_use",{"codes":["F14B24"]}),
           ("download_cem",{"codes":["F14B24"]}),
           ("download_conabio",{"themes":["anp"],"codes":["F14B24"]}),
           ("download_country_sheets",{"country":"peru","codes":["24-k"]}),
           ("show_country_index",{"country":"argentina","scale":"50000","refresh":True}),
           ("download_data",{"source":"conabio","themes":["ramsar"],"options":{"state":"México"}})]
    for mode, exc in (("sin red", urllib.error.URLError(socket.gaierror(11001, "getaddrinfo failed"))),
                      ("lento", socket.timeout("timed out")),
                      ("error 503", urllib.error.HTTPError("http://x", 503, "Service Unavailable", {}, None))):
        def boom(*a, **k):
            raise exc
        urllib.request.urlopen = boom
        for tool, args in CASES:
            t0=time.time() if False else _t.time()
            try:
                args=dict(args)
                if tool not in R.names(): print("??", tool, "no existe"); continue
                known={p.name for p in R.get(tool).params}
                args={k:v for k,v in args.items() if k in known or tool=="download_data"}
                R.execute(tool, args); print("MAL", mode, tool, "terminó sin error")
            except ToolError as e:
                print("OK " if _t.time()-t0 < 20 else "LENTO", mode, tool, "%.1fs" % (_t.time()-t0), "|", str(e)[:150].replace("\n"," "))
            except Exception as e:
                print("MAL", mode, tool, type(e).__name__, str(e)[:150])
    app.quit()
QTimer.singleShot(500,go); app.exec()

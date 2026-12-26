"""Punto de entrada: pestaña lateral «Owen» en la ventana principal Y en cada diseñador de layouts."""

import os

from qgis.PyQt.QtCore import QEvent, QObject, QTimer, Qt
from qgis.PyQt.QtGui import QIcon
from .core.i18n import tr
try:
    from qgis.PyQt.QtGui import QAction  # Qt6 / QGIS 4
except ImportError:
    from qgis.PyQt.QtWidgets import QAction  # Qt5 / QGIS 3

from .core import settings

_HERE = os.path.dirname(__file__)


def _right_area():
    value = getattr(Qt, "RightDockWidgetArea", None)
    return value if value is not None else Qt.DockWidgetArea.RightDockWidgetArea


class _WhenShown(QObject):
    """Avisa cuando se abre un panel, venga de donde venga: su pestaña, el menú Ver › Paneles o el atajo. `visibilityChanged`
    no sirve: si comparte lugar con otro panel abierto, aparece detrás y no lo dice."""

    def __init__(self, dock, callback):
        super().__init__(dock)
        self.callback = callback
        dock.installEventFilter(self)

    def eventFilter(self, dock, event):
        if event.type() == getattr(QEvent, "Type", QEvent).Show and not event.spontaneous():
            QTimer.singleShot(0, lambda: None if dock.isHidden() else self.callback())
        return False


class _WhenClosed(QObject):
    """Avisa cuando la persona cierra un panel (su X o su botón), no cuando otro ocupa su lugar: eso sólo lo esconde."""

    def __init__(self, dock, callback):
        super().__init__(dock)
        self.callback = callback
        dock.installEventFilter(self)

    def eventFilter(self, dock, event):
        if event.type() == getattr(QEvent, "Type", QEvent).Close:
            QTimer.singleShot(0, lambda: self.callback() if dock.isHidden() else None)
        return False


class _Surface:
    """Una ventana con su pestaña lateral y su panel de chat (lienzo principal o un diseñador)."""

    def __init__(self, plugin, window, add_dock, remove_dock, layout=None):
        from .ui.side_tab import SideTabBar
        self.plugin = plugin
        self.window = window
        self.add_dock = add_dock
        self.remove_dock = remove_dock
        self.layout = layout
        self.dock = None
        self.suspended = False
        self._was_open = False
        self.tab = SideTabBar(window, self.toggle)

    def visible(self):
        return self.dock is not None and self.dock.isVisible()

    def ensure_dock(self):
        if self.dock is None:
            from .ui.chat_dock import ChatDock
            self.dock = ChatDock(self.plugin.iface, self.plugin.get_tools(), self.plugin.open_settings, self.window,
                                 layout=self.layout)
            self.dock.setAllowedAreas(_right_area())
            self.add_dock(_right_area(), self.dock)
            self.dock.visibilityChanged.connect(self.tab.set_checked)
            self.dock.persona_changed.connect(self.tab.set_persona)
            _WhenShown(self.dock, lambda: self.plugin.alternate(self.dock))
        return self.dock

    def toggle(self, show):
        dock = self.ensure_dock()
        if show:
            self.plugin.alternate(dock)
        dock.setVisible(bool(show))
        if show:
            dock.raise_()
            dock.input.setFocus()   # la primera vez, la instalación aparece como tarjeta dentro del chat
        self.tab.set_checked(bool(show))

    def suspend(self, on):
        """Un layout en pestaña no lleva Owen propio: lo atiende el panel principal. Su conversación, si tenía una, se
        guarda y reaparece al sacarlo a su ventana. Devuelve True si acaba de esconder un panel abierto."""
        if on == self.suspended:
            return False
        self.suspended = on
        closed = False
        if on:
            self._was_open = closed = self.dock is not None and not self.dock.isHidden()
            if self.dock is not None:
                self.dock.hide()
        elif self.dock is not None and self._was_open:
            self.dock.show()
        self.tab.setVisible(not on)
        return closed

    def remove(self):
        if self.dock is not None:
            from .core import maps
            maps.unwatch(self.dock._follow_view)
            self.dock.disconnect_mobile()
            try:
                self.remove_dock(self.dock)
            except Exception:  # noqa: BLE001 - la ventana puede estar cerrándose
                pass
            self.dock.deleteLater()
            self.dock = None
        try:
            self.window.removeToolBar(self.tab)
        except Exception:  # noqa: BLE001
            pass
        self.tab.deleteLater()


class OwenPlugin:
    def __init__(self, iface):
        self.iface = iface
        self.action = None
        self.tools = None
        self.main = None
        self.catalog_tab = None      # la pestaña lateral «Catálogo», sólo con los mapas en pestañas
        self.symbology_tab = None    # «Simbología»: sólo desde que se abre con su botón hasta que se cierra
        self.symbology_open = self.symbology_waits = False
        self.designers = {}  # id(designer) -> _Surface

    # Compatibilidad con código anterior.
    @property
    def dock(self):
        return self.main.dock if self.main else None

    @property
    def side_tab(self):
        return self.main.tab if self.main else None

    def get_tools(self):
        if self.tools is None:
            from .tools.qgis_tools import QgisTools
            self.tools = QgisTools(self.iface)
            try:   # acciones que otros complementos le dan a Owen
                from . import api
                api.attach(self.tools.registry)
            except Exception:  # noqa: BLE001
                pass
        return self.tools

    def initGui(self):
        try:                       # preferencias y datos de cuando el complemento se llamaba «copiloto»
            settings.migrate_settings()
            settings.data_dir()
        except Exception:  # noqa: BLE001 - nunca impedir que cargue
            pass
        try:                       # lo pesado (temporales y modelos) fuera del disco del sistema, junto a las descargas
            settings.apply_temp_dir()
            self._move_models()
        except Exception:  # noqa: BLE001
            pass
        try:                       # letras de los mapas: sin esto un proyecto reabierto usaría otra
            from .tools.map_design_tools import load_fonts
            load_fonts()
        except Exception:  # noqa: BLE001
            pass
        old = os.path.join(os.path.dirname(_HERE), "copiloto")
        if os.path.isdir(old):
            self.iface.messageBar().pushWarning(
                "Owen", tr("Sigue instalada la versión anterior de Owen (carpeta «copiloto»). Desinstálala en "
                        "Complementos → Administrar complementos y reinicia QGIS para no tener dos Owen."))
        icon = QIcon(os.path.join(_HERE, "resources", "owen.svg"))
        self.action = QAction(icon, tr("Mostrar/ocultar Owen"), self.iface.mainWindow())
        self.action.triggered.connect(lambda: self.toggle(not self.main.visible()))
        try:   # Ctrl+Alt+O desde cualquier parte de QGIS (el usuario lo puede cambiar en Atajos de teclado)
            from .ui.shortcuts import TOGGLE_KEY
            self.iface.registerMainWindowAction(self.action, TOGGLE_KEY)
        except Exception:  # noqa: BLE001
            pass
        self.iface.addPluginToMenu(tr("&Owen"), self.action)
        self.settings_action = QAction(tr("Modelo y configuración…"), self.iface.mainWindow())
        self.settings_action.triggered.connect(self.open_settings)
        self.iface.addPluginToMenu(tr("&Owen"), self.settings_action)
        from .ui import icons
        self.manual_action = QAction(icons.manual_icon("#10b981", 18), tr("Manual de Owen"), self.iface.mainWindow())
        self.manual_action.triggered.connect(lambda: self.open_manual())
        self.iface.addPluginToMenu(tr("&Owen"), self.manual_action)
        self.diagram_action = QAction(icons.mindmap_icon("#10b981", 18), tr("Diagrama de pasos"), self.iface.mainWindow())
        self.diagram_action.triggered.connect(lambda: self.open_diagram())
        self.iface.addPluginToMenu(tr("&Owen"), self.diagram_action)
        self.main = _Surface(self, self.iface.mainWindow(), self.iface.addDockWidget, self.iface.removeDockWidget)
        # También en los diseñadores de layout (los ya abiertos y los que se abran).
        for signal, slot in (("layoutDesignerOpened", self.on_designer_opened),
                             ("layoutDesignerWillBeClosed", self.on_designer_closed)):
            sig = getattr(self.iface, signal, None)
            if sig is not None:
                sig.connect(slot)
        for designer in getattr(self.iface, "openLayoutDesigners", lambda: [])():
            self.on_designer_opened(designer)
        # El índice de cartas de INEGI del mapa se mantiene al día con la carpeta de descargas.
        try:
            from qgis.PyQt.QtCore import QTimer
            from .tools.source_tools import start_index_watch
            QTimer.singleShot(3000, start_index_watch)
        except Exception:  # noqa: BLE001
            pass
        # Revisa en segundo plano si se publicó una versión nueva del modelo entrenado (una vez al día).
        try:
            from qgis.PyQt.QtCore import QTimer
            from .core import countries
            countries.load_catalog(settings.data_dir())
            QTimer.singleShot(15000, self._check_sources)
            QTimer.singleShot(20000, self._check_model_update)
            QTimer.singleShot(5000, self._prewarm_engine)
            QTimer.singleShot(8000, self._resume_phone)
        except Exception:  # noqa: BLE001
            pass
        self._start_maps()
        self._start_scenes()
        self._start_symbology()
        # Asistente de errores: botón «Preguntar a Owen» cuando falla un geoproceso o un script.
        self.error_watcher = None
        try:
            from .ui.error_watch import ErrorWatcher
            self.error_watcher = ErrorWatcher(self.iface, self.ask_about_error, self.iface.mainWindow())
        except Exception:  # noqa: BLE001 - nunca impedir que cargue
            self.error_watcher = None

    def _start_maps(self):
        """Mapas con pestañas dentro del proyecto. Si sigue activo el complemento Multimap Layout suelto, manda ése y se
        avisa: dos a la vez se pelearían por las capas."""
        try:
            from .core import maps
            if maps.enabled() and maps.standalone_active():
                from qgis.PyQt.QtCore import QTimer
                QTimer.singleShot(2500, self._offer_own_maps)
                return
            maps.watch(self._one_owen)
            maps.start(self.iface)
            self._place_catalog_tab()
        except Exception:  # noqa: BLE001 - nunca impedir que cargue
            pass

    def _place_catalog_tab(self):
        """«Catálogo» en la barra lateral, debajo de «Owen». Los dos paneles ocupan el mismo lugar y se alternan."""
        from .core import maps
        m = maps.manager()
        if self.catalog_tab is not None:
            self.main.tab.removeAction(self.catalog_tab.place)
            self.catalog_tab.place.deleteLater()      # se lleva su botón
            self.catalog_tab = None
        if m is None or m.catalog is None:
            return
        self.catalog_tab = self.main.tab.add_tab(tr("Catálogo"), m.catalog_icon,
                                                 tr("Mostrar u ocultar los mapas, layouts y escenas del proyecto"), m.show_catalog)
        m.catalog.visibilityChanged.connect(self._catalog_shown)
        _WhenShown(m.catalog, lambda: self.alternate(m.catalog))

    def _catalog_shown(self, shown):
        if self.main is None or self.catalog_tab is None:
            return
        self.main.tab.set_checked(shown, self.catalog_tab)

    def _place_symbology_tab(self, dock):
        """«Simbología» en la barra lateral. Sale al abrir el panel con su botón y se va al cerrarlo; mientras tanto se alterna."""
        if self.symbology_tab is not None:
            self.main.tab.removeAction(self.symbology_tab.place)
            self.symbology_tab.place.deleteLater()
            self.symbology_tab, self.symbology_open = None, False
        if dock is None or self.main is None:
            return
        from .simbologia.plugin import plugin_icon
        dock.setProperty("owen_chat", True)        # al ver un layout o una escena lo guarda `_show_symbology_tab`

        def toggle(show):
            dock.setVisible(bool(show))
            if show:
                dock.raise_()
        self.symbology_tab = self.main.tab.add_tab(tr("Simbología"), plugin_icon(),
                                                   tr("Mostrar u ocultar la simbología de la capa. Con la X del panel se quita esta pestaña."), toggle)
        self.symbology_tab.place.setVisible(False)

        def shown():
            self.symbology_open = True
            self._show_symbology_tab()
            self.main.tab.set_checked(True, self.symbology_tab)
            self.alternate(dock)

        def closed():
            self.symbology_open = False
            self._show_symbology_tab()
        dock.visibilityChanged.connect(lambda seen: self.symbology_tab is not None and self.main.tab.set_checked(seen, self.symbology_tab))
        _WhenShown(dock, shown)
        _WhenClosed(dock, closed)
        if not dock.isHidden():
            shown()                       # QGIS ya lo enseñó al ponerlo en la ventana

    def _show_symbology_tab(self):
        """Sin el panel Capas a la vista (un layout o una escena) no hay capa que simbolizar: la pestaña espera."""
        if self.symbology_tab is None:
            return
        from .core import maps, symbology
        away, dock = maps.covers_layers(), symbology.panel().dock
        if away and not dock.isHidden():
            dock.hide()
            self.symbology_waits = True
        elif not away and self.symbology_waits:
            self.symbology_waits = False
            others = (self.main.dock, maps.manager().catalog if maps.manager() is not None else None)
            if self.symbology_open and all(d is None or d.isHidden() for d in others):
                dock.show()               # como estaba, salvo que mientras tanto se haya abierto otro en su lugar
        self.symbology_tab.place.setVisible(self.symbology_open and not away)

    def alternate(self, opened):
        """Owen, Catálogo y Simbología ocupan el mismo hueco a la derecha: al abrirse uno (`opened`) se esconden los otros. Uno
        flotando o en otro lado de la ventana no estorba y se queda."""
        from .core import maps, symbology
        if self.main is None or opened is None:
            return
        m, item, window = maps.manager(), symbology.panel(), self.iface.mainWindow()
        catalog = m.catalog if m is not None else None
        docks = [d for d in (self.main.dock, catalog, item.dock if item is not None else None) if d is not None]
        if opened not in docks or opened.isFloating():
            return
        for other in docks:
            if other is opened or other.isFloating() or window.dockWidgetArea(other) != window.dockWidgetArea(opened):
                continue
            if not other.isHidden():
                other.hide()
            if other not in window.tabifiedDockWidgets(opened):
                window.tabifyDockWidget(other, opened)       # el mismo hueco: al alternar no cambia el ancho del mapa
        if opened is catalog and len(docks) == 1 and not catalog.property("owen_ancho"):
            catalog.setProperty("owen_ancho", True)      # la primera vez QGIS le da el ancho de otro panel; después manda la persona
            window.resizeDocks([catalog], [300], getattr(Qt, "Orientation", Qt).Horizontal)

    def _start_scenes(self):
        """Las escenas 3D del proyecto, en pestañas junto a los mapas."""
        try:
            from .tools import scene_view
            scene_view.start(self.iface, lambda text: (self.toggle(True), self.main.dock._send_text(text)),
                             lambda tool, args: self.get_tools().registry.execute(tool, args))
        except Exception:  # noqa: BLE001 - nunca impedir que cargue
            pass

    def _start_symbology(self):
        """El panel Simbología avanzada, con su botón en la barra del panel Capas. Si sigue activo el complemento suelto, manda ése."""
        try:
            from .core import symbology
            if symbology.enabled() and symbology.standalone_active():
                from qgis.PyQt.QtCore import QTimer
                QTimer.singleShot(3000, lambda: self._offer_own(symbology.retire_standalone, tr(
                    "Owen ya trae Simbología avanzada. Para usar la de Owen hay que desactivar el complemento suelto; "
                    "la simbología de tus proyectos se conserva.")))
                return
            symbology.watch_dock(self._place_symbology_tab)
            from .core import maps
            maps.watch(self._show_symbology_tab)
            symbology.start(self.iface)
        except Exception:  # noqa: BLE001 - nunca impedir que cargue
            pass

    def initProcessing(self):  # noqa: N802 - nombre de QGIS: qgis_process carga sólo las herramientas de Procesos
        from .core import symbology
        symbology.start_provider()

    def _offer_own_maps(self):
        from .core import maps
        self._offer_own(maps.retire_standalone, tr("Owen ya trae Multimap Layout. Para usar el de Owen hay que desactivar el "
                                                   "complemento suelto; tus mapas y layouts se conservan."))

    def _offer_own(self, retire, text):
        if self.main is None:
            return
        from qgis.PyQt.QtWidgets import QPushButton
        bar = self.iface.messageBar()
        item = bar.createMessage("Owen", text)
        button = QPushButton(tr("Usar el de Owen"))

        def go():
            bar.popWidget(item)
            retire()
            bar.pushSuccess("Owen", tr("Listo. Guarda tu proyecto y reinicia QGIS."))
        button.clicked.connect(go)
        item.layout().addWidget(button)
        try:
            from qgis.core import Qgis
            level = Qgis.Info if hasattr(Qgis, "Info") else Qgis.MessageLevel.Info
        except Exception:  # noqa: BLE001
            level = 0
        bar.pushWidget(item, level, 0)

    def _resume_phone(self):
        """Vuelve a conectar el teléfono recordado, sin abrir el panel si está cerrado."""
        try:
            from .core import phone_link, qfield_link
            if self.main is None or not (phone_link.load(settings.data_dir())
                                         or qfield_link.Phones(settings.data_dir()).items):
                return
            hidden = self.main.dock is None
            dock = self.main.ensure_dock()
            if hidden:
                dock.hide()
            dock.resume_mobile()
        except Exception:  # noqa: BLE001 - nunca estorbar al abrir QGIS
            pass

    def _move_models(self):
        """Copia en segundo plano los modelos de <perfil>/owen/models a la carpeta de Owen junto a las descargas.
        El que esté en uso sigue funcionando; su copia vieja se borra al volver a abrir QGIS."""
        inst = settings.installer()
        if inst.models_dir == inst.legacy_models_dir or not os.path.isdir(inst.legacy_models_dir):
            return
        import threading

        def run():
            try:
                inst.move_models()
            except Exception:  # noqa: BLE001 - se intenta otra vez la próxima vez
                pass
        threading.Thread(target=run, name="owen-move-models", daemon=True).start()

    def _prewarm_engine(self):
        """Al abrir QGIS: arranca el motor del modelo en segundo plano y recupera de disco lo que ya había leído
        de sus instrucciones, para que la primera pregunta no tarde. El panel completa el resto al abrirse."""
        try:
            if not settings.prewarm_enabled() or settings.mode() != settings.MODE_LOCAL:
                return
            if self.main is not None and self.main.dock is not None:
                return                      # el panel ya se encarga
            provider = settings.make_provider()
            model = getattr(provider, "model", None)
            from .providers.llamacpp import LlamaCppProvider
            if not isinstance(model, LlamaCppProvider) or not model.status()[0]:
                return
        except Exception:  # noqa: BLE001
            return
        import threading

        def run():
            try:
                model.prewarm(None)
            except Exception:  # noqa: BLE001 - se intentará al preguntar
                pass
        threading.Thread(target=run, name="owen-engine", daemon=True).start()

    def _check_sources(self):
        from .core import countries
        from .ui.workers import FuncWorker
        if self.main is None or settings.mode() != settings.MODE_LOCAL:
            return
        folder = settings.data_dir()
        self._source_worker = FuncWorker(lambda: countries.load_catalog(folder, refresh=True),
                                         self.iface.mainWindow())
        self._source_worker.start()

    def _check_model_update(self):
        import time
        if self.main is None or settings.mode() != settings.MODE_LOCAL:
            return
        try:
            last = float(settings.get("last_model_check", "0") or 0)
        except (TypeError, ValueError):
            last = 0.0
        inst = settings.installer()
        self._check_plugin_version()
        try:                               # versiones anteriores del modelo que quedaron (p. ej. abiertas al actualizar)
            inst.cleanup_old_models()
        except Exception:  # noqa: BLE001
            pass
        if inst.update_pending(settings.persona(inst).key):          # ya se sabía de una versión nueva: avisar sin volver a consultar
            self._offer_model_update()
            return
        if time.time() - last < 20 * 3600:
            return
        from .ui.workers import FuncWorker
        self._update_worker = FuncWorker(inst.update_catalog, self.iface.mainWindow())

        def done(_newer):
            settings.set_("last_model_check", str(time.time()))
            self._check_plugin_version()
            fresh = settings.installer()
            if fresh.update_pending(settings.persona(fresh).key):
                self._offer_model_update()
        self._update_worker.done.connect(done)
        self._update_worker.failed.connect(lambda _e: None)   # sin Internet: se intenta otro día
        self._update_worker.start()

    def _check_plugin_version(self):
        """Si el catálogo dice que el modelo necesita un complemento más nuevo: aviso (una vez por sesión)."""
        if getattr(self, "_plugin_notice_shown", False):
            return
        try:
            from .core import plugin_update
            text = plugin_update.catalog_notice(plugin_update.version(), settings.min_plugin())
        except Exception:  # noqa: BLE001
            return
        if not text:
            return
        self._plugin_notice_shown = True
        try:
            from qgis.core import Qgis
            level = Qgis.Warning if hasattr(Qgis, "Warning") else Qgis.MessageLevel.Warning
        except Exception:  # noqa: BLE001
            level = 1
        from .core.i18n import translate_text
        self.iface.messageBar().pushMessage("Owen", translate_text(text), level, 0)

    def _offer_model_update(self):
        """Modelo nuevo publicado: el aviso va DENTRO del chat, con el botón para bajarlo ahí mismo (pedido de
        Chuy: sin ir a Configuración › Modelo). Si el panel nunca se abrió, una línea en la barra lo abre."""
        shown = False
        for surface in [self.main] + list(self.designers.values()):
            if surface is not None and surface.dock is not None:
                try:
                    surface.dock.chat.add_model_update()
                    shown = True
                except Exception:  # noqa: BLE001
                    pass
        if shown and self.main is not None and self.main.visible():
            return
        if getattr(self, "_update_bar_shown", False):
            return
        self._update_bar_shown = True
        from qgis.PyQt.QtWidgets import QPushButton
        from .ui.chat_view import model_version
        inst = settings.installer()
        bar = self.iface.messageBar()
        from .core import persona
        who = settings.persona(inst)
        item = bar.createMessage("Owen", persona.voice(tr("Hay un modelo nuevo de Owen (%s). Ábrelo en el chat para "
                                                          "descargarlo."), who) % model_version(inst.official_id(who.key)))
        button = QPushButton(tr("Abrir el chat"))

        def go():
            bar.popWidget(item)
            self.toggle(True)
            dock = self.main.dock if self.main is not None else None
            if dock is not None:
                dock.chat.add_model_update()
        button.clicked.connect(go)
        item.layout().addWidget(button)
        try:
            from qgis.core import Qgis
            level = Qgis.Info if hasattr(Qgis, "Info") else Qgis.MessageLevel.Info
        except Exception:  # noqa: BLE001
            level = 0
        bar.pushWidget(item, level, 0)

    def ask_about_error(self, text):
        self.toggle(True)
        dock = self.main.ensure_dock()
        dock.ask_about_error(text)

    def on_designer_opened(self, designer):
        key = id(designer)
        if key in self.designers:
            return
        window = designer.window()
        self.designers[key] = _Surface(self, window, window.addDockWidget, window.removeDockWidget,
                                       layout=designer.layout())
        self._one_owen()

    def _one_owen(self):
        """Un solo Owen por ventana: los layouts en pestaña usan el panel principal; los que tienen ventana propia, el suyo."""
        from .core import maps
        for designer in getattr(self.iface, "openLayoutDesigners", lambda: [])():
            surface = self.designers.get(id(designer))
            if surface is not None and surface.suspend(maps.is_embedded(designer)) and not self.main.visible():
                self.main.toggle(True)          # estaba usando Owen en ese layout: que lo siga teniendo a la vista

    def on_designer_closed(self, designer):
        surface = self.designers.pop(id(designer), None)
        if surface is not None:
            surface.remove()

    def unload(self):
        try:                       # antes que el chat: el diagrama le pertenece
            from .ui.diagram import close as close_diagram
            close_diagram()
        except Exception:  # noqa: BLE001
            pass
        try:
            from .tools import scene_view
            scene_view.stop()
        except Exception:  # noqa: BLE001
            pass
        try:
            from .core import symbology
            symbology.stop()
            symbology.watch_dock(None)
        except Exception:  # noqa: BLE001
            pass
        try:                       # primero los mapas: devuelve sus capas al proyecto y la ventana a su lugar
            from .core import maps
            maps.unwatch(self._one_owen)
            maps.unwatch(self._show_symbology_tab)
            maps.stop()
        except Exception:  # noqa: BLE001
            pass
        try:
            from .tools.source_tools import stop_index_watch
            stop_index_watch()
        except Exception:  # noqa: BLE001
            pass
        if getattr(self, "error_watcher", None) is not None:
            self.error_watcher.stop()
            self.error_watcher = None
        try:
            from .core import voice
            voice.SPEAKER.stop()
        except Exception:  # noqa: BLE001
            pass
        for signal, slot in (("layoutDesignerOpened", self.on_designer_opened),
                             ("layoutDesignerWillBeClosed", self.on_designer_closed)):
            sig = getattr(self.iface, signal, None)
            if sig is not None:
                try:
                    sig.disconnect(slot)
                except (TypeError, RuntimeError):
                    pass
        for surface in list(self.designers.values()):
            surface.remove()
        self.designers.clear()
        if self.main is not None:
            if self.main.dock is not None:
                try:
                    self.main.dock.provider.shutdown()
                except Exception:  # noqa: BLE001
                    pass
            self.main.remove()
            self.main = None
        try:
            self.iface.unregisterMainWindowAction(self.action)
        except Exception:  # noqa: BLE001
            pass
        for act in (self.action, getattr(self, "settings_action", None), getattr(self, "manual_action", None),
                    getattr(self, "diagram_action", None)):
            if act:
                self.iface.removePluginMenu(tr("&Owen"), act)
        self.action = None
        from .ui.manual_view import close_manual
        close_manual()
        from .providers.llamacpp import SERVER, VISION_SERVER
        SERVER.stop()
        VISION_SERVER.stop()

    def toggle(self, show):
        self.main.toggle(show)

    def open_diagram(self):
        self.toggle(True)
        self.main.ensure_dock().toggle_diagram()

    def open_manual(self, chapter=""):
        from .ui.manual_view import show_manual
        return show_manual(chapter)

    def open_settings(self):
        from .ui.setup_dialog import SetupDialog
        dlg = SetupDialog(self.iface.mainWindow())
        dlg.exec()
        chapter = dlg.manual_after
        if chapter is not None:         # «Abrir aparte» en la página del manual
            self.open_manual(chapter)
        try:
            from .core import maps
            if maps.enabled() != (maps.manager() is not None) and not maps.standalone_active():
                maps.apply(self.iface)
                self._place_catalog_tab()
                self._start_scenes()
        except Exception:  # noqa: BLE001
            pass
        try:
            from .core import symbology
            if symbology.enabled() != (symbology.panel() is not None) and not symbology.standalone_active():
                symbology.apply(self.iface)
        except Exception:  # noqa: BLE001
            pass
        for surface in [self.main] + list(self.designers.values()):
            if surface is not None and surface.dock is not None:
                surface.dock.reload_provider()
            elif surface is not None:
                surface.tab.set_persona(settings.persona())

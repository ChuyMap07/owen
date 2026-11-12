"""Ventana de primer uso y configuración: instala todo con un clic, sin claves ni programas aparte."""

import html

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from ..core import settings
from ..installer.system import free_disk_gb, recommend_model, total_ram_gb
from .workers import InstallWorker, SelfTestWorker


def _yes():
    value = getattr(QMessageBox, "Yes", None)
    return value if value is not None else QMessageBox.StandardButton.Yes


class SetupDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Owen — modelo y configuración")
        self.setMinimumWidth(560)
        self.installer = settings.installer()
        self.ram = total_ram_gb()
        self._worker = None
        self._build_ui()
        self._load()

    # ------------------------------------------------------------------ UI
    def _build_ui(self):
        lay = QVBoxLayout(self)
        intro = QLabel("Owen funciona <b>en tu computadora</b>: sin claves de API, sin cuentas y sin "
                       "programas aparte. Sólo la primera instalación descarga el motor y el modelo; "
                       "después funciona sin Internet y tus datos no salen del equipo.")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        free = free_disk_gb(settings.data_dir())
        self.lbl_pc = QLabel("Tu equipo: %s de RAM · %s libres en disco" % (
            "%.0f GB" % self.ram if self.ram else "RAM desconocida",
            "%.1f GB" % free if free is not None else "?"))
        lay.addWidget(self.lbl_pc)

        self.mode_group = QButtonGroup(self)
        # --- local integrado
        box = QGroupBox()
        bl = QVBoxLayout(box)
        self.rb_local = QRadioButton("Asistente local integrado (recomendado)")
        bl.addWidget(self.rb_local)
        self.local_panel = QWidget()
        fl = QFormLayout(self.local_panel)
        self.cb_model = QComboBox()
        self.cb_model.currentIndexChanged.connect(self._refresh_local)
        fl.addRow("Modelo:", self.cb_model)
        self.lbl_desc = QLabel()
        self.lbl_desc.setWordWrap(True)
        fl.addRow(self.lbl_desc)
        self.lbl_state = QLabel()
        self.lbl_state.setWordWrap(True)
        fl.addRow(self.lbl_state)
        self.progress = QProgressBar()
        self.progress.hide()
        fl.addRow(self.progress)
        row = QHBoxLayout()
        self.b_install = QPushButton("Instalar")
        self.b_install.clicked.connect(self.install)
        self.b_cancel = QPushButton("Cancelar")
        self.b_cancel.clicked.connect(self.cancel_install)
        self.b_cancel.hide()
        self.b_import = QPushButton("Desde archivo…")
        self.b_import.setToolTip("Usar un modelo .gguf que ya tienes (p. ej. el que entrenaste en Colab). "
                                 "Se agrega a la lista sin copiarlo ni reemplazar a los demás.")
        self.b_import.clicked.connect(self.import_file)
        self.b_delete = QPushButton("Eliminar modelo")
        self.b_delete.clicked.connect(self.delete_model)
        self.b_catalog = QPushButton("Buscar modelos nuevos")
        self.b_catalog.setToolTip("Descarga la lista actualizada de modelos (no instala nada).")
        self.b_catalog.clicked.connect(self.update_catalog)
        for b in (self.b_install, self.b_cancel, self.b_import, self.b_delete):
            row.addWidget(b)
        row.addStretch(1)
        row.addWidget(self.b_catalog)
        fl.addRow(row)
        bl.addWidget(self.local_panel)
        lay.addWidget(box)

        # --- sólo reglas
        self.rb_rules = QRadioButton("Sólo reglas (0 MB): órdenes comunes como «pinta México de verde», "
                                     "«oculta la capa ríos», «buffer de 500 m a escuelas»")
        lay.addWidget(self.rb_rules)

        # --- ollama (avanzado)
        self.rb_ollama = QRadioButton("Avanzado: usar un Ollama que ya tengas instalado")
        lay.addWidget(self.rb_ollama)
        self.ollama_panel = QWidget()
        fo = QFormLayout(self.ollama_panel)
        self.ed_url = QLineEdit()
        self.ed_omodel = QLineEdit()
        fo.addRow("Dirección:", self.ed_url)
        fo.addRow("Modelo:", self.ed_omodel)
        lay.addWidget(self.ollama_panel)

        for rb in (self.rb_local, self.rb_rules, self.rb_ollama):
            self.mode_group.addButton(rb)
            rb.toggled.connect(self._mode_changed)

        # --- aprendizaje
        learn = QGroupBox("Opciones")
        lv = QVBoxLayout(learn)
        ll = QHBoxLayout()
        self.chk_learn = QCheckBox("Recordar las peticiones que funcionaron para mejorar (sólo en este equipo)")
        ll.addWidget(self.chk_learn, 1)
        self.b_forget = QPushButton()
        self.b_forget.clicked.connect(self.clear_memory)
        ll.addWidget(self.b_forget)
        lv.addLayout(ll)
        self.chk_code = QCheckBox("Modo avanzado: permitir que el modelo escriba código PyQGIS para tareas sin "
                                  "herramienta (siempre te muestra el código y pide confirmación)")
        lv.addWidget(self.chk_code)
        import os
        from qgis.PyQt.QtCore import QUrl
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        legal = QLabel('Owen funciona en tu equipo y no envía tus datos. <a href="%s">Aviso de privacidad</a> · '
                       '<a href="%s">Licencia GPL v2+</a>' % (
                           QUrl.fromLocalFile(os.path.join(base, "PRIVACIDAD.md")).toString(),
                           QUrl.fromLocalFile(os.path.join(base, "LICENSE")).toString()))
        legal.setObjectName("legalLabel")
        legal.setOpenExternalLinks(True)
        legal.setWordWrap(True)
        lv.addWidget(legal)
        lay.addWidget(learn)

        improve = QGroupBox("Mejorar el modelo")
        iv = QVBoxLayout(improve)
        self.lbl_fail = QLabel()
        self.lbl_fail.setWordWrap(True)
        iv.addWidget(self.lbl_fail)
        row3 = QHBoxLayout()
        self.b_selftest = QPushButton("Autoexamen")
        self.b_selftest.setToolTip("El modelo resuelve ~42 tareas de prueba sin tocar tu proyecto (10–30 min)")
        self.b_selftest.clicked.connect(self.run_selftest)
        b_export = QPushButton("Exportar fallos…")
        b_export.clicked.connect(self.export_failures)
        b_clear = QPushButton("Borrar fallos")
        b_clear.clicked.connect(self.clear_failures)
        for b in (self.b_selftest, b_export, b_clear):
            row3.addWidget(b)
        row3.addStretch(1)
        iv.addLayout(row3)
        lay.addWidget(improve)

        btns = QHBoxLayout()
        btns.addStretch(1)
        b_save = QPushButton("Guardar")
        b_save.setDefault(True)
        b_save.clicked.connect(self.save)
        b_close = QPushButton("Cerrar")
        b_close.clicked.connect(self.reject)
        btns.addWidget(b_save)
        btns.addWidget(b_close)
        lay.addLayout(btns)

    def _fill_models(self, selected):
        self.cb_model.blockSignals(True)
        self.cb_model.clear()
        rec = recommend_model(self.installer.models(), self.ram, self.installer.default_model_id())
        for m in self.installer.models():
            label = "%s · %.1f GB" % (m["name"], m["size_gb"])
            if m["id"] == rec:
                label += "  ✓ recomendado para tu equipo"
            self.cb_model.addItem(label, m["id"])
        idx = self.cb_model.findData(selected)
        self.cb_model.setCurrentIndex(max(idx, 0))
        self.cb_model.blockSignals(False)

    def _load(self):
        self._fill_models(settings.model_id(self.installer))
        mode = settings.mode()
        {settings.MODE_RULES: self.rb_rules, settings.MODE_OLLAMA: self.rb_ollama}.get(
            mode, self.rb_local).setChecked(True)
        self.ed_url.setText(settings.ollama_url())
        self.ed_omodel.setText(settings.ollama_model())
        self.chk_learn.setChecked(settings.learning_enabled())
        self.chk_code.setChecked(settings.code_enabled())
        self._refresh_memory()
        self._refresh_failures()
        self._mode_changed()
        self._refresh_local()

    def _mode_changed(self, *_):
        self.local_panel.setEnabled(self.rb_local.isChecked())
        self.ollama_panel.setVisible(self.rb_ollama.isChecked())

    def _refresh_memory(self):
        self.b_forget.setText("Olvidar (%d ejemplos)" % len(settings.memory()))

    def _refresh_local(self, *_):
        model_id = self.cb_model.currentData()
        if not model_id:
            return
        m = self.installer.model(model_id)
        warn = ""
        if self.ram and m.get("ram_gb", 0) > self.ram + 0.5:
            warn = " <b style='color:#c62828'>Tu equipo tiene menos RAM de la recomendada.</b>"
        self.lbl_desc.setText("%s Recomendado: %d GB de RAM. Licencia %s.%s"
                              % (html.escape(m["desc"]), m["ram_gb"], m.get("license", "?"), warn))
        rt = self.installer.runtime_installed()
        mi = self.installer.model_installed(model_id)
        if rt and mi:
            self.lbl_state.setText("<span style='color:#2e7d32'>● Instalado. Funciona sin Internet.</span>")
        else:
            missing = []
            if not rt:
                missing.append("motor llama.cpp (≈ 30 MB)")
            if not mi:
                missing.append("modelo (%.1f GB)" % m["size_gb"])
            self.lbl_state.setText("○ Falta descargar: %s. Se hace una sola vez." % ", ".join(missing))
        busy = self._worker is not None
        self.b_install.setEnabled(not (rt and mi) and not busy)
        self.b_install.setText("Instalado" if rt and mi else "Instalar")
        self.b_delete.setEnabled((mi or bool(m.get("local"))) and not busy)
        self.b_delete.setText("Quitar de la lista" if m.get("local") else "Eliminar modelo")
        self.b_import.setEnabled(not busy)

    # ------------------------------------------------------------ acciones
    def install(self):
        model_id = self.cb_model.currentData()
        m = self.installer.model(model_id)
        free = free_disk_gb(settings.data_dir())
        if free is not None and free < m["size_gb"] * 1.2 + 0.2:
            QMessageBox.warning(self, "Owen", "No hay espacio suficiente: se necesitan unos %.1f GB y hay %.1f GB."
                                % (m["size_gb"] * 1.2 + 0.2, free))
            return
        self.progress.setRange(0, 0)
        self.progress.show()
        self.b_cancel.show()
        self._worker = InstallWorker(self.installer, model_id, self)
        self._worker.progress.connect(self._on_progress)
        self._worker.finished_ok.connect(self._on_installed)
        self._worker.failed.connect(self._on_failed)
        self._refresh_local()
        self._worker.start()

    def cancel_install(self):
        if self._worker:
            self._worker.cancel()

    def _on_progress(self, label, done, total):
        if total > 0:
            self.progress.setRange(0, 1000)
            self.progress.setValue(int(1000 * done / total))
            self.progress.setFormat("%s — %.0f / %.0f MB" % (label, done / 1e6, total / 1e6))
        else:
            self.progress.setRange(0, 0)
            self.progress.setFormat(label)
        self.progress.setToolTip(label)

    def _finish(self):
        self._worker = None
        self.b_selftest.setEnabled(True)
        self.progress.hide()
        self.b_cancel.hide()
        self._refresh_local()

    def _on_installed(self):
        self._finish()
        QMessageBox.information(self, "Owen", "¡Listo! Owen ya funciona sin Internet.")

    def _on_failed(self, error):
        self._finish()
        QMessageBox.warning(self, "Owen", error)

    def import_file(self):
        """Usa un .gguf de la computadora tal como está (sin copiarlo) y lo agrega a la lista de modelos.

        Así no hace falta espacio extra en disco y los modelos anteriores (p. ej. la v1) se conservan para
        compararlos con el autoexamen.
        """
        import os
        from qgis.PyQt.QtWidgets import QFileDialog
        path, _ = QFileDialog.getOpenFileName(self, "Elige el modelo (.gguf)", os.path.expanduser("~"),
                                              "Modelos GGUF (*.gguf)")
        if not path:
            return
        if "download" in path.lower() or "descarga" in path.lower():
            if QMessageBox.question(
                    self, "Owen", "El modelo se usará desde esa carpeta, sin copiarlo. Si después limpias "
                    "«Descargas», Owen ya no lo encontrará.\n\nRecomendado: muévelo antes a una carpeta fija "
                    "(p. ej. Documentos\\Owen) y elígelo desde ahí.\n\n¿Usarlo desde Descargas de todos "
                    "modos?") != _yes():
                return
        try:
            model_id = self.installer.add_local_model(path)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Owen", str(exc))
            return
        self._fill_models(model_id)
        self._refresh_local()
        extra = "" if self.installer.runtime_installed() else (
            " Falta el motor (≈ 30 MB): pulsa «Instalar» para descargarlo.")
        QMessageBox.information(self, "Owen", "Listo: «%s» está en la lista de modelos y quedó elegido. Pulsa "
                                "«Guardar» para usarlo.%s" % (self.installer.model(model_id)["name"], extra))

    def delete_model(self):
        model_id = self.cb_model.currentData()
        local = self.installer.model(model_id).get("local")
        question = ("¿Quitar este modelo de la lista? El archivo .gguf no se borra." if local else
                    "¿Eliminar el modelo del disco? Podrás descargarlo de nuevo.")
        if QMessageBox.question(self, "Owen", question) != _yes():
            return
        from ..providers.llamacpp import SERVER
        SERVER.stop()
        try:
            self.installer.delete_model(model_id)
        except OSError as exc:
            QMessageBox.warning(self, "Owen", str(exc))
        if local:
            self._fill_models(self.installer.default_model_id())
        self._refresh_local()

    def update_catalog(self):
        wait = getattr(Qt, "WaitCursor", None)
        QApplication.setOverrideCursor(wait if wait is not None else Qt.CursorShape.WaitCursor)
        try:
            newer = self.installer.update_catalog()
        except Exception as exc:  # noqa: BLE001
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, "Owen", str(exc))
            return
        QApplication.restoreOverrideCursor()
        if newer:
            self._fill_models(self.cb_model.currentData())
            self._refresh_local()
            QMessageBox.information(self, "Owen", "Hay modelos nuevos en la lista.")
        else:
            QMessageBox.information(self, "Owen", "Ya tienes la lista de modelos más reciente.")

    # ---------------------------------------------------- mejorar el modelo
    def _refresh_failures(self):
        counts = settings.failures().summary()
        total = sum(counts.values())
        if not total:
            self.lbl_fail.setText("No hay fallos registrados. Owen guarda automáticamente lo que sale mal "
                                  "(y lo que marques con 👎) para convertirlo en nuevas lecciones.")
            return
        from ..core.feedback import KINDS
        detail = ", ".join("%s: %d" % (KINDS.get(k, k).lower(), v) for k, v in sorted(counts.items()))
        self.lbl_fail.setText("<b>%d casos registrados</b> (%s). Expórtalos y compártelos para entrenar la "
                              "siguiente versión del modelo." % (total, html.escape(detail)))

    def _test_chat(self):
        """Función chat del modelo elegido en este diálogo (sin el motor de reglas)."""
        import os
        if self.rb_rules.isChecked():
            raise RuntimeError("El modo «Sólo reglas» no usa modelo: elige el asistente local u Ollama.")
        if self.rb_ollama.isChecked():
            from ..providers.ollama import OllamaProvider
            prov = OllamaProvider(self.ed_omodel.text().strip(), self.ed_url.text().strip())
        else:
            from ..providers.llamacpp import LlamaCppProvider
            model_id = self.cb_model.currentData()
            prov = LlamaCppProvider(self.installer, model_id, os.path.join(settings.data_dir(), "logs"))
        ok, msg = prov.status()
        if not ok:
            raise RuntimeError(msg)
        return prov.chat

    def run_selftest(self):
        from ..core.selftest import load_cases
        if self._worker is not None:
            return
        try:
            chat = self._test_chat()
            cases = load_cases(settings.selftest_path())
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Owen", str(exc))
            return
        if QMessageBox.question(self, "Owen", "El modelo resolverá %d tareas de prueba (no se modifica tu "
                                "proyecto). Puede tardar 10–30 minutos según tu equipo. ¿Empezar?"
                                % len(cases)) != _yes():
            return
        self.progress.setRange(0, len(cases))
        self.progress.setValue(0)
        self.progress.setFormat("Autoexamen: %v / %m")
        self.progress.show()
        self.b_cancel.show()
        self._worker = SelfTestWorker(chat, cases, self)
        self._worker.progress.connect(self._on_selftest_progress)
        self._worker.finished_ok.connect(self._on_selftest_done)
        self._worker.failed.connect(self._on_failed)
        self.b_selftest.setEnabled(False)
        self._refresh_local()
        self._worker.start()

    def _on_selftest_progress(self, i, n, secs):
        self.progress.setValue(i)
        self.progress.setFormat("Autoexamen: %d / %d  (≈ %d s por tarea)" % (i, n, secs))

    def _on_selftest_done(self, summary, failures):
        self._finish()
        self.b_selftest.setEnabled(True)
        log = settings.failures()
        for f in failures:
            log.add("autoexamen", f["request"], messages=f["messages"], detail={
                "tipo": f["template"], "esperado": f["expected"], "obtenido": f["got"][:2000]})
        self._refresh_failures()
        import os
        try:
            with open(os.path.join(settings.data_dir(), "autoexamen_ultimo.txt"), "w", encoding="utf-8") as fh:
                fh.write(summary["report"])
        except OSError:
            pass
        o = summary["overall"]
        QMessageBox.information(self, "Owen — autoexamen", (
            "Tareas resueltas correctamente: %.0f%% (%d tareas)\n"
            "JSON válido %.0f%% · acción correcta %.0f%% · herramientas correctas %.0f%%\n\n"
            "Las %d tareas falladas se guardaron como casos para mejorar el modelo.\n\n%s")
            % (o["args"], summary["n"], o["valid"], o["action"], o["tools"], len(failures),
               summary["report"].split("\n\n", 1)[-1]))

    def export_failures(self):
        import os
        from qgis.PyQt.QtWidgets import QFileDialog
        log = settings.failures()
        if not len(log):
            QMessageBox.information(self, "Owen", "No hay fallos registrados todavía.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Guardar casos", os.path.join(
            os.path.expanduser("~"), "copiloto_fallos.jsonl"), "Casos de Owen (*.jsonl)")
        if not path:
            return
        with_ctx = QMessageBox.question(
            self, "Owen", "¿Incluir los nombres de capas y campos de tus proyectos? Ayudan a entender los "
            "fallos; si son confidenciales, elige «No».") == _yes()
        n = log.export(path, include_context=with_ctx)
        QMessageBox.information(self, "Owen", "Guardé %d casos en:\n%s\n\nCompártelo para crear nuevas "
                                                  "lecciones de entrenamiento." % (n, path))

    def clear_failures(self):
        if QMessageBox.question(self, "Owen", "¿Borrar todos los fallos registrados?") == _yes():
            settings.failures().clear()
            self._refresh_failures()

    def clear_memory(self):
        settings.memory().clear()
        self._refresh_memory()

    def save(self):
        mode = (settings.MODE_RULES if self.rb_rules.isChecked() else
                settings.MODE_OLLAMA if self.rb_ollama.isChecked() else settings.MODE_LOCAL)
        settings.set_("mode", mode)
        settings.set_("model_id", self.cb_model.currentData())
        settings.set_("ollama_url", self.ed_url.text().strip())
        settings.set_("ollama_model", self.ed_omodel.text().strip())
        settings.set_("learning", "true" if self.chk_learn.isChecked() else "false")
        settings.set_("allow_code", "true" if self.chk_code.isChecked() else "false")
        settings.set_("first_run_done", "true")
        if mode == settings.MODE_LOCAL and not (self.installer.runtime_installed()
                                                and self.installer.model_installed(self.cb_model.currentData())):
            QMessageBox.information(self, "Owen", "Mientras no instales el modelo, Owen funcionará "
                                                      "sólo con reglas (órdenes comunes).")
        self.accept()

    def reject(self):
        if self._worker:
            self._worker.cancel()
            self._worker.wait(5000)
        super().reject()

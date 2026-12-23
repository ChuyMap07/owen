"""Ejercicios cortos sin modificar el proyecto ni llamar al modelo."""
import json
import math
from qgis.PyQt.QtWidgets import QDialog, QLineEdit, QMessageBox, QPushButton, QVBoxLayout

from ..core import settings, practice_progress as P
from ..core.i18n import tr
from .automations import _label, _line, _Picker
from . import icons, theme
from .widgets import DialogHead, finish


class Practice(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("OwenPractice")
        self.setWindowTitle(tr("Práctica personalizada"))
        self.setStyleSheet(theme.dialog_qss(theme.tokens(self), self.objectName()))
        self.resize(530, 380)
        self.levels = P.read(settings.get(P.KEY, ""))
        box = QVBoxLayout(self)
        box.setContentsMargins(20, 18, 20, 18)
        t = theme.tokens(self)
        head = DialogHead(t, icons.book_icon, "", tr("Se guarda sólo el nivel de cada tema en este perfil."))
        self.title = head.title
        box.addWidget(head)
        self.topic = _Picker()
        self.topic.addItem(tr("Reforzar mis temas pendientes"), "")
        for k, title in P.TOPICS.items():
            self.topic.addItem(tr(title), k)
        box.addWidget(self.topic)
        self.question = _label("")
        box.addWidget(self.question)
        self.value = QLineEdit()
        self.value.setPlaceholderText(tr("Escribe sólo el número"))
        self.submit = QPushButton(tr("Comprobar"))
        theme.set_class(self.submit, "primary")
        self.submit.clicked.connect(self.grade)
        box.addLayout(_line(self.value, self.submit))
        self.comment = _label("")
        box.addWidget(self.comment, 1)
        reset = QPushButton(tr("Borrar progreso"))
        reset.clicked.connect(self.reset)
        self.forward = QPushButton(tr("Siguiente ejercicio"))
        self.forward.clicked.connect(self.next)
        for button in (reset, self.submit, self.forward):
            button.setAutoDefault(False)
        self.value.returnPressed.connect(self.grade)
        box.addLayout(_line(reset, self.forward))
        finish(self, t, ((self.submit, icons.check_icon), (reset, icons.trash_icon),
                         (self.forward, icons.chevron_right_icon)))
        self.current = None
        self.topic.currentIndexChanged.connect(self.next)
        self.next()

    def next(self, *_):
        self.current = self.topic.currentData() or P.recommend(self.levels, self.current)
        level = self.levels.get(self.current, 0)
        self.title.setText(tr(P.TOPICS[self.current]) + "   ·   " + tr("Nivel %d de 4") % (level+1))
        q, args, self.expected, self.hint = P.exercise(self.current, level)
        self.question.setText(tr(q) % args)
        self.comment.clear()
        self.value.clear()
        self.value.setEnabled(True)
        self.value.setFocus()
        self.submit.setEnabled(True)
        self.forward.setEnabled(False)

    def grade(self):
        if not self.submit.isEnabled():
            return
        try:
            value = float(self.value.text().replace(",", "."))
            if not math.isfinite(value):
                raise ValueError
        except ValueError:
            self.comment.setText(tr("Escribe sólo el número"))
            return
        correct = math.isclose(self.expected, value, abs_tol=1e-7)
        self.levels = P.update(self.levels, self.current, correct)
        settings.set_(P.KEY, json.dumps(self.levels))
        self.comment.setText((tr("Correcto") if correct else tr("Respuesta esperada · %g") % self.expected)
                             + "\n" + tr(self.hint))
        self.value.setEnabled(False)
        self.submit.setEnabled(False)
        self.forward.setEnabled(True)
        self.forward.setFocus()

    def reset(self):
        buttons = getattr(QMessageBox, "StandardButton", QMessageBox)
        if QMessageBox.question(self, "Owen", tr("¿Borrar el progreso de práctica de este perfil?"),
                                buttons.Yes | buttons.No, buttons.No) == buttons.Yes:
            self.levels = {}
            settings.set_(P.KEY, "")
            self.next()

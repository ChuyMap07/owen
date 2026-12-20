"""Dos proyectos y un panel abierto, sin modelos ni servicios externos."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from qgis.core import QgsApplication, QgsProject, Qgis
from owen.core import settings, share
from owen.tools.notes_tools import notes_context
from owen.tools.qgis_tools import QgisTools
from owen.ui.chat_dock import ChatDock
from owen.ui.setup_dialog import SetupDialog


def test(folder):
    project = QgsProject.instance()
    first, second = (str(Path(folder, name + ".qgz")) for name in ("Este", "Oeste"))
    assert project.write(first)
    data = settings.memory()
    assert data.key and settings.set_project_note(data, "Distancias en km")
    assert "Distancias en km" in notes_context()
    assert not settings.set_project_note(data, "postgresql://usuario@ejemplo")
    steps = [{"tool": "style_layer", "args": {"layer": "Hidrografía"}}]
    data.add("pinta los ríos", steps)
    data.add("pinta con password=ejemplo", steps)
    data.add("otro ejemplo", [{"tool": "f", "args": {"token": "ejemplo"}}])
    assert len(data) == 1
    tools = QgisTools(None)
    dock = ChatDock(None, tools, lambda: None)
    dock.agent.start_turn("capa conocida")
    dock.attachments.append("archivo")
    dock._sent.append("capa conocida")
    tools.result_order.append("viejo")
    generation = dock._generation
    project.clear()
    assert not dock.agent.messages and not dock._sent and not dock.attachments
    assert not tools.result_order and dock._generation > generation
    assert settings.memory().key is None
    assert settings.set_project_note(settings.memory(), "ejemplo temporal")
    project.clear()
    assert not settings.memory().note
    assert project.write(second)
    assert not len(dock.memory) and "Distancias en km" not in notes_context()
    assert not settings.set_project_note(data, "otro")
    assert project.read(first)
    assert len(dock.memory) == 1 and "Distancias en km" in notes_context()
    setup = SetupDialog()
    assert setup.project_note.text() == "Distancias en km"
    assert setup.b_forget.isEnabled()
    setup.clear_memory()
    assert not setup.b_forget.isEnabled()
    setup.project_note.setText("Superficies en hectáreas")
    with patch.object(settings, "set_"), patch.object(share, "set_enabled"):
        setup.save()
    assert dock.memory.note == "Superficies en hectáreas"
    assert not len(dock.memory) and not Path(data.path).exists()
    setup.close()
    dock.close()
    print("OK", Qgis.QGIS_VERSION, "memoria aislada y olvido inmediato")


with TemporaryDirectory() as folder:
    app = QgsApplication([], True, folder)
    app.initQgis()
    try:
        with patch.object(settings, "data_dir", return_value=folder), patch.object(
                settings, "mode", return_value=settings.MODE_RULES), patch.object(share, "flush_async"):
            test(folder)
    finally:
        QgsProject.instance().clear()
        app.exitQgis()

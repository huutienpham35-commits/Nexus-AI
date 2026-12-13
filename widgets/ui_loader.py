"""
TÁC GIẢ : PHẠM HỮU TIẾN
"""
from pathlib import Path
from PySide6.QtCore import QFile, QIODevice
from PySide6.QtUiTools import QUiLoader
from PySide6.QtWidgets import QWidget

class CustomUiLoader(QUiLoader):
    def __init__(self, base_instance=None, custom_widgets=None):
        super().__init__(base_instance)
        self.base_instance = base_instance
        self.custom_widgets = custom_widgets or {}
        for name, cls in self.custom_widgets.items():
            self.registerCustomWidget(cls)

    def createWidget(self, class_name, parent=None, name=""):
        if class_name in self.custom_widgets:
            widget = self.custom_widgets[class_name](parent)
            if name:
                widget.setObjectName(name)
            return widget
        return super().createWidget(class_name, parent, name)

def load_ui_file(ui_file_path: Path, parent: QWidget = None, custom_widgets=None) -> QWidget:

    ui_file = QFile(str(ui_file_path))
    if not ui_file.open(QIODevice.ReadOnly):
        raise FileNotFoundError(f"Could not open UI file: {ui_file_path}")

    loader = CustomUiLoader(parent, custom_widgets=custom_widgets)
    widget = loader.load(ui_file, parent)
    ui_file.close()

    if widget is None:
        raise RuntimeError(f"Failed to load UI file: {ui_file_path}")

    return widget

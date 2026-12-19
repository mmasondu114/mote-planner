"""Shared model selection for discovery, connected agents and chat."""

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import QComboBox

from .theme import COLORS, make_icon


class ModelPicker(QComboBox):
    def set_models(self, models: list[str], current: str, endpoints: dict[str, str]) -> None:
        def lightweight(mid: str) -> bool:
            return mid.endswith(("-low", "-sol")) or "flash" in mid or "-mini" in mid

        with QSignalBlocker(self):
            self.clear()
            choices = list(dict.fromkeys([*models, current] if current else models))
            for mid in sorted(choices, key=lambda value: not lightweight(value)):
                endpoint = endpoints.get(mid, "")
                suffix = ""
                if endpoint.startswith("local://gemini?"):
                    suffix = "  ·  Gemini CLI"
                elif endpoint.startswith("local://agy?"):
                    suffix = "  ·  agy"
                self.addItem(mid + suffix, mid)
                if lightweight(mid):
                    self.setItemIcon(self.count() - 1, make_icon("bolt", COLORS["brand"], 14))
                self.setItemData(self.count() - 1, mid + suffix, Qt.ItemDataRole.ToolTipRole)
            if current:
                self.setCurrentIndex(self.findData(current))
            self.view().setMinimumWidth(max(250, self.view().sizeHintForColumn(0) + 52))

    def model_id(self) -> str:
        text = self.currentText().strip()
        if self.currentIndex() >= 0 and text == self.itemText(self.currentIndex()):
            return self.currentData()
        return text

"""Sistema de Undo/Redo baseado em snapshots (espelhando Greenshot.Memento)."""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any, List, Optional, Tuple

from PIL import Image


@dataclass
class EditorSnapshot:
    image: Image.Image
    elements: List[Any]
    step_counter: int
    description: str = ""


class UndoManager:
    """Pilha de Desfazer/Refazer simples, segura e fácil de estender."""

    def __init__(self, max_history: int = 40) -> None:
        self.max_history = max_history
        self._undo: List[EditorSnapshot] = []
        self._redo: List[EditorSnapshot] = []

    def push(self, image: Image.Image, elements: List[Any], step_counter: int, description: str = "") -> None:
        snap = EditorSnapshot(
            image=image.copy(),
            elements=copy.deepcopy(elements),
            step_counter=step_counter,
            description=description,
        )
        self._undo.append(snap)
        if len(self._undo) > self.max_history:
            self._undo.pop(0)
        self._redo.clear()

    def can_undo(self) -> bool:
        return bool(self._undo)

    def can_redo(self) -> bool:
        return bool(self._redo)

    def undo(
        self, current_image: Image.Image, current_elements: List[Any], current_step_counter: int
    ) -> Optional[EditorSnapshot]:
        if not self._undo:
            return None
        self._redo.append(
            EditorSnapshot(
                image=current_image.copy(),
                elements=copy.deepcopy(current_elements),
                step_counter=current_step_counter,
            )
        )
        return self._undo.pop()

    def redo(
        self, current_image: Image.Image, current_elements: List[Any], current_step_counter: int
    ) -> Optional[EditorSnapshot]:
        if not self._redo:
            return None
        self._undo.append(
            EditorSnapshot(
                image=current_image.copy(),
                elements=copy.deepcopy(current_elements),
                step_counter=current_step_counter,
            )
        )
        return self._redo.pop()

    def clear(self) -> None:
        self._undo.clear()
        self._redo.clear()

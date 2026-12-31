"""Área de Cópias / Transferência com miniaturas, item ativo, salvar em lote e exportar PDF."""

from __future__ import annotations

import math
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, List, Optional, Tuple

from PIL import Image, ImageDraw

from .capture import save_image
from .clipboard import copy_files_to_clipboard, copy_image_to_clipboard

try:
    from pynput.keyboard import Controller as KbController
    from pynput.keyboard import Key
except Exception:
    KbController = None
    Key = None


@dataclass
class ClipItem:
    image: Image.Image
    title: str
    created_at: str = field(default_factory=lambda: datetime.now().strftime("%H:%M:%S"))
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    selected: bool = False
    _thumb_cache: Optional[Image.Image] = field(default=None, repr=False, compare=False)
    _thumb_size: Tuple[int, int] = field(default=(0, 0), repr=False, compare=False)

    def thumbnail(self, max_w: int = 136, max_h: int = 86) -> Image.Image:
        if self._thumb_cache is None or self._thumb_size != (max_w, max_h):
            th = self.image.convert("RGB").copy()
            th.thumbnail((max_w, max_h), Image.Resampling.LANCZOS)
            self._thumb_cache = th
            self._thumb_size = (max_w, max_h)
        return self._thumb_cache

    def invalidate_thumb(self) -> None:
        self._thumb_cache = None
        self._thumb_size = (0, 0)


class ClipboardHistory:
    """Mantém o histórico de capturas/cópias, item ativo no editor e notifica a UI."""

    def __init__(self, max_items: int = 40) -> None:
        self.max_items = max_items
        self.items: List[ClipItem] = []
        self.active_item_id: Optional[str] = None
        self._listeners: List[Callable[[], None]] = []

    def subscribe(self, fn: Callable[[], None]) -> None:
        if fn not in self._listeners:
            self._listeners.append(fn)

    def unsubscribe(self, fn: Callable[[], None]) -> None:
        if fn in self._listeners:
            self._listeners.remove(fn)

    def _notify(self) -> None:
        for fn in list(self._listeners):
            try:
                fn()
            except Exception:
                pass

    def add(self, image: Image.Image, title: str = "Captura", select: bool = False, set_active: bool = True) -> ClipItem:
        item = ClipItem(image=image.copy().convert("RGBA"), title=title, selected=select)
        self.items.insert(0, item)
        if len(self.items) > self.max_items:
            self.items = self.items[: self.max_items]
        if set_active:
            self.active_item_id = item.id
        self._notify()
        return item

    def set_active(self, item_id: Optional[str]) -> None:
        if self.active_item_id != item_id:
            self.active_item_id = item_id
            self._notify()

    def update_image(self, item_id: str, image: Image.Image) -> None:
        item = self.get_by_id(item_id)
        if item is not None:
            item.image = image.copy().convert("RGBA")
            item.invalidate_thumb()
            self._notify()

    def remove(self, item_id: str) -> None:
        self.items = [it for it in self.items if it.id != item_id]
        if self.active_item_id == item_id:
            self.active_item_id = self.items[0].id if self.items else None
        self._notify()

    def clear(self) -> None:
        self.items.clear()
        self.active_item_id = None
        self._notify()

    def toggle_select(self, item_id: str) -> None:
        for it in self.items:
            if it.id == item_id:
                it.selected = not it.selected
                break
        self._notify()

    def select_all(self, value: bool = True) -> None:
        for it in self.items:
            it.selected = value
        self._notify()

    def get_selected(self) -> List[ClipItem]:
        return [it for it in self.items if it.selected]

    def get_by_id(self, item_id: str) -> Optional[ClipItem]:
        for it in self.items:
            if it.id == item_id:
                return it
        return None


def export_items_to_temp_files(items: List[ClipItem], temp_dir: Path) -> List[Path]:
    """Salva os itens selecionados em arquivos PNG separados (para CF_HDROP ou anexos)."""
    temp_dir.mkdir(parents=True, exist_ok=True)
    paths: List[Path] = []
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    for idx, it in enumerate(items, start=1):
        safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in it.title)[:24] or "captura"
        p = temp_dir / f"{stamp}_{idx:02d}_{safe}.png"
        it.image.save(p, format="PNG")
        paths.append(p)
    return paths


def save_items_sequentially(
    items: List[ClipItem],
    folder: Path,
    base_name: str,
    fmt: str = "PNG",
    jpeg_quality: int = 92,
) -> List[Path]:
    """Salva todas as imagens selecionadas como arquivos separados numerados (ex: relatorio_01.png)."""
    folder.mkdir(parents=True, exist_ok=True)
    ext = fmt.lower()
    if ext == "jpeg":
        ext = "jpg"
    clean_base = "".join(c if c.isalnum() or c in " -_" else "_" for c in base_name).strip() or "captura"
    pad = max(2, len(str(len(items))))
    saved: List[Path] = []
    for idx, it in enumerate(items, start=1):
        p = folder / f"{clean_base}_{idx:0{pad}d}.{ext}"
        save_image(it.image, p, fmt=fmt, jpeg_quality=jpeg_quality)
        saved.append(p)
    return saved


def _grid_for_count(per_page: int, landscape: bool) -> Tuple[int, int]:
    """Retorna (cols, rows) ideal para a quantidade de imagens por página."""
    if per_page <= 1:
        return (1, 1)
    if per_page == 2:
        return (2, 1) if landscape else (1, 2)
    if per_page == 3:
        return (3, 1) if landscape else (1, 3)
    if per_page == 4:
        return (2, 2)
    if per_page <= 6:
        return (3, 2) if landscape else (2, 3)
    if per_page <= 8:
        return (4, 2) if landscape else (2, 4)
    cols = math.ceil(math.sqrt(per_page))
    rows = math.ceil(per_page / cols)
    return (cols, rows) if landscape else (rows, cols)


def export_items_to_pdf(
    items: List[ClipItem],
    out_path: Path,
    per_page: int = 1,
    orientation: str = "portrait",
    margin: int = 56,
    gap: int = 28,
) -> Path:
    """Exporta as imagens selecionadas para um único PDF A4 (150 DPI, nítido e leve)."""
    if not items:
        raise ValueError("Nenhuma imagem para exportar.")
    landscape = orientation.lower().startswith("p") and orientation.lower() in ("paisagem", "landscape")
    if orientation.lower() in ("landscape", "paisagem"):
        landscape = True
    elif orientation.lower() in ("portrait", "retrato"):
        landscape = False

    # A4 em 150 DPI: 1240 x 1754 px (ou invertido em paisagem)
    page_w, page_h = (1754, 1240) if landscape else (1240, 1754)
    per_page = max(1, int(per_page))
    cols, rows = _grid_for_count(per_page, landscape)

    cell_w = (page_w - margin * 2 - gap * (cols - 1)) / cols
    cell_h = (page_h - margin * 2 - gap * (rows - 1)) / rows

    pages: List[Image.Image] = []
    for start in range(0, len(items), per_page):
        chunk = items[start : start + per_page]
        page = Image.new("RGB", (page_w, page_h), (255, 255, 255))
        draw = ImageDraw.Draw(page)
        for i, it in enumerate(chunk):
            r = i // cols
            c = i % cols
            x0 = margin + c * (cell_w + gap)
            y0 = margin + r * (cell_h + gap)
            im = it.image.convert("RGB")
            scale = min(cell_w / max(1, im.width), cell_h / max(1, im.height))
            nw = max(1, int(round(im.width * scale)))
            nh = max(1, int(round(im.height * scale)))
            resized = im.resize((nw, nh), Image.Resampling.LANCZOS)
            px = int(round(x0 + (cell_w - nw) / 2))
            py = int(round(y0 + (cell_h - nh) / 2))
            page.paste(resized, (px, py))
            draw.rectangle((px - 1, py - 1, px + nw, py + nh), outline=(210, 214, 220), width=1)
        pages.append(page)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    first, rest = pages[0], pages[1:]
    first.save(out_path, "PDF", resolution=150.0, save_all=True, append_images=rest)
    return out_path


def copy_items_as_files(items: List[ClipItem], temp_dir: Path) -> bool:
    """Copia todas as imagens selecionadas como arquivos separados no clipboard (CF_HDROP)."""
    if not items:
        return False
    paths = export_items_to_temp_files(items, temp_dir)
    return copy_files_to_clipboard(paths)


def paste_items_separately_async(
    items: List[ClipItem],
    initial_delay_s: float = 2.0,
    between_delay_s: float = 0.45,
    press_enter_between: bool = True,
    on_status: Optional[Callable[[str], None]] = None,
    on_done: Optional[Callable[[], None]] = None,
) -> None:
    """Cola cada imagem selecionada separadamente no app em foco via Ctrl+V sequencial."""
    if not items or KbController is None or Key is None:
        if on_status:
            on_status("pynput indisponível para colagem sequencial.")
        if on_done:
            on_done()
        return

    ordered = list(items)

    def _worker() -> None:
        kb = KbController()
        for sec in range(int(initial_delay_s), 0, -1):
            if on_status:
                on_status(f"Clique no destino! Colando {len(ordered)} imagem(ns) em {sec}s...")
            time.sleep(1.0)

        for idx, it in enumerate(ordered, start=1):
            if on_status:
                on_status(f"Colando {idx}/{len(ordered)}: {it.title}...")
            copy_image_to_clipboard(it.image)
            time.sleep(0.18)
            kb.press(Key.ctrl)
            kb.press("v")
            kb.release("v")
            kb.release(Key.ctrl)
            if press_enter_between and idx < len(ordered):
                time.sleep(0.12)
                kb.press(Key.enter)
                kb.release(Key.enter)
            time.sleep(between_delay_s)

        if on_status:
            on_status(f"Concluído! {len(ordered)} imagem(ns) coladas separadamente.")
        if on_done:
            on_done()

    t = threading.Thread(target=_worker, daemon=True)
    t.start()

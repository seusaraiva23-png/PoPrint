"""Motor de captura (espelhando Greenshot.Plugin.CaptureMode e WindowCapture)."""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional, Tuple

import mss
from PIL import Image

from .clipboard import read_image_from_clipboard
from .config import AppConfig


@dataclass
class CaptureResult:
    image: Image.Image
    mode: str
    title: str = ""
    region: Optional[Tuple[int, int, int, int]] = None  # left, top, width, height


def enable_dpi_awareness() -> None:
    """Ativa DPI awareness no Windows para coordenadas pixel-exatas em telas com escala."""
    if sys.platform != "win32":
        return
    try:
        # Per-monitor v2 quando disponível
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        return
    except Exception:
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        return
    except Exception:
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def get_virtual_screen_rect() -> Tuple[int, int, int, int]:
    """Retorna (left, top, width, height) cobrindo todos os monitores."""
    with mss.mss() as sct:
        mon = sct.monitors[0]
        return mon["left"], mon["top"], mon["width"], mon["height"]


def capture_rect(left: int, top: int, width: int, height: int) -> Image.Image:
    width = max(1, int(width))
    height = max(1, int(height))
    with mss.mss() as sct:
        raw = sct.grab({"left": int(left), "top": int(top), "width": width, "height": height})
        return Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX").convert("RGBA")


def capture_fullscreen() -> CaptureResult:
    left, top, width, height = get_virtual_screen_rect()
    img = capture_rect(left, top, width, height)
    return CaptureResult(image=img, mode="FullScreen", title="Tela Cheia", region=(left, top, width, height))


def _get_window_title(hwnd: int) -> str:
    if sys.platform != "win32" or not hwnd:
        return ""
    length = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
    if length <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(length + 1)
    ctypes.windll.user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


def _get_window_bounds(hwnd: int) -> Optional[Tuple[int, int, int, int]]:
    """Usa DwmGetWindowAttribute(DWMWA_EXTENDED_FRAME_BOUNDS) para evitar bordas invisíveis."""
    if sys.platform != "win32" or not hwnd:
        return None
    rect = wintypes.RECT()
    DWMWA_EXTENDED_FRAME_BOUNDS = 9
    try:
        res = ctypes.windll.dwmapi.DwmGetWindowAttribute(
            hwnd, DWMWA_EXTENDED_FRAME_BOUNDS, ctypes.byref(rect), ctypes.sizeof(rect)
        )
        if res == 0 and rect.right > rect.left and rect.bottom > rect.top:
            return (rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top)
    except Exception:
        pass
    if ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        if rect.right > rect.left and rect.bottom > rect.top:
            return (rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top)
    return None


def capture_active_window() -> Optional[CaptureResult]:
    if sys.platform != "win32":
        return capture_fullscreen()
    hwnd = ctypes.windll.user32.GetForegroundWindow()
    if not hwnd:
        return None
    bounds = _get_window_bounds(hwnd)
    if not bounds:
        return None
    left, top, width, height = bounds
    img = capture_rect(left, top, width, height)
    title = _get_window_title(hwnd) or "Janela Ativa"
    return CaptureResult(image=img, mode="ActiveWindow", title=title, region=bounds)


def capture_last_region(config: AppConfig) -> Optional[CaptureResult]:
    if not config.last_region or len(config.last_region) != 4:
        return None
    left, top, width, height = (int(v) for v in config.last_region)
    if width <= 0 or height <= 0:
        return None
    img = capture_rect(left, top, width, height)
    return CaptureResult(image=img, mode="LastRegion", title="Última Região", region=(left, top, width, height))


def capture_from_clipboard() -> Optional[CaptureResult]:
    img = read_image_from_clipboard()
    if img is None:
        return None
    return CaptureResult(image=img, mode="Clipboard", title="Área de Transferência")


def capture_from_file(path: Path) -> CaptureResult:
    img = Image.open(path).convert("RGBA")
    return CaptureResult(image=img, mode="File", title=path.stem)


def build_output_path(config: AppConfig, title: str = "") -> Path:
    out_dir = config.ensure_output_dir()
    stamp = datetime.now().strftime(config.filename_pattern)
    ext = config.output_format.lower()
    if ext == "jpeg":
        ext = "jpg"
    safe_title = "".join(c if c.isalnum() or c in " -_" else "_" for c in title).strip()
    if safe_title and safe_title not in ("Tela Cheia", "Região", "Última Região"):
        name = f"{stamp}_{safe_title[:32]}.{ext}"
    else:
        name = f"{stamp}.{ext}"
    candidate = out_dir / name
    i = 1
    while candidate.exists():
        candidate = out_dir / f"{candidate.stem}_{i}.{ext}"
        i += 1
    return candidate


def save_image(img: Image.Image, path: Path, fmt: Optional[str] = None, jpeg_quality: int = 92) -> Path:
    target_fmt = (fmt or path.suffix.lstrip(".") or "PNG").upper()
    if target_fmt == "JPG":
        target_fmt = "JPEG"
    if target_fmt in ("JPEG", "BMP"):
        img_to_save = img.convert("RGB")
    else:
        img_to_save = img
    kwargs = {}
    if target_fmt == "JPEG":
        kwargs["quality"] = int(jpeg_quality)
        kwargs["optimize"] = True
    elif target_fmt == "WEBP":
        kwargs["quality"] = int(jpeg_quality)
    img_to_save.save(path, format=target_fmt, **kwargs)
    return path

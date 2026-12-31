"""Integração nativa com a área de transferência do Windows via ctypes (CF_DIB)."""

from __future__ import annotations

import ctypes
import io
import struct
import sys
from pathlib import Path
from typing import List, Optional, Sequence

from PIL import Image, ImageGrab

CF_DIB = 8
CF_HDROP = 15
GMEM_MOVEABLE = 0x0002

if sys.platform == "win32":
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    kernel32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalUnlock.restype = ctypes.c_bool
    kernel32.GlobalFree.argtypes = [ctypes.c_void_p]
    kernel32.GlobalFree.restype = ctypes.c_void_p
    user32.OpenClipboard.argtypes = [ctypes.c_void_p]
    user32.OpenClipboard.restype = ctypes.c_bool
    user32.CloseClipboard.argtypes = []
    user32.CloseClipboard.restype = ctypes.c_bool
    user32.EmptyClipboard.argtypes = []
    user32.EmptyClipboard.restype = ctypes.c_bool
    user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
    user32.SetClipboardData.restype = ctypes.c_void_p


def copy_image_to_clipboard(img: Image.Image) -> bool:
    """Copia uma imagem PIL para a área de transferência do Windows como CF_DIB."""
    if sys.platform != "win32":
        return False

    buf = io.BytesIO()
    img.convert("RGB").save(buf, "BMP")
    # Remove os 14 bytes do BITMAPFILEHEADER; o restante é exatamente um DIB válido.
    dib_data = buf.getvalue()[14:]

    h_mem = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(dib_data))
    if not h_mem:
        return False

    ptr = kernel32.GlobalLock(h_mem)
    if not ptr:
        kernel32.GlobalFree(h_mem)
        return False

    try:
        ctypes.memmove(ptr, dib_data, len(dib_data))
    finally:
        kernel32.GlobalUnlock(h_mem)

    if not user32.OpenClipboard(None):
        kernel32.GlobalFree(h_mem)
        return False

    try:
        user32.EmptyClipboard()
        res = user32.SetClipboardData(CF_DIB, h_mem)
        if not res:
            kernel32.GlobalFree(h_mem)
            return False
        # Após SetClipboardData bem-sucedido, o sistema assume a posse de h_mem.
        return True
    finally:
        user32.CloseClipboard()


def read_image_from_clipboard() -> Optional[Image.Image]:
    """Lê uma imagem da área de transferência, se houver."""
    try:
        data = ImageGrab.grabclipboard()
        if isinstance(data, Image.Image):
            return data.convert("RGBA")
        if isinstance(data, list) and data:
            first = data[0]
            return Image.open(first).convert("RGBA")
    except Exception:
        return None
    return None


def copy_files_to_clipboard(paths: Sequence[Path]) -> bool:
    """Copia uma ou mais imagens como arquivos separados via CF_HDROP (Explorer/WhatsApp/Email)."""
    if sys.platform != "win32" or not paths:
        return False

    # Estrutura DROPFILES (20 bytes): pFiles(I), pt.x(i), pt.y(i), fNC(i), fWide(i)
    dropfiles = struct.pack("IIIII", 20, 0, 0, 0, 1)
    file_list = "\0".join(str(Path(p).resolve()) for p in paths) + "\0\0"
    payload = dropfiles + file_list.encode("utf-16le")

    h_mem = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(payload))
    if not h_mem:
        return False

    ptr = kernel32.GlobalLock(h_mem)
    if not ptr:
        kernel32.GlobalFree(h_mem)
        return False

    try:
        ctypes.memmove(ptr, payload, len(payload))
    finally:
        kernel32.GlobalUnlock(h_mem)

    if not user32.OpenClipboard(None):
        kernel32.GlobalFree(h_mem)
        return False

    try:
        user32.EmptyClipboard()
        res = user32.SetClipboardData(CF_HDROP, h_mem)
        if not res:
            kernel32.GlobalFree(h_mem)
            return False
        return True
    finally:
        user32.CloseClipboard()

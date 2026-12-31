"""Captura com rolagem automática e emenda inteligente de frames (100% Pillow, sem OpenCV/NumPy)."""

from __future__ import annotations

import threading
import time
import tkinter as tk
from typing import Callable, List, Optional, Tuple

from PIL import Image, ImageChops, ImageStat

from .capture import CaptureResult, capture_rect

try:
    from pynput import keyboard as _pynput_kb
    from pynput.mouse import Controller as _MouseController
except Exception:
    _pynput_kb = None
    _MouseController = None


def _frames_are_equal(a: Image.Image, b: Image.Image, threshold: float = 0.8) -> bool:
    """Detecta se a página chegou ao fim (frames praticamente idênticos)."""
    sa = a.convert("RGB").resize((180, 120), Image.Resampling.BILINEAR)
    sb = b.convert("RGB").resize((180, 120), Image.Resampling.BILINEAR)
    diff = ImageChops.difference(sa, sb)
    mean_err = sum(ImageStat.Stat(diff).mean) / 3.0
    return mean_err < threshold


def _find_vertical_shift(prev_img: Image.Image, curr_img: Image.Image) -> Optional[int]:
    """Encontra quantos pixels a página rolou para baixo (dy > 0) usando apenas Pillow."""
    w, h = prev_img.size
    if h < 120 or w < 40:
        return None

    # Reduz para busca rápida mantendo proporção vertical
    scale = min(1.0, 260.0 / w)
    sw = max(32, int(round(w * scale)))
    sh = max(64, int(round(h * scale)))

    pg = prev_img.convert("L").resize((sw, sh), Image.Resampling.BILINEAR)
    cg = curr_img.convert("L").resize((sw, sh), Image.Resampling.BILINEAR)

    mx = max(4, int(sw * 0.04))
    strip_h = max(20, int(sh * 0.14))
    ref_y2 = int(sh * 0.88)
    ref_y1 = max(int(sh * 0.30), ref_y2 - strip_h)
    tpl_h = ref_y2 - ref_y1
    if tpl_h < 14:
        return None

    template = pg.crop((mx, ref_y1, sw - mx, ref_y2))

    # Busca grossa (passo 2px)
    best_y = None
    best_err = float("inf")
    for y in range(0, ref_y1, 2):
        cand = cg.crop((mx, y, sw - mx, y + tpl_h))
        err = ImageStat.Stat(ImageChops.difference(cand, template)).mean[0]
        if err < best_err:
            best_err = err
            best_y = y

    if best_y is None:
        return None

    # Refino fino (passo 1px) em volta do melhor ponto
    for y in range(max(0, best_y - 2), min(ref_y1, best_y + 3)):
        cand = cg.crop((mx, y, sw - mx, y + tpl_h))
        err = ImageStat.Stat(ImageChops.difference(cand, template)).mean[0]
        if err < best_err:
            best_err = err
            best_y = y

    if best_err > 18.0:
        return None

    dy_scaled = ref_y1 - best_y
    if dy_scaled <= 2:
        return 0
    return max(0, min(h, int(round(dy_scaled / scale))))


def stitch_frames(frames: List[Image.Image]) -> Image.Image:
    """Emenda uma lista de frames verticais removendo sobreposições automaticamente."""
    if not frames:
        raise ValueError("Nenhum frame para emendar.")
    if len(frames) == 1:
        return frames[0].convert("RGBA")

    w = frames[0].width
    strips: List[Image.Image] = [frames[0].convert("RGBA")]
    total_h = frames[0].height

    prev = frames[0]
    for curr in frames[1:]:
        if _frames_are_equal(prev, curr):
            continue
        dy = _find_vertical_shift(prev, curr)
        if dy is None:
            dy = int(curr.height * 0.65)
        if dy <= 4:
            continue
        crop_top = max(0, curr.height - dy)
        new_strip = curr.crop((0, crop_top, w, curr.height)).convert("RGBA")
        strips.append(new_strip)
        total_h += new_strip.height
        prev = curr

    canvas = Image.new("RGBA", (w, total_h), (255, 255, 255, 255))
    y_cursor = 0
    for s in strips:
        canvas.paste(s, (0, y_cursor))
        y_cursor += s.height
    return canvas


class ScrollingCaptureSession:
    """Executa a captura com rolagem em background com selo flutuante e cancelamento via ESC."""

    def __init__(
        self,
        master: tk.Misc,
        region: Tuple[int, int, int, int],
        on_done: Callable[[Optional[CaptureResult]], None],
        scroll_clicks: int = -6,
        settle_delay_s: float = 0.38,
        max_frames: int = 25,
    ) -> None:
        self.master = master
        self.region = region  # (left, top, width, height)
        self.on_done = on_done
        self.scroll_clicks = scroll_clicks
        self.settle_delay_s = settle_delay_s
        self.max_frames = max_frames

        self._stop_event = threading.Event()
        self._esc_listener = None
        self._toast: Optional[tk.Toplevel] = None
        self._toast_lbl: Optional[tk.Label] = None

    def start(self) -> None:
        self._build_toast()
        if _pynput_kb is not None:
            def _on_key(key):
                if key == _pynput_kb.Key.esc:
                    self._stop_event.set()
                    return False

            try:
                self._esc_listener = _pynput_kb.Listener(on_press=_on_key)
                self._esc_listener.daemon = True
                self._esc_listener.start()
            except Exception:
                self._esc_listener = None

        t = threading.Thread(target=self._worker, daemon=True)
        t.start()

    def _build_toast(self) -> None:
        self._toast = tk.Toplevel(self.master)
        self._toast.overrideredirect(True)
        self._toast.attributes("-topmost", True)
        self._toast.configure(bg="#141820")
        sw = self.master.winfo_screenwidth()
        self._toast.geometry(f"330x44+{sw - 350}+20")
        frame = tk.Frame(self._toast, bg="#141820", highlightbackground="#00B0FF", highlightthickness=2, padx=12, pady=8)
        frame.pack(fill="both", expand=True)
        self._toast_lbl = tk.Label(
            frame,
            text="Rolando página... (#1)  •  ESC para parar",
            bg="#141820",
            fg="#FFFFFF",
            font=("Segoe UI", 9, "bold"),
        )
        self._toast_lbl.pack()

    def _update_toast(self, text: str) -> None:
        if self._toast_lbl is not None and self._toast is not None:
            try:
                self._toast_lbl.configure(text=text)
            except Exception:
                pass

    def _cleanup_and_finish(self, result: Optional[CaptureResult]) -> None:
        if self._esc_listener is not None:
            try:
                self._esc_listener.stop()
            except Exception:
                pass
            self._esc_listener = None
        if self._toast is not None:
            try:
                self._toast.destroy()
            except Exception:
                pass
            self._toast = None
        self.on_done(result)

    def _worker(self) -> None:
        left, top, width, height = self.region
        frames: List[Image.Image] = []
        mouse = _MouseController() if _MouseController is not None else None

        try:
            if mouse is not None:
                mouse.position = (left + width // 2, top + height // 2)
                time.sleep(0.18)

            first = capture_rect(left, top, width, height)
            frames.append(first)
            unchanged_streak = 0

            for _ in range(2, self.max_frames + 1):
                if self._stop_event.is_set():
                    break
                self.master.after(
                    0,
                    lambda n=len(frames): self._update_toast(f"Rolando página... ({n} quadros)  •  ESC para concluir"),
                )
                if mouse is None:
                    break
                mouse.scroll(0, self.scroll_clicks)
                time.sleep(self.settle_delay_s)

                if self._stop_event.is_set():
                    break

                nxt = capture_rect(left, top, width, height)
                if _frames_are_equal(frames[-1], nxt):
                    unchanged_streak += 1
                    if unchanged_streak >= 2:
                        break
                    continue
                unchanged_streak = 0
                frames.append(nxt)

            stitched = stitch_frames(frames)
            res = CaptureResult(
                image=stitched,
                mode="Scrolling",
                title=f"Página Rolada ({len(frames)}x)",
                region=self.region,
            )
            self.master.after(0, lambda r=res: self._cleanup_and_finish(r))
        except Exception:
            self.master.after(0, lambda: self._cleanup_and_finish(None))

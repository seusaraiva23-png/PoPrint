"""Overlay interativo de captura de região (espelhando Greenshot.Forms.CaptureForm)."""

from __future__ import annotations

import tkinter as tk
from typing import Callable, Optional, Tuple

from PIL import Image, ImageEnhance, ImageTk

from .capture import CaptureResult, capture_rect, get_virtual_screen_rect

try:
    from pynput import keyboard as _pynput_kb
except Exception:
    _pynput_kb = None


class RegionCaptureOverlay:
    """Tela congelada em tela cheia com máscara escura, recorte nítido, mira e lupa."""

    def __init__(
        self,
        master: tk.Misc,
        on_captured: Callable[[Optional[CaptureResult]], None],
        show_magnifier: bool = True,
        hint_text: Optional[str] = None,
    ) -> None:
        self.master = master
        self.on_captured = on_captured
        self.show_magnifier = show_magnifier
        self._closed = False
        self._esc_listener = None

        self.left, self.top, self.width, self.height = get_virtual_screen_rect()
        self.full_image: Image.Image = capture_rect(self.left, self.top, self.width, self.height)
        self.dimmed_image: Image.Image = ImageEnhance.Brightness(
            self.full_image.convert("RGB")
        ).enhance(0.45)

        self.win = tk.Toplevel(master)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.geometry(f"{self.width}x{self.height}+{self.left}+{self.top}")
        self.win.configure(cursor="crosshair")

        self.canvas = tk.Canvas(
            self.win,
            width=self.width,
            height=self.height,
            highlightthickness=0,
            bd=0,
        )
        self.canvas.pack(fill="both", expand=True)

        self._tk_dimmed = ImageTk.PhotoImage(self.dimmed_image)
        self._tk_crop: Optional[ImageTk.PhotoImage] = None
        self._tk_mag: Optional[ImageTk.PhotoImage] = None

        self.canvas.create_image(0, 0, anchor="nw", image=self._tk_dimmed)

        # Itens dinâmicos
        self._cross_h = self.canvas.create_line(0, 0, self.width, 0, fill="#64B5F6", width=1, dash=(4, 4))
        self._cross_v = self.canvas.create_line(0, 0, 0, self.height, fill="#64B5F6", width=1, dash=(4, 4))
        self._crop_item = self.canvas.create_image(0, 0, anchor="nw")
        self._rect_item = self.canvas.create_rectangle(0, 0, 0, 0, outline="#4FC3F7", width=2)
        self._badge_bg = self.canvas.create_rectangle(0, 0, 0, 0, fill="#1E1E1E", outline="#4FC3F7", width=1)
        self._badge_text = self.canvas.create_text(
            0, 0, text="", fill="#FFFFFF", font=("Segoe UI", 10, "bold"), anchor="nw"
        )
        self._mag_border = self.canvas.create_rectangle(0, 0, 0, 0, outline="#FFFFFF", width=2)
        self._mag_item = self.canvas.create_image(0, 0, anchor="nw")
        self._mag_cross_h = self.canvas.create_line(0, 0, 0, 0, fill="#FF5252", width=1)
        self._mag_cross_v = self.canvas.create_line(0, 0, 0, 0, fill="#FF5252", width=1)
        self._mag_label_bg = self.canvas.create_rectangle(0, 0, 0, 0, fill="#1E1E1E", outline="#FFFFFF")
        self._mag_label = self.canvas.create_text(
            0, 0, text="", fill="#FFFFFF", font=("Consolas", 9), anchor="nw"
        )

        # Hint inicial
        msg = hint_text or "Arraste para selecionar a região  •  ESC ou botão direito para cancelar"
        self._hint_bg = self.canvas.create_rectangle(
            self.width // 2 - 280, 18, self.width // 2 + 280, 54, fill="#141820", outline="#4FC3F7", width=2
        )
        self._hint_text = self.canvas.create_text(
            self.width // 2,
            36,
            text=msg,
            fill="#FFFFFF",
            font=("Segoe UI", 10, "bold"),
        )

        self._dragging = False
        self._start_x = 0
        self._start_y = 0

        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Button-3>", lambda _e: self._cancel())
        self.win.bind("<Escape>", lambda _e: self._cancel())
        self.canvas.bind("<Escape>", lambda _e: self._cancel())
        self.win.bind_all("<Escape>", self._on_global_escape, add="+")
        self.win.protocol("WM_DELETE_WINDOW", self._cancel)

        self.win.update_idletasks()
        self.win.lift()
        self.win.focus_force()
        self.canvas.focus_set()
        try:
            self.win.grab_set()
        except Exception:
            pass
        # Garante foco no Windows overrideredirect e listener global de ESC durante a captura
        self.win.after(20, lambda: self.win.focus_force() if not self._closed else None)
        if _pynput_kb is not None:
            def _on_key(key):
                if key == _pynput_kb.Key.esc and not self._closed:
                    try:
                        self.master.after(0, self._cancel)
                    except Exception:
                        pass
            try:
                self._esc_listener = _pynput_kb.Listener(on_press=_on_key)
                self._esc_listener.daemon = True
                self._esc_listener.start()
            except Exception:
                self._esc_listener = None

    def _on_global_escape(self, _event: tk.Event) -> str:
        self._cancel()
        return "break"

    def _on_press(self, event: tk.Event) -> None:
        self._dragging = True
        self._start_x = event.x
        self._start_y = event.y
        self.canvas.itemconfigure(self._hint_bg, state="hidden")
        self.canvas.itemconfigure(self._hint_text, state="hidden")

    def _on_motion(self, event: tk.Event) -> None:
        x, y = event.x, event.y
        self.canvas.coords(self._cross_h, 0, y, self.width, y)
        self.canvas.coords(self._cross_v, x, 0, x, self.height)
        self._update_magnifier(x, y)

    def _on_drag(self, event: tk.Event) -> None:
        if not self._dragging:
            return
        x1, y1 = min(self._start_x, event.x), min(self._start_y, event.y)
        x2, y2 = max(self._start_x, event.x), max(self._start_y, event.y)
        x1 = max(0, min(self.width - 1, x1))
        y1 = max(0, min(self.height - 1, y1))
        x2 = max(x1 + 1, min(self.width, x2))
        y2 = max(y1 + 1, min(self.height, y2))

        self.canvas.coords(self._cross_h, 0, event.y, self.width, event.y)
        self.canvas.coords(self._cross_v, event.x, 0, event.x, self.height)

        crop = self.full_image.crop((x1, y1, x2, y2))
        self._tk_crop = ImageTk.PhotoImage(crop)
        self.canvas.coords(self._crop_item, x1, y1)
        self.canvas.itemconfigure(self._crop_item, image=self._tk_crop)
        self.canvas.coords(self._rect_item, x1, y1, x2, y2)

        w, h = x2 - x1, y2 - y1
        badge_x = x1
        badge_y = y1 - 26 if y1 >= 30 else y2 + 6
        label = f"{w} × {h} px"
        self.canvas.coords(self._badge_text, badge_x + 8, badge_y + 3)
        self.canvas.itemconfigure(self._badge_text, text=label)
        bbox = self.canvas.bbox(self._badge_text)
        if bbox:
            self.canvas.coords(self._badge_bg, bbox[0] - 6, bbox[1] - 3, bbox[2] + 6, bbox[3] + 3)

        self._update_magnifier(event.x, event.y)

    def _update_magnifier(self, x: int, y: int) -> None:
        if not self.show_magnifier:
            return
        sample_radius = 12
        zoom = 5
        size = (sample_radius * 2 + 1) * zoom

        src = self.full_image.convert("RGB")
        # Pega uma região pequena ao redor do cursor (com padding se perto da borda)
        box_l = x - sample_radius
        box_t = y - sample_radius
        patch = Image.new("RGB", (sample_radius * 2 + 1, sample_radius * 2 + 1), (0, 0, 0))
        cl = max(0, box_l)
        ct = max(0, box_t)
        cr = min(self.width, x + sample_radius + 1)
        cb = min(self.height, y + sample_radius + 1)
        if cr > cl and cb > ct:
            sub = src.crop((cl, ct, cr, cb))
            patch.paste(sub, (cl - box_l, ct - box_t))

        mag_img = patch.resize((size, size), Image.Resampling.NEAREST)
        self._tk_mag = ImageTk.PhotoImage(mag_img)

        mx = x + 22 if x + size + 36 < self.width else x - size - 22
        my = y + 22 if y + size + 52 < self.height else y - size - 48
        self.canvas.coords(self._mag_item, mx, my)
        self.canvas.itemconfigure(self._mag_item, image=self._tk_mag)
        self.canvas.coords(self._mag_border, mx - 1, my - 1, mx + size + 1, my + size + 1)
        cx, cy = mx + size // 2, my + size // 2
        self.canvas.coords(self._mag_cross_h, mx, cy, mx + size, cy)
        self.canvas.coords(self._mag_cross_v, cx, my, cx, my + size)

        px = max(0, min(self.width - 1, x))
        py = max(0, min(self.height - 1, y))
        r, g, b = src.getpixel((px, py))
        txt = f"({self.left + px},{self.top + py})  #{r:02X}{g:02X}{b:02X}"
        self.canvas.coords(self._mag_label, mx + 4, my + size + 5)
        self.canvas.itemconfigure(self._mag_label, text=txt)
        self.canvas.coords(self._mag_label_bg, mx - 1, my + size + 2, mx + size + 1, my + size + 24)

    def _on_release(self, event: tk.Event) -> None:
        if not self._dragging:
            return
        self._dragging = False
        x1, y1 = min(self._start_x, event.x), min(self._start_y, event.y)
        x2, y2 = max(self._start_x, event.x), max(self._start_y, event.y)
        if x2 - x1 < 4 or y2 - y1 < 4:
            self._cancel()
            return
        crop = self.full_image.crop((x1, y1, x2, y2))
        region = (self.left + x1, self.top + y1, x2 - x1, y2 - y1)
        self._close()
        self.on_captured(CaptureResult(image=crop, mode="Region", title="Região", region=region))

    def _cancel(self) -> None:
        if self._closed:
            return
        self._close()
        self.on_captured(None)

    def _close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self._esc_listener is not None:
            try:
                self._esc_listener.stop()
            except Exception:
                pass
            self._esc_listener = None
        try:
            self.win.unbind_all("<Escape>")
        except Exception:
            pass
        try:
            self.win.grab_release()
        except Exception:
            pass
        try:
            self.win.destroy()
        except Exception:
            pass

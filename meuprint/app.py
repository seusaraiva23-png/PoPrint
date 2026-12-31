"""Aplicação principal PoPrint (captura única/lote + Área de Cópias + bandeja + atalhos configuráveis)."""

from __future__ import annotations

import os
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Dict, Optional

from .capture import (
    CaptureResult,
    build_output_path,
    capture_active_window,
    capture_from_clipboard,
    capture_from_file,
    capture_fullscreen,
    capture_last_region,
    enable_dpi_awareness,
    save_image,
)
from .clipboard import copy_image_to_clipboard
from .config import AppConfig
from .dialogs import check_external_hotkey_conflict
from .editor import ImageEditorWindow
from .history import ClipboardHistory, ClipItem
from .icons import IconCache, apply_window_icon, center_window
from .overlay import RegionCaptureOverlay
from .scrolling import ScrollingCaptureSession
from .startup import (
    ensure_startup_points_to_current,
    is_startup_enabled,
    set_startup_enabled,
    terminate_other_instances,
)
from .systray import SystemTrayIcon
from .tray_panel import ClipboardTrayPanel, Tooltip

try:
    from pynput import keyboard as pynput_kb
except Exception:
    pynput_kb = None

HOTKEY_LABELS = [
    ("hotkey_region", "Região Única"),
    ("hotkey_batch_region", "Região em Lote (ESC finaliza)"),
    ("hotkey_scrolling", "Captura com Rolagem (Site)"),
    ("hotkey_fullscreen", "Tela Cheia"),
    ("hotkey_window", "Janela Ativa"),
    ("hotkey_last_region", "Última Região"),
]


def _format_hotkey_short(hk: str) -> str:
    """Converte '<ctrl>+<shift>+<print_screen>' em 'Ctrl+Shift+PrtSc'."""
    if not hk:
        return "Sem atalho"
    repl = {
        "<ctrl>": "Ctrl",
        "<alt>": "Alt",
        "<shift>": "Shift",
        "<cmd>": "Win",
        "<print_screen>": "PrtSc",
        "<page_up>": "PgUp",
        "<page_down>": "PgDn",
        "<delete>": "Del",
        "<insert>": "Ins",
        "<enter>": "Enter",
        "<space>": "Espaço",
        "<tab>": "Tab",
        "<home>": "Home",
        "<end>": "End",
    }
    parts = []
    for raw in hk.split("+"):
        tok = raw.strip().lower()
        if not tok:
            continue
        if tok in repl:
            parts.append(repl[tok])
        elif tok.startswith("<") and tok.endswith(">"):
            parts.append(tok[1:-1].upper())
        else:
            parts.append(tok.upper() if len(tok) == 1 else tok.capitalize())
    return "+".join(parts) if parts else "Sem atalho"


class PoPrintApp:
    def __init__(self) -> None:
        enable_dpi_awareness()
        # Finaliza qualquer versão anterior em execução e carrega as configurações salvas em %LOCALAPPDATA%\PoPrint
        self.config = AppConfig.load()
        terminate_other_instances()
        if self.config.first_run and self.config.start_with_windows:
            set_startup_enabled(True)
        else:
            # Garante que o registro do Windows aponte para ESTA versão (impede a antiga de voltar)
            ensure_startup_points_to_current()
        self.config.start_with_windows = is_startup_enabled()
        self.history = ClipboardHistory(max_items=50)

        self.root = tk.Tk()
        self.root.title("PoPrint V3 — Captura, Editor & Área de Cópias")
        self.root.configure(bg="#1E1F22")
        self.root.minsize(760, 540)
        apply_window_icon(self.root)
        center_window(self.root, 880, 690)

        self.icons = IconCache()
        self._hotkeys_listener = None
        self._editor: Optional[ImageEditorWindow] = None
        self._exiting = False
        self._batch_count = 0
        self._batch_last_item: Optional[ClipItem] = None
        self._batch_bar: Optional[tk.Toplevel] = None
        self._batch_bar_pos: Optional[tuple[int, int]] = None

        self._build_ui()
        self._start_hotkeys()

        self._tray_icon = SystemTrayIcon(
            tooltip="PoPrint — PrintScreen para capturar",
            on_show=lambda: self.root.after(0, self.show_window),
            on_capture_region=lambda: self.root.after(0, self.trigger_region),
            on_capture_fullscreen=lambda: self.root.after(0, self.trigger_fullscreen),
            on_capture_window=lambda: self.root.after(0, self.trigger_active_window),
            on_exit=lambda: self.root.after(0, self.exit_app),
        )
        self._tray_icon.start()

        self.root.protocol("WM_DELETE_WINDOW", self._on_close_button)

        if "--tray" in sys.argv:
            self.root.withdraw()
        elif self.config.first_run:
            # Primeira execução: abre automaticamente a tela de configurações para definir os atalhos
            self.root.after(180, self.open_settings)

    # ------------------------------------------------------------------ UI --
    def _build_ui(self) -> None:
        header = tk.Frame(self.root, bg="#141618", padx=16, pady=10)
        header.pack(fill="x")
        tk.Label(header, text="PoPrint V3", bg="#141618", fg="#FFFFFF", font=("Segoe UI", 16, "bold")).pack(side="left")
        tk.Label(
            header,
            text="   Captura única & em lote • Editor HD • Área de Cópias",
            bg="#141618",
            fg="#9AA0A6",
            font=("Segoe UI", 9),
        ).pack(side="left", pady=(4, 0))

        b_cfg = tk.Button(
            header,
            text="⚙ Configurações & Atalhos",
            bg="#262A30",
            fg="#E8EAED",
            activebackground="#353B44",
            relief="flat",
            padx=12,
            pady=5,
            cursor="hand2",
            command=self.open_settings,
        )
        b_cfg.pack(side="right")
        Tooltip(b_cfg, "Definir pasta padrão, formato e atalhos das modalidades de captura")

        body = tk.Frame(self.root, bg="#1E1F22")
        body.pack(fill="both", expand=True)

        left = tk.Frame(body, bg="#1E1F22", width=350, padx=14, pady=14)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)

        tk.Label(left, text="Modalidades de Captura", bg="#1E1F22", fg="#CFD3D8", font=("Segoe UI", 10, "bold")).pack(
            anchor="w", pady=(0, 8)
        )

        self._cap_btns: Dict[str, tk.Button] = {}
        self._cap_titles: Dict[str, str] = {}
        btn_specs = [
            ("hotkey_region", "region", "Região Única", "#1976D2", self.trigger_region, "Captura 1 região e abre no editor"),
            ("hotkey_batch_region", "tray", "Região em Lote", "#00838F", self.trigger_batch_region, "Captura várias regiões com barra flutuante sempre no topo"),
            ("hotkey_scrolling", "scroll", "Captura com Rolagem", "#6A1B9A", self.trigger_scrolling, "Seleciona a área de um site/PDF e rola automaticamente emendando tudo numa imagem longa"),
            ("hotkey_fullscreen", "fullscreen", "Tela Cheia", "#282C32", self.trigger_fullscreen, "Captura todos os monitores"),
            ("hotkey_window", "window", "Janela Ativa", "#282C32", self.trigger_active_window, "Captura apenas a janela em foco"),
            ("hotkey_last_region", "undo", "Última Região", "#282C32", self.trigger_last_region, "Recaptura a última área selecionada"),
        ]
        for hk_key, ic_name, title, color, cmd, tip in btn_specs:
            self._cap_titles[hk_key] = title
            ic = self.icons.get(ic_name, size=22, color="#FFFFFF", accent="#81D4FA")
            hk_short = _format_hotkey_short(getattr(self.config, hk_key, ""))
            hover_bg = (
                "#1E88E5" if color == "#1976D2"
                else "#0097A7" if color == "#00838F"
                else "#7B1FA2" if color == "#6A1B9A"
                else "#353A42"
            )
            btn = tk.Button(
                left,
                text=f"   {title}\n   {hk_short}",
                image=ic,
                compound="left",
                justify="left",
                bg=color,
                fg="#FFFFFF",
                activebackground=hover_bg,
                activeforeground="#FFFFFF",
                relief="flat",
                anchor="w",
                padx=12,
                pady=7,
                font=("Segoe UI", 9, "bold" if color in ("#1976D2", "#00838F", "#6A1B9A") else "normal"),
                cursor="hand2",
                command=cmd,
            )
            btn.pack(fill="x", pady=3)
            Tooltip(btn, tip)
            self._cap_btns[hk_key] = btn

        row = tk.Frame(left, bg="#1E1F22")
        row.pack(fill="x", pady=(10, 6))
        ic_open = self.icons.get("folder", size=20, color="#E8EAED", accent="#FFB74D")
        ic_paste = self.icons.get("paste", size=20, color="#E8EAED", accent="#4FC3F7")
        b_open = tk.Button(
            row, text="  Abrir", image=ic_open, compound="left", bg="#2E3238", fg="#FFFFFF", relief="flat", pady=6, cursor="hand2", command=self.open_file
        )
        b_open.pack(side="left", fill="x", expand=True, padx=(0, 4))
        Tooltip(b_open, "Abrir imagem do computador no editor")

        b_paste = tk.Button(
            row, text="  Colar", image=ic_paste, compound="left", bg="#2E3238", fg="#FFFFFF", relief="flat", pady=6, cursor="hand2", command=self.open_clipboard
        )
        b_paste.pack(side="left", fill="x", expand=True, padx=(4, 0))
        Tooltip(b_paste, "Abrir imagem da área de transferência no editor")

        tk.Frame(left, bg="#32363D", height=1).pack(fill="x", pady=8)
        self._hk_var = tk.BooleanVar(value=self.config.hotkeys_enabled)
        self._open_ed_var = tk.BooleanVar(value=self.config.open_editor_on_capture)
        self._clip_var = tk.BooleanVar(value=self.config.copy_to_clipboard_on_capture)
        self._save_var = tk.BooleanVar(value=self.config.save_on_capture)
        self._startup_var = tk.BooleanVar(value=self.config.start_with_windows)
        self._tray_var = tk.BooleanVar(value=self.config.close_to_tray)

        for label, var in [
            ("Atalhos globais ativos", self._hk_var),
            ("Abrir editor ao capturar", self._open_ed_var),
            ("Copiar automaticamente ao capturar", self._clip_var),
            ("Salvar automaticamente na pasta padrão", self._save_var),
            ("Iniciar com o Windows", self._startup_var),
            ("Ao fechar, minimizar para a bandeja", self._tray_var),
        ]:
            tk.Checkbutton(
                left,
                text=label,
                variable=var,
                bg="#1E1F22",
                fg="#DDDDDD",
                selectcolor="#2C2F33",
                activebackground="#1E1F22",
                activeforeground="#FFFFFF",
                font=("Segoe UI", 9),
                command=self._sync_quick_options,
            ).pack(anchor="w", pady=1)

        tk.Label(
            left,
            text="No modo Lote, cada área selecionada vai direto para as miniaturas. Pressione ESC para encerrar e editar.",
            bg="#1E1F22",
            fg="#8E969E",
            font=("Segoe UI", 8),
            wraplength=295,
            justify="left",
        ).pack(side="bottom", anchor="w", pady=(6, 0))

        tk.Frame(body, bg="#32363D", width=1).pack(side="left", fill="y")

        self._tray = ClipboardTrayPanel(
            body,
            history=self.history,
            config=self.config,
            on_open_item=self._open_history_item,
            on_status=self._set_status,
            on_before_paste=lambda: self.root.iconify(),
            on_after_paste=lambda: self.root.deiconify(),
            thumb_width=190,
            thumb_height=115,
            columns=2,
        )
        self._tray.pack(side="left", fill="both", expand=True)

        self._status = tk.Label(
            self.root,
            text="Pronto. Use os botões ou os atalhos globais.",
            bg="#141618",
            fg="#81D4FA",
            anchor="w",
            padx=12,
            pady=5,
            font=("Segoe UI", 9),
        )
        self._status.pack(fill="x", side="bottom")

    def _refresh_button_labels(self) -> None:
        for key, btn in self._cap_btns.items():
            hk_short = _format_hotkey_short(getattr(self.config, key, ""))
            t = self._cap_titles.get(key, key)
            btn.configure(text=f"   {t}\n   {hk_short}")

    # ------------------------------------------------------------ Hotkeys --
    def _start_hotkeys(self) -> None:
        self._stop_hotkeys()
        if not self.config.hotkeys_enabled or pynput_kb is None:
            return
        actions = {
            self.config.hotkey_region: lambda: self.root.after(0, self.trigger_region),
            self.config.hotkey_batch_region: lambda: self.root.after(0, self.trigger_batch_region),
            self.config.hotkey_scrolling: lambda: self.root.after(0, self.trigger_scrolling),
            self.config.hotkey_fullscreen: lambda: self.root.after(0, self.trigger_fullscreen),
            self.config.hotkey_window: lambda: self.root.after(0, self.trigger_active_window),
            self.config.hotkey_last_region: lambda: self.root.after(0, self.trigger_last_region),
        }
        mapping = {k: v for k, v in actions.items() if k and k.strip()}
        if not mapping:
            return
        try:
            self._hotkeys_listener = pynput_kb.GlobalHotKeys(mapping)
            self._hotkeys_listener.daemon = True
            self._hotkeys_listener.start()
        except Exception as exc:
            self._set_status(f"Aviso: atalhos globais indisponíveis ({exc})")

    def _stop_hotkeys(self) -> None:
        if self._hotkeys_listener is not None:
            try:
                self._hotkeys_listener.stop()
            except Exception:
                pass
            self._hotkeys_listener = None

    def _sync_quick_options(self) -> None:
        self.config.hotkeys_enabled = bool(self._hk_var.get())
        self.config.open_editor_on_capture = bool(self._open_ed_var.get())
        self.config.copy_to_clipboard_on_capture = bool(self._clip_var.get())
        self.config.save_on_capture = bool(self._save_var.get())
        self.config.close_to_tray = bool(self._tray_var.get())

        want_startup = bool(self._startup_var.get())
        if want_startup != self.config.start_with_windows:
            if set_startup_enabled(want_startup):
                self.config.start_with_windows = want_startup
                self._set_status(
                    "PoPrint configurado para iniciar com o Windows."
                    if want_startup
                    else "Inicialização com o Windows desativada."
                )
            else:
                self._startup_var.set(self.config.start_with_windows)
                self._set_status("Não foi possível alterar a inicialização com o Windows.")

        self.config.save()
        if self.config.hotkeys_enabled:
            self._start_hotkeys()
        else:
            self._stop_hotkeys()

    # ------------------------------------------------------------ Captures --
    def _hide_and_run(self, fn) -> None:
        self._was_visible = self.root.state() != "withdrawn"
        self.root.withdraw()
        delay = max(180, int(self.config.capture_delay_ms))
        self.root.after(delay, fn)

    def _restore_main(self) -> None:
        if getattr(self, "_was_visible", True):
            self.show_window()

    def show_window(self) -> None:
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def _handle_result(self, result: Optional[CaptureResult]) -> None:
        self._restore_main()
        if result is None:
            self._set_status("Captura cancelada (ESC).")
            return

        if result.mode in ("Region", "LastRegion") and result.region is not None:
            self.config.last_region = list(result.region)
            self.config.save()

        item = self.history.add(result.image, title=result.title or result.mode, set_active=True)

        if self.config.copy_to_clipboard_on_capture:
            copy_image_to_clipboard(result.image)
            # Garante que somente a área capturada fique no clipboard (sobrescreve o PrintScreen nativo do Windows)
            self.root.after(120, lambda im=result.image: copy_image_to_clipboard(im))

        if self.config.save_on_capture:
            p = build_output_path(self.config, result.title)
            save_image(result.image, p, self.config.output_format, self.config.jpeg_quality)
            self._set_status(f"Capturado e salvo: {p.name}")

        if self.config.open_editor_on_capture:
            self._open_editor(result, item_id=item.id)
        self._set_status(f"Capturado ({result.mode}): {result.image.width}×{result.image.height}px")

    def _handle_batch_step(self, result: Optional[CaptureResult]) -> None:
        if result is None:
            # Se o usuário apertou ESC durante uma seleção:
            # - se já havia capturas feitas, reexibe a barra flutuante (ou finaliza se não havia nenhuma)
            if self._batch_count > 0:
                self._show_batch_bar()
                self._set_status(f"Seleção cancelada. {self._batch_count} captura(s) no lote — clique 'Finalizar' ou 'Capturar mais'.")
                return
            self._finish_batch()
            return

        self._batch_count += 1
        item = self.history.add(result.image, title=f"Lote #{self._batch_count}", set_active=True)
        self._batch_last_item = item
        if self.config.copy_to_clipboard_on_capture:
            copy_image_to_clipboard(result.image)
            self.root.after(120, lambda im=result.image: copy_image_to_clipboard(im))
        if self.config.save_on_capture:
            p = build_output_path(self.config, item.title)
            save_image(result.image, p, self.config.output_format, self.config.jpeg_quality)

        # Pausa o lote e exibe a janelinha moderna flutuante sempre no topo
        # para o usuário navegar até a próxima tela / site / PDF!
        self._show_batch_bar()

    def _show_batch_bar(self) -> None:
        self._hide_batch_bar()

        bar = tk.Toplevel(self.root)
        bar.overrideredirect(True)
        bar.attributes("-topmost", True)
        bar.configure(bg="#00BFA5")  # Borda fina brilhante moderna
        apply_window_icon(bar)

        w, h = 420, 62
        if self._batch_bar_pos is not None:
            x, y = self._batch_bar_pos
        else:
            sw = self.root.winfo_screenwidth()
            x = (sw - w) // 2
            y = 22
        bar.geometry(f"{w}x{h}+{x}+{y}")

        inner = tk.Frame(bar, bg="#141820", padx=12, pady=10)
        inner.pack(fill="both", expand=True, padx=2, pady=2)

        # Alça de arraste para posicionar a barrinha onde quiser
        drag = {"dx": 0, "dy": 0}

        def _drag_start(e: tk.Event):
            drag["dx"] = e.x_root - bar.winfo_x()
            drag["dy"] = e.y_root - bar.winfo_y()

        def _drag_move(e: tk.Event):
            nx = e.x_root - drag["dx"]
            ny = e.y_root - drag["dy"]
            self._batch_bar_pos = (nx, ny)
            bar.geometry(f"+{nx}+{ny}")

        grip = tk.Label(inner, text="⋮⋮", bg="#141820", fg="#607D8B", font=("Segoe UI", 12, "bold"), cursor="fleur")
        grip.pack(side="left", padx=(0, 8))
        grip.bind("<ButtonPress-1>", _drag_start)
        grip.bind("<B1-Motion>", _drag_move)
        Tooltip(grip, "Arraste para mover esta barra")

        # Badge de contagem
        badge = tk.Frame(inner, bg="#1E293B", padx=10, pady=4)
        badge.pack(side="left", padx=(0, 10))
        badge.bind("<ButtonPress-1>", _drag_start)
        badge.bind("<B1-Motion>", _drag_move)
        lbl_cnt = tk.Label(
            badge,
            text=f"Lote: {self._batch_count}",
            bg="#1E293B",
            fg="#4FC3F7",
            font=("Segoe UI", 10, "bold"),
        )
        lbl_cnt.pack()
        lbl_cnt.bind("<ButtonPress-1>", _drag_start)
        lbl_cnt.bind("<B1-Motion>", _drag_move)

        # Botão Finalizar (verde moderno)
        b_fin = tk.Button(
            inner,
            text="✔  Finalizar",
            bg="#2E7D32",
            fg="#FFFFFF",
            activebackground="#388E3C",
            relief="flat",
            padx=14,
            pady=6,
            font=("Segoe UI", 9, "bold"),
            cursor="hand2",
            command=self._finish_batch,
        )
        b_fin.pack(side="right", padx=(6, 0))
        Tooltip(b_fin, "Encerrar lote e abrir todas as capturas no editor com a Área de Cópias")

        # Botão Capturar mais (destaque ciano/azul)
        b_more = tk.Button(
            inner,
            text="➕  Capturar mais",
            bg="#00838F",
            fg="#FFFFFF",
            activebackground="#0097A7",
            relief="flat",
            padx=14,
            pady=6,
            font=("Segoe UI", 9, "bold"),
            cursor="hand2",
            command=self._capture_more_batch,
        )
        b_more.pack(side="right")
        Tooltip(b_more, "Esconder esta barra e capturar a próxima tela")

        bar.bind("<Escape>", lambda _e: self._finish_batch())
        bar.lift()
        self._batch_bar = bar

    def _hide_batch_bar(self) -> None:
        if self._batch_bar is not None:
            try:
                self._batch_bar.destroy()
            except Exception:
                pass
            self._batch_bar = None

    def _capture_more_batch(self) -> None:
        self._hide_batch_bar()
        self.root.after(180, self._open_batch_overlay)

    def _finish_batch(self) -> None:
        self._hide_batch_bar()
        count = self._batch_count
        last_item = self._batch_last_item
        self._batch_count = 0
        self._batch_last_item = None
        self._restore_main()
        if count > 0 and last_item is not None and self.config.open_editor_on_capture:
            self._open_editor(
                CaptureResult(image=last_item.image, mode="BatchRegion", title=last_item.title),
                item_id=last_item.id,
            )
        self._set_status(
            f"Modo Lote finalizado! {count} captura(s) pronta(s) no editor."
            if count > 0
            else "Captura em lote cancelada."
        )

    def _open_batch_overlay(self) -> None:
        hint = (
            f"MODO LOTE ({self._batch_count} capturada(s))  •  Arraste a próxima área  •  ESC volta para a barra"
        )
        RegionCaptureOverlay(
            self.root,
            on_captured=self._handle_batch_step,
            show_magnifier=self.config.show_magnifier_in_overlay,
            hint_text=hint,
        )

    def _open_history_item(self, item: ClipItem) -> None:
        self._open_editor(CaptureResult(image=item.image, mode="History", title=item.title), item_id=item.id)

    def _open_editor(self, result: CaptureResult, item_id: Optional[str] = None) -> None:
        if self._editor is not None:
            try:
                if self._editor.win.winfo_exists():
                    self._editor.load_new_image(result.image, result.title, item_id=item_id)
                    return
            except Exception:
                pass
        self._editor = ImageEditorWindow(
            self.root,
            result.image,
            self.config,
            history=self.history,
            item_id=item_id,
            title=result.title,
            on_saved=lambda p: self._set_status(f"Salvo: {p.name}"),
        )

    def trigger_region(self) -> None:
        def _go():
            RegionCaptureOverlay(
                self.root,
                on_captured=self._handle_result,
                show_magnifier=self.config.show_magnifier_in_overlay,
            )

        self._hide_and_run(_go)

    def trigger_batch_region(self) -> None:
        self._batch_count = 0
        self._batch_last_item = None
        self._hide_and_run(self._open_batch_overlay)

    def trigger_scrolling(self) -> None:
        def _on_area(res: Optional[CaptureResult]):
            if res is None or res.region is None:
                self._restore_main()
                self._set_status("Captura com rolagem cancelada (ESC).")
                return
            ScrollingCaptureSession(
                self.root,
                region=res.region,
                on_done=self._handle_result,
            ).start()

        def _go():
            RegionCaptureOverlay(
                self.root,
                on_captured=_on_area,
                show_magnifier=self.config.show_magnifier_in_overlay,
                hint_text="CAPTURA COM ROLAGEM  •  Selecione a área do site que rola  •  ESC cancela",
            )

        self._hide_and_run(_go)

    def trigger_fullscreen(self) -> None:
        self._hide_and_run(lambda: self._handle_result(capture_fullscreen()))

    def trigger_active_window(self) -> None:
        self._hide_and_run(lambda: self._handle_result(capture_active_window()))

    def trigger_last_region(self) -> None:
        res = capture_last_region(self.config)
        if res is None:
            self.show_window()
            messagebox.showinfo("Última região", "Nenhuma região capturada ainda.", parent=self.root)
            return
        self._hide_and_run(lambda: self._handle_result(capture_last_region(self.config)))

    def open_file(self) -> None:
        path = filedialog.askopenfilename(
            parent=self.root,
            filetypes=[("Imagens", "*.png;*.jpg;*.jpeg;*.bmp;*.webp;*.gif"), ("Todos", "*.*")],
        )
        if path:
            res = capture_from_file(Path(path))
            it = self.history.add(res.image, title=res.title, set_active=True)
            self._open_editor(res, item_id=it.id)

    def open_clipboard(self) -> None:
        res = capture_from_clipboard()
        if res is None:
            messagebox.showinfo("Área de transferência", "Nenhuma imagem encontrada na área de transferência.", parent=self.root)
            return
        it = self.history.add(res.image, title=res.title, set_active=True)
        self._open_editor(res, item_id=it.id)

    # ------------------------------------------------------------ Settings --
    def open_settings(self) -> None:
        # Pausa os atalhos globais enquanto a tela de configurações está aberta
        # para que pressionar PrintScreen/Ctrl+etc. grave o atalho em vez de disparar captura!
        self._stop_hotkeys()

        dlg = tk.Toplevel(self.root)
        dlg.title("Configurações & Atalhos — PoPrint")
        dlg.configure(bg="#181A1F")
        dlg.resizable(False, False)
        apply_window_icon(dlg)
        dlg.transient(self.root)

        recording_state = {"active": False, "listener": None, "btn": None, "entry": None, "prev": "", "var": None, "mods": set()}

        def _stop_recording(restore: bool = False):
            lst = recording_state.get("listener")
            if lst is not None:
                try:
                    lst.stop()
                except Exception:
                    pass
                recording_state["listener"] = None
            if restore and recording_state["var"] is not None:
                recording_state["var"].set(recording_state["prev"])
            if recording_state["btn"] is not None:
                try:
                    recording_state["btn"].configure(text="Gravar", bg="#2C3038")
                except Exception:
                    pass
            if recording_state["entry"] is not None:
                try:
                    recording_state["entry"].configure(highlightbackground="#323742", highlightcolor="#4FC3F7")
                except Exception:
                    pass
            recording_state["active"] = False
            recording_state["btn"] = None
            recording_state["entry"] = None
            recording_state["var"] = None
            recording_state["mods"] = set()

        def _close_settings():
            _stop_recording(restore=True)
            dlg.destroy()
            self._start_hotkeys()

        dlg.protocol("WM_DELETE_WINDOW", _close_settings)

        tk.Frame(dlg, bg="#1976D2", height=4).pack(fill="x")
        hdr = tk.Frame(dlg, bg="#21242B", padx=20, pady=12)
        hdr.pack(fill="x")
        tk.Label(hdr, text="Configurações & Atalhos", bg="#21242B", fg="#FFFFFF", font=("Segoe UI", 13, "bold")).pack(anchor="w")
        tk.Label(hdr, text="Clique no campo, clique em Gravar (o atalho atual é apagado) e pressione as novas teclas", bg="#21242B", fg="#9AA0A6", font=("Segoe UI", 9)).pack(anchor="w")

        body = tk.Frame(dlg, bg="#181A1F", padx=20, pady=12)
        body.pack(fill="both", expand=True)

        dir_var = tk.StringVar(value=self.config.output_dir)
        fmt_var = tk.StringVar(value=self.config.output_format)
        qual_var = tk.IntVar(value=self.config.jpeg_quality)
        mag_var = tk.BooleanVar(value=self.config.show_magnifier_in_overlay)
        startup_var = tk.BooleanVar(value=self.config.start_with_windows)
        tray_var = tk.BooleanVar(value=self.config.close_to_tray)

        hk_vars: Dict[str, tk.StringVar] = {
            key: tk.StringVar(value=getattr(self.config, key, "")) for key, _ in HOTKEY_LABELS
        }

        r0 = tk.Frame(body, bg="#181A1F")
        r0.pack(fill="x", pady=4)
        tk.Label(r0, text="Pasta padrão:", bg="#181A1F", fg="#CFD3D8", width=16, anchor="w").pack(side="left")
        tk.Entry(r0, textvariable=dir_var, bg="#121418", fg="#FFF", insertbackground="#4FC3F7", relief="flat", highlightthickness=1, highlightbackground="#323742").pack(side="left", fill="x", expand=True, ipady=4)
        tk.Button(
            r0, text="...", bg="#2C3038", fg="#FFF", relief="flat", padx=10,
            command=lambda: dir_var.set(filedialog.askdirectory(parent=dlg, initialdir=dir_var.get()) or dir_var.get()),
        ).pack(side="left", padx=(4, 0))

        r1 = tk.Frame(body, bg="#181A1F")
        r1.pack(fill="x", pady=4)
        tk.Label(r1, text="Formato padrão:", bg="#181A1F", fg="#CFD3D8", width=16, anchor="w").pack(side="left")
        ttk.Combobox(r1, textvariable=fmt_var, values=("PNG", "JPEG", "WEBP", "BMP"), state="readonly", width=10).pack(side="left")
        tk.Label(r1, text="   Qualidade:", bg="#181A1F", fg="#CFD3D8").pack(side="left")
        tk.Spinbox(r1, from_=40, to=100, textvariable=qual_var, width=6).pack(side="left", padx=4)

        opts = tk.Frame(body, bg="#181A1F")
        opts.pack(fill="x", pady=6)
        for text, var in [
            ("Mostrar lupa no overlay", mag_var),
            ("Iniciar com o Windows", startup_var),
            ("Ao fechar, ir para a bandeja", tray_var),
        ]:
            tk.Checkbutton(opts, text=text, variable=var, bg="#181A1F", fg="#DDD", selectcolor="#121418", activebackground="#181A1F").pack(side="left", padx=(0, 12))

        tk.Frame(body, bg="#323742", height=1).pack(fill="x", pady=8)
        tk.Label(
            body,
            text="Atalhos das modalidades de captura (atalhos globais pausados enquanto esta janela está aberta):",
            bg="#181A1F",
            fg="#81D4FA",
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor="w", pady=(0, 6))

        def _key_to_token(key) -> tuple[bool, str]:
            """Converte tecla pynput em (is_modifier, token_string)."""
            if pynput_kb is None:
                return (False, "")
            K = pynput_kb.Key
            if key in (K.ctrl, K.ctrl_l, K.ctrl_r):
                return (True, "<ctrl>")
            if key in (K.alt, K.alt_l, K.alt_r, K.alt_gr):
                return (True, "<alt>")
            if key in (K.shift, K.shift_l, K.shift_r):
                return (True, "<shift>")
            if key in (K.cmd, K.cmd_l, K.cmd_r):
                return (True, "<cmd>")
            if key == K.print_screen:
                return (False, "<print_screen>")
            if key == K.esc:
                return (False, "<esc>")
            if hasattr(key, "name") and key.name:
                return (False, f"<{key.name.lower()}>")
            if hasattr(key, "char") and key.char:
                ch = key.char
                # Quando Ctrl está pressionado, char pode vir como caractere de controle (0x01-0x1A)
                if len(ch) == 1 and 1 <= ord(ch) <= 26:
                    return (False, chr(ord(ch) + 96))
                return (False, ch.lower())
            if hasattr(key, "vk") and key.vk:
                vk = key.vk
                if vk == 0x2C:
                    return (False, "<print_screen>")
                if 0x70 <= vk <= 0x7B:
                    return (False, f"<f{vk - 0x6F}>")
                if 0x41 <= vk <= 0x5A or 0x30 <= vk <= 0x39:
                    return (False, chr(vk).lower())
            return (False, "")

        def _capture_key_into(target_var: tk.StringVar, entry_ref: tk.Entry, btn_ref: tk.Button):
            if recording_state["active"]:
                _stop_recording(restore=True)

            if pynput_kb is None:
                messagebox.showerror("Erro", "pynput não está disponível para gravar atalhos.", parent=dlg)
                return

            prev_val = target_var.get()
            target_var.set("")  # Apaga automaticamente o atalho atual
            entry_ref.configure(highlightbackground="#FFB300", highlightcolor="#FFB300")
            entry_ref.focus_set()
            btn_ref.configure(text="Pressione...", bg="#F57C00")
            recording_state.update(
                {"active": True, "btn": btn_ref, "entry": entry_ref, "prev": prev_val, "var": target_var, "mods": set()}
            )
            dlg.update()

            def _on_press(key):
                if not recording_state["active"]:
                    return False
                is_mod, tok = _key_to_token(key)
                if not tok:
                    return True
                if tok == "<esc>":
                    dlg.after(0, lambda: _stop_recording(restore=True))
                    return False
                if is_mod:
                    recording_state["mods"].add(tok)
                    return True

                ordered_mods = [m for m in ("<ctrl>", "<alt>", "<shift>", "<cmd>") if m in recording_state["mods"]]
                combo = "+".join(ordered_mods + [tok])

                def _finish(c=combo):
                    target_var.set(c)
                    _stop_recording(restore=False)

                dlg.after(0, _finish)
                return False

            def _on_release(key):
                is_mod, tok = _key_to_token(key)
                if is_mod and tok in recording_state["mods"]:
                    recording_state["mods"].discard(tok)

            try:
                listener = pynput_kb.Listener(on_press=_on_press, on_release=_on_release)
                listener.daemon = True
                listener.start()
                recording_state["listener"] = listener
            except Exception as exc:
                _stop_recording(restore=True)
                messagebox.showerror("Erro ao gravar atalho", str(exc), parent=dlg)

        for key, label in HOTKEY_LABELS:
            row = tk.Frame(body, bg="#181A1F")
            row.pack(fill="x", pady=3)
            tk.Label(row, text=label + ":", bg="#181A1F", fg="#E8EAED", width=26, anchor="w", font=("Segoe UI", 9)).pack(side="left")
            ent_hk = tk.Entry(
                row, textvariable=hk_vars[key], bg="#121418", fg="#81D4FA", insertbackground="#4FC3F7",
                relief="flat", highlightthickness=1, highlightbackground="#323742", highlightcolor="#4FC3F7", font=("Consolas", 9),
                readonlybackground="#121418",
            )
            ent_hk.pack(side="left", fill="x", expand=True, ipady=4)
            btn_rec = tk.Button(row, text="Gravar", bg="#2C3038", fg="#FFF", relief="flat", padx=10, cursor="hand2")
            btn_rec.configure(command=lambda v=hk_vars[key], e=ent_hk, b=btn_rec: _capture_key_into(v, e, b))
            btn_rec.pack(side="left", padx=(5, 0))
            Tooltip(btn_rec, "Apaga o atalho atual e grava a próxima combinação de teclas pressionada")

            btn_clr = tk.Button(row, text="✕", bg="#2C3038", fg="#EF9A9A", relief="flat", padx=6, cursor="hand2", command=lambda v=hk_vars[key]: v.set(""))
            btn_clr.pack(side="left", padx=(3, 0))
            Tooltip(btn_clr, "Limpar este atalho")

        def _save():
            if recording_state["active"]:
                _stop_recording(restore=True)

            # 1) Conflitos INTERNOS entre modalidades do PoPrint
            seen: Dict[str, str] = {}
            label_map = dict(HOTKEY_LABELS)
            final_hks: Dict[str, str] = {k: v.get().strip().lower() for k, v in hk_vars.items()}

            for key, hk in list(final_hks.items()):
                if not hk:
                    continue
                if hk in seen:
                    prev_key = seen[hk]
                    ok = messagebox.askyesno(
                        "Conflito de atalho",
                        f"O atalho '{hk}' já está definido para '{label_map[prev_key]}'.\n\n"
                        f"Deseja sobrescrever e usá-lo para '{label_map[key]}'?",
                        parent=dlg,
                    )
                    if ok:
                        final_hks[prev_key] = ""
                        seen[hk] = key
                    else:
                        return
                else:
                    seen[hk] = key

            # 2) Conflitos EXTERNOS (Windows / Greenshot / OneDrive / outros apps)
            for key, hk in list(final_hks.items()):
                if not hk:
                    continue
                if check_external_hotkey_conflict(hk):
                    ok = messagebox.askyesno(
                        "Atalho em uso por outro aplicativo",
                        f"O atalho '{hk}' ({label_map[key]}) está em uso por outro programa ou pelo Windows.\n\n"
                        f"Deseja assumir e sobrescrever este atalho no PoPrint?",
                        parent=dlg,
                    )
                    if not ok:
                        return

            self.config.output_dir = dir_var.get().strip() or self.config.output_dir
            self.config.output_format = fmt_var.get()
            self.config.jpeg_quality = int(qual_var.get())
            self.config.show_magnifier_in_overlay = bool(mag_var.get())
            self.config.close_to_tray = bool(tray_var.get())
            self._tray_var.set(self.config.close_to_tray)

            for key, hk in final_hks.items():
                setattr(self.config, key, hk)

            want_startup = bool(startup_var.get())
            if set_startup_enabled(want_startup):
                self.config.start_with_windows = want_startup
                self._startup_var.set(want_startup)

            self.config.first_run = False
            self.config.save()
            self._refresh_button_labels()
            dlg.destroy()
            self._start_hotkeys()
            self._set_status("Configurações e atalhos salvos com sucesso!")

        btns = tk.Frame(body, bg="#181A1F")
        btns.pack(fill="x", pady=(14, 2))
        tk.Button(btns, text="Abrir pasta", bg="#2C3038", fg="#FFF", relief="flat", padx=12, pady=7, command=lambda: os.startfile(self.config.ensure_output_dir())).pack(side="left")
        tk.Button(btns, text="Cancelar", bg="#2C3038", fg="#FFF", relief="flat", padx=16, pady=7, command=_close_settings).pack(side="right", padx=(6, 0))
        tk.Button(btns, text="Salvar", bg="#1976D2", fg="#FFFFFF", relief="flat", padx=20, pady=7, font=("Segoe UI", 9, "bold"), command=_save).pack(side="right")

        dlg.bind("<Escape>", lambda _e: _close_settings() if not recording_state["active"] else None)
        center_window(dlg, 590, 565, parent=None)
        dlg.grab_set()
        dlg.focus_force()

    def _set_status(self, text: str) -> None:
        self._status.configure(text=text)

    def _on_close_button(self) -> None:
        if self.config.close_to_tray and not self._exiting:
            self.root.withdraw()
        else:
            self.exit_app()

    def exit_app(self) -> None:
        self._exiting = True
        self._stop_hotkeys()
        if self._tray_icon is not None:
            self._tray_icon.stop()
        try:
            self.root.destroy()
        except Exception:
            pass

    def run(self) -> None:
        self.root.mainloop()

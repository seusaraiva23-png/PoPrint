"""Editor de imagens e anotações estilo Greenshot moderno (alta definição, Ctrl+V em camada, auto-contraste e auto-fit)."""

from __future__ import annotations

import copy
import os
import tkinter as tk
from pathlib import Path
from tkinter import colorchooser, filedialog, simpledialog, ttk
from typing import Callable, List, Optional, Tuple

from PIL import Image, ImageTk

from .capture import build_output_path, save_image
from .clipboard import copy_image_to_clipboard, read_image_from_clipboard
from .config import AppConfig
from .effects import (
    apply_border,
    apply_brightness,
    apply_drop_shadow,
    apply_flip_horizontal,
    apply_flip_vertical,
    apply_grayscale,
    apply_invert,
    apply_rotate,
)
from .dialogs import ask_open_saved_folder
from .elements import DrawableElement, detect_contrast_color, render_elements_onto_image
from .history import ClipboardHistory, ClipItem
from .icons import IconCache, apply_window_icon
from .memento import UndoManager
from .tray_panel import ClipboardTrayPanel, Tooltip

TOOLS = [
    ("select", "select", "Selecionar / Mover / Redimensionar (V)"),
    ("rect", "rect", "Retângulo (R)"),
    ("ellipse", "ellipse", "Elipse (E)"),
    ("line", "line", "Linha reta (L)"),
    ("arrow", "arrow", "Seta (A)"),
    ("freehand", "freehand", "Desenho livre à mão (F)"),
    ("text", "text", "Inserir texto (T)"),
    ("speech_bubble", "speech_bubble", "Balão de fala com texto (B)"),
    ("step_label", "step_label", "Marcador numerado 1, 2, 3... (N)"),
    ("highlight", "highlight", "Marca-texto / Destaque colorido (H)"),
    ("obfuscate", "obfuscate", "Ofuscar área: pixelizar ou borrar (O)"),
    ("crop", "crop", "Recortar imagem inteira ou imagem colada selecionada (C)"),
]


class ImageEditorWindow:
    """Janela única do editor estilo Greenshot com miniaturas à direita."""

    def __init__(
        self,
        master: tk.Misc,
        image: Image.Image,
        config: AppConfig,
        history: Optional[ClipboardHistory] = None,
        item_id: Optional[str] = None,
        title: str = "Sem título",
        on_saved: Optional[Callable[[Path], None]] = None,
    ) -> None:
        self.master = master
        self.config = config
        self.history = history
        self.active_item_id: Optional[str] = item_id
        self.title_text = title
        self.on_saved = on_saved
        self.icons = IconCache()

        self.base_image: Image.Image = image.convert("RGBA")
        self.elements: List[DrawableElement] = []
        self.undo_mgr = UndoManager()
        self.step_counter = 1
        self.last_save_path: Optional[Path] = None
        self.modified = False

        self.current_tool = "arrow"
        self.selected_id: Optional[str] = None
        self.zoom = 1.0
        self._tray_visible = True

        self._drag_mode: Optional[str] = None  # draw, move, resize, crop
        self._drag_start: Tuple[float, float] = (0.0, 0.0)
        self._resize_handle: Optional[str] = None
        self._temp_element: Optional[DrawableElement] = None
        self._crop_rect: Optional[Tuple[float, float, float, float]] = None
        self._tk_preview: Optional[ImageTk.PhotoImage] = None
        self._crop_target_id: Optional[str] = None  # Se setado, recorta apenas a imagem colada

        self.win = tk.Toplevel(master)
        self.win.geometry("1320x800")
        self.win.minsize(920, 580)
        self.win.configure(bg="#202225")
        apply_window_icon(self.win)
        self._update_window_title()

        self._build_menu()
        self._build_action_toolbar()
        self._build_props_toolbar()
        self._build_body()
        self._build_status_bar()
        self._bind_shortcuts()

        self._apply_auto_contrast(self.base_image)
        if self.history is not None and self.active_item_id is not None:
            self.history.set_active(self.active_item_id)

        self.set_tool("arrow")
        # Aguarda layout do canvas para dimensionar a imagem automaticamente (auto-fit)
        self.win.after(60, self.fit_to_window)

    def _apply_auto_contrast(self, img: Image.Image) -> None:
        is_dark, contrast_hex = detect_contrast_color(img)
        self.config.line_color = contrast_hex
        self._line_color_btn.configure(bg=contrast_hex)
        tema = "escuro → linha clara" if is_dark else "claro → linha escura"
        self._set_status(f"Contraste automático: fundo {tema} ({contrast_hex})")

    def _commit_active_to_history(self) -> None:
        """Salva a edição atual na miniatura correspondente antes de trocar de imagem."""
        if self.history is not None and self.active_item_id is not None and self.modified:
            self.history.update_image(self.active_item_id, self.render_final_image())

    def load_new_image(self, image: Image.Image, title: str = "Nova Captura", item_id: Optional[str] = None) -> None:
        if item_id is not None and item_id == self.active_item_id:
            self.win.lift()
            self.win.focus_force()
            return
        self._commit_active_to_history()
        self.active_item_id = item_id
        self.base_image = image.convert("RGBA")
        self.elements.clear()
        self.undo_mgr.clear()
        self.step_counter = 1
        self.selected_id = None
        self._crop_rect = None
        self._crop_target_id = None
        self.title_text = title
        self.last_save_path = None
        self.modified = False
        self._apply_crop_btn.pack_forget()
        self._apply_auto_contrast(self.base_image)
        if self.history is not None and self.active_item_id is not None:
            self.history.set_active(self.active_item_id)
        self._update_window_title()
        self.fit_to_window()
        self.win.deiconify()
        self.win.lift()
        self.win.focus_force()

    def _update_window_title(self) -> None:
        mark = " *" if self.modified else ""
        self.win.title(f"PoPrint Editor — {self.title_text}{mark}  ({self.base_image.width}×{self.base_image.height})")

    # ------------------------------------------------------------------ UI --
    def _icon_btn(
        self,
        parent: tk.Misc,
        icon_name: str,
        command: Callable,
        tooltip: str,
        size: int = 24,
        box: int = 40,
        bg: str = "#26292E",
        accent: str = "#4FC3F7",
    ) -> tk.Button:
        ic = self.icons.get(icon_name, size=size, color="#E8EAED", accent=accent)
        btn = tk.Button(
            parent,
            image=ic,
            width=box,
            height=box,
            bg=bg,
            activebackground="#363B42",
            relief="flat",
            bd=0,
            cursor="hand2",
            command=command,
        )
        Tooltip(btn, tooltip)
        return btn

    def _build_menu(self) -> None:
        menubar = tk.Menu(self.win)

        m_file = tk.Menu(menubar, tearoff=0)
        m_file.add_command(label="Salvar como... (Ctrl+Shift+S)", command=self.save_as)
        m_file.add_command(label="Salvar (Ctrl+S)", command=self.save_quick)
        m_file.add_command(label="Salvar na pasta padrão", command=self.save_default_dir)
        m_file.add_separator()
        m_file.add_command(label="Copiar imagem (Ctrl+C)", command=self.copy_to_clipboard)
        m_file.add_command(label="Colar imagem por cima (Ctrl+V)", command=self.paste_overlay_image)
        m_file.add_command(label="Adicionar versão editada à Área de Cópias", command=self.add_edited_to_tray)
        m_file.add_separator()
        m_file.add_command(label="Abrir pasta de capturas", command=lambda: os.startfile(self.config.ensure_output_dir()))
        m_file.add_separator()
        m_file.add_command(label="Fechar", command=self.win.destroy)
        menubar.add_cascade(label="Arquivo", menu=m_file)

        m_edit = tk.Menu(menubar, tearoff=0)
        m_edit.add_command(label="Desfazer (Ctrl+Z)", command=self.undo)
        m_edit.add_command(label="Refazer (Ctrl+Y)", command=self.redo)
        m_edit.add_separator()
        m_edit.add_command(label="Excluir selecionado (Delete)", command=self.delete_selected)
        m_edit.add_command(label="Achatar anotações na imagem", command=self.flatten_elements)
        m_edit.add_command(label="Limpar todas as anotações", command=self.clear_all_elements)
        menubar.add_cascade(label="Editar", menu=m_edit)

        m_obj = tk.Menu(menubar, tearoff=0)
        m_obj.add_command(label="Duplicar selecionado", command=self._duplicate_selected)
        m_obj.add_command(label="Trazer para frente", command=self._bring_to_front)
        menubar.add_cascade(label="Objeto", menu=m_obj)

        m_fx = tk.Menu(menubar, tearoff=0)
        m_fx.add_command(label="Borda escura (4px)", command=lambda: self._apply_fx("border", lambda im: apply_border(im, 4, "#222222")))
        m_fx.add_command(label="Sombra projetada", command=lambda: self._apply_fx("shadow", apply_drop_shadow))
        m_fx.add_separator()
        m_fx.add_command(label="Escala de cinza", command=lambda: self._apply_fx("gray", apply_grayscale))
        m_fx.add_command(label="Inverter cores", command=lambda: self._apply_fx("invert", apply_invert))
        m_fx.add_command(label="Mais brilho (+20%)", command=lambda: self._apply_fx("bright+", lambda im: apply_brightness(im, 1.2)))
        m_fx.add_command(label="Menos brilho (-20%)", command=lambda: self._apply_fx("bright-", lambda im: apply_brightness(im, 0.8)))
        m_fx.add_separator()
        m_fx.add_command(label="Girar 90° horário", command=lambda: self._apply_fx("rot90r", lambda im: apply_rotate(im, -90)))
        m_fx.add_command(label="Girar 90° anti-horário", command=lambda: self._apply_fx("rot90l", lambda im: apply_rotate(im, 90)))
        m_fx.add_command(label="Espelhar horizontal", command=lambda: self._apply_fx("fliph", apply_flip_horizontal))
        m_fx.add_command(label="Espelhar vertical", command=lambda: self._apply_fx("flipv", apply_flip_vertical))
        menubar.add_cascade(label="Efeitos", menu=m_fx)

        m_view = tk.Menu(menubar, tearoff=0)
        m_view.add_command(label="Mostrar/ocultar Área de Cópias", command=self.toggle_tray)
        m_view.add_separator()
        m_view.add_command(label="Ajustar à janela", command=self.fit_to_window)
        m_view.add_command(label="Zoom 100% (Ctrl+0)", command=lambda: self.set_zoom(1.0))
        m_view.add_command(label="Aumentar zoom (+)", command=lambda: self.set_zoom(self.zoom * 1.25))
        m_view.add_command(label="Diminuir zoom (-)", command=lambda: self.set_zoom(self.zoom / 1.25))
        menubar.add_cascade(label="Exibir", menu=m_view)

        self.win.config(menu=menubar)

    def _build_action_toolbar(self) -> None:
        bar = tk.Frame(self.win, bg="#1A1C20", padx=8, pady=5)
        bar.pack(side="top", fill="x")

        actions = [
            ("save", self.save_quick, "Salvar imagem atual (Ctrl+S)", "#66BB6A"),
            ("copy", self.copy_to_clipboard, "Copiar imagem para a área de transferência (Ctrl+C, sem duplicar)", "#4FC3F7"),
            ("paste", self.paste_overlay_image, "Colar imagem por cima da atual para mover/redimensionar/recortar (Ctrl+V)", "#FFB74D"),
            ("folder", lambda: os.startfile(self.config.ensure_output_dir()), "Abrir pasta onde as capturas são salvas", "#FFB74D"),
            None,
            ("undo", self.undo, "Desfazer última ação (Ctrl+Z)", "#4FC3F7"),
            ("redo", self.redo, "Refazer ação desfeita (Ctrl+Y)", "#4FC3F7"),
            ("trash", self.delete_selected, "Excluir elemento selecionado (Delete)", "#EF5350"),
            None,
            ("border", lambda: self._apply_fx("border", lambda im: apply_border(im, 4, "#222222")), "Adicionar borda escura (4px)", "#4FC3F7"),
            ("effects", lambda: self._apply_fx("shadow", apply_drop_shadow), "Aplicar sombra projetada na imagem", "#BA68C8"),
            ("rotate_left", lambda: self._apply_fx("rot90l", lambda im: apply_rotate(im, 90)), "Girar 90° para a esquerda", "#4FC3F7"),
            ("rotate_right", lambda: self._apply_fx("rot90r", lambda im: apply_rotate(im, -90)), "Girar 90° para a direita", "#4FC3F7"),
            ("flip_h", lambda: self._apply_fx("fliph", apply_flip_horizontal), "Espelhar horizontalmente", "#4FC3F7"),
            ("flip_v", lambda: self._apply_fx("flipv", apply_flip_vertical), "Espelhar verticalmente", "#4FC3F7"),
        ]

        for spec in actions:
            if spec is None:
                tk.Frame(bar, bg="#33373E", width=1, height=28).pack(side="left", padx=5, pady=4)
                continue
            icon_name, cmd, tip, accent = spec
            self._icon_btn(bar, icon_name, cmd, tip, size=24, box=40, bg="#1A1C20", accent=accent).pack(
                side="left", padx=2
            )

        # Controles de zoom explícitos na barra superior
        tk.Frame(bar, bg="#33373E", width=1, height=28).pack(side="left", padx=6, pady=4)
        b_zout = tk.Button(bar, text="−", width=3, bg="#26292E", fg="#FFF", relief="flat", font=("Segoe UI", 11, "bold"), command=lambda: self.set_zoom(self.zoom / 1.25))
        b_zout.pack(side="left", padx=1)
        Tooltip(b_zout, "Diminuir zoom (- ou Ctrl+Scroll)")

        self._zoom_btn = tk.Button(bar, text="100%", width=6, bg="#26292E", fg="#81D4FA", relief="flat", font=("Segoe UI", 9, "bold"), command=lambda: self.set_zoom(1.0))
        self._zoom_btn.pack(side="left", padx=1)
        Tooltip(self._zoom_btn, "Voltar para 100% (Ctrl+0)")

        b_zin = tk.Button(bar, text="+", width=3, bg="#26292E", fg="#FFF", relief="flat", font=("Segoe UI", 11, "bold"), command=lambda: self.set_zoom(self.zoom * 1.25))
        b_zin.pack(side="left", padx=1)
        Tooltip(b_zin, "Aumentar zoom (+ ou Ctrl+Scroll)")

        b_fit = tk.Button(bar, text="Ajustar", bg="#26292E", fg="#E8EAED", relief="flat", padx=8, font=("Segoe UI", 9), command=self.fit_to_window)
        b_fit.pack(side="left", padx=(4, 2))
        Tooltip(b_fit, "Ajustar a imagem para caber inteira na área do editor")

        if self.history is not None:
            ic_tray = self.icons.get("tray", size=22, color="#FFFFFF", accent="#4FC3F7")
            self._tray_toggle_btn = tk.Button(
                bar,
                text="  Área de Cópias",
                image=ic_tray,
                compound="left",
                bg="#1976D2",
                fg="#FFFFFF",
                activebackground="#1E88E5",
                relief="flat",
                padx=12,
                pady=6,
                font=("Segoe UI", 9, "bold"),
                cursor="hand2",
                command=self.toggle_tray,
            )
            self._tray_toggle_btn.pack(side="right", padx=4)
            Tooltip(self._tray_toggle_btn, "Mostrar ou ocultar o painel de miniaturas à direita")

    def _build_props_toolbar(self) -> None:
        bar = tk.Frame(self.win, bg="#25282E", padx=10, pady=5)
        bar.pack(side="top", fill="x")

        tk.Label(bar, text="Linha:", bg="#25282E", fg="#CFD3D8", font=("Segoe UI", 9)).pack(side="left", padx=(2, 4))
        self._line_color_btn = tk.Button(
            bar, width=4, height=1, bg=self.config.line_color, relief="solid", bd=1, cursor="hand2", command=self._pick_line_color
        )
        self._line_color_btn.pack(side="left", padx=2)
        Tooltip(self._line_color_btn, "Escolher cor da linha, seta, borda ou texto")

        tk.Label(bar, text="Fundo:", bg="#25282E", fg="#CFD3D8", font=("Segoe UI", 9)).pack(side="left", padx=(10, 4))
        self._fill_color_btn = tk.Button(
            bar,
            text="∅" if not self.config.fill_color else "",
            width=4,
            height=1,
            bg=self.config.fill_color or "#383C44",
            fg="#FFFFFF",
            relief="solid",
            bd=1,
            cursor="hand2",
            command=self._pick_fill_color,
        )
        self._fill_color_btn.pack(side="left", padx=2)
        Tooltip(self._fill_color_btn, "Escolher cor de preenchimento (retângulo, elipse, balão)")

        b_clear_fill = tk.Button(bar, text="✕", width=2, bg="#383C44", fg="#CCC", relief="flat", command=self._clear_fill_color)
        b_clear_fill.pack(side="left", padx=(1, 8))
        Tooltip(b_clear_fill, "Deixar preenchimento transparente")

        tk.Label(bar, text="Espessura:", bg="#25282E", fg="#CFD3D8", font=("Segoe UI", 9)).pack(side="left", padx=(6, 4))
        self._thickness_var = tk.IntVar(value=self.config.line_thickness)
        sp_th = tk.Spinbox(bar, from_=1, to=30, width=4, textvariable=self._thickness_var, command=self._on_prop_change, font=("Segoe UI", 10))
        sp_th.pack(side="left", padx=2)
        sp_th.bind("<Return>", lambda _e: self._on_prop_change())
        Tooltip(sp_th, "Espessura das linhas, setas e bordas em pixels")

        tk.Label(bar, text="Pixel:", bg="#25282E", fg="#CFD3D8", font=("Segoe UI", 9)).pack(side="left", padx=(12, 4))
        self._pixel_var = tk.IntVar(value=self.config.pixel_size)
        sp_px = tk.Spinbox(bar, from_=4, to=40, width=4, textvariable=self._pixel_var, command=self._on_prop_change, font=("Segoe UI", 10))
        sp_px.pack(side="left", padx=2)
        sp_px.bind("<Return>", lambda _e: self._on_prop_change())
        Tooltip(sp_px, "Tamanho do bloco de pixelização ao usar Ofuscar")

        self._obf_var = tk.StringVar(value=self.config.obfuscate_mode)
        cb_obf = ttk.Combobox(bar, textvariable=self._obf_var, values=("pixelize", "blur"), width=8, state="readonly")
        cb_obf.pack(side="left", padx=(6, 8))
        cb_obf.bind("<<ComboboxSelected>>", lambda _e: self._on_prop_change())
        Tooltip(cb_obf, "Modo de ofuscamento: pixelizar ou borrar (blur)")

        tk.Label(bar, text="Fonte:", bg="#25282E", fg="#CFD3D8", font=("Segoe UI", 9)).pack(side="left", padx=(6, 4))
        self._font_size_var = tk.IntVar(value=self.config.font_size)
        sp_fs = tk.Spinbox(bar, from_=8, to=96, width=4, textvariable=self._font_size_var, command=self._on_prop_change, font=("Segoe UI", 10))
        sp_fs.pack(side="left", padx=2)
        sp_fs.bind("<Return>", lambda _e: self._on_prop_change())
        Tooltip(sp_fs, "Tamanho da fonte para textos, balões e marcadores")

        tk.Label(bar, text="Ponta:", bg="#25282E", fg="#CFD3D8", font=("Segoe UI", 9)).pack(side="left", padx=(10, 4))
        self._arrow_var = tk.StringVar(value=self.config.arrow_heads)
        cb_arr = ttk.Combobox(bar, textvariable=self._arrow_var, values=("end", "start", "both", "none"), width=6, state="readonly")
        cb_arr.pack(side="left", padx=2)
        cb_arr.bind("<<ComboboxSelected>>", lambda _e: self._on_prop_change())
        Tooltip(cb_arr, "Posição das pontas da seta (fim, início, ambas ou nenhuma)")

        self._shadow_var = tk.BooleanVar(value=self.config.shadow)
        cb_sh = tk.Checkbutton(
            bar,
            text="Sombra",
            variable=self._shadow_var,
            bg="#25282E",
            fg="#E8EAED",
            selectcolor="#383C44",
            activebackground="#25282E",
            activeforeground="#FFF",
            font=("Segoe UI", 9),
            command=self._on_prop_change,
        )
        cb_sh.pack(side="left", padx=(10, 2))
        Tooltip(cb_sh, "Ativar/desativar sombra suave nos desenhos e imagens coladas")

        self._apply_crop_btn = tk.Button(
            bar,
            text="✔ Aplicar Corte",
            bg="#F57C00",
            fg="white",
            relief="flat",
            padx=10,
            pady=3,
            font=("Segoe UI", 9, "bold"),
            command=self.apply_crop,
        )
        Tooltip(self._apply_crop_btn, "Confirmar o recorte selecionado (Enter)")

    def _build_body(self) -> None:
        body = tk.Frame(self.win, bg="#2C2F33")
        body.pack(side="top", fill="both", expand=True)

        self._tool_frame = tk.Frame(body, bg="#1A1C20", padx=5, pady=6)
        self._tool_frame.pack(side="left", fill="y")
        self._tool_buttons: dict[str, tk.Button] = {}
        for key, icon_name, tip in TOOLS:
            btn = self._icon_btn(
                self._tool_frame,
                icon_name,
                lambda k=key: self.set_tool(k),
                tip,
                size=26,
                box=44,
                bg="#24272C",
            )
            btn.pack(pady=3)
            self._tool_buttons[key] = btn

        tk.Frame(body, bg="#33373E", width=1).pack(side="left", fill="y")

        canvas_wrap = tk.Frame(body, bg="#2F3238")
        canvas_wrap.pack(side="left", fill="both", expand=True)

        self.canvas = tk.Canvas(canvas_wrap, bg="#3A3D43", highlightthickness=0, takefocus=1)
        self._vscroll = ttk.Scrollbar(canvas_wrap, orient="vertical", command=self.canvas.yview)
        self._hscroll = ttk.Scrollbar(canvas_wrap, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(xscrollcommand=self._hscroll.set, yscrollcommand=self._vscroll.set)

        self._vscroll.pack(side="right", fill="y")
        self._hscroll.pack(side="bottom", fill="x")
        self.canvas.pack(side="left", fill="both", expand=True)

        self.canvas.bind("<ButtonPress-1>", self._on_mouse_down)
        self.canvas.bind("<B1-Motion>", self._on_mouse_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_mouse_up)
        self.canvas.bind("<Motion>", self._on_mouse_move)
        self.canvas.bind("<Double-Button-1>", self._on_double_click)
        self.canvas.bind("<Button-3>", self._on_right_click)
        self.canvas.bind("<Control-MouseWheel>", self._on_ctrl_wheel)

        self._tray_container: Optional[tk.Frame] = None
        if self.history is not None:
            self._tray_container = tk.Frame(body, bg="#1B1D20", width=300)
            self._tray_container.pack(side="right", fill="y")
            self._tray_container.pack_propagate(False)
            self._tray_panel = ClipboardTrayPanel(
                self._tray_container,
                history=self.history,
                config=self.config,
                on_open_item=lambda it: self.load_new_image(it.image, it.title, item_id=it.id),
                on_status=self._set_status,
                on_before_paste=lambda: self.win.iconify(),
                on_after_paste=lambda: self.win.deiconify(),
                thumb_width=120,
                thumb_height=74,
                columns=2,
            )
            self._tray_panel.pack(fill="both", expand=True)

    def _build_status_bar(self) -> None:
        sb = tk.Frame(self.win, bg="#16181A", padx=10, pady=4)
        sb.pack(side="bottom", fill="x")
        self._status_label = tk.Label(sb, text="Pronto", bg="#16181A", fg="#CCCCCC", font=("Segoe UI", 9))
        self._status_label.pack(side="left")
        self._zoom_label = tk.Label(sb, text="100%", bg="#16181A", fg="#81D4FA", font=("Segoe UI", 9, "bold"))
        self._zoom_label.pack(side="right")

    def toggle_tray(self) -> None:
        if self._tray_container is None:
            return
        if self._tray_visible:
            self._tray_container.pack_forget()
            self._tray_visible = False
        else:
            self._tray_container.pack(side="right", fill="y")
            self._tray_visible = True

    def _bind_shortcuts(self) -> None:
        self.win.bind("<Control-z>", lambda _e: self.undo())
        self.win.bind("<Control-y>", lambda _e: self.redo())
        self.win.bind("<Control-s>", lambda _e: self.save_quick())
        self.win.bind("<Control-S>", lambda _e: self.save_as())
        # Ctrl+C copia para o clipboard SEM duplicar miniatura!
        self.win.bind("<Control-c>", lambda _e: self.copy_to_clipboard())
        # Ctrl+V cola imagem do clipboard POR CIMA da atual como camada editável!
        self.win.bind("<Control-v>", lambda _e: self.paste_overlay_image())
        self.win.bind("<Delete>", lambda _e: self.delete_selected())
        self.win.bind("<Escape>", self._on_escape)
        self.win.bind("<Return>", lambda _e: self.apply_crop() if self._crop_rect else None)
        self.win.bind("<Control-0>", lambda _e: self.set_zoom(1.0))
        self.win.bind("<plus>", lambda _e: self.set_zoom(self.zoom * 1.25))
        self.win.bind("<minus>", lambda _e: self.set_zoom(self.zoom / 1.25))

        key_map = {
            "v": "select", "r": "rect", "e": "ellipse", "l": "line",
            "a": "arrow", "f": "freehand", "t": "text", "b": "speech_bubble",
            "n": "step_label", "h": "highlight", "o": "obfuscate", "c": "crop",
        }
        for k, tool in key_map.items():
            self.win.bind(k, lambda _e, t=tool: self.set_tool(t))

    # ------------------------------------------------------------ Actions --
    def set_tool(self, tool: str) -> None:
        self.current_tool = tool
        for key, btn in self._tool_buttons.items():
            btn.configure(bg="#1976D2" if key == tool else "#24272C")
        if tool == "crop":
            sel = self._get_selected()
            if sel is not None and sel.kind == "image":
                self._crop_target_id = sel.id
                self._set_status("Modo corte na IMAGEM COLADA selecionada — arraste a área desejada.")
            else:
                self._crop_target_id = None
                self._set_status("Modo corte na imagem inteira — arraste a área desejada.")
        else:
            self._crop_rect = None
            self._crop_target_id = None
            self._apply_crop_btn.pack_forget()
        self.canvas.configure(cursor="arrow" if tool == "select" else "crosshair")
        self.redraw()

    def fit_to_window(self) -> None:
        """Redimensiona o zoom automaticamente para a imagem caber inteira no viewport do editor."""
        self.win.update_idletasks()
        cw = max(200, self.canvas.winfo_width() - 24)
        ch = max(200, self.canvas.winfo_height() - 24)
        scale_w = cw / max(1, self.base_image.width)
        scale_h = ch / max(1, self.base_image.height)
        fit = min(scale_w, scale_h, 1.0)
        self.set_zoom(fit)

    def set_zoom(self, value: float) -> None:
        self.zoom = max(0.15, min(5.0, value))
        pct = f"{int(round(self.zoom * 100))}%"
        self._zoom_label.configure(text=pct)
        if hasattr(self, "_zoom_btn"):
            self._zoom_btn.configure(text=pct)
        self.redraw()

    def _set_status(self, msg: str) -> None:
        self._status_label.configure(text=msg)

    def _push_undo(self, desc: str = "") -> None:
        self.undo_mgr.push(self.base_image, self.elements, self.step_counter, desc)
        self.modified = True
        self._update_window_title()

    def _pick_line_color(self) -> None:
        color = colorchooser.askcolor(color=self.config.line_color, parent=self.win)[1]
        if color:
            self.config.line_color = color
            self.config.add_recent_color(color)
            self.config.save()
            self._line_color_btn.configure(bg=color)
            self._on_prop_change()

    def _pick_fill_color(self) -> None:
        initial = self.config.fill_color or "#FFFFFF"
        color = colorchooser.askcolor(color=initial, parent=self.win)[1]
        if color:
            self.config.fill_color = color
            self.config.add_recent_color(color)
            self.config.save()
            self._fill_color_btn.configure(bg=color, text="")
            self._on_prop_change()

    def _clear_fill_color(self) -> None:
        self.config.fill_color = ""
        self.config.save()
        self._fill_color_btn.configure(bg="#383C44", text="∅")
        self._on_prop_change()

    def _on_prop_change(self) -> None:
        try:
            self.config.line_thickness = max(1, int(self._thickness_var.get()))
        except Exception:
            pass
        try:
            self.config.pixel_size = max(4, int(self._pixel_var.get()))
        except Exception:
            pass
        try:
            self.config.font_size = max(8, int(self._font_size_var.get()))
        except Exception:
            pass
        self.config.obfuscate_mode = self._obf_var.get()
        self.config.arrow_heads = self._arrow_var.get()
        self.config.shadow = bool(self._shadow_var.get())
        self.config.save()

        sel = self._get_selected()
        if sel is not None:
            self._push_undo("prop")
            sel.line_color = self.config.line_color
            sel.fill_color = self.config.fill_color
            sel.thickness = self.config.line_thickness
            sel.pixel_size = self.config.pixel_size
            sel.font_size = self.config.font_size
            sel.obfuscate_mode = self.config.obfuscate_mode
            sel.arrow_heads = self.config.arrow_heads
            sel.shadow = self.config.shadow
            self.redraw()

    def _get_selected(self) -> Optional[DrawableElement]:
        if not self.selected_id:
            return None
        for el in self.elements:
            if el.id == self.selected_id:
                return el
        return None

    def _to_img_coords(self, event: tk.Event) -> Tuple[float, float]:
        return self.canvas.canvasx(event.x) / self.zoom, self.canvas.canvasy(event.y) / self.zoom

    def _handle_at(self, el: DrawableElement, ix: float, iy: float) -> Optional[str]:
        tol = 10.0 / self.zoom
        bx1, by1, bx2, by2 = el.bounds()
        if el.kind in ("line", "arrow"):
            if abs(ix - el.x1) <= tol and abs(iy - el.y1) <= tol:
                return "p1"
            if abs(ix - el.x2) <= tol and abs(iy - el.y2) <= tol:
                return "p2"
            return None
        if el.kind in ("freehand", "step_label"):
            return None
        for name, (hx, hy) in (("nw", (bx1, by1)), ("ne", (bx2, by1)), ("sw", (bx1, by2)), ("se", (bx2, by2))):
            if abs(ix - hx) <= tol and abs(iy - hy) <= tol:
                return name
        return None

    # ------------------------------------------------------------ Canvas --
    def _on_mouse_move(self, event: tk.Event) -> None:
        ix, iy = self._to_img_coords(event)
        self._set_status(
            f"Pos: ({int(ix)}, {int(iy)})  •  Imagem: {self.base_image.width}×{self.base_image.height}  •  Elementos: {len(self.elements)}"
        )

    def _on_mouse_down(self, event: tk.Event) -> None:
        self.canvas.focus_set()
        ix, iy = self._to_img_coords(event)
        self._drag_start = (ix, iy)

        if self.current_tool == "select":
            sel = self._get_selected()
            if sel is not None:
                h = self._handle_at(sel, ix, iy)
                if h is not None:
                    self._push_undo("resize")
                    self._drag_mode = "resize"
                    self._resize_handle = h
                    return
            for el in reversed(self.elements):
                if el.hit_test(ix, iy):
                    self.selected_id = el.id
                    self._push_undo("move")
                    self._drag_mode = "move"
                    self.redraw()
                    return
            self.selected_id = None
            self._drag_mode = None
            self.redraw()
            return

        if self.current_tool == "crop":
            self._drag_mode = "crop"
            self._crop_rect = (ix, iy, ix, iy)
            self.redraw()
            return

        if self.current_tool == "step_label":
            self._push_undo("step")
            el = DrawableElement(
                kind="step_label",
                x1=ix,
                y1=iy,
                x2=ix,
                y2=iy,
                line_color=self.config.line_color,
                font_family=self.config.font_family,
                font_size=max(14, self.config.font_size),
                shadow=self.config.shadow,
                step_number=self.step_counter,
            )
            self.step_counter += 1
            self.elements.append(el)
            self.selected_id = el.id
            self.redraw()
            return

        if self.current_tool == "text":
            txt = simpledialog.askstring("Texto", "Digite o texto da anotação:", parent=self.win)
            if txt:
                self._push_undo("text")
                el = DrawableElement(
                    kind="text",
                    x1=ix,
                    y1=iy,
                    x2=ix + 160,
                    y2=iy + 40,
                    line_color=self.config.line_color,
                    fill_color=self.config.fill_color,
                    text=txt,
                    font_family=self.config.font_family,
                    font_size=self.config.font_size,
                    shadow=self.config.shadow,
                )
                self.elements.append(el)
                self.selected_id = el.id
                self.redraw()
            return

        fill = self.config.highlight_color if self.current_tool == "highlight" else self.config.fill_color
        self._temp_element = DrawableElement(
            kind=self.current_tool,
            x1=ix,
            y1=iy,
            x2=ix,
            y2=iy,
            line_color=self.config.line_color,
            fill_color=fill,
            thickness=self.config.line_thickness,
            font_family=self.config.font_family,
            font_size=self.config.font_size,
            arrow_heads=self.config.arrow_heads,
            obfuscate_mode=self.config.obfuscate_mode,
            pixel_size=self.config.pixel_size,
            blur_radius=self.config.blur_radius,
            shadow=self.config.shadow,
            points=[(ix, iy)] if self.current_tool == "freehand" else [],
        )
        self._drag_mode = "draw"

    def _draw_fast_preview(self) -> None:
        """Preview vetorial instantâneo via Canvas nativo (60-144 FPS) sem re-renderizar PIL."""
        self.canvas.delete("preview")
        self.canvas.delete("selection")
        z = self.zoom

        if self._drag_mode == "crop" and self._crop_rect is not None:
            x1, y1, x2, y2 = (v * z for v in self._crop_rect)
            self.canvas.create_rectangle(x1, y1, x2, y2, outline="#FF9800", width=2, dash=(6, 4), tags="preview")
            w, h = abs(self._crop_rect[2] - self._crop_rect[0]), abs(self._crop_rect[3] - self._crop_rect[1])
            self.canvas.create_text(
                x1 + 6, max(12, y1 - 10), text=f"{int(w)}×{int(h)}", fill="#FFB300",
                font=("Segoe UI", 9, "bold"), anchor="w", tags="preview",
            )
            return

        el = self._temp_element if self._drag_mode == "draw" else self._get_selected()
        if el is None:
            return

        col = el.line_color or "#4FC3F7"
        th = max(1, int(round(el.thickness * z)))
        x1, y1, x2, y2 = el.x1 * z, el.y1 * z, el.x2 * z, el.y2 * z
        bx1, by1, bx2, by2 = (v * z for v in el.bounds())

        if self._drag_mode in ("move", "resize"):
            # Contorno nítido em movimento/redimensionamento
            outline = "#FFB300" if el.kind == "image" else col
            if el.kind in ("line", "arrow"):
                arrow_opt = "last" if el.arrow_heads == "end" else ("first" if el.arrow_heads == "start" else ("both" if el.arrow_heads == "both" else "none"))
                self.canvas.create_line(
                    x1, y1, x2, y2, fill=outline, width=max(2, th),
                    arrow=arrow_opt if el.kind == "arrow" else "none",
                    dash=(6, 3), tags="preview",
                )
                for hx, hy in ((x1, y1), (x2, y2)):
                    self.canvas.create_oval(hx - 5, hy - 5, hx + 5, hy + 5, fill=outline, outline="#000", tags="preview")
            elif el.kind == "ellipse":
                self.canvas.create_oval(bx1, by1, bx2, by2, outline=outline, width=max(2, th), dash=(6, 3), tags="preview")
            else:
                self.canvas.create_rectangle(bx1, by1, bx2, by2, outline=outline, width=2, dash=(6, 3), tags="preview")
            if el.kind not in ("line", "arrow", "freehand", "step_label"):
                for hx, hy in ((bx1, by1), (bx2, by1), (bx1, by2), (bx2, by2)):
                    self.canvas.create_rectangle(hx - 5, hy - 5, hx + 5, hy + 5, fill=outline, outline="#000", tags="preview")
            w, h = abs(el.x2 - el.x1), abs(el.y2 - el.y1)
            self.canvas.create_text(
                bx1 + 6, max(12, by1 - 10), text=f"{int(w)}×{int(h)}", fill=outline,
                font=("Segoe UI", 9, "bold"), anchor="w", tags="preview",
            )
            return

        # Modo desenho (arraste inicial de novo objeto)
        if el.kind == "rect":
            self.canvas.create_rectangle(bx1, by1, bx2, by2, outline=col, width=th, fill="", tags="preview")
        elif el.kind == "ellipse":
            self.canvas.create_oval(bx1, by1, bx2, by2, outline=col, width=th, fill="", tags="preview")
        elif el.kind in ("line", "arrow"):
            arrow_opt = "last" if el.arrow_heads == "end" else ("first" if el.arrow_heads == "start" else ("both" if el.arrow_heads == "both" else "none"))
            self.canvas.create_line(
                x1, y1, x2, y2, fill=col, width=th,
                arrow=arrow_opt if el.kind == "arrow" else "none",
                capstyle="round", tags="preview",
            )
        elif el.kind == "freehand" and len(el.points) >= 2:
            flat = [coord for pt in el.points for coord in (pt[0] * z, pt[1] * z)]
            self.canvas.create_line(*flat, fill=col, width=th, smooth=True, capstyle="round", joinstyle="round", tags="preview")
        elif el.kind == "highlight":
            self.canvas.create_rectangle(bx1, by1, bx2, by2, outline="#FDD835", width=2, dash=(4, 2), tags="preview")
        elif el.kind == "obfuscate":
            self.canvas.create_rectangle(bx1, by1, bx2, by2, outline="#90A4AE", width=2, dash=(4, 4), tags="preview")
        elif el.kind == "speech_bubble":
            self.canvas.create_rectangle(bx1, by1, bx2, by2, outline=col, width=th, fill="", dash=(5, 3), tags="preview")

    def _on_mouse_drag(self, event: tk.Event) -> None:
        ix, iy = self._to_img_coords(event)

        if self._drag_mode == "move":
            sel = self._get_selected()
            if sel is not None:
                sel.move(ix - self._drag_start[0], iy - self._drag_start[1])
                self._drag_start = (ix, iy)
                self._draw_fast_preview()
            return

        if self._drag_mode == "resize":
            sel = self._get_selected()
            if sel is not None and self._resize_handle:
                h = self._resize_handle
                if h == "p1":
                    sel.x1, sel.y1 = ix, iy
                elif h == "p2":
                    sel.x2, sel.y2 = ix, iy
                else:
                    bx1, by1, bx2, by2 = sel.bounds()
                    if "w" in h:
                        bx1 = ix
                    if "e" in h:
                        bx2 = ix
                    if "n" in h:
                        by1 = iy
                    if "s" in h:
                        by2 = iy
                    sel.x1, sel.y1, sel.x2, sel.y2 = bx1, by1, bx2, by2
                self._draw_fast_preview()
            return

        if self._drag_mode == "crop" and self._crop_rect is not None:
            sx, sy = self._drag_start
            self._crop_rect = (min(sx, ix), min(sy, iy), max(sx, ix), max(sy, iy))
            self._draw_fast_preview()
            return

        if self._drag_mode == "draw" and self._temp_element is not None:
            if self._temp_element.kind == "freehand":
                self._temp_element.points.append((ix, iy))
            self._temp_element.x2 = ix
            self._temp_element.y2 = iy
            self._draw_fast_preview()

    def _on_mouse_up(self, _event: tk.Event) -> None:
        self.canvas.delete("preview")
        if self._drag_mode in ("move", "resize"):
            self._drag_mode = None
            self._resize_handle = None
            self.redraw()
            return

        if self._drag_mode == "crop" and self._crop_rect is not None:
            x1, y1, x2, y2 = self._crop_rect
            if x2 - x1 >= 8 and y2 - y1 >= 8:
                self._apply_crop_btn.pack(side="left", padx=(12, 2))
                alvo = "imagem colada" if self._crop_target_id else "imagem inteira"
                self._set_status(f"Corte ({alvo}): {int(x2-x1)}×{int(y2-y1)}  •  Enter ou 'Aplicar Corte'")
            else:
                self._crop_rect = None
                self._apply_crop_btn.pack_forget()
            self._drag_mode = None
            self.redraw()
            return

        if self._drag_mode == "draw" and self._temp_element is not None:
            el = self._temp_element
            self._temp_element = None
            if el.kind == "speech_bubble":
                if abs(el.x2 - el.x1) < 25 or abs(el.y2 - el.y1) < 25:
                    el.x2, el.y2 = el.x1 + 220, el.y1 + 84
                txt = simpledialog.askstring("Balão de fala", "Texto do balão:", parent=self.win)
                el.text = txt if txt is not None else "Nota"
            self._push_undo("add")
            self.elements.append(el)
            self.selected_id = el.id
            self.redraw()

        self._drag_mode = None
        self._resize_handle = None

    def _on_double_click(self, event: tk.Event) -> None:
        ix, iy = self._to_img_coords(event)
        for el in reversed(self.elements):
            if el.kind in ("text", "speech_bubble") and el.hit_test(ix, iy):
                new_txt = simpledialog.askstring("Editar texto", "Texto:", initialvalue=el.text, parent=self.win)
                if new_txt is not None:
                    self._push_undo("edit_text")
                    el.text = new_txt
                    self.redraw()
                return

    def _on_right_click(self, event: tk.Event) -> None:
        ix, iy = self._to_img_coords(event)
        for el in reversed(self.elements):
            if el.hit_test(ix, iy):
                self.selected_id = el.id
                self.redraw()
                menu = tk.Menu(self.win, tearoff=0)
                if el.kind == "image":
                    menu.add_command(label="Recortar esta imagem colada", command=lambda: self.set_tool("crop"))
                menu.add_command(label="Duplicar", command=self._duplicate_selected)
                menu.add_command(label="Trazer para frente", command=self._bring_to_front)
                menu.add_separator()
                menu.add_command(label="Excluir (Delete)", command=self.delete_selected)
                menu.tk_popup(event.x_root, event.y_root)
                return

    def _on_ctrl_wheel(self, event: tk.Event) -> None:
        self.set_zoom(self.zoom * 1.15 if event.delta > 0 else self.zoom / 1.15)

    def _on_escape(self, _event: tk.Event) -> None:
        if self._crop_rect is not None:
            self._crop_rect = None
            self._crop_target_id = None
            self._apply_crop_btn.pack_forget()
            self.redraw()
        else:
            self.selected_id = None
            self.set_tool("select")

    # ------------------------------------------------------------ Render --
    def render_final_image(self) -> Image.Image:
        items = list(self.elements)
        if self._temp_element is not None:
            items.append(self._temp_element)
        return render_elements_onto_image(self.base_image, items)

    def redraw(self) -> None:
        self.canvas.delete("all")
        rendered = self.render_final_image()

        dw = max(1, int(round(rendered.width * self.zoom)))
        dh = max(1, int(round(rendered.height * self.zoom)))
        display_img = (
            rendered.resize((dw, dh), Image.Resampling.LANCZOS)
            if abs(self.zoom - 1.0) > 0.001
            else rendered
        )

        self._tk_preview = ImageTk.PhotoImage(display_img)
        self.canvas.create_image(0, 0, anchor="nw", image=self._tk_preview)
        self.canvas.configure(scrollregion=(0, 0, dw, dh))

        sel = self._get_selected()
        if sel is not None and self.current_tool == "select":
            if sel.kind in ("line", "arrow"):
                for hx, hy in ((sel.x1, sel.y1), (sel.x2, sel.y2)):
                    sx, sy = hx * self.zoom, hy * self.zoom
                    self.canvas.create_oval(sx - 5, sy - 5, sx + 5, sy + 5, fill="#4FC3F7", outline="#000", tags="selection")
            else:
                bx1, by1, bx2, by2 = sel.bounds()
                sx1, sy1, sx2, sy2 = bx1 * self.zoom, by1 * self.zoom, bx2 * self.zoom, by2 * self.zoom
                outline = "#FFB300" if sel.kind == "image" else "#4FC3F7"
                self.canvas.create_rectangle(sx1, sy1, sx2, sy2, outline=outline, width=2 if sel.kind == "image" else 1, dash=(5, 3), tags="selection")
                if sel.kind not in ("freehand", "step_label"):
                    for hx, hy in ((sx1, sy1), (sx2, sy1), (sx1, sy2), (sx2, sy2)):
                        self.canvas.create_rectangle(hx - 5, hy - 5, hx + 5, hy + 5, fill=outline, outline="#000", tags="selection")

        if self._crop_rect is not None:
            x1, y1, x2, y2 = (v * self.zoom for v in self._crop_rect)
            self.canvas.create_rectangle(x1, y1, x2, y2, outline="#FF9800", width=2, dash=(6, 4))

    # ------------------------------------------------------------ Commands --
    def paste_overlay_image(self) -> None:
        """Ctrl+V: cola imagem da área de transferência POR CIMA da atual como camada editável."""
        ov = read_image_from_clipboard()
        if ov is None:
            self._set_status("Nenhuma imagem na área de transferência para colar.")
            return
        self._push_undo("paste_overlay")
        # Dimensiona se for maior que 70% da imagem base
        max_w = max(80, int(self.base_image.width * 0.7))
        max_h = max(80, int(self.base_image.height * 0.7))
        tw, th = ov.size
        if tw > max_w or th > max_h:
            sc = min(max_w / tw, max_h / th)
            tw, th = max(20, int(tw * sc)), max(20, int(th * sc))
        x1 = max(0, (self.base_image.width - tw) / 2)
        y1 = max(0, (self.base_image.height - th) / 2)
        el = DrawableElement(
            kind="image",
            x1=x1,
            y1=y1,
            x2=x1 + tw,
            y2=y1 + th,
            overlay_image=ov.convert("RGBA"),
            shadow=self.config.shadow,
        )
        self.elements.append(el)
        self.selected_id = el.id
        self.set_tool("select")
        self._set_status("Imagem colada por cima! Arraste para mover, use os cantos para redimensionar ou Corte para recortar.")

    def undo(self) -> None:
        snap = self.undo_mgr.undo(self.base_image, self.elements, self.step_counter)
        if snap is None:
            self._set_status("Nada para desfazer.")
            return
        self.base_image = snap.image
        self.elements = snap.elements
        self.step_counter = snap.step_counter
        self.selected_id = None
        self._update_window_title()
        self.redraw()

    def redo(self) -> None:
        snap = self.undo_mgr.redo(self.base_image, self.elements, self.step_counter)
        if snap is None:
            self._set_status("Nada para refazer.")
            return
        self.base_image = snap.image
        self.elements = snap.elements
        self.step_counter = snap.step_counter
        self.selected_id = None
        self._update_window_title()
        self.redraw()

    def delete_selected(self) -> None:
        if not self.selected_id:
            return
        self._push_undo("delete")
        self.elements = [e for e in self.elements if e.id != self.selected_id]
        self.selected_id = None
        self.redraw()

    def _duplicate_selected(self) -> None:
        sel = self._get_selected()
        if sel is None:
            return
        self._push_undo("dup")
        dup = copy.deepcopy(sel)
        dup.id = DrawableElement(kind="rect", x1=0, y1=0, x2=0, y2=0).id
        dup.move(16, 16)
        self.elements.append(dup)
        self.selected_id = dup.id
        self.redraw()

    def _bring_to_front(self) -> None:
        sel = self._get_selected()
        if sel is None:
            return
        self._push_undo("order")
        self.elements = [e for e in self.elements if e.id != sel.id] + [sel]
        self.redraw()

    def flatten_elements(self) -> None:
        if not self.elements:
            return
        self._push_undo("flatten")
        self.base_image = self.render_final_image()
        self.elements.clear()
        self.selected_id = None
        self.redraw()

    def clear_all_elements(self) -> None:
        if not self.elements:
            return
        self._push_undo("clear")
        self.elements.clear()
        self.selected_id = None
        self.redraw()

    def apply_crop(self) -> None:
        if not self._crop_rect:
            return
        x1, y1, x2, y2 = self._crop_rect

        # Caso 1: recortar APENAS a imagem colada por cima!
        if self._crop_target_id:
            target = next((e for e in self.elements if e.id == self._crop_target_id and e.kind == "image"), None)
            if target is not None and target.overlay_image is not None:
                bx1, by1, bx2, by2 = target.bounds()
                ix1 = max(bx1, min(bx2 - 4, x1))
                iy1 = max(by1, min(by2 - 4, y1))
                ix2 = max(ix1 + 4, min(bx2, x2))
                iy2 = max(iy1 + 4, min(by2, y2))
                ow, oh = target.overlay_image.size
                sx = ow / max(1.0, bx2 - bx1)
                sy = oh / max(1.0, by2 - by1)
                crop_box = (
                    int(round((ix1 - bx1) * sx)),
                    int(round((iy1 - by1) * sy)),
                    int(round((ix2 - bx1) * sx)),
                    int(round((iy2 - by1) * sy)),
                )
                self._push_undo("crop_overlay")
                target.overlay_image = target.overlay_image.crop(crop_box)
                target.x1, target.y1, target.x2, target.y2 = ix1, iy1, ix2, iy2
                self.selected_id = target.id
                self._crop_rect = None
                self._crop_target_id = None
                self._apply_crop_btn.pack_forget()
                self.set_tool("select")
                self._set_status("Imagem colada recortada com sucesso!")
                return

        # Caso 2: recortar a imagem inteira
        w, h = self.base_image.size
        ix1 = max(0, min(w - 1, int(round(x1))))
        iy1 = max(0, min(h - 1, int(round(y1))))
        ix2 = max(ix1 + 1, min(w, int(round(x2))))
        iy2 = max(iy1 + 1, min(h, int(round(y2))))
        self._push_undo("crop")
        self.base_image = self.render_final_image().crop((ix1, iy1, ix2, iy2))
        self.elements.clear()
        self.selected_id = None
        self._crop_rect = None
        self._crop_target_id = None
        self._apply_crop_btn.pack_forget()
        self._update_window_title()
        self.set_tool("select")
        self.fit_to_window()

    def _apply_fx(self, name: str, fn: Callable[[Image.Image], Image.Image]) -> None:
        self._push_undo(name)
        flattened = self.render_final_image()
        self.base_image = fn(flattened)
        self.elements.clear()
        self.selected_id = None
        self._update_window_title()
        self.redraw()

    def copy_to_clipboard(self) -> None:
        """Ctrl+C: envia a imagem para a área de transferência SEM duplicar miniatura."""
        img = self.render_final_image()
        ok = copy_image_to_clipboard(img)
        self._commit_active_to_history()
        self._set_status("Imagem copiada para a área de transferência!" if ok else "Falha ao copiar.")

    def add_edited_to_tray(self) -> None:
        if self.history is not None:
            it = self.history.add(self.render_final_image(), title=f"{self.title_text} (cópia)")
            self.active_item_id = it.id
            self._set_status("Nova cópia adicionada à Área de Cópias.")

    def save_default_dir(self) -> None:
        path = build_output_path(self.config, self.title_text)
        save_image(self.render_final_image(), path, self.config.output_format, self.config.jpeg_quality)
        self.last_save_path = path
        self.modified = False
        self._commit_active_to_history()
        self._update_window_title()
        self._set_status(f"Salvo em: {path}")
        if self.on_saved:
            self.on_saved(path)
        ask_open_saved_folder(self.win, path.parent, f"Imagem salva como '{path.name}'.")

    def save_quick(self) -> None:
        if self.last_save_path is not None:
            save_image(self.render_final_image(), self.last_save_path, jpeg_quality=self.config.jpeg_quality)
            self.modified = False
            self._commit_active_to_history()
            self._update_window_title()
            self._set_status(f"Salvo em: {self.last_save_path}")
            if self.on_saved:
                self.on_saved(self.last_save_path)
            ask_open_saved_folder(self.win, self.last_save_path.parent, f"Imagem salva como '{self.last_save_path.name}'.")
        else:
            self.save_as()

    def save_as(self) -> None:
        default = build_output_path(self.config, self.title_text)
        filename = filedialog.asksaveasfilename(
            parent=self.win,
            initialdir=str(default.parent),
            initialfile=default.name,
            defaultextension=f".{self.config.output_format.lower()}",
            filetypes=[
                ("PNG (*.png)", "*.png"),
                ("JPEG (*.jpg;*.jpeg)", "*.jpg;*.jpeg"),
                ("WEBP (*.webp)", "*.webp"),
                ("BMP (*.bmp)", "*.bmp"),
            ],
        )
        if not filename:
            return
        path = Path(filename)
        save_image(self.render_final_image(), path, jpeg_quality=self.config.jpeg_quality)
        self.last_save_path = path
        self.modified = False
        self._commit_active_to_history()
        self._update_window_title()
        self._set_status(f"Salvo em: {path}")
        if self.on_saved:
            self.on_saved(path)
        ask_open_saved_folder(self.win, path.parent, f"Imagem salva como '{path.name}'.")

"""Área de Cópias / Transferência (miniaturas, destaque da ativa, Ctrl+C sem duplicar, lote e PDF)."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import messagebox
from typing import Callable, Dict, Optional

from PIL import ImageTk

from .clipboard import copy_image_to_clipboard
from .config import AppConfig
from .dialogs import ask_open_saved_folder, show_export_pdf_dialog, show_save_sequential_dialog
from .history import (
    ClipboardHistory,
    ClipItem,
    copy_items_as_files,
    export_items_to_pdf,
    paste_items_separately_async,
    save_items_sequentially,
)


class Tooltip:
    """Tooltip moderno leve para qualquer botão ou controle."""

    def __init__(self, widget: tk.Widget, text: str) -> None:
        self.widget = widget
        self.text = text
        self._tip: Optional[tk.Toplevel] = None
        widget.bind("<Enter>", self._show, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")

    def _show(self, _e: tk.Event) -> None:
        if self._tip or not self.text:
            return
        x = self.widget.winfo_rootx() + min(self.widget.winfo_width() + 6, 48)
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
        # Evita sair da borda direita da tela
        sw = self.widget.winfo_screenwidth()
        if x + 220 > sw:
            x = max(8, sw - 260)
        self._tip = tw = tk.Toplevel(self.widget)
        tw.wm_overrideredirect(True)
        tw.attributes("-topmost", True)
        tw.wm_geometry(f"+{x}+{y}")
        tk.Label(
            tw,
            text=self.text,
            bg="#111315",
            fg="#F1F3F4",
            relief="solid",
            bd=1,
            padx=8,
            pady=4,
            font=("Segoe UI", 9),
        ).pack()

    def _hide(self, _e: Optional[tk.Event] = None) -> None:
        if self._tip is not None:
            try:
                self._tip.destroy()
            except Exception:
                pass
            self._tip = None


class ClipboardTrayPanel(tk.Frame):
    """Bandeja visual de miniaturas com destaque da imagem ativa, Ctrl+C sem duplicar, lote e PDF."""

    def __init__(
        self,
        master: tk.Misc,
        history: ClipboardHistory,
        config: AppConfig,
        on_open_item: Callable[[ClipItem], None],
        on_status: Optional[Callable[[str], None]] = None,
        on_before_paste: Optional[Callable[[], None]] = None,
        on_after_paste: Optional[Callable[[], None]] = None,
        thumb_width: int = 128,
        thumb_height: int = 78,
        columns: int = 2,
    ) -> None:
        super().__init__(master, bg="#1B1D20")
        self.history = history
        self.config = config
        self.on_open_item = on_open_item
        self.on_status = on_status
        self.on_before_paste = on_before_paste
        self.on_after_paste = on_after_paste
        self.thumb_width = thumb_width
        self.thumb_height = thumb_height
        self.columns = max(1, columns)

        self._photo_refs: Dict[str, ImageTk.PhotoImage] = {}
        self._check_vars: Dict[str, tk.BooleanVar] = {}
        self._focused_item_id: Optional[str] = None
        self._enter_between_var = tk.BooleanVar(value=True)

        self._build_ui()
        self.history.subscribe(self.refresh)
        self.refresh()

    def destroy(self) -> None:
        self.history.unsubscribe(self.refresh)
        super().destroy()

    def _emit_status(self, msg: str) -> None:
        if self.on_status:
            self.on_status(msg)

    def _build_ui(self) -> None:
        head = tk.Frame(self, bg="#16181A", padx=10, pady=9)
        head.pack(fill="x")
        self._count_lbl = tk.Label(
            head,
            text="Área de Cópias (0)",
            bg="#16181A",
            fg="#FFFFFF",
            font=("Segoe UI", 10, "bold"),
        )
        self._count_lbl.pack(side="left")

        # Barra moderna com 3 botões equilibrados: Todas | Nenhuma | Limpar
        sel_bar = tk.Frame(self, bg="#1B1D20", padx=8, pady=6)
        sel_bar.pack(fill="x")
        sel_bar.columnconfigure((0, 1, 2), weight=1, uniform="sel")

        b_all = tk.Button(
            sel_bar,
            text="Todas",
            bg="#26303D",
            fg="#81D4FA",
            activebackground="#324152",
            activeforeground="#FFFFFF",
            relief="flat",
            pady=5,
            font=("Segoe UI", 9, "bold"),
            cursor="hand2",
            command=lambda: self.history.select_all(True),
        )
        b_all.grid(row=0, column=0, sticky="ew", padx=(0, 3))
        Tooltip(b_all, "Marcar todas as miniaturas")

        b_none = tk.Button(
            sel_bar,
            text="Nenhuma",
            bg="#2A2E35",
            fg="#CFD3D8",
            activebackground="#373C45",
            activeforeground="#FFFFFF",
            relief="flat",
            pady=5,
            font=("Segoe UI", 9),
            cursor="hand2",
            command=lambda: self.history.select_all(False),
        )
        b_none.grid(row=0, column=1, sticky="ew", padx=3)
        Tooltip(b_none, "Desmarcar todas as miniaturas")

        b_clear = tk.Button(
            sel_bar,
            text="Limpar",
            bg="#3A2326",
            fg="#EF9A9A",
            activebackground="#4E2A2F",
            activeforeground="#FFFFFF",
            relief="flat",
            pady=5,
            font=("Segoe UI", 9, "bold"),
            cursor="hand2",
            command=self.history.clear,
        )
        b_clear.grid(row=0, column=2, sticky="ew", padx=(3, 0))
        Tooltip(b_clear, "Apagar todas as miniaturas da Área de Cópias")

        # Ações de colagem e exportação em lote
        act_bar = tk.Frame(self, bg="#1B1D20", padx=8, pady=4)
        act_bar.pack(fill="x")

        self._paste_btn = tk.Button(
            act_bar,
            text="Colar uma por uma (Word/Chat)",
            bg="#1976D2",
            fg="#FFFFFF",
            activebackground="#1E88E5",
            activeforeground="#FFFFFF",
            relief="flat",
            padx=8,
            pady=6,
            font=("Segoe UI", 9, "bold"),
            cursor="hand2",
            command=self._paste_selected,
        )
        self._paste_btn.pack(fill="x", pady=(0, 2))
        Tooltip(
            self._paste_btn,
            "Dá 2s para você clicar no Word, Email ou WhatsApp e cola cada imagem selecionada uma após a outra (Ctrl+V).",
        )

        cb_enter = tk.Checkbutton(
            act_bar,
            text="Pular linha (Enter) entre cada imagem colada",
            variable=self._enter_between_var,
            bg="#1B1D20",
            fg="#9AA0A6",
            selectcolor="#2C3035",
            activebackground="#1B1D20",
            activeforeground="#FFFFFF",
            font=("Segoe UI", 8),
        )
        cb_enter.pack(anchor="w", pady=(0, 5))
        Tooltip(cb_enter, "Quando marcado, aperta Enter após cada Ctrl+V para não colar as imagens grudadas na mesma linha.")

        row_files = tk.Frame(act_bar, bg="#1B1D20")
        row_files.pack(fill="x", pady=(0, 3))

        self._save_seq_btn = tk.Button(
            row_files,
            text="💾 Salvar seq.",
            bg="#2E7D32",
            fg="#FFFFFF",
            relief="flat",
            padx=6,
            pady=5,
            font=("Segoe UI", 8, "bold"),
            cursor="hand2",
            command=self._save_selected_sequentially,
        )
        self._save_seq_btn.pack(side="left", fill="x", expand=True, padx=(0, 2))
        Tooltip(self._save_seq_btn, "Salvar selecionadas como arquivos separados numerados (_01, _02...)")

        self._pdf_btn = tk.Button(
            row_files,
            text="📄 Exportar PDF",
            bg="#C62828",
            fg="#FFFFFF",
            relief="flat",
            padx=6,
            pady=5,
            font=("Segoe UI", 8, "bold"),
            cursor="hand2",
            command=self._export_selected_pdf,
        )
        self._pdf_btn.pack(side="left", fill="x", expand=True, padx=(2, 0))
        Tooltip(self._pdf_btn, "Juntar selecionadas em um único arquivo PDF (escolher qtd/página e orientação)")

        self._files_btn = tk.Button(
            act_bar,
            text="🗂 Copiar como arquivos",
            bg="#37474F",
            fg="#FFFFFF",
            relief="flat",
            padx=8,
            pady=5,
            font=("Segoe UI", 8),
            cursor="hand2",
            command=self._copy_selected_as_files,
        )
        self._files_btn.pack(fill="x")
        Tooltip(self._files_btn, "Copia as imagens selecionadas como arquivos PNG separados no clipboard")

        # Área rolável das miniaturas
        wrap = tk.Frame(self, bg="#1B1D20")
        wrap.pack(fill="both", expand=True, padx=6, pady=6)

        self._canvas = tk.Canvas(wrap, bg="#141618", highlightthickness=0, takefocus=1)
        self._scroll = tk.Scrollbar(wrap, orient="vertical", command=self._canvas.yview)
        self._canvas.configure(yscrollcommand=self._scroll.set)
        self._scroll.pack(side="right", fill="y")
        self._canvas.pack(side="left", fill="both", expand=True)

        self._grid_frame = tk.Frame(self._canvas, bg="#141618")
        self._win_id = self._canvas.create_window((0, 0), window=self._grid_frame, anchor="nw")

        self._grid_frame.bind(
            "<Configure>",
            lambda _e: self._canvas.configure(scrollregion=self._canvas.bbox("all")),
        )
        self._canvas.bind(
            "<Configure>",
            lambda e: self._canvas.itemconfigure(self._win_id, width=e.width),
        )
        self._canvas.bind("<Enter>", lambda _e: self._canvas.bind_all("<MouseWheel>", self._on_wheel))
        self._canvas.bind("<Leave>", lambda _e: self._canvas.unbind_all("<MouseWheel>"))

        # Ctrl+C na miniatura envia apenas para a área de transferência (sem duplicar!)
        self._canvas.bind("<Control-c>", self._on_ctrl_c_focused)

    def _on_wheel(self, event: tk.Event) -> None:
        self._canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def _on_ctrl_c_focused(self, _event: tk.Event) -> str:
        target_id = self._focused_item_id or self.history.active_item_id
        if target_id:
            it = self.history.get_by_id(target_id)
            if it is not None:
                self._copy_one(it)
                return "break"
        return "break"

    def refresh(self) -> None:
        for child in self._grid_frame.winfo_children():
            child.destroy()
        self._photo_refs.clear()
        self._check_vars.clear()

        items = self.history.items
        active_id = self.history.active_item_id
        sel_count = sum(1 for it in items if it.selected)
        self._count_lbl.configure(text=f"Área de Cópias ({len(items)})")
        if sel_count > 0:
            self._paste_btn.configure(text=f"Colar {sel_count} uma por uma (Word/Chat)")
            self._save_seq_btn.configure(text=f"💾 Salvar {sel_count} seq.")
            self._pdf_btn.configure(text=f"📄 PDF ({sel_count})")
            self._files_btn.configure(text=f"🗂 Copiar {sel_count} como arquivos")
        else:
            self._paste_btn.configure(text="Colar todas uma por uma (Word/Chat)")
            self._save_seq_btn.configure(text="💾 Salvar seq.")
            self._pdf_btn.configure(text="📄 Exportar PDF")
            self._files_btn.configure(text="🗂 Copiar todas como arquivos")

        if not items:
            tk.Label(
                self._grid_frame,
                text="Nenhuma captura ainda.\n\nSuas capturas aparecerão aqui\nem miniatura.\nClique para abrir no editor ou\nmarque para colar/salvar/PDF.",
                bg="#141618",
                fg="#7F868D",
                font=("Segoe UI", 9),
                justify="center",
                pady=24,
            ).pack(fill="x", expand=True)
            return

        for idx, it in enumerate(items):
            r = idx // self.columns
            c = idx % self.columns
            is_active = it.id == active_id
            if is_active:
                card_bg = "#332A14"
                border_color = "#FFB300"  # Destaque dourado forte para a imagem aberta no editor
                border_w = 3
            elif it.selected:
                card_bg = "#1E3A5F"
                border_color = "#4FC3F7"
                border_w = 2
            else:
                card_bg = "#22252A"
                border_color = "#32363D"
                border_w = 1

            card = tk.Frame(
                self._grid_frame,
                bg=card_bg,
                highlightbackground=border_color,
                highlightthickness=border_w,
                padx=3,
                pady=3,
            )
            card.grid(row=r, column=c, padx=3, pady=3, sticky="nsew")

            # Linha superior: checkbox + # + badge ATIVA + excluir
            top = tk.Frame(card, bg=card_bg)
            top.pack(fill="x")
            var = tk.BooleanVar(value=it.selected)
            self._check_vars[it.id] = var
            cb = tk.Checkbutton(
                top,
                text=f"#{idx + 1}",
                variable=var,
                bg=card_bg,
                fg="#FFE082" if is_active else "#E8EAED",
                selectcolor="#141618",
                activebackground=card_bg,
                activeforeground="#FFF",
                font=("Segoe UI", 8, "bold" if is_active else "normal"),
                command=lambda item_id=it.id: self.history.toggle_select(item_id),
            )
            cb.pack(side="left")

            if is_active:
                tk.Label(
                    top,
                    text="EDITANDO",
                    bg="#FFB300",
                    fg="#141618",
                    font=("Segoe UI", 6, "bold"),
                    padx=3,
                ).pack(side="left", padx=2)

            b_del = tk.Button(
                top,
                text="✕",
                bg=card_bg,
                fg="#EF9A9A",
                relief="flat",
                font=("Segoe UI", 8, "bold"),
                padx=2,
                command=lambda item_id=it.id: self.history.remove(item_id),
            )
            b_del.pack(side="right")
            Tooltip(b_del, "Remover esta miniatura")

            # Miniatura clicável: 1 clique = abre no editor e foca p/ Ctrl+C (sem duplicar)
            th = it.thumbnail(self.thumb_width, self.thumb_height)
            photo = ImageTk.PhotoImage(th)
            self._photo_refs[it.id] = photo
            lbl_img = tk.Label(card, image=photo, bg="#0F1113", cursor="hand2")
            lbl_img.pack(fill="x", pady=2)
            lbl_img.bind("<Button-1>", lambda _e, item=it: self._select_and_open(item))
            Tooltip(lbl_img, "Clique para editar • Ctrl+C copia para a área de transferência (sem duplicar)")

            # Rodapé: dimensões + Copiar
            bot = tk.Frame(card, bg=card_bg)
            bot.pack(fill="x")
            tk.Label(
                bot,
                text=f"{it.image.width}×{it.image.height}",
                bg=card_bg,
                fg="#9AA0A6",
                font=("Consolas", 7),
            ).pack(side="left")
            b_cp = tk.Button(
                bot,
                text="Copiar",
                bg="#2F353C",
                fg="#E8EAED",
                relief="flat",
                font=("Segoe UI", 7),
                padx=5,
                command=lambda item=it: self._copy_one(item),
            )
            b_cp.pack(side="right")
            Tooltip(b_cp, "Enviar esta imagem para a área de transferência (sem duplicar a miniatura)")

        for c in range(self.columns):
            self._grid_frame.columnconfigure(c, weight=1)

    def _select_and_open(self, item: ClipItem) -> None:
        self._focused_item_id = item.id
        self._canvas.focus_set()
        self.history.set_active(item.id)
        self.on_open_item(item)

    def _get_target_items(self) -> list[ClipItem]:
        sel = self.history.get_selected()
        target = sel if sel else list(self.history.items)
        # Ordem cronológica (da mais antiga para a mais nova)
        return list(reversed(target))

    def _copy_one(self, item: ClipItem) -> None:
        ok = copy_image_to_clipboard(item.image)
        self._emit_status(
            f"Copiada para área de transferência: {item.title}" if ok else "Falha ao copiar."
        )

    def _save_selected_sequentially(self) -> None:
        items = self._get_target_items()
        if not items:
            self._emit_status("Nenhuma captura para salvar.")
            return
        res = show_save_sequential_dialog(self.winfo_toplevel(), len(items), self.config)
        if res is None:
            return
        folder, base_name, fmt = res
        saved = save_items_sequentially(
            items,
            folder,
            base_name,
            fmt=fmt,
            jpeg_quality=self.config.jpeg_quality,
        )
        self._emit_status(f"{len(saved)} arquivo(s) salvos em {folder} (ex: {saved[0].name}).")
        ask_open_saved_folder(
            self.winfo_toplevel(),
            folder,
            f"{len(saved)} imagem(ns) salvas como {saved[0].name} ... {saved[-1].name}",
        )

    def _export_selected_pdf(self) -> None:
        items = self._get_target_items()
        if not items:
            self._emit_status("Nenhuma captura para exportar em PDF.")
            return
        res = show_export_pdf_dialog(self.winfo_toplevel(), len(items), self.config)
        if res is None:
            return
        out_path, per_page, orientation = res
        try:
            export_items_to_pdf(
                items,
                out_path,
                per_page=per_page,
                orientation=orientation,
            )
            self._emit_status(f"PDF gerado: {out_path}")
            ask_open_saved_folder(
                self.winfo_toplevel(),
                out_path.parent,
                f"PDF '{out_path.name}' gerado ({per_page}/página, {orientation}).",
            )
        except Exception as exc:
            messagebox.showerror("Erro ao exportar PDF", str(exc), parent=self.winfo_toplevel())

    def _copy_selected_as_files(self) -> None:
        items = self._get_target_items()
        if not items:
            self._emit_status("Nenhuma captura disponível.")
            return
        temp_dir = Path(self.config.ensure_output_dir()) / "_area_de_copias"
        ok = copy_items_as_files(items, temp_dir)
        self._emit_status(
            f"{len(items)} imagem(ns) copiadas como arquivos separados! Cole com Ctrl+V."
            if ok
            else "Falha ao copiar arquivos para a área de transferência."
        )

    def _paste_selected(self) -> None:
        items = self._get_target_items()
        if not items:
            self._emit_status("Nenhuma captura disponível.")
            return
        if self.on_before_paste:
            self.on_before_paste()
        paste_items_separately_async(
            items,
            initial_delay_s=2.0,
            between_delay_s=0.45,
            press_enter_between=bool(self._enter_between_var.get()),
            on_status=lambda msg: self.after(0, lambda m=msg: self._emit_status(m)),
            on_done=lambda: self.after(0, self.on_after_paste) if self.on_after_paste else None,
        )

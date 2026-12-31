"""Diálogos modernos, centralizados e escuros (Salvar em lote, Exportar PDF, Pós-salvamento)."""

from __future__ import annotations

import os
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk
from typing import Dict, Optional, Tuple

from .config import AppConfig
from .icons import apply_window_icon, center_window

BG = "#181A1F"
CARD_BG = "#21242B"
BORDER = "#323742"
INPUT_BG = "#121418"
FG = "#F1F3F4"
MUTED = "#9AA0A6"
ACCENT = "#1976D2"
ACCENT_HOVER = "#1E88E5"
GREEN = "#2E7D32"
RED = "#C62828"


def _styled_entry(parent: tk.Misc, textvariable: tk.StringVar, width: int = 28) -> tk.Entry:
    return tk.Entry(
        parent,
        textvariable=textvariable,
        width=width,
        bg=INPUT_BG,
        fg=FG,
        insertbackground="#4FC3F7",
        relief="flat",
        highlightthickness=1,
        highlightbackground=BORDER,
        highlightcolor="#4FC3F7",
        font=("Segoe UI", 10),
    )


def _header(dlg: tk.Toplevel, title: str, subtitle: str, accent_bar: str = ACCENT) -> None:
    tk.Frame(dlg, bg=accent_bar, height=4).pack(fill="x")
    hdr = tk.Frame(dlg, bg=CARD_BG, padx=20, pady=14)
    hdr.pack(fill="x")
    tk.Label(hdr, text=title, bg=CARD_BG, fg=FG, font=("Segoe UI", 13, "bold")).pack(anchor="w")
    tk.Label(hdr, text=subtitle, bg=CARD_BG, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w", pady=(2, 0))
    tk.Frame(dlg, bg=BORDER, height=1).pack(fill="x")


def ask_open_saved_folder(parent: tk.Misc, folder: Path, summary: str) -> None:
    """Diálogo moderno ao término do salvamento oferecendo abrir a pasta de destino."""
    dlg = tk.Toplevel(parent)
    dlg.title("Salvamento concluído")
    dlg.configure(bg=BG)
    dlg.resizable(False, False)
    apply_window_icon(dlg)
    dlg.transient(parent)

    _header(dlg, "Arquivos salvos com sucesso", summary, accent_bar=GREEN)

    body = tk.Frame(dlg, bg=BG, padx=22, pady=16)
    body.pack(fill="both", expand=True)
    tk.Label(
        body,
        text="Pasta de destino:",
        bg=BG,
        fg=MUTED,
        font=("Segoe UI", 8, "bold"),
    ).pack(anchor="w")
    tk.Label(
        body,
        text=str(folder),
        bg=INPUT_BG,
        fg="#81D4FA",
        font=("Consolas", 9),
        padx=10,
        pady=7,
        anchor="w",
        wraplength=390,
        justify="left",
    ).pack(fill="x", pady=(4, 14))

    btns = tk.Frame(body, bg=BG)
    btns.pack(fill="x")

    def _open():
        try:
            os.startfile(folder)
        except Exception:
            pass
        dlg.destroy()

    tk.Button(
        btns,
        text="Fechar",
        bg="#2C3038",
        fg=FG,
        activebackground="#3A3F49",
        relief="flat",
        padx=18,
        pady=8,
        font=("Segoe UI", 9),
        cursor="hand2",
        command=dlg.destroy,
    ).pack(side="right", padx=(8, 0))
    tk.Button(
        btns,
        text="Abrir pasta de destino",
        bg=GREEN,
        fg="#FFFFFF",
        activebackground="#388E3C",
        relief="flat",
        padx=20,
        pady=8,
        font=("Segoe UI", 9, "bold"),
        cursor="hand2",
        command=_open,
    ).pack(side="right")

    dlg.bind("<Escape>", lambda _e: dlg.destroy())
    dlg.bind("<Return>", lambda _e: _open())
    center_window(dlg, 450, 225, parent=None)
    dlg.grab_set()
    dlg.focus_force()


def show_save_sequential_dialog(parent: tk.Misc, count: int, config: AppConfig) -> Optional[Tuple[Path, str, str]]:
    """Diálogo moderno centralizado para salvar várias capturas com numeração sequencial."""
    result: Dict[str, object] = {}

    dlg = tk.Toplevel(parent)
    dlg.title("Salvar selecionadas")
    dlg.configure(bg=BG)
    dlg.resizable(False, False)
    apply_window_icon(dlg)
    dlg.transient(parent)

    _header(
        dlg,
        f"Salvar {count} imagem(ns) separadamente",
        "Cada arquivo receberá numeração sequencial ao final (_01, _02, ...)",
        accent_bar=GREEN,
    )

    body = tk.Frame(dlg, bg=BG, padx=22, pady=16)
    body.pack(fill="both", expand=True)

    name_var = tk.StringVar(value="captura")
    fmt_var = tk.StringVar(value=config.output_format.upper())
    folder_var = tk.StringVar(value=str(config.ensure_output_dir()))
    default_var = tk.BooleanVar(value=False)

    tk.Label(body, text="Nome base do arquivo", bg=BG, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w")
    row_top = tk.Frame(body, bg=BG)
    row_top.pack(fill="x", pady=(4, 12))
    ent_name = _styled_entry(row_top, name_var, width=26)
    ent_name.pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 8))
    ent_name.select_range(0, "end")

    cb_fmt = ttk.Combobox(row_top, textvariable=fmt_var, values=("PNG", "JPEG", "WEBP", "BMP"), state="readonly", width=8)
    cb_fmt.pack(side="left", ipady=4)

    tk.Label(body, text="Pasta de destino", bg=BG, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w")
    row_dir = tk.Frame(body, bg=BG)
    row_dir.pack(fill="x", pady=(4, 6))
    _styled_entry(row_dir, folder_var, width=32).pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 6))
    tk.Button(
        row_dir,
        text="Procurar...",
        bg="#2C3038",
        fg=FG,
        relief="flat",
        padx=10,
        pady=6,
        font=("Segoe UI", 9),
        cursor="hand2",
        command=lambda: folder_var.set(
            filedialog.askdirectory(parent=dlg, initialdir=folder_var.get()) or folder_var.get()
        ),
    ).pack(side="left")

    tk.Checkbutton(
        body,
        text="Tornar esta pasta o diretório padrão",
        variable=default_var,
        bg=BG,
        fg="#CFD8DC",
        selectcolor=INPUT_BG,
        activebackground=BG,
        activeforeground=FG,
        font=("Segoe UI", 9),
    ).pack(anchor="w", pady=(2, 14))

    btns = tk.Frame(body, bg=BG)
    btns.pack(fill="x")

    def _confirm():
        folder = Path(folder_var.get().strip() or config.ensure_output_dir())
        base = name_var.get().strip() or "captura"
        fmt = fmt_var.get().upper()
        if default_var.get():
            config.output_dir = str(folder)
            config.save()
        result["value"] = (folder, base, fmt)
        dlg.destroy()

    tk.Button(
        btns,
        text="Cancelar",
        bg="#2C3038",
        fg=FG,
        relief="flat",
        padx=18,
        pady=8,
        font=("Segoe UI", 9),
        cursor="hand2",
        command=dlg.destroy,
    ).pack(side="right", padx=(8, 0))
    tk.Button(
        btns,
        text=f"Salvar {count} arquivo(s)",
        bg=GREEN,
        fg="#FFFFFF",
        activebackground="#388E3C",
        relief="flat",
        padx=20,
        pady=8,
        font=("Segoe UI", 9, "bold"),
        cursor="hand2",
        command=_confirm,
    ).pack(side="right")

    dlg.bind("<Escape>", lambda _e: dlg.destroy())
    dlg.bind("<Return>", lambda _e: _confirm())
    center_window(dlg, 480, 315, parent=None)
    dlg.grab_set()
    ent_name.focus_force()
    parent.wait_window(dlg)
    return result.get("value")  # type: ignore[return-value]


def show_export_pdf_dialog(parent: tk.Misc, count: int, config: AppConfig) -> Optional[Tuple[Path, int, str]]:
    """Diálogo moderno centralizado para exportar imagens em um único PDF A4."""
    result: Dict[str, object] = {}

    dlg = tk.Toplevel(parent)
    dlg.title("Exportar para PDF")
    dlg.configure(bg=BG)
    dlg.resizable(False, False)
    apply_window_icon(dlg)
    dlg.transient(parent)

    _header(
        dlg,
        "Exportar para PDF",
        f"Agrupar {count} imagem(ns) em um único arquivo A4 em alta resolução",
        accent_bar=RED,
    )

    body = tk.Frame(dlg, bg=BG, padx=22, pady=16)
    body.pack(fill="both", expand=True)

    name_var = tk.StringVar(value="capturas")
    per_page_var = tk.StringVar(value="2")
    orient_var = tk.StringVar(value="Retrato")
    folder_var = tk.StringVar(value=str(config.ensure_output_dir()))
    default_var = tk.BooleanVar(value=False)

    tk.Label(body, text="Nome do arquivo PDF", bg=BG, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w")
    ent_name = _styled_entry(body, name_var, width=36)
    ent_name.pack(fill="x", pady=(4, 12), ipady=6)
    ent_name.select_range(0, "end")

    # Linha: Imagens por página + Orientação (botões toggle modernos)
    grid = tk.Frame(body, bg=BG)
    grid.pack(fill="x", pady=(0, 12))

    col_l = tk.Frame(grid, bg=BG)
    col_l.pack(side="left", fill="x", expand=True, padx=(0, 10))
    tk.Label(col_l, text="Imagens por página", bg=BG, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w", pady=(0, 4))
    ttk.Combobox(
        col_l, textvariable=per_page_var, values=("1", "2", "3", "4", "6", "8"), state="readonly", width=12
    ).pack(anchor="w", ipady=4)

    col_r = tk.Frame(grid, bg=BG)
    col_r.pack(side="left", fill="x", expand=True)
    tk.Label(col_r, text="Orientação da página", bg=BG, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w", pady=(0, 4))
    seg = tk.Frame(col_r, bg=INPUT_BG, padx=2, pady=2)
    seg.pack(anchor="w")

    btn_ret = tk.Button(seg, text="Retrato", relief="flat", padx=12, pady=4, font=("Segoe UI", 9, "bold"), cursor="hand2")
    btn_pai = tk.Button(seg, text="Paisagem", relief="flat", padx=12, pady=4, font=("Segoe UI", 9, "bold"), cursor="hand2")

    def _set_orient(val: str):
        orient_var.set(val)
        if val == "Retrato":
            btn_ret.configure(bg=ACCENT, fg="#FFFFFF")
            btn_pai.configure(bg=INPUT_BG, fg=MUTED)
        else:
            btn_pai.configure(bg=ACCENT, fg="#FFFFFF")
            btn_ret.configure(bg=INPUT_BG, fg=MUTED)

    btn_ret.configure(command=lambda: _set_orient("Retrato"))
    btn_pai.configure(command=lambda: _set_orient("Paisagem"))
    btn_ret.pack(side="left", padx=1)
    btn_pai.pack(side="left", padx=1)
    _set_orient("Retrato")

    tk.Label(body, text="Pasta de destino", bg=BG, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w")
    row_dir = tk.Frame(body, bg=BG)
    row_dir.pack(fill="x", pady=(4, 6))
    _styled_entry(row_dir, folder_var, width=32).pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 6))
    tk.Button(
        row_dir,
        text="Procurar...",
        bg="#2C3038",
        fg=FG,
        relief="flat",
        padx=10,
        pady=6,
        font=("Segoe UI", 9),
        cursor="hand2",
        command=lambda: folder_var.set(
            filedialog.askdirectory(parent=dlg, initialdir=folder_var.get()) or folder_var.get()
        ),
    ).pack(side="left")

    tk.Checkbutton(
        body,
        text="Tornar esta pasta o diretório padrão",
        variable=default_var,
        bg=BG,
        fg="#CFD8DC",
        selectcolor=INPUT_BG,
        activebackground=BG,
        activeforeground=FG,
        font=("Segoe UI", 9),
    ).pack(anchor="w", pady=(2, 14))

    btns = tk.Frame(body, bg=BG)
    btns.pack(fill="x")

    def _confirm():
        nm = name_var.get().strip() or "capturas"
        if not nm.lower().endswith(".pdf"):
            nm += ".pdf"
        folder = Path(folder_var.get().strip() or config.ensure_output_dir())
        if default_var.get():
            config.output_dir = str(folder)
            config.save()
        result["value"] = (folder / nm, int(per_page_var.get()), orient_var.get())
        dlg.destroy()

    tk.Button(
        btns,
        text="Cancelar",
        bg="#2C3038",
        fg=FG,
        relief="flat",
        padx=18,
        pady=8,
        font=("Segoe UI", 9),
        cursor="hand2",
        command=dlg.destroy,
    ).pack(side="right", padx=(8, 0))
    tk.Button(
        btns,
        text="Gerar PDF",
        bg=RED,
        fg="#FFFFFF",
        activebackground="#D32F2F",
        relief="flat",
        padx=22,
        pady=8,
        font=("Segoe UI", 9, "bold"),
        cursor="hand2",
        command=_confirm,
    ).pack(side="right")

    dlg.bind("<Escape>", lambda _e: dlg.destroy())
    dlg.bind("<Return>", lambda _e: _confirm())
    center_window(dlg, 500, 385, parent=None)
    dlg.grab_set()
    ent_name.focus_force()
    parent.wait_window(dlg)
    return result.get("value")  # type: ignore[return-value]


# -------------------- Verificação de conflito de atalho no Windows --------------------
_VK_MAP = {
    "<print_screen>": 0x2C,
    "<space>": 0x20,
    "<tab>": 0x09,
    "<enter>": 0x0D,
    "<insert>": 0x2D,
    "<delete>": 0x2E,
    "<home>": 0x24,
    "<end>": 0x23,
    "<page_up>": 0x21,
    "<page_down>": 0x22,
}
for _i in range(1, 13):
    _VK_MAP[f"<f{_i}>"] = 0x6F + _i


def parse_hotkey_to_win32(hotkey_str: str) -> Optional[Tuple[int, int]]:
    """Converte string estilo pynput ('<ctrl>+<shift>+<print_screen>') em (mods, vk)."""
    if not hotkey_str:
        return None
    parts = [p.strip().lower() for p in hotkey_str.split("+") if p.strip()]
    mods = 0
    vk = 0
    for p in parts:
        if p in ("<ctrl>", "ctrl", "<control>"):
            mods |= 0x0002  # MOD_CONTROL
        elif p in ("<alt>", "alt"):
            mods |= 0x0001  # MOD_ALT
        elif p in ("<shift>", "shift"):
            mods |= 0x0004  # MOD_SHIFT
        elif p in ("<cmd>", "<win>", "win", "<super>"):
            mods |= 0x0008  # MOD_WIN
        elif p in _VK_MAP:
            vk = _VK_MAP[p]
        elif len(p) == 1:
            vk = ord(p.upper())
        else:
            return None
    if vk == 0:
        return None
    return mods, vk


def check_external_hotkey_conflict(hotkey_str: str) -> bool:
    """Retorna True se outro aplicativo do Windows já registrou este atalho."""
    if sys.platform != "win32":
        return False
    parsed = parse_hotkey_to_win32(hotkey_str)
    if parsed is None:
        return False
    mods, vk = parsed
    import ctypes

    user32 = ctypes.windll.user32
    test_id = 0x7A4F
    ok = user32.RegisterHotKey(None, test_id, mods | 0x4000, vk)  # MOD_NOREPEAT
    if ok:
        user32.UnregisterHotKey(None, test_id)
        return False
    return True

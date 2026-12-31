"""Configuração persistente (equivalente a CoreConfiguration + EditorConfiguration)."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional


def get_app_data_dir() -> Path:
    """Retorna e cria automaticamente o diretório de dados do PoPrint (%LOCALAPPDATA%\\PoPrint)."""
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
        app_dir = base / "PoPrint"
    else:
        app_dir = Path.home() / ".poprint"
    app_dir.mkdir(parents=True, exist_ok=True)
    return app_dir


APP_DATA_DIR = get_app_data_dir()
CONFIG_PATH = APP_DATA_DIR / "poprint_config.json"


@dataclass
class AppConfig:
    # Captura
    output_dir: str = str(Path.home() / "Pictures" / "PoPrint")
    output_format: str = "PNG"  # PNG, JPEG, BMP, WEBP
    jpeg_quality: int = 92
    filename_pattern: str = "poprint_%Y-%m-%d_%H-%M-%S"
    capture_delay_ms: int = 0
    copy_to_clipboard_on_capture: bool = True
    open_editor_on_capture: bool = True
    save_on_capture: bool = False
    show_magnifier_in_overlay: bool = True
    start_with_windows: bool = True
    close_to_tray: bool = True
    first_run: bool = True
    last_region: Optional[List[int]] = None  # [left, top, width, height]

    # Atalhos globais (em branco na primeira execução para o usuário definir)
    hotkeys_enabled: bool = True
    hotkey_region: str = ""
    hotkey_batch_region: str = ""
    hotkey_scrolling: str = ""
    hotkey_fullscreen: str = ""
    hotkey_window: str = ""
    hotkey_last_region: str = ""
    hotkey_suppress_conflicts: bool = True

    # Editor (valores padrão das ferramentas)
    line_color: str = "#E53935"
    fill_color: str = ""  # "" = transparente
    highlight_color: str = "#FFFF00"
    line_thickness: int = 3
    font_family: str = "Segoe UI"
    font_size: int = 16
    font_bold: bool = False
    font_italic: bool = False
    arrow_heads: str = "end"  # none, start, end, both
    obfuscate_mode: str = "pixelize"  # pixelize, blur
    pixel_size: int = 10
    blur_radius: int = 8
    shadow: bool = True
    reuse_editor: bool = True
    recent_colors: List[str] = field(
        default_factory=lambda: [
            "#E53935",
            "#1E88E5",
            "#43A047",
            "#FDD835",
            "#FB8C00",
            "#8E24AA",
            "#000000",
            "#FFFFFF",
        ]
    )

    def ensure_output_dir(self) -> Path:
        p = Path(self.output_dir)
        p.mkdir(parents=True, exist_ok=True)
        return p

    def add_recent_color(self, hex_color: str) -> None:
        if not hex_color:
            return
        hex_color = hex_color.upper()
        if hex_color in self.recent_colors:
            self.recent_colors.remove(hex_color)
        self.recent_colors.insert(0, hex_color)
        self.recent_colors = self.recent_colors[:12]

    def save(self, path: Path = CONFIG_PATH) -> None:
        path.write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def load(cls, path: Path = CONFIG_PATH) -> "AppConfig":
        if not path.exists():
            # Migra configuração antiga (meuprint_config.json) se existir
            legacy_candidates = [
                Path(sys.executable).resolve().parent / "meuprint_config.json",
                Path(__file__).resolve().parent.parent / "meuprint_config.json",
            ]
            for legacy in legacy_candidates:
                if legacy.exists():
                    try:
                        data = json.loads(legacy.read_text(encoding="utf-8"))
                        valid_fields = {f for f in cls.__dataclass_fields__}
                        filtered = {k: v for k, v in data.items() if k in valid_fields}
                        cfg = cls(**filtered)
                        cfg.save(path)
                        return cfg
                    except Exception:
                        pass
            cfg = cls()
            cfg.save(path)
            return cfg
        try:
            data: Dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
            valid_fields = {f for f in cls.__dataclass_fields__}
            filtered = {k: v for k, v in data.items() if k in valid_fields}
            return cls(**filtered)
        except Exception:
            return cls()

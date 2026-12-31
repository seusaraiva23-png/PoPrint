"""Gerenciamento de inicialização automática com o Windows e substituição de versões antigas."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import List

APP_RUN_NAME = "PoPrint"
LEGACY_RUN_NAMES = ("MeuPrint", "PoPrint_V1", "PoPrint_V2", "PoPrint_V3", "PoPrint_V4")
RUN_KEY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
CREATE_NO_WINDOW = 0x08000000


def _build_launch_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{Path(sys.executable).resolve()}" --tray'
    exe = Path(sys.executable)
    pythonw = exe.with_name("pythonw.exe")
    runner = pythonw if pythonw.exists() else exe
    main_py = Path(__file__).resolve().parent.parent / "main.py"
    return f'"{runner}" "{main_py}" --tray'


def terminate_other_instances() -> List[int]:
    """Finaliza quaisquer instâncias anteriores de PoPrint/MeuPrint (excluindo o processo atual)."""
    if sys.platform != "win32":
        return []
    my_pid = os.getpid()
    killed: List[int] = []
    try:
        out = subprocess.check_output(
            ["tasklist", "/FO", "CSV", "/NH"],
            creationflags=CREATE_NO_WINDOW,
            text=True,
            errors="ignore",
        )
        for line in out.splitlines():
            parts = [p.strip('"') for p in line.split('","')]
            if len(parts) < 2:
                continue
            proc_name = parts[0].lower()
            try:
                pid = int(parts[1])
            except ValueError:
                continue
            if pid == my_pid:
                continue
            if (proc_name.startswith("poprint") or proc_name.startswith("meuprint")) and proc_name.endswith(".exe"):
                subprocess.run(
                    ["taskkill", "/F", "/PID", str(pid)],
                    creationflags=CREATE_NO_WINDOW,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                killed.append(pid)
    except Exception:
        pass
    return killed


def cleanup_legacy_startup_entries() -> None:
    """Remove entradas antigas (ex.: MeuPrint / PoPrint_V1) para que não voltem ao iniciar o Windows."""
    if sys.platform != "win32":
        return
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_ALL_ACCESS) as key:
            for name in LEGACY_RUN_NAMES:
                if name == APP_RUN_NAME:
                    continue
                try:
                    winreg.DeleteValue(key, name)
                except FileNotFoundError:
                    pass
    except Exception:
        pass


def is_startup_enabled() -> bool:
    if sys.platform != "win32":
        return False
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, APP_RUN_NAME)
            return True
    except FileNotFoundError:
        return False
    except Exception:
        return False


def set_startup_enabled(enabled: bool) -> bool:
    if sys.platform != "win32":
        return False
    try:
        cleanup_legacy_startup_entries()
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, APP_RUN_NAME, 0, winreg.REG_SZ, _build_launch_command())
            else:
                try:
                    winreg.DeleteValue(key, APP_RUN_NAME)
                except FileNotFoundError:
                    pass
        return True
    except Exception:
        return False


def ensure_startup_points_to_current() -> bool:
    """Se a inicialização com o Windows estiver ativa, aponta para o executável atual (substituindo o antigo)."""
    cleanup_legacy_startup_entries()
    if is_startup_enabled():
        return set_startup_enabled(True)
    return False

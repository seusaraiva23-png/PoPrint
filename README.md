<div align="center">

# PoPrint

**Captura de tela moderna para Windows • Screenshot Tool & Annotation Editor**

Alternativa leve e open-source ao Greenshot / Lightshot com **editor HD**, **captura em lote com barra flutuante**, **captura com rolagem (scrolling screenshot)**, **Área de Cópias em miniaturas** e **exportação para PDF**.

[![Release](https://img.shields.io/github/v/release/seusaraiva23-png/PoPrint?color=1976D2&label=Release)](https://github.com/seusaraiva23-png/PoPrint/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/seusaraiva23-png/PoPrint/total?color=2E7D32&label=Downloads)](https://github.com/seusaraiva23-png/PoPrint/releases)
[![Windows](https://img.shields.io/badge/OS-Windows%2010%2F11-0078D4?logo=windows)](https://github.com/seusaraiva23-png/PoPrint/releases/latest)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](requirements.txt)
[![License: MIT](https://img.shields.io/badge/License-MIT-F59E0B)](LICENSE)

### [⬇ Baixar PoPrint V3 (`PoPrint_V3.exe` • 21 MB • sem precisar de Python)](https://github.com/seusaraiva23-png/PoPrint/releases/download/v3.0.0/PoPrint_V3.exe)

</div>

---

## Principais recursos (Features)

- **Modalidades de captura** (com atalhos globais configuráveis):
  - **Região Única** — overlay em tela cheia com mira, dimensões, lupa RGB e cancelamento instantâneo por `ESC`.
  - **Região em Lote (Batch Screenshot)** — barra moderna flutuante sempre no topo (`➕ Capturar mais` / `✔ Finalizar`) para pausar entre capturas, navegar entre sites/PDFs e editar tudo junto depois.
  - **Captura com Rolagem (Scrolling Screenshot)** — rola a área de um site ou documento automaticamente e emenda tudo em uma única imagem longa (100% Pillow, sem OpenCV/NumPy).
  - **Tela Cheia** (suporte multi-monitor).
  - **Janela Ativa** (via `DwmGetWindowAttribute`, sem bordas invisíveis do Windows).
  - **Última Região**.
- **Editor HD em janela única:**
  - Retângulos, elipses, linhas, setas, desenho livre, texto, marcadores numerados, marca-texto, ofuscar (pixelizar/blur) e balões de fala com **supersampling anti-aliased** e sombras suaves.
  - **Preview vetorial instantâneo** durante arraste, movimento e redimensionamento.
  - **Auto-contraste inteligente** (detecta fundo escuro/claro e escolhe cor de linha contrastante).
  - **`Ctrl+C`** copia apenas para a área de transferência (sem duplicar miniatura).
  - **`Ctrl+V`** cola uma imagem **por cima da atual** como camada editável (mover, redimensionar e recortar individualmente).
  - Auto-ajuste de zoom ao abrir + controles `−`, `100%`, `+` e `Ajustar`.
- **Área de Cópias (Miniaturas):**
  - Destaca a imagem atualmente aberta no editor (`EDITANDO`).
  - **Colar separadas (`Ctrl+V` sequencial)**, **Copiar como arquivos (`CF_HDROP`)**, **Salvar em sequência (`_01`, `_02`, ...)** e **Exportar para PDF único** (quantidade por página e orientação Retrato/Paisagem).
  - Diálogos escuros modernos e centralizados com opção de definir pasta padrão e abrir o diretório ao concluir.
- **Integração nativa com o Windows:**
  - Ícone próprio na bandeja do sistema (tecla `P`) e opção de minimizar para a bandeja ao fechar.
  - **Iniciar com o Windows** com atualização automática de versões antigas (herda config em `%LOCALAPPDATA%\PoPrint\`, encerra processos antigos e atualiza a inicialização).
  - Gravador de atalhos via hook global (captura `PrintScreen`, `Ctrl`/`Alt`/`Shift`, `F1–F12`, etc.) com detecção de conflitos.

---

## Instalação / Download

### Opção 1 — Executável pronto (Windows)
Baixe e execute **[`PoPrint_V3.exe`](https://github.com/seusaraiva23-png/PoPrint/releases/download/v3.0.0/PoPrint_V3.exe)** na aba [Releases](https://github.com/seusaraiva23-png/PoPrint/releases). Não precisa ter Python instalado.

### Opção 2 — Executar pelo código-fonte

```powershell
# 1. Criar ambiente virtual e instalar dependências
.\criar_venv.bat

# 2. Executar
.\executar.bat
```

Ou manualmente:

```powershell
pip install -r requirements.txt
python main.py
```

### Como compilar o `.exe`

```powershell
.\compilar.bat
```

Gera `dist\PoPrint_V3.exe` (~21 MB, independente de Python, sem OpenCV/NumPy).

---

## Estrutura do projeto

| Arquivo | Descrição |
|---|---|
| `main.py` | Ponto de entrada |
| `meuprint/app.py` | Controlador principal, atalhos globais, barra flutuante de lote e configurações |
| `meuprint/capture.py` | Motores de captura e salvamento |
| `meuprint/overlay.py` | Overlay de seleção de região com lupa e cancelamento `ESC` |
| `meuprint/scrolling.py` | Captura com rolagem e emenda de frames (100% Pillow) |
| `meuprint/editor.py` | Editor visual HD com preview rápido durante arraste |
| `meuprint/elements.py` | Renderização vetorial anti-aliased e camada de imagem colada |
| `meuprint/effects.py` | Filtros e efeitos de imagem |
| `meuprint/history.py` | Histórico, salvamento sequencial e exportação PDF |
| `meuprint/tray_panel.py` | Painel visual de miniaturas e tooltips |
| `meuprint/dialogs.py` | Diálogos modernos centralizados e checagem de conflito de atalho |
| `meuprint/clipboard.py` | Área de transferência nativa do Windows (`CF_DIB` / `CF_HDROP`) |
| `meuprint/icons.py` | Ícones vetoriais e ícone da tecla `P` |
| `meuprint/systray.py` | Ícone nativo na bandeja (`Shell_NotifyIconW`) |
| `meuprint/startup.py` | Inicialização com o Windows e substituição de versões antigas |
| `meuprint/config.py` | Configuração persistente em `%LOCALAPPDATA%\PoPrint\poprint_config.json` |
| `meuprint/memento.py` | Sistema de Undo/Redo |

## Dependências

- [Pillow](https://python-pillow.org/)
- [mss](https://github.com/BoboTiG/python-mss)
- [pynput](https://github.com/moses-palmer/pynput)
- Biblioteca padrão do Python (`tkinter`, `ctypes`, `winreg`)

## English Summary

**PoPrint** is a lightweight, open-source Windows screenshot & annotation tool inspired by Greenshot. It includes single-region capture with magnifier, **non-sequential batch capture** with an always-on-top floating control pill, **scrolling capture** (pure Pillow, no OpenCV/NumPy), a high-DPI anti-aliased editor with instant canvas drag preview, smart auto-contrast colors, multi-thumbnail clipboard tray with sequential paste, batch save, and A4 PDF export.

## Licença

Distribuído sob a licença **MIT**. Veja [LICENSE](LICENSE).

<img width="509" height="141" alt="captura6_01" src="https://github.com/user-attachments/assets/7b31611c-a088-4fd6-a7c1-90cf462860bf" />
<img width="1324" height="825" alt="PoPrint_03" src="https://github.com/user-attachments/assets/9c6ad3bc-6d6b-4917-8d10-caa5f45b680a" />
<img width="1076" height="860" alt="captura5_01" src="https://github.com/user-attachments/assets/7c9888c6-44c3-4b4e-90f4-46da6ef24663" />


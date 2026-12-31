# PoPrint V3

Aplicativo leve e modular de **captura de tela, edição rápida e Área de Cópias** para Windows, desenvolvido em Python com interface moderna inspirada no fluxo de trabalho do Greenshot.

> Executáveis prontos (`.exe`, sem necessidade de Python) devem ser publicados na aba **Releases** do repositório.

## Principais recursos

- **Modalidades de captura** (com atalhos globais configuráveis):
  - **Região Única** — overlay em tela cheia com mira, dimensões, lupa RGB e cancelamento instantâneo por `ESC`.
  - **Região em Lote (barra flutuante)** — pausa entre capturas com uma barra moderna sempre no topo (`➕ Capturar mais` / `✔ Finalizar`) para você navegar entre sites, abas ou PDFs antes de editar tudo junto.
  - **Captura com Rolagem (Site / PDF)** — rola a área selecionada automaticamente e emenda os quadros em uma imagem longa (100% Pillow, sem OpenCV/NumPy).
  - **Tela Cheia** (suporte multi-monitor).
  - **Janela Ativa** (via `DwmGetWindowAttribute` para evitar bordas invisíveis do Windows).
  - **Última Região**.
- **Editor HD em janela única:**
  - Linhas, setas, elipses, retângulos, desenho livre e balões de fala com **supersampling anti-aliased** e sombras suaves.
  - **Preview vetorial instantâneo** durante o arraste/redimensionamento para máxima fluidez.
  - **Auto-contraste inteligente** (detecta fundo claro/escuro e escolhe cor de linha contrastante).
  - **`Ctrl+C`** envia somente para a área de transferência (sem duplicar miniatura).
  - **`Ctrl+V`** cola uma imagem **por cima da atual** como camada editável (mover, redimensionar e recortar individualmente).
  - Auto-ajuste de zoom ao abrir + controles `−`, `100%`, `+` e `Ajustar`.
- **Área de Cópias (Miniaturas):**
  - Destaca a imagem aberta no editor (`EDITANDO`).
  - **Colar separadas (`Ctrl+V` sequencial)**, **Copiar como arquivos (`CF_HDROP`)**, **Salvar em sequência (`_01`, `_02`, ...)** e **Exportar para PDF único** (escolha de imagens por página e orientação Retrato/Paisagem).
  - Diálogos modernos centralizados com opção de definir pasta padrão e abrir o diretório ao concluir.
- **Integração com o Windows:**
  - Ícone próprio na bandeja do sistema (tecla `P`) e opção de minimizar para a bandeja ao fechar.
  - **Iniciar com o Windows** com atualização automática de versões antigas (herda config de `%LOCALAPPDATA%\PoPrint\`, encerra processos antigos e atualiza a inicialização).
  - Gravador de atalhos via hook global (captura `PrintScreen`, `Ctrl`/`Alt`/`Shift`, `F1–F12`, etc.) com detecção de conflitos.

## Como executar a partir do código-fonte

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

## Como compilar o executável (`.exe`)

```powershell
.\compilar.bat
```

Gera `dist\PoPrint_V3.exe` (~21 MB, independente de Python, sem OpenCV/NumPy).

## Estrutura do projeto

- `main.py` — ponto de entrada
- `meuprint/app.py` — controlador principal, atalhos globais, barra flutuante de lote e configurações
- `meuprint/capture.py` — motores de captura e salvamento
- `meuprint/overlay.py` — overlay de seleção de região com lupa e cancelamento `ESC`
- `meuprint/scrolling.py` — captura com rolagem e emenda de frames (100% Pillow)
- `meuprint/editor.py` — editor visual HD com preview rápido durante arraste
- `meuprint/elements.py` — renderização vetorial anti-aliased e camada de imagem colada
- `meuprint/effects.py` — filtros e efeitos de imagem
- `meuprint/history.py` — histórico, salvamento sequencial e exportação PDF
- `meuprint/tray_panel.py` — painel visual de miniaturas e tooltips
- `meuprint/dialogs.py` — diálogos modernos centralizados e checagem de conflito de atalho
- `meuprint/clipboard.py` — área de transferência nativa do Windows (`CF_DIB` / `CF_HDROP`)
- `meuprint/icons.py` — ícones vetoriais e ícone da tecla `P`
- `meuprint/systray.py` — ícone nativo na bandeja (`Shell_NotifyIconW`)
- `meuprint/startup.py` — inicialização com o Windows e substituição de versões antigas
- `meuprint/config.py` — configuração persistente em `%LOCALAPPDATA%\PoPrint\poprint_config.json`
- `meuprint/memento.py` — sistema de Undo/Redo

## Dependências

- [Pillow](https://python-pillow.org/)
- [mss](https://github.com/BoboTiG/python-mss)
- [pynput](https://github.com/moses-palmer/pynput)
- Biblioteca padrão do Python (`tkinter`, `ctypes`, `winreg`)

## Licença

Distribuído sob a licença **MIT**. Veja [LICENSE](LICENSE).

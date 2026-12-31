# MeuPrint

Clone modular em Python inspirado na arquitetura do **Greenshot 1.2.10.6** (analisado estaticamente com REA em `C:\Program Files\Greenshot`), projetado para ser fácil de entender e modificar.

## Mapeamento da arquitetura (Greenshot → MeuPrint)

| Módulo no Greenshot 1.2.10.6 | Evidência REA | Arquivo no MeuPrint |
|---|---|---|
| `Greenshot.MainForm` / `CaptureHelper` | `ev_c72bef1f...` (177 tipos) | `meuprint/app.py` |
| `Greenshot.Plugin.CaptureMode` / `WindowCapture` | `ev_005ea1b2...` (322 tipos) | `meuprint/capture.py` |
| `Greenshot.Forms.CaptureForm` | `ev_c72bef1f...` | `meuprint/overlay.py` |
| `Greenshot.ImageEditorForm` / `Surface` | `ev_670d38c3...` | `meuprint/editor.py` |
| `Greenshot.Drawing.*` / `DrawingModes` | `ev_e5bd4561...` | `meuprint/elements.py` |
| `Greenshot.Memento.*` | `ev_c72bef1f...` | `meuprint/memento.py` |
| `GreenshotPlugin.Effects.*` / `Drawing.Filters.*` | `ev_005ea1b2...` | `meuprint/effects.py` |
| `GreenshotPlugin.Core.ClipboardHelper` | `ev_005ea1b2...` | `meuprint/clipboard.py` |
| `CoreConfiguration` / `EditorConfiguration` | `ev_31ef7db6...` | `meuprint/config.py` |

> **Dependências:** apenas pacotes já instalados no ambiente (`Pillow`, `mss`, `pynput`) + stdlib (`tkinter`, `ctypes`). Nenhum pacote extra é necessário.

## Como executar

```powershell
python main.py
```

## Recursos incluídos

- **Captura:** Região (overlay com mira, máscara escura, dimensões e lupa com RGB hex), Tela Cheia, Janela Ativa (usa `DwmGetWindowAttribute` para evitar bordas invisíveis do Windows), Última Região, Abrir Arquivo, Colar da Área de Transferência.
- **Atalhos globais:** `PrintScreen` (região), `Ctrl+PrintScreen` (tela cheia), `Alt+PrintScreen` (janela ativa), `Shift+PrintScreen` (última região).
- **Editor de anotações:** Seleção/mover/redimensionar, Retângulo, Elipse, Linha, Seta (com opção de ponta `end`, `start`, `both`, `none`), Desenho livre, Texto, Balão de fala, Marcador numerado (Step Label auto-incremental), Marca-texto/Destaque, Ofuscar (pixelizar ou borrar), Corte (Crop).
- **Efeitos de imagem:** Borda, Sombra projetada, Escala de cinza, Inverter, Brilho +/-, Girar 90°, Espelhar H/V.
- **Undo/Redo:** `Ctrl+Z` / `Ctrl+Y` (baseado em snapshots em `meuprint/memento.py`).
- **Exportação:** Copiar para área de transferência Windows (`Ctrl+C`, `CF_DIB` nativo), Salvar (`Ctrl+S`), Salvar como (`Ctrl+Shift+S`), Salvar na pasta padrão (`PNG`, `JPEG`, `WEBP`, `BMP`).

## Atalhos no Editor

- Ferramentas: `V` Sel, `R` Ret, `E` Eli, `L` Lin, `A` Set, `F` Láp, `T` Txt, `B` Balão, `N` Passo, `H` Destaque, `O` Ofuscar, `C` Cortar
- Ações: `Ctrl+Z` Desfazer, `Ctrl+Y` Refazer, `Ctrl+C` Copiar, `Ctrl+S` Salvar, `Delete` Excluir, `Enter` Aplicar corte, `Esc` Cancelar/Seleção, `Ctrl+Scroll` / `+` / `-` / `Ctrl+0` Zoom.

## Onde estender no futuro

- **Nova ferramenta de desenho:** adicione em `TOOLS` (`meuprint/editor.py`) e no renderizador `render_elements_onto_image` (`meuprint/elements.py`).
- **Novo efeito:** adicione a função em `meuprint/effects.py` e conecte no menu `Efeitos` em `meuprint/editor.py`.
- **Novo destino (ex.: OCR, Imgur, Telegram, Drive):** adicione um callback após `save_image` ou `render_final_image` em `meuprint/editor.py` / `meuprint/app.py`.
- **Configurações extras:** adicione campos na dataclass `AppConfig` (`meuprint/config.py`); elas são salvas automaticamente em `meuprint_config.json`.

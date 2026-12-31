"""Elementos desenháveis de alta definição (supersampling anti-aliased + camada de imagem colada)."""

from __future__ import annotations

import math
import textwrap
import uuid
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .effects import apply_blur, apply_highlight, apply_pixelize, hex_to_rgb


def _load_font(family: str, size: int, bold: bool = False, italic: bool = False) -> ImageFont.ImageFont:
    size = max(8, int(round(size)))
    candidates = []
    fam = family.lower().strip()
    if "segoe" in fam:
        if bold and italic:
            candidates.append("segoeuiz.ttf")
        elif bold:
            candidates.append("segoeuib.ttf")
        elif italic:
            candidates.append("segoeuii.ttf")
        candidates.append("segoeui.ttf")
    elif "consolas" in fam:
        if bold and italic:
            candidates.append("consolaz.ttf")
        elif bold:
            candidates.append("consolab.ttf")
        elif italic:
            candidates.append("consolai.ttf")
        candidates.append("consola.ttf")
    elif "arial" in fam:
        if bold and italic:
            candidates.append("arialbi.ttf")
        elif bold:
            candidates.append("arialbd.ttf")
        elif italic:
            candidates.append("ariali.ttf")
        candidates.append("arial.ttf")
    candidates.extend(["segoeuib.ttf" if bold else "segoeui.ttf", "segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"])
    for name in candidates:
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            continue
    return ImageFont.load_default()


def detect_contrast_color(img: Image.Image) -> Tuple[bool, str]:
    """Detecta se a imagem é predominantemente escura ou clara e retorna (is_dark, hex_color)."""
    small = img.convert("RGB").resize((64, 64), Image.Resampling.BILINEAR)
    pixels = list(small.getdata())
    if not pixels:
        return False, "#D32F2F"
    # Luminância perceptual média (Rec. 601)
    avg_lum = sum(0.299 * r + 0.587 * g + 0.114 * b for r, g, b in pixels) / len(pixels)
    if avg_lum < 128:
        # Fundo escuro -> cor clara vibrante e nítida
        return True, "#00E5FF"
    # Fundo claro -> cor escura vibrante de alto contraste
    return False, "#D32F2F"


def _color_luminance(hex_color: str) -> float:
    r, g, b = hex_to_rgb(hex_color)
    return 0.299 * r + 0.587 * g + 0.114 * b


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: float) -> str:
    """Quebra texto em múltiplas linhas para caber perfeitamente dentro de um balão."""
    lines: List[str] = []
    for paragraph in (text or "").splitlines() or [""]:
        words = paragraph.split(" ")
        if not words:
            lines.append("")
            continue
        current = words[0]
        for word in words[1:]:
            candidate = f"{current} {word}"
            bbox = draw.textbbox((0, 0), candidate, font=font)
            if (bbox[2] - bbox[0]) <= max_width:
                current = candidate
            else:
                lines.append(current)
                current = word
        lines.append(current)
    return "\n".join(lines)


@dataclass
class DrawableElement:
    """Representa qualquer anotação vetorial, filtro ou imagem colada por cima."""

    kind: str  # rect, ellipse, line, arrow, text, freehand, highlight, obfuscate, step_label, speech_bubble, image
    x1: float
    y1: float
    x2: float
    y2: float
    line_color: str = "#D32F2F"
    fill_color: str = ""
    thickness: int = 3
    text: str = ""
    font_family: str = "Segoe UI"
    font_size: int = 18
    font_bold: bool = False
    font_italic: bool = False
    arrow_heads: str = "end"  # none, start, end, both
    obfuscate_mode: str = "pixelize"  # pixelize, blur
    pixel_size: int = 10
    blur_radius: int = 8
    shadow: bool = True
    step_number: int = 1
    points: List[Tuple[float, float]] = field(default_factory=list)
    overlay_image: Optional[Image.Image] = None
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])

    def bounds(self) -> Tuple[float, float, float, float]:
        if self.kind == "freehand" and self.points:
            xs = [p[0] for p in self.points]
            ys = [p[1] for p in self.points]
            return min(xs), min(ys), max(xs), max(ys)
        return min(self.x1, self.x2), min(self.y1, self.y2), max(self.x1, self.x2), max(self.y1, self.y2)

    def move(self, dx: float, dy: float) -> None:
        self.x1 += dx
        self.y1 += dy
        self.x2 += dx
        self.y2 += dy
        if self.points:
            self.points = [(x + dx, y + dy) for x, y in self.points]

    def hit_test(self, px: float, py: float, tolerance: float = 8.0) -> bool:
        if self.kind in ("line", "arrow"):
            return _point_to_segment_dist(px, py, self.x1, self.y1, self.x2, self.y2) <= max(
                tolerance, self.thickness + 5
            )
        if self.kind == "freehand" and len(self.points) >= 2:
            for i in range(len(self.points) - 1):
                a, b = self.points[i], self.points[i + 1]
                if _point_to_segment_dist(px, py, a[0], a[1], b[0], b[1]) <= max(
                    tolerance, self.thickness + 5
                ):
                    return True
            return False
        if self.kind == "step_label":
            r = max(16.0, self.font_size * 0.95)
            return math.hypot(px - self.x1, py - self.y1) <= r + 4
        bx1, by1, bx2, by2 = self.bounds()
        return (bx1 - tolerance) <= px <= (bx2 + tolerance) and (by1 - tolerance) <= py <= (by2 + tolerance)


def _point_to_segment_dist(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> float:
    dx, dy = x2 - x1, y2 - y1
    if dx == 0 and dy == 0:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def _draw_smooth_line(
    draw: ImageDraw.ImageDraw,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    color: Tuple[int, int, int, int],
    width: int,
) -> None:
    """Linha com extremidades arredondadas para acabamento profissional."""
    draw.line((x1, y1, x2, y2), fill=color, width=width)
    r = width / 2.0
    if r >= 1.5:
        draw.ellipse((x1 - r, y1 - r, x1 + r, y1 + r), fill=color)
        draw.ellipse((x2 - r, y2 - r, x2 + r, y2 + r), fill=color)


def _draw_arrowhead(
    draw: ImageDraw.ImageDraw,
    x_from: float,
    y_from: float,
    x_to: float,
    y_to: float,
    color: Tuple[int, int, int, int],
    thickness: int,
) -> Tuple[float, float]:
    """Desenha ponta de seta triangular nítida e retorna onde a haste deve parar."""
    angle = math.atan2(y_to - y_from, x_to - x_from)
    head_len = max(16.0, thickness * 4.5)
    spread = math.radians(26)
    p1 = (x_to - head_len * math.cos(angle - spread), y_to - head_len * math.sin(angle - spread))
    p2 = (x_to - head_len * math.cos(angle + spread), y_to - head_len * math.sin(angle + spread))
    draw.polygon([(x_to, y_to), p1, p2], fill=color)
    # Recua a linha levemente para não vazar pela ponta da seta
    back = head_len * 0.65
    return (x_to - back * math.cos(angle), y_to - back * math.sin(angle))


def render_elements_onto_image(base_image: Image.Image, elements: List[DrawableElement]) -> Image.Image:
    """Renderiza imagem base + filtros + camadas de imagem + vetores com supersampling anti-aliased."""
    result = base_image.convert("RGBA").copy()
    w, h = result.size

    # 1) Filtros baseados em região (obfuscate / highlight)
    for el in elements:
        if el.kind not in ("obfuscate", "highlight"):
            continue
        bx1, by1, bx2, by2 = el.bounds()
        ix1 = max(0, min(w - 1, int(round(bx1))))
        iy1 = max(0, min(h - 1, int(round(by1))))
        ix2 = max(ix1 + 1, min(w, int(round(bx2))))
        iy2 = max(iy1 + 1, min(h, int(round(by2))))
        crop = result.crop((ix1, iy1, ix2, iy2))
        if el.kind == "obfuscate":
            filtered = apply_blur(crop, el.blur_radius) if el.obfuscate_mode == "blur" else apply_pixelize(crop, el.pixel_size)
        else:
            filtered = apply_highlight(crop, el.fill_color or el.line_color or "#FFFF00", 0.42)
        result.paste(filtered, (ix1, iy1))

    # 2) Imagens coladas por cima (camadas redimensionáveis / recortáveis)
    for el in elements:
        if el.kind != "image" or el.overlay_image is None:
            continue
        bx1, by1, bx2, by2 = el.bounds()
        tw = max(4, int(round(bx2 - bx1)))
        th = max(4, int(round(by2 - by1)))
        ov = el.overlay_image.convert("RGBA").resize((tw, th), Image.Resampling.LANCZOS)
        if el.shadow:
            pad = 12
            sh = Image.new("RGBA", (tw + pad * 2, th + pad * 2), (0, 0, 0, 0))
            sh_draw = ImageDraw.Draw(sh)
            sh_draw.rectangle((pad + 3, pad + 4, pad + tw + 3, pad + th + 4), fill=(0, 0, 0, 95))
            sh = sh.filter(ImageFilter.GaussianBlur(5))
            result.alpha_composite(sh, (int(round(bx1)) - pad, int(round(by1)) - pad))
        result.alpha_composite(ov, (int(round(bx1)), int(round(by1))))

    # 3) Camada vetorial com SUPERSAMPLING para linhas/curvas/setas/balões perfeitamente suaves
    vec_elements = [el for el in elements if el.kind not in ("obfuscate", "highlight", "image")]
    if not vec_elements:
        return result

    # Usa 3x em imagens médias/normais e 2x em imagens gigantes (>2200px) para equilíbrio entre nitidez e velocidade
    ss = 2 if max(w, h) > 2200 else 3
    sw, sh = w * ss, h * ss
    shadow_layer = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    vec_layer = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow_layer)
    d = ImageDraw.Draw(vec_layer)

    has_shadow = False

    for el in vec_elements:
        lc = (*hex_to_rgb(el.line_color), 255)
        fc = (*hex_to_rgb(el.fill_color), 255) if el.fill_color else None
        th = max(1, int(round(el.thickness * ss)))
        bx1, by1, bx2, by2 = (v * ss for v in el.bounds())
        x1, y1, x2, y2 = el.x1 * ss, el.y1 * ss, el.x2 * ss, el.y2 * ss
        sh_off_x, sh_off_y = 2.5 * ss, 3.0 * ss
        sh_col = (0, 0, 0, 105)

        if el.kind == "rect":
            if el.shadow:
                has_shadow = True
                sd.rounded_rectangle(
                    (bx1 + sh_off_x, by1 + sh_off_y, bx2 + sh_off_x, by2 + sh_off_y),
                    radius=max(2, int(2 * ss)),
                    outline=sh_col,
                    width=th,
                )
            d.rounded_rectangle((bx1, by1, bx2, by2), radius=max(2, int(2 * ss)), fill=fc, outline=lc, width=th)

        elif el.kind == "ellipse":
            if el.shadow:
                has_shadow = True
                sd.ellipse((bx1 + sh_off_x, by1 + sh_off_y, bx2 + sh_off_x, by2 + sh_off_y), outline=sh_col, width=th)
            d.ellipse((bx1, by1, bx2, by2), fill=fc, outline=lc, width=th)

        elif el.kind in ("line", "arrow"):
            lx1, ly1, lx2, ly2 = x1, y1, x2, y2
            if el.kind == "arrow":
                if el.arrow_heads in ("end", "both"):
                    lx2, ly2 = _draw_arrowhead(d, x1, y1, x2, y2, lc, th)
                    if el.shadow:
                        has_shadow = True
                        _draw_arrowhead(sd, x1 + sh_off_x, y1 + sh_off_y, x2 + sh_off_x, y2 + sh_off_y, sh_col, th)
                if el.arrow_heads in ("start", "both"):
                    lx1, ly1 = _draw_arrowhead(d, x2, y2, x1, y1, lc, th)
                    if el.shadow:
                        has_shadow = True
                        _draw_arrowhead(sd, x2 + sh_off_x, y2 + sh_off_y, x1 + sh_off_x, y1 + sh_off_y, sh_col, th)
            if el.shadow:
                has_shadow = True
                _draw_smooth_line(sd, lx1 + sh_off_x, ly1 + sh_off_y, lx2 + sh_off_x, ly2 + sh_off_y, sh_col, th)
            _draw_smooth_line(d, lx1, ly1, lx2, ly2, lc, th)

        elif el.kind == "freehand" and len(el.points) >= 2:
            pts = [(p[0] * ss, p[1] * ss) for p in el.points]
            if el.shadow:
                has_shadow = True
                pts_s = [(p[0] + sh_off_x, p[1] + sh_off_y) for p in pts]
                d_pts_s = pts_s
                sd.line(d_pts_s, fill=sh_col, width=th, joint="curve")
            d.line(pts, fill=lc, width=th, joint="curve")
            r = th / 2.0
            for px, py in (pts[0], pts[-1]):
                d.ellipse((px - r, py - r, px + r, py + r), fill=lc)

        elif el.kind == "text":
            font = _load_font(el.font_family, el.font_size * ss, el.font_bold, el.font_italic)
            txt = el.text or "Texto"
            if fc is not None:
                tb = d.multiline_textbbox((bx1, by1), txt, font=font, spacing=int(6 * ss))
                pad = int(8 * ss)
                if el.shadow:
                    has_shadow = True
                    sd.rounded_rectangle(
                        (tb[0] - pad + sh_off_x, tb[1] - pad + sh_off_y, tb[2] + pad + sh_off_x, tb[3] + pad + sh_off_y),
                        radius=int(6 * ss),
                        fill=sh_col,
                    )
                d.rounded_rectangle(
                    (tb[0] - pad, tb[1] - pad, tb[2] + pad, tb[3] + pad),
                    radius=int(6 * ss),
                    fill=fc,
                    outline=lc,
                    width=max(2, int(2 * ss)),
                )
            elif el.shadow:
                has_shadow = True
                sd.multiline_text((bx1 + sh_off_x, by1 + sh_off_y), txt, fill=(0, 0, 0, 120), font=font, spacing=int(6 * ss))
            d.multiline_text((bx1, by1), txt, fill=lc, font=font, spacing=int(6 * ss))

        elif el.kind == "speech_bubble":
            bubble_fill = fc if fc is not None else (255, 255, 255, 248)
            bw = max(110.0 * ss, bx2 - bx1)
            bh = max(48.0 * ss, by2 - by1)
            rx1, ry1, rx2, ry2 = bx1, by1, bx1 + bw, by1 + bh
            radius = min(14 * ss, bw * 0.16, bh * 0.25)
            tail_h = 18 * ss
            tail_poly = [(rx1 + 22 * ss, ry2 - th * 0.4), (rx1 + 44 * ss, ry2 - th * 0.4), (rx1 + 14 * ss, ry2 + tail_h)]

            if el.shadow:
                has_shadow = True
                sd.rounded_rectangle(
                    (rx1 + sh_off_x, ry1 + sh_off_y, rx2 + sh_off_x, ry2 + sh_off_y),
                    radius=radius,
                    fill=sh_col,
                )
                sd.polygon([(p[0] + sh_off_x, p[1] + sh_off_y) for p in tail_poly], fill=sh_col)

            # Corpo e cauda com contorno limpo e emenda invisível
            d.rounded_rectangle((rx1, ry1, rx2, ry2), radius=radius, fill=bubble_fill, outline=lc, width=th)
            d.polygon(tail_poly, fill=bubble_fill)
            d.line((tail_poly[0], tail_poly[2]), fill=lc, width=th)
            d.line((tail_poly[1], tail_poly[2]), fill=lc, width=th)
            # Cobre a aresta interna entre o corpo e a cauda
            d.line(
                (rx1 + 22 * ss + th * 0.6, ry2 - th * 0.2, rx1 + 44 * ss - th * 0.6, ry2 - th * 0.2),
                fill=bubble_fill,
                width=max(2, int(th * 1.4)),
            )

            # Texto elegante dentro do balão com contraste automático e quebra de linha
            fill_hex = el.fill_color if el.fill_color else "#FFFFFF"
            txt_color = (245, 247, 250, 255) if _color_luminance(fill_hex) < 130 else (30, 34, 42, 255)
            pad_x, pad_y = 14 * ss, 10 * ss
            font = _load_font(el.font_family, el.font_size * ss, bold=True, italic=el.font_italic)
            wrapped = _wrap_text(d, el.text or "Anotação", font, max(40 * ss, bw - pad_x * 2))
            d.multiline_text((rx1 + pad_x, ry1 + pad_y), wrapped, fill=txt_color, font=font, spacing=int(5 * ss))

        elif el.kind == "step_label":
            r = max(16.0, el.font_size * 0.95) * ss
            cx, cy = x1, y1
            bg = (*hex_to_rgb(el.line_color), 255)
            text_col = (20, 24, 30, 255) if _color_luminance(el.line_color) > 165 else (255, 255, 255, 255)
            if el.shadow:
                has_shadow = True
                sd.ellipse((cx - r + sh_off_x, cy - r + sh_off_y, cx + r + sh_off_x, cy + r + sh_off_y), fill=sh_col)
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=bg, outline=(255, 255, 255, 255), width=max(2, int(2.5 * ss)))
            font = _load_font(el.font_family, int(r * 1.12), bold=True)
            num_txt = str(el.step_number)
            tb = d.textbbox((0, 0), num_txt, font=font)
            tw_t, th_t = tb[2] - tb[0], tb[3] - tb[1]
            d.text((cx - tw_t / 2 - tb[0], cy - th_t / 2 - tb[1]), num_txt, fill=text_col, font=font)

    # Aplica desfoque suave real apenas na camada de sombra
    if has_shadow:
        shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(radius=max(1.5, 2.2 * ss)))
        shadow_small = shadow_layer.resize((w, h), Image.Resampling.LANCZOS)
        result = Image.alpha_composite(result, shadow_small)

    vec_small = vec_layer.resize((w, h), Image.Resampling.LANCZOS)
    return Image.alpha_composite(result, vec_small)

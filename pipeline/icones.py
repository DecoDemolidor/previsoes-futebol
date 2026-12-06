"""Gera os ícones PNG da app (só biblioteca padrão). Uso: python -m pipeline.icones"""
from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path

FUNDO = (15, 20, 25)
VERDE = (46, 160, 67)
BRANCO = (240, 244, 248)
ESCURO = (22, 27, 34)


def _png(w, h, px) -> bytes:
    raw = b"".join(b"\x00" + bytes(c for p in px[y * w:(y + 1) * w] for c in p) for y in range(h))
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def _dentro_poligono(x, y, pts):
    dentro = False
    j = len(pts) - 1
    for i in range(len(pts)):
        xi, yi = pts[i]
        xj, yj = pts[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            dentro = not dentro
        j = i
    return dentro


def icone(n: int, escala: float = 1.0) -> bytes:
    c = n / 2
    r_anel = 0.40 * n * escala
    r_bola = 0.33 * n * escala
    r_pent = 0.12 * n * escala
    pent = [(c + r_pent * math.cos(math.radians(-90 + 72 * k)), c + r_pent * math.sin(math.radians(-90 + 72 * k)))
            for k in range(5)]
    px = []
    for y in range(n):
        for x in range(n):
            d = math.hypot(x + .5 - c, y + .5 - c)
            if d <= r_bola:
                cor = ESCURO if _dentro_poligono(x + .5, y + .5, pent) else BRANCO
                # "costuras" a partir dos vértices do pentágono
                for vx, vy in pent:
                    ang = math.atan2(vy - c, vx - c)
                    ex, ey = c + r_bola * math.cos(ang), c + r_bola * math.sin(ang)
                    # distância do ponto ao segmento vértice→borda
                    sx, sy = ex - vx, ey - vy
                    t = max(0, min(1, ((x + .5 - vx) * sx + (y + .5 - vy) * sy) / (sx * sx + sy * sy)))
                    if math.hypot(x + .5 - (vx + t * sx), y + .5 - (vy + t * sy)) < n * 0.012 * escala:
                        cor = ESCURO
                px.append(cor)
            elif d <= r_anel:
                px.append(VERDE)
            else:
                px.append(FUNDO)
    return _png(n, n, px)


if __name__ == "__main__":
    pasta = Path(__file__).resolve().parent.parent / "web" / "icons"
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "icon-192.png").write_bytes(icone(192))
    (pasta / "icon-512.png").write_bytes(icone(512))
    (pasta / "icon-512-maskable.png").write_bytes(icone(512, escala=0.78))
    print("Ícones gerados em", pasta)

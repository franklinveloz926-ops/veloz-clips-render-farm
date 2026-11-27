"""Captura UN TROZO de fotogramas 1080x1920 con Chromium sin pantalla (Playwright).
Es la misma captura que captura.py, pero solo los fotogramas [start, end):
cada trabajo de GitHub Actions corre un trozo distinto en paralelo y todos
usan los mismos índices globales, así los trozos encajan al unirlos.

Uso por variables de entorno (el workflow grande):
    VIDEO_DIR=videos/mi-video CHUNK_INDEX=3 CHUNK_SIZE=60 python captura_chunk.py
Uso clásico por argumentos (sigue funcionando, lo usa el workflow de prueba):
    captura_chunk.py --start 180 --end 240 --outdir frames

El total de fotogramas se deriva de la carpeta del video: primero se lee el
TOTAL embebido en pagina.html (P.total, el que realmente dibuja la página);
si no está, se calcula como última palabra + 1,8 s (la regla de build_pagina.py).
TOTAL_FRAMES, si se pasa, manda sobre lo derivado (es la autoridad del job
"prepare", que es quien calcula la matriz de trozos).
Cada fotograma es determinista: setTime(t) fija el estado exacto.
"""
import argparse
import json
import math
import os
import re
import sys
from playwright.sync_api import sync_playwright

FPS = 30
TAIL_S = 1.8          # cierre tras la última palabra (regla de build_pagina.py)
CHUNK_SIZE_DEFAULT = 60


def derive_total_frames(video_dir):
    """Total de fotogramas del video. Devuelve (total_frames, fuente)."""
    timings_path = os.path.join(video_dir, "word_timings.json")
    pagina_path = os.path.join(video_dir, "pagina.html")
    total_formula = None
    if os.path.exists(timings_path):
        with open(timings_path) as f:
            timings = json.load(f)
        words = timings.get("words") or [
            w for s in timings.get("scenes", []) for w in s.get("words", [])
        ]
        if not words:
            raise ValueError(f"sin palabras en {timings_path}")
        last_end = max(float(w["end"]) for w in words)
        total_formula = round(last_end + TAIL_S, 1)
    if os.path.exists(pagina_path):
        html = open(pagina_path).read()
        m = re.search(r'"total"\s*:\s*([0-9]+(?:\.[0-9]+)?)', html)
        if m:
            total_page = float(m.group(1))
            if total_formula is not None and abs(total_page - total_formula) > 0.05:
                print(f"aviso: TOTAL de pagina.html ({total_page} s) difiere de "
                      f"la fórmula ({total_formula} s); manda la página.", flush=True)
            return math.ceil(total_page * FPS), "pagina.html (P.total)"
    if total_formula is not None:
        return math.ceil(total_formula * FPS), "word_timings.json (última palabra + 1,8 s)"
    # Sin archivos de tiempos: comportamiento histórico de la muestra de 10 s.
    print("aviso: no hay word_timings.json ni pagina.html con total; uso 10,0 s.",
          flush=True)
    return int(10.0 * FPS), "defecto 10,0 s"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", type=int, default=None)
    ap.add_argument("--end", type=int, default=None)
    ap.add_argument("--dir", default=os.environ.get("VIDEO_DIR", "."),
                    help="carpeta del video (pagina.html + word_timings.json)")
    ap.add_argument("--outdir", default="frames")
    args = ap.parse_args()

    video_dir = args.dir
    derived, source = derive_total_frames(video_dir)
    env_total = os.environ.get("TOTAL_FRAMES")
    if env_total:
        total_frames = int(env_total)
        if total_frames != derived:
            print(f"aviso: TOTAL_FRAMES={total_frames} difiere de lo derivado "
                  f"({derived} por {source}); manda TOTAL_FRAMES.", flush=True)
    else:
        total_frames = derived
    print(f"video: {video_dir} | total: {total_frames} fotogramas ({source})",
          flush=True)

    if args.start is not None and args.end is not None:
        start, end = args.start, args.end
    else:
        chunk_index = int(os.environ.get("CHUNK_INDEX", "0"))
        chunk_size = int(os.environ.get("CHUNK_SIZE", str(CHUNK_SIZE_DEFAULT)))
        start = chunk_index * chunk_size
        end = min(start + chunk_size, total_frames)
    assert 0 <= start < end <= total_frames, \
        f"rango {start}..{end} fuera de 0..{total_frames}"
    times = [(i, i / FPS) for i in range(start, end)]
    os.makedirs(args.outdir, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(
            args=["--no-sandbox", "--disable-gpu", "--hide-scrollbars",
                  "--force-device-scale-factor=1"])
        page = browser.new_page(viewport={"width": 1080, "height": 1920}, device_scale_factor=1)
        page.goto("file://" + os.path.abspath(os.path.join(video_dir, "pagina.html")))
        page.wait_for_timeout(500)
        for i, t in times:
            page.evaluate(f"setTime({t})")
            page.wait_for_timeout(5)
            # índice LOCAL dentro del trozo (0..59): el MP4 del trozo se
            # codifica desde 0 y los trozos se unen en orden al final.
            page.screenshot(path=f"{args.outdir}/f_{i - start:04d}.jpg", type="jpeg", quality=88)
            if i % 50 == 0:
                print(f"frame {i}/{total_frames} t={t:.2f}s", flush=True)
        browser.close()
    print(f"listo: fotogramas {start}..{end - 1} en {args.outdir}/ "
          f"({end - start} de {total_frames})")


if __name__ == "__main__":
    main()

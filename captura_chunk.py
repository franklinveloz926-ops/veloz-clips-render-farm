"""Captura UN TROZO de fotogramas 1080x1920 con Chromium sin pantalla (Playwright).
Es la misma captura que captura.py, pero solo los fotogramas [start, end):
cada trabajo de GitHub Actions corre un trozo distinto en paralelo y todos
usan los mismos índices globales, así los trozos encajan al unirlos.

Uso: captura_chunk.py --start 0 --end 60   (fotogramas 0..59)
     captura_chunk.py --start 60 --end 120
Cada fotograma es determinista: setTime(t) fija el estado exacto.
"""
import argparse
import json
import os
import sys
from playwright.sync_api import sync_playwright

FPS = 30
TOTAL = 10.0

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", type=int, required=True)
    ap.add_argument("--end", type=int, required=True)
    ap.add_argument("--outdir", default="frames")
    args = ap.parse_args()
    n_total = int(TOTAL * FPS)
    assert 0 <= args.start < args.end <= n_total, "rango fuera de 0..%d" % n_total
    times = [(i, i / FPS) for i in range(args.start, args.end)]
    os.makedirs(args.outdir, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(
            args=["--no-sandbox", "--disable-gpu", "--hide-scrollbars",
                  "--force-device-scale-factor=1"])
        page = browser.new_page(viewport={"width": 1080, "height": 1920}, device_scale_factor=1)
        page.goto("file://" + os.path.abspath("pagina.html"))
        page.wait_for_timeout(500)
        for i, t in times:
            page.evaluate(f"setTime({t})")
            page.wait_for_timeout(5)
            # índice LOCAL dentro del trozo (0..59): el MP4 del trozo se
            # codifica desde 0 y los trozos se unen en orden al final.
            page.screenshot(path=f"{args.outdir}/f_{i - args.start:04d}.jpg", type="jpeg", quality=88)
            if i % 50 == 0:
                print(f"frame {i}/{n_total} t={t:.2f}s", flush=True)
        browser.close()
    print(f"listo: fotogramas {args.start}..{args.end - 1} en {args.outdir}/")

if __name__ == "__main__":
    main()

"""Convierte REPORTE.md en evidencia/reporte-reto-m4.pdf.

Pasa el markdown a HTML con la librería ``markdown`` y lo imprime con el Chromium
de Playwright, el mismo que usa la compuerta e2e. Las imágenes y los enlaces
relativos se resuelven desde la carpeta del reporte.

Uso, desde ``reto/``:
    uv run --with markdown python scripts/report_pdf.py
"""

import sys
from pathlib import Path

import markdown
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "REPORTE.md"
TARGET = ROOT / "evidencia" / "reporte-reto-m4.pdf"

STYLE = """
body { font-family: "Segoe UI", Arial, sans-serif; font-size: 10.5pt; line-height: 1.4;
       color: #1b1b1b; }
h1 { font-size: 18pt; border-bottom: 2px solid #333; padding-bottom: 4px; }
h2 { font-size: 14pt; margin-top: 18px; border-bottom: 1px solid #bbb; }
table { border-collapse: collapse; width: 100%; margin: 8px 0; font-size: 9pt;
        page-break-inside: auto; }
tr { page-break-inside: avoid; }
th, td { border: 1px solid #bbb; padding: 3px 5px; text-align: left; vertical-align: top; }
th { background: #eee; }
code { font-family: Consolas, monospace; font-size: 9pt; background: #f3f3f3; }
img { max-width: 100%; max-height: 420px; display: block; margin: 8px auto;
      border: 1px solid #ccc; }
a { color: #0b5394; text-decoration: none; }
"""


def build_html(text: str) -> str:
    """Devuelve el documento HTML completo a partir del markdown del reporte."""
    # El reporte anida listas con 2 espacios, como GitHub; la librería pide 4 por omisión.
    body = markdown.markdown(text, extensions=["tables", "fenced_code"], tab_length=2)
    return (
        '<!doctype html><html lang="es"><head><meta charset="utf-8">'
        f"<base href=\"{ROOT.as_uri()}/\"><style>{STYLE}</style></head>"
        f"<body>{body}</body></html>"
    )


def main() -> int:
    """Escribe el PDF y devuelve el código de salida."""
    html_path = ROOT / "output" / "reporte.html"
    html_path.parent.mkdir(exist_ok=True)
    html_path.write_text(build_html(SOURCE.read_text(encoding="utf-8")), encoding="utf-8")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.goto(html_path.as_uri())
        page.wait_for_load_state("networkidle")
        page.pdf(path=str(TARGET), format="Letter", print_background=True,
                 margin={"top": "15mm", "bottom": "15mm", "left": "14mm", "right": "14mm"})
        browser.close()
    print(f"[OK] {TARGET.relative_to(ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Build a static GitHub Pages PDF download website (docs/) from a course site.

Crawls all specialties, modules, and material categories on the target site,
exports each public HTML page to PDF using Playwright Chromium print-to-PDF,
and writes ``docs/manifest.json`` for the static ``docs/index.html`` frontend.
"""

from __future__ import annotations

import argparse
import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin

from playwright.sync_api import Page, sync_playwright

from extractor import (
    DEFAULT_URL,
    InvalidAccessCodeError,
    export_pdf,
    prompt_access_code,
    unlock_and_expand_solutions,
    wait_for_page_ready,
    with_retries,
)

logger = logging.getLogger("build_site")
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)


def sanitize_segment(text: str) -> str:
    """Convert a label into a safe directory or file name segment."""
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "_", text).strip("_")
    return cleaned[:80] or "item"


def discover_catalog(page: Page, base_url: str, timeout_ms: int) -> list[dict]:
    """Discover all specialties, modules, materials, and item links on the SPA."""
    page.goto(base_url, wait_until="networkidle", timeout=timeout_ms)
    specialties = [
        btn.inner_text().splitlines()[0].strip()
        for btn in page.locator("main button").all()
    ]

    entries: list[dict] = []
    for s_idx, specialty in enumerate(specialties):
        page.goto(f"{base_url}#{s_idx}", wait_until="networkidle", timeout=timeout_ms)
        page.wait_for_timeout(300)
        modules = [
            btn.inner_text().splitlines()[0].strip()
            for btn in page.locator("main button").all()
            if "Specialties" not in btn.inner_text()
        ]

        for m_idx, module in enumerate(modules):
            page.goto(f"{base_url}#{s_idx}/{m_idx}", wait_until="networkidle", timeout=timeout_ms)
            page.wait_for_timeout(300)
            materials = [
                btn.inner_text().splitlines()[0].strip()
                for btn in page.locator("main button").all()
                if btn.inner_text().strip() not in ("Specialties", specialty)
            ]

            for t_idx, material in enumerate(materials):
                page.goto(
                    f"{base_url}#{s_idx}/{m_idx}/{t_idx}",
                    wait_until="networkidle",
                    timeout=timeout_ms,
                )
                page.wait_for_timeout(300)
                links = page.evaluate(
                    """() => Array.from(document.querySelectorAll('main a[href]')).map(a => ({
                        title: (a.innerText || a.textContent || '').replace(/\\s+/g, ' ').trim(),
                        href: a.getAttribute('href') || ''
                    })).filter(x => x.href && !x.href.startsWith('#'))"""
                )
                for item_idx, link in enumerate(links, start=1):
                    clean_title = re.sub(r"\s+Open$", "", link["title"]).strip()
                    full_url = urljoin(base_url, link["href"])
                    entries.append(
                        {
                            "specialty": specialty,
                            "module": module,
                            "material": material,
                            "title": clean_title or f"Item {item_idx}",
                            "sourceUrl": full_url,
                            "index": item_idx,
                        }
                    )
    return entries


def build_site(
    *,
    base_url: str = DEFAULT_URL,
    docs_dir: Path = Path("docs"),
    paper_format: str = "A4",
    retries: int = 3,
    timeout_ms: int = 30_000,
    with_solutions: bool = False,
    access_code: str | None = None,
) -> Path:
    """Export all discovered public pages to PDFs and write ``docs/manifest.json``."""
    if access_code is None:
        access_code = prompt_access_code(skip_solutions=not with_solutions)
    pdfs_root = docs_dir / "pdfs"
    pdfs_root.mkdir(parents=True, exist_ok=True)
    manifest_items: list[dict] = []

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            nav_ctx = browser.new_context(viewport={"width": 1280, "height": 900})
            nav_page = nav_ctx.new_page()
            try:
                catalog = with_retries(
                    lambda: discover_catalog(nav_page, base_url, timeout_ms),
                    retries=retries,
                    description="Discover full course catalog",
                )
            finally:
                nav_ctx.close()

            logger.info("Found %d total items across all specialties.", len(catalog))

            for entry in catalog:
                rel_dir = (
                    Path("pdfs")
                    / sanitize_segment(entry["specialty"])
                    / sanitize_segment(entry["module"])
                    / sanitize_segment(entry["material"])
                )
                stem = f"{entry['index']:02d}_{sanitize_segment(entry['title'])}"
                rel_pdf = (rel_dir / f"{stem}.pdf").as_posix()
                out_pdf = docs_dir / rel_pdf
                rel_sol_pdf = (rel_dir / f"{stem}_Solutions.pdf").as_posix()
                out_sol_pdf = docs_dir / rel_sol_pdf

                def render_one(
                    url: str = entry["sourceUrl"],
                    dest: Path = out_pdf,
                    sol_dest: Path = out_sol_pdf,
                ) -> bool:
                    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
                    page = ctx.new_page()
                    has_solutions = False
                    try:
                        logger.info("Exporting %s -> %s", entry["title"], dest)
                        page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
                        wait_for_page_ready(page)
                        export_pdf(page, dest, paper_format)
                        if access_code:
                            try:
                                if unlock_and_expand_solutions(page, access_code, timeout_ms):
                                    export_pdf(page, sol_dest, paper_format)
                                    has_solutions = True
                                    logger.info("Exported solutions -> %s", sol_dest)
                            except InvalidAccessCodeError as exc:
                                logger.warning("Access code rejected for %s: %s", entry["title"], exc)
                    finally:
                        ctx.close()
                    return has_solutions

                has_sol = with_retries(
                    render_one,
                    retries=retries,
                    description=f"Export {entry['title']}",
                )

                size_bytes = out_pdf.stat().st_size
                item_record: dict = {
                    "specialty": entry["specialty"],
                    "module": entry["module"],
                    "material": entry["material"],
                    "title": entry["title"],
                    "sourceUrl": entry["sourceUrl"],
                    "pdfPath": rel_pdf,
                    "sizeBytes": size_bytes,
                }
                if has_sol and out_sol_pdf.exists():
                    item_record["solutionsPdfPath"] = rel_sol_pdf
                    item_record["solutionsSizeBytes"] = out_sol_pdf.stat().st_size
                manifest_items.append(item_record)
        finally:
            browser.close()

    manifest_path = docs_dir / "manifest.json"
    manifest = {
        "sourceSite": base_url,
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "totalCount": len(manifest_items),
        "items": manifest_items,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    logger.info("Wrote %s (%d PDFs).", manifest_path, len(manifest_items))
    return manifest_path


def main() -> int:
    """CLI entry point for building the static PDF hub."""
    parser = argparse.ArgumentParser(description="Build static PDF hub in docs/.")
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--docs-dir", type=Path, default=Path("docs"))
    parser.add_argument("--format", default="A4")
    parser.add_argument("--retries", type=int, default=3)
    parser.add_argument(
        "--with-solutions",
        action="store_true",
        help="Prompt for the teacher access code and also export *_Solutions.pdf files.",
    )
    args = parser.parse_args()

    build_site(
        base_url=args.url,
        docs_dir=args.docs_dir,
        paper_format=args.format,
        retries=args.retries,
        with_solutions=args.with_solutions,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

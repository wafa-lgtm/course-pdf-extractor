"""Local website-to-PDF extraction tool using Python and Playwright (Chromium).

Designed for course material SPAs and static tutorial pages (such as Izountar
Yousra's Course Materials site) that use client-side navigation and
teacher-code-gated Web Crypto solutions.
"""

from __future__ import annotations

import argparse
import getpass
import logging
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, TypeVar
from urllib.parse import urljoin

from playwright.sync_api import (
    Browser,
    Error as PlaywrightError,
    Page,
    TimeoutError as PlaywrightTimeoutError,
    sync_playwright,
)

DEFAULT_URL = "https://yousra1991.github.io/Course_materials_yousra_izountar/"
DEFAULT_SPECIALTY = "L3 ISIL"
DEFAULT_MODULE = "HCI"
DEFAULT_MATERIAL = "Tutorials"
DEFAULT_OUTPUT_DIR = "HCI_Tutorials"

T = TypeVar("T")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("course_pdf_extractor")


class InvalidAccessCodeError(Exception):
    """Raised when the website rejects the provided teacher access code."""


@dataclass(frozen=True)
class ExtractorConfig:
    """Runtime configuration for the website-to-PDF extractor."""

    base_url: str = DEFAULT_URL
    specialty: str | None = DEFAULT_SPECIALTY
    module: str | None = DEFAULT_MODULE
    material: str | None = DEFAULT_MATERIAL
    output_dir: Path = Path(DEFAULT_OUTPUT_DIR)
    paper_format: str = "A4"
    headless: bool = True
    retries: int = 3
    timeout_ms: int = 30_000
    skip_solutions: bool = False
    direct_urls: tuple[str, ...] = ()


@dataclass(frozen=True)
class MaterialItem:
    """Represents a single discovered tutorial or material page."""

    title: str
    url: str
    stem: str


def with_retries(
    action: Callable[[], T],
    *,
    retries: int,
    description: str,
    base_delay: float = 1.5,
) -> T:
    """Execute ``action`` with exponential backoff on transient Playwright errors."""
    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            return action()
        except InvalidAccessCodeError:
            raise
        except (PlaywrightError, PlaywrightTimeoutError, OSError) as exc:
            last_error = exc
            if attempt == retries:
                break
            delay = base_delay * (2 ** (attempt - 1))
            logger.warning(
                "%s failed (attempt %d/%d): %s. Retrying in %.1fs...",
                description,
                attempt,
                retries,
                exc,
                delay,
            )
            time.sleep(delay)
    raise RuntimeError(f"{description} failed after {retries} attempts: {last_error}") from last_error


def build_item_stem(title: str, url: str, index: int) -> str:
    """Build a clean, deterministic filename stem for a tutorial or material item."""
    match = re.search(r"tutorial\s+(\d+)(?:[._](\d+))?", title, re.IGNORECASE)
    if match:
        major = int(match.group(1))
        minor = match.group(2)
        if minor is not None:
            return f"Tutorial_{major:02d}_{minor}"
        return f"Tutorial_{major:02d}"

    url_match = re.search(r"tuto(\d+)(?:_(\d+))?", url, re.IGNORECASE)
    if url_match:
        major = int(url_match.group(1))
        minor = url_match.group(2)
        if minor is not None:
            return f"Tutorial_{major:02d}_{minor}"
        return f"Tutorial_{major:02d}"

    slug = re.sub(r"[^a-zA-Z0-9]+", "_", title).strip("_")
    return slug[:60] if slug else f"Material_{index:02d}"


def click_section_by_text(page: Page, target_text: str, timeout_ms: int) -> None:
    """Click a visible button or link whose text contains ``target_text``."""
    pattern = re.compile(re.escape(target_text), re.IGNORECASE)
    candidates = page.locator("main button, main a, button, a").filter(has_text=pattern)
    count = candidates.count()
    if count == 0:
        raise RuntimeError(f"Could not find navigation element matching '{target_text}'.")

    for idx in range(count):
        locator = candidates.nth(idx)
        if locator.is_visible():
            locator.click(timeout=timeout_ms)
            page.wait_for_timeout(300)
            return

    raise RuntimeError(f"Navigation element matching '{target_text}' was not visible.")


def discover_materials(page: Page, config: ExtractorConfig) -> list[MaterialItem]:
    """Navigate the course website hierarchy and return all material links."""
    if config.direct_urls:
        return [
            MaterialItem(
                title=f"Item {idx}",
                url=url,
                stem=build_item_stem("", url, idx),
            )
            for idx, url in enumerate(config.direct_urls, start=1)
        ]

    logger.info("Opening %s", config.base_url)
    page.goto(config.base_url, wait_until="networkidle", timeout=config.timeout_ms)

    for label, section in (
        ("specialty", config.specialty),
        ("module", config.module),
        ("material", config.material),
    ):
        if section:
            logger.info("Navigating %s -> %s", label, section)
            click_section_by_text(page, section, config.timeout_ms)

    raw_links = page.evaluate(
        """() => {
            const links = Array.from(document.querySelectorAll('main a[href]'));
            return links.map(a => ({
                title: (a.innerText || a.textContent || '').replace(/\\s+/g, ' ').trim(),
                href: a.getAttribute('href') || ''
            })).filter(item => item.href && !item.href.startsWith('#'));
        }"""
    )

    if not raw_links:
        raise RuntimeError("No tutorial/material links found after navigating sections.")

    seen_urls: set[str] = set()
    items: list[MaterialItem] = []
    for idx, entry in enumerate(raw_links, start=1):
        full_url = urljoin(page.url, entry["href"])
        if full_url in seen_urls:
            continue
        seen_urls.add(full_url)
        clean_title = re.sub(r"\s+Open$", "", entry["title"]).strip()
        stem = build_item_stem(clean_title, full_url, idx)
        items.append(MaterialItem(title=clean_title or stem, url=full_url, stem=stem))

    logger.info("Discovered %d tutorial/material page(s).", len(items))
    return items


def wait_for_page_ready(page: Page) -> None:
    """Wait for fonts, images, and optional math renderers before printing to PDF."""
    page.wait_for_load_state("networkidle")
    page.evaluate(
        """async () => {
            if (document.fonts && document.fonts.ready) {
                await document.fonts.ready;
            }
            if (window.MathJax && window.MathJax.startup && window.MathJax.startup.promise) {
                try { await window.MathJax.startup.promise; } catch (_) {}
            }
            const imgs = Array.from(document.images);
            await Promise.all(imgs.map(img => {
                if (img.complete) return Promise.resolve();
                return new Promise(resolve => {
                    img.addEventListener('load', resolve, { once: true });
                    img.addEventListener('error', resolve, { once: true });
                    setTimeout(resolve, 5000);
                });
            }));
        }"""
    )


def export_pdf(page: Page, output_path: Path, paper_format: str) -> None:
    """Render the current page to PDF using Chromium's print-to-PDF engine."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    page.emulate_media(media="print")
    page.pdf(
        path=str(output_path),
        format=paper_format,
        print_background=True,
        prefer_css_page_size=True,
        margin={"top": "12mm", "right": "12mm", "bottom": "12mm", "left": "12mm"},
    )
    page.emulate_media(media="screen")


def unlock_and_expand_solutions(page: Page, access_code: str, timeout_ms: int) -> bool:
    """Enter the teacher access code, unlock solutions, and expand all solution blocks.

    Returns True if solutions were unlocked and expanded, or False if the page
    does not contain a solution-unlock mechanism.
    """
    code_input = page.locator("#code")
    if code_input.count() == 0:
        logger.warning("No #code input found on %s; skipping solutions PDF.", page.url)
        return False

    code_input.fill(access_code, timeout=timeout_ms)
    unlock_btn = page.locator("button:has-text('Unlock solutions')")
    unlock_btn.click(timeout=timeout_ms)

    # PBKDF2 (250k iterations) + AES-GCM runs asynchronously in Web Crypto.
    page.wait_for_function(
        """() => {
            const solbar = document.getElementById('solbar');
            const msg = document.getElementById('msg');
            const unlocked = solbar && getComputedStyle(solbar).display !== 'none';
            const hasErr = msg && msg.textContent.trim().length > 0;
            return unlocked || hasErr;
        }""",
        timeout=timeout_ms,
    )

    err_text = page.locator("#msg").inner_text().strip()
    if err_text:
        raise InvalidAccessCodeError(err_text)

    show_all_btn = page.locator("button:has-text('Show all solutions')")
    if show_all_btn.count() > 0 and show_all_btn.first.is_visible():
        show_all_btn.first.click(timeout=timeout_ms)
    else:
        page.evaluate(
            "() => document.querySelectorAll('details.sol-d').forEach(d => { d.open = true; })"
        )

    wait_for_page_ready(page)
    return True


def process_tutorial(
    browser: Browser,
    item: MaterialItem,
    config: ExtractorConfig,
    access_code: str | None,
) -> tuple[Path, Path | None]:
    """Open a single tutorial page and export questions-only and optional solutions PDFs."""
    context = browser.new_context(viewport={"width": 1280, "height": 900})
    page = context.new_page()
    try:
        logger.info("Loading %s (%s)", item.stem, item.url)
        page.goto(item.url, wait_until="domcontentloaded", timeout=config.timeout_ms)
        wait_for_page_ready(page)

        questions_pdf = config.output_dir / f"{item.stem}.pdf"
        export_pdf(page, questions_pdf, config.paper_format)
        logger.info("Saved questions PDF: %s", questions_pdf)

        solutions_pdf: Path | None = None
        if access_code:
            unlocked = unlock_and_expand_solutions(page, access_code, config.timeout_ms)
            if unlocked:
                solutions_pdf = config.output_dir / f"{item.stem}_Solutions.pdf"
                export_pdf(page, solutions_pdf, config.paper_format)
                logger.info("Saved solutions PDF: %s", solutions_pdf)

        return questions_pdf, solutions_pdf
    finally:
        context.close()


def prompt_access_code(skip_solutions: bool) -> str | None:
    """Prompt the user locally at runtime for the teacher access code."""
    if skip_solutions:
        return None
    if not sys.stdin.isatty():
        logger.info("Non-interactive stdin detected; skipping solutions prompt.")
        return None
    code = getpass.getpass(
        "Enter teacher-provided access code (press Enter to skip solutions): "
    ).strip()
    return code or None


def run_extraction(config: ExtractorConfig, access_code: str | None = None) -> list[Path]:
    """Run the full discovery and PDF extraction pipeline."""
    config.output_dir.mkdir(parents=True, exist_ok=True)
    generated_files: list[Path] = []

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=config.headless)
        try:
            nav_context = browser.new_context(viewport={"width": 1280, "height": 900})
            nav_page = nav_context.new_page()
            try:
                items = with_retries(
                    lambda: discover_materials(nav_page, config),
                    retries=config.retries,
                    description="Discover materials",
                )
            finally:
                nav_context.close()

            if access_code is None:
                access_code = prompt_access_code(config.skip_solutions)

            current_code = access_code
            for item in items:
                while True:
                    try:
                        q_pdf, s_pdf = with_retries(
                            lambda item=item, code=current_code: process_tutorial(
                                browser, item, config, code
                            ),
                            retries=config.retries,
                            description=f"Extract {item.stem}",
                        )
                        generated_files.append(q_pdf)
                        if s_pdf is not None:
                            generated_files.append(s_pdf)
                        break
                    except InvalidAccessCodeError as exc:
                        logger.error("Access code rejected for %s: %s", item.stem, exc)
                        if not sys.stdin.isatty():
                            logger.warning("Skipping solutions for remaining items.")
                            current_code = None
                            continue
                        retry_code = getpass.getpass(
                            "Invalid code. Re-enter access code (or press Enter to skip solutions): "
                        ).strip()
                        current_code = retry_code or None
        finally:
            browser.close()

    return generated_files


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(
        description="Extract course tutorial pages to questions-only and solutions PDFs using Playwright."
    )
    parser.add_argument("--url", default=DEFAULT_URL, help="Course website root URL.")
    parser.add_argument("--specialty", default=DEFAULT_SPECIALTY, help="Specialty button/link text.")
    parser.add_argument("--module", default=DEFAULT_MODULE, help="Module button/link text.")
    parser.add_argument("--material", default=DEFAULT_MATERIAL, help="Material category text.")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path(DEFAULT_OUTPUT_DIR),
        help="Directory where generated PDFs are saved.",
    )
    parser.add_argument("--format", default="A4", help="PDF page format (default: A4).")
    parser.add_argument("--headed", action="store_true", help="Run Chromium in visible (non-headless) mode.")
    parser.add_argument("--retries", type=int, default=3, help="Number of retries per page load.")
    parser.add_argument("--timeout-ms", type=int, default=30_000, help="Navigation timeout in milliseconds.")
    parser.add_argument(
        "--skip-solutions",
        action="store_true",
        help="Only generate questions-only PDFs without prompting for an access code.",
    )
    parser.add_argument(
        "--direct-url",
        action="append",
        default=[],
        help="Optional direct tutorial URL(s) to bypass SPA navigation. Can be repeated.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    args = parse_args(argv)
    config = ExtractorConfig(
        base_url=args.url,
        specialty=args.specialty or None,
        module=args.module or None,
        material=args.material or None,
        output_dir=args.output_dir,
        paper_format=args.format,
        headless=not args.headed,
        retries=args.retries,
        timeout_ms=args.timeout_ms,
        skip_solutions=args.skip_solutions,
        direct_urls=tuple(args.direct_url),
    )
    try:
        files = run_extraction(config)
    except Exception as exc:
        logger.error("Extraction failed: %s", exc)
        return 1

    logger.info("Done! Generated %d PDF file(s) in %s", len(files), config.output_dir.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

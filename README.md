# Course Materials Website-to-PDF Extractor

A local Python + Playwright (Chromium) tool that navigates course material websites, extracts each tutorial page to a clean **questions-only PDF**, and—when given the teacher-provided access code at runtime—unlocks and expands the authorized solutions to save a separate **solutions PDF**.

> **Course content:** this repository contains only the tool. The course material belongs to its authors, so generated PDFs are for personal study and are not committed or published here.

## How the Target Website Works

Based on inspecting [Course Materials – Izountar Yousra](https://yousra1991.github.io/Course_materials_yousra_izountar/):

1. **Client-Side SPA Navigation**:
   - The landing page uses hash-based client-side routing (`#1` → `L3 ISIL`, `#1/0` → `Human-Computer Interaction (HCI)`, `#1/0/2` → `Tutorials`).
   - Clicking through `L3 ISIL` → `Human-Computer Interaction (HCI)` → `Tutorials` reveals 6 tutorial links (`Tuto1.html`, `Tuto2.html`, `Tuto3.html`, `Tuto4.html`, `Tuto5_1.html`, `Tuto5_2.html`).
2. **Solution-Access Mechanism**:
   - Each tutorial HTML page embeds AES-256-GCM encrypted solution blocks inside `<script id="enc-data" type="application/json">` (with a base64 `salt`, `iter: 250000` PBKDF2-SHA256 iterations, and `items` array).
   - Entering the teacher-provided access code into `#code` and clicking **Unlock solutions** runs Web Crypto PBKDF2 + AES-GCM decryption in the browser, replaces `.locked` placeholders with `<details class="sol-d">` elements, resolves any `img[data-ref]` images, hides `#unlockbar`, and shows `#solbar`.
   - Clicking **Show all solutions** (`setAll(true)`) expands all `<details class="sol-d">` blocks so they appear in print-to-PDF output.
3. **Print-to-PDF Styling**:
   - The pages include `@media print` rules that hide `.toolbar`, `#lb`, `.an-ui`, and `.ta-note`, while preserving diagrams, tables, code snippets, and page-break rules.

## Setup

```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
playwright install chromium
```

## Usage

Run the default extraction for **L3 ISIL → HCI → Tutorials**:

```bash
python extractor.py
```

When prompted, enter the teacher-provided access code (or press `Enter` to generate only the questions PDFs).

### Options for Reusability

```bash
python extractor.py \
  --url "https://yousra1991.github.io/Course_materials_yousra_izountar/" \
  --specialty "L3 ISIL" \
  --module "HCI" \
  --material "Tutorials" \
  --output-dir "HCI_Tutorials" \
  --format "A4" \
  --retries 3
```

- `--skip-solutions`: Generate only questions PDFs without prompting for an access code.
- `--headed`: Show the Chromium browser window while extracting.
- `--direct-url <URL>`: Bypass SPA navigation and extract one or more direct page URLs (repeatable).

## Output Structure

```text
HCI_Tutorials/
├── Tutorial_01.pdf
├── Tutorial_01_Solutions.pdf
├── Tutorial_02.pdf
├── Tutorial_02_Solutions.pdf
├── Tutorial_03.pdf
├── Tutorial_03_Solutions.pdf
├── Tutorial_04.pdf
├── Tutorial_04_Solutions.pdf
├── Tutorial_05_1.pdf
├── Tutorial_05_1_Solutions.pdf
├── Tutorial_05_2.pdf
└── Tutorial_05_2_Solutions.pdf
```

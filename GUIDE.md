# Student & Classmate Guide — Course PDF Extractor

## 1. Do Your Classmates Need to Install Anything?

It depends on how you share the project on GitHub:

- **If you want them to just download the PDFs (Zero Setup):**
  - By default, `.gitignore` excludes `HCI_Tutorials/` and `*.pdf`, so GitHub only stores the Python script.
  - If you want classmates to **just find the PDFs on GitHub** without installing anything:
    1. Run `extractor.py` locally to generate the PDFs.
    2. Either upload the PDFs as a **GitHub Release** (recommended, keeps the repo clean) **or** remove `HCI_Tutorials/` and `*.pdf` from `.gitignore` and commit them.
  - **Note on Solutions:** Only upload `*_Solutions.pdf` publicly if your teacher allows sharing unlocked solutions. Otherwise, share only the questions PDFs and let classmates unlock solutions locally with the teacher's code.

- **If you want them to run the tool themselves (One-Time Setup):**
  - They install Python + Playwright once (takes ~2 minutes) and can extract any section or unlock solutions on their own computer.

---

## 2. Can They Extract Labs, Lectures, or Master (M2 ASD) Without You?

**Yes.** The tool is not hardcoded to HCI Tutorials. On the website, we observed:
- **Specialties:** `L3 ISIL` and `M2 ASD` (Master)
- **Under L3 ISIL → HCI:** `Lectures`, `Labs`, `Tutorials`, and `Support Java Swing (PDF)`

Anyone can extract another section or the Master (`M2 ASD`) materials just by changing the CLI flags—no code edits needed:

### Extract L3 ISIL → HCI → Labs
```powershell
python extractor.py --specialty "L3 ISIL" --module "HCI" --material "Labs" --output-dir "HCI_Labs"
```

### Extract L3 ISIL → HCI → Lectures
```powershell
python extractor.py --specialty "L3 ISIL" --module "HCI" --material "Lectures" --output-dir "HCI_Lectures"
```

### Extract Master (M2 ASD) Materials
Replace `<MODULE_NAME>` with the module name shown under `M2 ASD` on the site, and `<MATERIAL_TYPE>` with `Lectures`, `Labs`, or `Tutorials`:
```powershell
python extractor.py --specialty "M2 ASD" --module "<MODULE_NAME>" --material "<MATERIAL_TYPE>" --output-dir "M2_ASD_Materials"
```

> **Note:** If a section on the website links directly to `.pdf` files instead of `.html` pages, you can simply download those PDFs directly from the browser (Chromium's `page.pdf()` is designed for HTML pages).

---

## 3. Step-by-Step Setup for Classmates (Windows / macOS / Linux)

1. **Install Python 3.10+** (if not already installed).
2. **Clone the repository and open its folder:**
   ```bash
   git clone https://github.com/Wafa-lgtm/course-pdf-extractor.git
   cd course-pdf-extractor
   ```
3. **Create a virtual environment and install dependencies:**
   - **Windows (PowerShell):**
     ```powershell
     python -m venv .venv
     .\.venv\Scripts\Activate.ps1
     pip install -r requirements.txt
     playwright install chromium
     ```
   - **macOS / Linux:**
     ```bash
     python3 -m venv .venv
     source .venv/bin/activate
     pip install -r requirements.txt
     playwright install chromium
     ```
4. **Run the extractor:**
   ```bash
   python extractor.py
   ```
   - When prompted, type the **teacher-provided access code** and press `Enter` to generate both questions and solutions PDFs.
   - Press `Enter` with an empty code (or run `python extractor.py --skip-solutions`) to generate **questions-only PDFs**.

---

## 4. Useful Options

| Flag | Purpose | Example |
| :--- | :--- | :--- |
| `--skip-solutions` | Skip the access-code prompt and export questions only | `python extractor.py --skip-solutions` |
| `--headed` | Show the Chromium window while running | `python extractor.py --headed` |
| `--output-dir` | Choose where PDFs are saved | `--output-dir "HCI_Labs"` |
| `--direct-url` | Extract specific page URL(s) directly (repeatable) | `--direct-url "https://.../Tuto1.html"` |
| `--retries` | Retry count if a page fails to load (default: `3`) | `--retries 5` |

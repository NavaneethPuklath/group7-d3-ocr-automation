# Group 7 – Deliverable 3: Documents OCR test automation

Test automation for three real scanned documents (`scan1_test.pdf`, `scan_2.pdf`, `scan_3.pdf`,
made with Adobe Scan for iOS): **52 test cases** = 37 real page captures (wrinkled, crumpled,
sideways, upside down, low light, angled, cropped ...) + 15 augmented copies (blur, dark, rotate,
heavy JPEG, sensor noise). Every case is OCR'd and scored against the document's ground truth.

| Document | Base case | Captures | Checks |
|---|---|---|---|
| HP Edge AI SJSUHack handout (`scan1_test`) | TC-DH | 12 | CA ≥ 95%, 10 exact values, heading order, no invented text |
| HBR Executive flyer (`scan_2`) | TC-DB | 13 | CA ≥ 95%, 6 exact values, card captions stay with headings |
| Moral Tensors and DecisionProofs paper (`scan_3`) | TC-DM | 12 | CA ≥ 95%, 19 exact values (IDs, versions, statistics), column reading order |

## Get the code

```bash
git clone https://github.com/NavaneethPuklath/group7-d3-ocr-automation.git Group7_D3
git clone https://github.com/NavaneethPuklath/cmpe287-ocr-testing.git      # dashboard app, next to Group7_D3
```

## Emulator → website: scan documents from the Android emulator

`emulator_to_dashboard.py` takes documents from the running emulator, sends them to the testing
website, lets you pick the master page, waits for the scan and prints every page's result plus a
link to the full report.

```bash
# terminal 1: the website (folder cmpe287-ocr-testing)
.venv/bin/python -m uvicorn src.api.app:app --port 8003

# terminal 2: this folder (emulator running, Adobe Scan signed in)
.venv/bin/python emulator_to_dashboard.py --list                          # files on the emulator
.venv/bin/python emulator_to_dashboard.py scan_3                          # Adobe Scan document by name; asks for the master page
.venv/bin/python emulator_to_dashboard.py scan1_test scan_2 --master 1
.venv/bin/python emulator_to_dashboard.py --pull /sdcard/Download/letter.pdf --master 2
```

Copy a file onto the emulator with `adb push letter.pdf /sdcard/Download/` (or drag it onto the
emulator window). Pulled files are kept in `documents/from_emulator/`.

## Run (Tesseract, no emulator needed)

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
brew install tesseract
.venv/bin/python documents/generate_cases.py --scans <folder with the three PDFs>   # images, ground truth, augmentations, test_cases.csv
.venv/bin/python run_tests.py --ocr tesseract
.venv/bin/python run_tests.py --ocr tesseract --score-only       # re-score without OCR
.venv/bin/python run_tests.py --ocr tesseract --only TC-DH-01,TC-DM-02~blur
```

Results: `documents/results/results.csv` and `documents/results/summary.txt` (pass rate, results by
augmentation, 3D-model coverage). OCR text per case is in `documents/scans_text/`.

## Run through Adobe Scan on an Android emulator (optional)

`run_tests.py` without `--ocr tesseract` imports every image into Adobe Scan on the emulator with
Appium, saves the PDF, and pulls the OCR'd text back through the share sheet. Setup:

```bash
npm install -g appium && appium driver install uiautomator2
tools/receiver/build.sh            # installs the "OCR Receiver" share target on the emulator
appium --address 127.0.0.1 --port 4723
```

Start the emulator (Android Studio), install Adobe Scan from the Play Store and sign in once.
Note: Adobe Scan's free plan only runs text recognition on scans of up to 4 pages.
`documents/export_existing.py` exports scans that already exist in Adobe Scan by name.

## Files

| File | What it does |
|---|---|
| `run_tests.py` | runs the suite: Tesseract (`--ocr tesseract`) or Adobe Scan via Appium; scoring; summary |
| `score.py` | pass/fail rules: CA ≥ 95%, exact values, reading order, captions/rows, script, invented text |
| `augment.py` | blur 1.5 px, dark ×0.55, rotate 4°, JPEG q12, noise σ18 |
| `documents/generate_cases.py` | builds the suite; capture contexts were labelled by looking at each page |
| `documents/spec.py`, `documents/model.py` | checks per document; 3D model (context × input × output) |
| `tools/receiver/`, `tools/screen.sh`, `find_buttons.py` | emulator helpers (share target, screen dump, button finder) |

## Dashboard

The testing app (`../cmpe287-ocr-testing`) shows these results on its **Adobe Scan D3** tab.
Ground truth comes from the app's document profiles (transcribed from page 1 of each scan; verify
before quoting absolute numbers).

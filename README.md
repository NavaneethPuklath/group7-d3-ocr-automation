# Group 7 – Deliverable 3: Adobe Scan test automation (Android emulator)

Every test image is pushed to an Android emulator, imported into **Adobe Scan** by Appium
(*Create from photos*, auto-crop off), saved as a PDF, OCR'd by Adobe's cloud, exported back
through the share sheet, and its text is scored against the ground truth.

| Suite | Folder | Test cases | Inputs |
|---|---|---|---|
| Websites | `.` (this folder) | 114 = 19 base + 95 augmented | screenshots / photos of web pages |
| Documents | `documents/` | 52 = 37 real captures of 3 documents + 15 augmented | the 3 Adobe Scan (iOS) PDFs: `scan1_test.pdf`, `scan_2.pdf`, `scan_3.pdf` |

## Get the code

```bash
git clone https://github.com/NavaneethPuklath/group7-d3-ocr-automation.git Group7_D3
git clone https://github.com/NavaneethPuklath/cmpe287-ocr-testing.git      # dashboard app, cloned next to Group7_D3
```

The dashboard reads this folder as `../Group7_D3`, so keep the two clones side by side.

## Documents with Tesseract (no emulator needed)

```bash
.venv/bin/python documents/generate_cases.py --scans <folder with scan1_test.pdf, scan_2.pdf, scan_3.pdf>
.venv/bin/python run_tests.py --suite documents --ocr tesseract     # needs: brew install tesseract
```

## Setup (once)

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
npm install -g appium && appium driver install uiautomator2
tools/receiver/build.sh            # builds + installs the "OCR Receiver" share target on the emulator
```

Start the emulator (Android Studio → Device Manager, or `emulator -avd Medium_Phone_API_37.0`),
install Adobe Scan from the Play Store and sign in once. Then start Appium:

```bash
appium --address 127.0.0.1 --port 4723
```

## Run

```bash
.venv/bin/python run_tests.py                      # websites suite
.venv/bin/python documents/generate_cases.py       # documents: images, ground truth, augmentations, test_cases.csv
.venv/bin/python run_tests.py --suite documents    # documents suite
.venv/bin/python run_tests.py --suite documents --score-only   # re-score without scanning
.venv/bin/python run_tests.py --only TC-W1,TC-W5~dark          # a few cases
```

A rerun skips images that already have text in `scans_text/` (use `--redo` to scan again).
Each suite writes `scans_pdf/` (Adobe's PDFs), `scans_text/`, `results/results.csv` and `results/summary.txt`
(pass rate, results by augmentation, 3D-model coverage, results that changed since the recorded run).

## Files

| File | What it does |
|---|---|
| `run_tests.py` | Appium driver for Adobe Scan + scan loop + scoring, for either suite |
| `score.py` | pass/fail rules: CA ≥ 95% on the feature, exact values, reading order, captions/rows, script, invented text |
| `spec.py`, `model.py`, `test_cases.csv` | websites: what each case checks, 3D model, test case list |
| `augment.py` | blur 1.5 px, dark ×0.55, rotate 4°, JPEG q12, noise σ18 (measured from the original augmented images) |
| `documents/generate_cases.py` | builds the documents suite; capture contexts were labelled by looking at each page |
| `documents/spec.py`, `documents/model.py` | documents: checks per document, 3D model (context × input × output) |
| `tools/receiver/` | tiny Android app that receives Adobe Scan's "Send a copy" PDF so adb can pull it |
| `tools/screen.sh` | dumps the emulator's current screen (elements + screenshot), used to map Adobe Scan's UI |

## Dashboard

The testing app (`../cmpe287-ocr-testing`) has an **Adobe Scan D3** tab reading these results
(`[d3] dir` in its `config/settings.toml`). After the documents suite has run,

```bash
cd ../cmpe287-ocr-testing && .venv/bin/python scripts/run_adobe_android_doctests.py
```

also runs the app's 46-check document test plan on Adobe Scan's output (engine `scan_text`), so it
shows up on the main Dashboard next to the Tesseract runs.

## Notes

* Adobe Scan shows a premium upsell after saving and occasionally a rating prompt; the driver closes
  them with their X / "No, thanks". It never touches purchase options and never uses "Share link"
  (that would make the scan public).
* Every scan is stored in the signed-in Adobe account (Adobe Document Cloud).
* The original D3 zip was truncated: `spec.py` came from the 2B Websites package, 81 augmented images
  were regenerated with `augment.py`, and the Appium runner was rewritten.
* Document ground truth comes from the testing app's profiles (transcribed from page 1 of each scan,
  marked "verify before relying on absolute numbers").

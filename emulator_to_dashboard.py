#!/usr/bin/env python3
"""Take documents from the Android emulator, scan them in the OCR testing website, show the results.

  1. gets each document from the emulator:
       - a scan that already exists in Adobe Scan, by name (Share -> Send a copy -> OCR Receiver), or
       - a PDF / image file on the emulator's storage (adb pull), e.g. /sdcard/Download/letter.pdf
  2. sends it to the website (cmpe287-ocr-testing), which counts the pages; you pick the master page
  3. the website scans every page against the master (46 checks per page); this script waits,
     prints the per-page results and the link to the full report on the website

Start the website first (in cmpe287-ocr-testing):  .venv/bin/python -m uvicorn src.api.app:app --port 8003

  python3 emulator_to_dashboard.py scan_3                    # Adobe Scan document "scan_3", asks for the master page
  python3 emulator_to_dashboard.py scan1_test scan_2 --master 1
  python3 emulator_to_dashboard.py --pull /sdcard/Download/letter.pdf --master 2
  python3 emulator_to_dashboard.py --list                    # what is on the emulator (Download, Documents, Pictures)
  python3 emulator_to_dashboard.py scan_3 --url https://cmpe287-ocr-testing.onrender.com
"""
import argparse
import difflib
import json
import os
import shutil
import sys
import time

import urllib3

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "documents"))
import export_existing as emu  # noqa: E402  (adb helpers + Adobe Scan exporter)

OUT = os.path.join(HERE, "documents", "from_emulator")
DEVICE_DIRS = ["/sdcard/Download", "/sdcard/Documents", "/sdcard/Pictures"]
http = urllib3.PoolManager(timeout=urllib3.Timeout(connect=10, read=300))


# ------------------------------------------------------------------ emulator
def check_emulator():
    out = emu.adb("get-state").strip()
    if out != "device":
        sys.exit("No emulator found (adb: %r). Start it in Android Studio (Device Manager) and try again." % out)


def adobe_documents():
    emu.adb("shell", "am", "force-stop", "io.appium.uiautomator2.server")       # it blocks screen reads
    emu.adb("shell", "am", "force-stop", "io.appium.uiautomator2.server.test")
    return emu.list_documents()


def list_device_files():
    print("Recent Adobe Scan documents: %s" % (", ".join(adobe_documents()) or "(none found)"))
    exts = (".pdf", ".jpg", ".jpeg", ".png", ".tif", ".tiff")
    for d in DEVICE_DIRS:
        out = emu.adb("shell", "ls", "-1", d)
        files = ["%s/%s" % (d, l.strip()) for l in out.splitlines() if l.strip().lower().endswith(exts)]
        print("%s: %s" % (d, ", ".join(files) if files else "(no PDFs or images)"))
    print("Scan an Adobe Scan document by its name, e.g.:  ./SCAN.command scan_3")


def pull_file(device_path):
    os.makedirs(OUT, exist_ok=True)
    dest = os.path.join(OUT, os.path.basename(device_path))
    data = emu.adb("exec-out", "cat", device_path, binary=True)
    if not data or data.startswith(b"cat:"):
        sys.exit("Could not read %s from the emulator (does it exist? try --list)" % device_path)
    open(dest, "wb").write(data)
    return dest


def export_from_adobe_scan(name):
    # Appium's helper blocks screen dumps; stop it (it restarts with the next Appium session)
    emu.adb("shell", "am", "force-stop", "io.appium.uiautomator2.server")
    emu.adb("shell", "am", "force-stop", "io.appium.uiautomator2.server.test")
    path, size = emu.export(name)
    os.makedirs(OUT, exist_ok=True)
    dest = os.path.join(OUT, os.path.basename(path))
    shutil.copyfile(path, dest)          # export_existing also keeps its copy in documents/adobe_existing/
    return dest


# ------------------------------------------------------------------ website API
def api(method, url, fields=None):
    r = http.request(method, url, fields=fields) if fields else http.request(method, url)
    body = r.data.decode("utf-8", "replace")
    try:
        data = json.loads(body)
    except ValueError:
        data = {"error": body[:200]}
    if r.status >= 400:
        raise RuntimeError("%s %s -> %s: %s" % (method, url.split("/api/")[-1], r.status, data.get("error") or data.get("detail")))
    return data


def check_website(base):
    try:
        h = api("GET", base + "/api/health")
    except Exception as e:
        sys.exit("The website is not reachable at %s (%s).\nStart it in cmpe287-ocr-testing:  "
                 ".venv/bin/python -m uvicorn src.api.app:app --port 8003" % (base, e))
    print("website: %s  (OCR: %s)" % (base, h.get("tesseract") or h.get("ocr_mode")))


def choose_master(info, master):
    n = info["pages"]
    if master:
        if not 1 <= master <= n:
            sys.exit("--master %d does not exist: the document has %d page(s)" % (master, n))
        return master
    if n == 1:
        return 1
    while True:
        ans = input("  Which page is the master (1-%d) [1]: " % n).strip() or "1"
        if ans.isdigit() and 1 <= int(ans) <= n:
            return int(ans)
        print("  please type a number from 1 to %d" % n)


def scan(base, path, master, engine):
    name = os.path.basename(path)
    data = open(path, "rb").read()
    ctype = "application/pdf" if name.lower().endswith(".pdf") else "image/jpeg"
    info = api("POST", base + "/api/doctests/inspect", {"file": (name, data, ctype)})
    words = info.get("text_layer_words")
    print("\n%s: %d page(s)%s%s" % (name, info["pages"], " · made by " + info["producer"] if info.get("producer") else "",
                                    " · embedded text layer: %d words" % words if words is not None else ""))
    m = choose_master(info, master)
    engines = engine or ("scan_text,tesseract" if words else "tesseract")
    print("  scanning all %d page(s) against page %d (master) with %s ..." % (info["pages"], m, engines))
    r = api("POST", base + "/api/doctests", {"files": (name, data, ctype), "master_page": str(m), "engine": engines})
    last = ""
    while True:
        j = api("GET", base + "/api/jobs/" + r["job_id"])
        msg = "  %3d%%  %s" % (round((j.get("progress") or 0) * 100), j.get("message") or "")
        if msg != last:
            print(msg, flush=True)
            last = msg
        if j.get("status") != "running":
            break
        time.sleep(2)
    for rid in r["run_ids"]:
        d = api("GET", base + "/api/doctests/" + rid)
        rep = d.get("report")
        if not rep:
            print("  run %s FAILED: %s" % (rid, d["run"].get("message")))
            continue
        s = rep["summary"]
        print("\n  %s [%s]  master page %d  ·  test cases %s  ·  %s" % (
            rep["document_name"], rep.get("ocr_engine", "tesseract"), rep["master_page"], s["cases_total"],
            "  ".join("%s %d" % (k, v) for k, v in s["case_counts"].items())))
        print("  master char accuracy %.1f%%  ·  avg test-page char accuracy %s" % (
            100 * (s["master_char_accuracy"] or 0),
            "%.1f%%" % (100 * s["avg_char_accuracy_test_pages"]) if s.get("avg_char_accuracy_test_pages") is not None else "–"))
        print("  %-5s %-7s %-16s %8s %8s  %s" % ("page", "role", "verdict", "chars", "words", "pass/warn/fail/na"))
        for p in rep["pages"]:
            mt, c = p["metrics"], p["counts"]
            print("  %-5d %-7s %-16s %7.1f%% %7.1f%%  %d/%d/%d/%d" % (
                p["page"], p["role"], p["status"], 100 * mt["character_accuracy"], 100 * mt["word_accuracy"],
                c["PASS"], c["WARNING"], c["FAIL"], c["N/A"]))
        print("  full report: %s/#doctests/%s" % (base, rid))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="*", help="Adobe Scan document names on the emulator (e.g. scan_3)")
    ap.add_argument("--pull", action="append", default=[], metavar="DEVICE_PATH",
                    help="a PDF/image file on the emulator, e.g. /sdcard/Download/letter.pdf (repeatable)")
    ap.add_argument("--master", type=int, help="master page for every document (default: ask)")
    ap.add_argument("--url", default="http://127.0.0.1:8003", help="website address (default http://127.0.0.1:8003)")
    ap.add_argument("--engine", help="tesseract, scan_text, adobe or a comma list (default: tesseract, "
                                     "plus scan_text when the PDF has a text layer)")
    ap.add_argument("--list", action="store_true", help="list PDFs/images on the emulator and stop")
    a = ap.parse_args()
    base = a.url.rstrip("/")

    check_emulator()
    if a.list:
        list_device_files()
        return
    if not a.names and not a.pull:
        ap.error("give Adobe Scan document names (e.g. scan_3) and/or --pull <file on the emulator>; --list shows files")
    check_website(base)

    files = []
    for name in a.names:
        print("emulator: exporting '%s' from Adobe Scan ..." % name, flush=True)
        try:
            files.append(export_from_adobe_scan(name))
        except emu.NotFound as e:
            print("\n  '%s' is not a document in Adobe Scan." % name)
            close = difflib.get_close_matches(name, e.available, n=3, cutoff=0.5)
            if close:
                print("  Did you mean: %s ?" % ", ".join(close))
            print("  Recent documents in Adobe Scan: %s" % (", ".join(e.available) or "(none found)"))
            continue
        print("  -> %s" % os.path.relpath(files[-1], HERE))
    if not files and not a.pull:
        sys.exit(1)
    for p in a.pull:
        print("emulator: pulling %s ..." % p, flush=True)
        files.append(pull_file(p))
        print("  -> %s" % os.path.relpath(files[-1], HERE))
    for f in files:
        scan(base, f, a.master, a.engine)


if __name__ == "__main__":
    main()

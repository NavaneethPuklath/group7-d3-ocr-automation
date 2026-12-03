# Deliverable 3 test automation: drives Adobe Scan on the Android emulator with Appium,
# gets back the OCR'd PDF for every test image, extracts its text and scores it.
#
#   1. emulator running (emulator-5554), Adobe Scan installed and signed in
#   2. OCR Receiver helper installed (tools/receiver/build.sh) - it is the share target that saves the PDF
#   3. appium running:  appium --address 127.0.0.1 --port 4723
#   4. python3 run_tests.py --ocr tesseract   (Documents suite, 52 test cases, local Tesseract, no emulator)
#      python3 run_tests.py                   (same cases through Adobe Scan on the emulator)
#      python3 run_tests.py --only TC-DH-01,TC-DM-02~blur
#      python3 run_tests.py --score-only    (re-score what is already in scans_text/)
#      python3 run_tests.py --redo          (scan again even if the text is already there)
#
# a suite is a folder with test_cases.csv, spec.py, model.py, ground_truth/ and the images.
# output (inside the suite folder): scans_pdf/<image>_adobe.pdf, scans_text/<image>_adobe.txt,
#                                   results/results.csv, results/summary.txt
import argparse, csv, importlib.util, os, subprocess, sys, time
import pymupdf

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from score import score_one, write_csv

SUITES = {'documents': os.path.join(HERE, 'documents')}
SUITE = HERE
SPEC, model = None, None

ADB = os.path.expanduser('~/Library/Android/sdk/platform-tools/adb')
DEVICE = 'emulator-5554'
SCAN_PKG = 'com.adobe.scan.android'
RECV_PKG = 'com.group7.ocrreceiver'
PHONE_DIR = '/sdcard/Pictures/OCRTest'
PDF_DIR = os.path.join(HERE, 'scans_pdf')
TXT_DIR = os.path.join(HERE, 'scans_text')
RES_DIR = os.path.join(HERE, 'results')


def use_suite(name):
    # point every path at the suite folder and load its spec.py and model.py
    global SUITE, SPEC, model, PDF_DIR, TXT_DIR, RES_DIR
    SUITE = SUITES.get(name, os.path.abspath(name))

    def load(mod):
        sp = importlib.util.spec_from_file_location('%s_%s' % (os.path.basename(SUITE), mod), os.path.join(SUITE, mod + '.py'))
        m = importlib.util.module_from_spec(sp)
        sp.loader.exec_module(m)
        return m
    SPEC, model = load('spec').SPEC, load('model')
    PDF_DIR, TXT_DIR, RES_DIR = (os.path.join(SUITE, d) for d in ('scans_pdf', 'scans_text', 'results'))


POPUP_BUTTONS = ['Skip', 'Not now', 'No thanks', 'No, thanks', 'Got it', 'Later', 'Close', 'Maybe later', 'Dismiss']


def adb(*args, binary=False):
    out = subprocess.run([ADB, '-s', DEVICE] + list(args), capture_output=True, check=False, stdin=subprocess.DEVNULL)
    return out.stdout if binary else out.stdout.decode(errors='replace').strip()


# ---------------------------------------------------------------- test case list
def load_cases():
    cases = []
    for row in csv.DictReader(open(os.path.join(SUITE, 'test_cases.csv'))):
        img = row['image']
        cases.append(dict(test_id=row['test_id'], base=row['base_test_case'], aug=row['augmentation'],
                          image=img, stem=os.path.splitext(os.path.basename(img))[0],
                          gt=row['ground_truth'], recorded=row.get('result_recorded_run', ''),
                          document=row.get('document', ''), rule=row.get('decision_rule', ''),
                          input_leaves=row.get('input_leaves', ''), context_leaves=row.get('context_leaves', '')))
    return cases


# ---------------------------------------------------------------- Appium driver
class AdobeScan:
    def __init__(self):
        from appium import webdriver
        from appium.options.android import UiAutomator2Options
        o = UiAutomator2Options()
        o.platform_name = 'Android'
        o.automation_name = 'UiAutomator2'
        o.device_name = DEVICE
        o.udid = DEVICE
        o.app_package = SCAN_PKG
        o.app_activity = '.SplashActivity'
        o.no_reset = True
        o.auto_launch = False
        o.new_command_timeout = 900
        self.d = webdriver.Remote('http://127.0.0.1:4723', options=o)
        self.d.update_settings({'waitForIdleTimeout': 300})

    # -- small helpers
    def _find(self, how, value, timeout):
        from appium.webdriver.common.appiumby import AppiumBy
        by = {'desc': AppiumBy.ACCESSIBILITY_ID, 'ui': AppiumBy.ANDROID_UIAUTOMATOR}[how]
        end = time.time() + timeout
        while True:
            els = self.d.find_elements(by, value)
            if els:
                return els[0]
            if time.time() > end:
                return None
            time.sleep(0.5)

    def desc(self, d, timeout=15):
        return self._find('desc', d, timeout)

    def text(self, t, timeout=15):
        return self._find('ui', 'new UiSelector().text("%s")' % t, timeout)

    def tap(self, el):
        # tap the centre of the element (Compose views often are not clickable themselves)
        self.d.execute_script('mobile: clickGesture', {'elementId': el.id})

    def must(self, el, what):
        if el is None:
            self.d.save_screenshot(os.path.join(RES_DIR, 'error_screen.png'))
            raise RuntimeError('could not find "%s" (screenshot: results/error_screen.png)' % what)
        return el

    def close_popups(self):
        # "Get Adobe Scan Premium" upsell: close it with its X ("Cancel"); never touch the plan buttons
        if self.text('Get Adobe Scan Premium', 0) is not None:
            x = self.desc('Cancel', 2)
            if x is not None:
                self.tap(x)
                time.sleep(1.5)
        for b in POPUP_BUTTONS:
            el = self.text(b, timeout=0)
            if el is not None:
                self.tap(el)
                time.sleep(1)

    def save_pdf(self):
        # the review screen needs a moment before taps register; retry until it is gone
        self.must(self.text('Save PDF', 60), 'Save PDF')
        time.sleep(2)
        for _ in range(4):
            el = self.text('Save PDF', 2)
            if el is None:
                break
            self.tap(el)
            time.sleep(3)
        if self.text('Save PDF', 1) is not None:
            raise RuntimeError('Save PDF did not respond')
        for _ in range(5):
            self.close_popups()
            if self.desc('Scan Options', 2) is not None:
                return
        self.must(self.desc('Scan Options', 10), 'home screen after saving')

    # -- flow
    def scroll_top(self):
        # the home list can be left scrolled (or pushed down by an ad card); the newest scan must be on screen
        for _ in range(3):
            self.d.swipe(540, 700, 540, 1900, 300)
        time.sleep(0.5)

    def go_home(self):
        self.d.activate_app(SCAN_PKG)
        for _ in range(6):
            if self.desc('Scan Options', timeout=3):
                self.scroll_top()
                return
            if self.text('Save PDF', 0) is not None:   # left on a review screen: finish it
                self.save_pdf()
                continue
            self.close_popups()
            if self.desc('Scan Options', timeout=1):
                return
            self.d.back()
        self.d.terminate_app(SCAN_PKG)
        self.d.activate_app(SCAN_PKG)
        self.must(self.desc('Scan Options', 20), 'Adobe Scan home screen')

    def import_photo(self, filename):
        self.tap(self.must(self.desc('Scan Options'), 'Scan Options button'))
        self.tap(self.must(self.text('Create from photos'), 'Create from photos'))
        allow = self.text('Allow all', timeout=3)
        if allow is not None:
            self.tap(allow)
        self.must(self.text('Add from photos', 15), 'photo picker')
        self.auto_crop_off()
        self.tap(self.must(self.desc(filename, 20), 'image %s in picker' % filename))
        self.must(self.desc(filename + ' selected.', 5), 'selection of %s' % filename)
        self.tap(self.must(self.desc('Done'), 'Done'))
        self.save_pdf()

    def auto_crop_off(self):
        # the Auto-crop row is the checkable view that contains the "Auto-crop" label
        row = self._find('ui', 'new UiSelector().checkable(true).childSelector(new UiSelector().text("Auto-crop"))', 3)
        if row is None:
            label = self.text('Auto-crop', 3)
            row = label.find_element('xpath', '..') if label is not None else None
        if row is not None and row.get_attribute('checked') == 'true':
            self.tap(row)
            time.sleep(0.5)

    def wait_uploaded(self, timeout=240):
        # Adobe Scan runs OCR in the cloud; the card says "Uploading..." until it is done
        self.must(self.text('Just now', 30), 'new scan card')
        end = time.time() + timeout
        while time.time() < end:
            self.close_popups()
            if self.text('Uploading...', 0) is None and self.text('Processing...', 0) is None:
                return
            time.sleep(2)
        raise RuntimeError('scan still uploading after %ds' % timeout)

    def send_to_receiver(self):
        # top card: Share -> Send a copy -> OCR Receiver (never "Share link", which makes the file public)
        share = self.text('Share', 5)
        if share is None:
            self.close_popups()
            self.scroll_top()
            share = self.text('Share', 10)
        self.tap(self.must(share, 'Share on newest scan'))
        time.sleep(1.5)
        self.close_popups()
        self.tap(self.must(self.text('Send a copy'), 'Send a copy'))
        target = self.text('OCR Receiver', 5)
        if target is None:
            target = self._find('ui', 'new UiScrollable(new UiSelector().scrollable(true))'
                                      '.scrollIntoView(new UiSelector().text("OCR Receiver"))', 10)
        self.tap(self.must(target, 'OCR Receiver in share sheet'))

    def quit(self):
        self.d.quit()


# ---------------------------------------------------------------- phone file helpers
def push_image(path):
    adb('shell', 'rm', '-rf', PHONE_DIR)
    adb('shell', 'mkdir', '-p', PHONE_DIR)
    # remove old test images from the gallery index so the picker stays clean
    adb('shell', 'content', 'delete', '--uri', 'content://media/external/images/media',
        '--where', "relative_path='Pictures/OCRTest/'")
    adb('push', path, PHONE_DIR + '/')
    name = os.path.basename(path)
    adb('shell', 'am', 'broadcast', '-a', 'android.intent.action.MEDIA_SCANNER_SCAN_FILE',
        '-d', 'file://%s/%s' % (PHONE_DIR, name))
    time.sleep(2)
    return name


def inbox():
    out = adb('shell', 'run-as', RECV_PKG, 'ls', 'files/inbox')
    return set(x for x in out.split() if x.endswith('.pdf'))


def wait_new_pdf(before, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        new = inbox() - before
        if new:
            return sorted(new)[-1]
        time.sleep(1)
    raise RuntimeError('no PDF arrived in OCR Receiver')


def pull_pdf(name, dest):
    data = adb('exec-out', 'run-as', RECV_PKG, 'cat', 'files/inbox/' + name, binary=True)
    open(dest, 'wb').write(data)
    adb('shell', 'run-as', RECV_PKG, 'rm', 'files/inbox/' + name)


def pdf_text(path):
    doc = pymupdf.open(path)
    return ''.join(p.get_text('text') for p in doc)


# ---------------------------------------------------------------- scanning
def scan_one(app, image_path, stem):
    pdf_out = os.path.join(PDF_DIR, stem + '_adobe.pdf')
    txt_out = text_path(stem)
    for attempt in (1, 2):
        try:
            app.go_home()
            fname = push_image(image_path)
            app.import_photo(fname)
            app.wait_uploaded()
            before = inbox()
            app.send_to_receiver()
            pull_pdf(wait_new_pdf(before), pdf_out)
            text = pdf_text(pdf_out)
            if not text.strip():
                raise RuntimeError('PDF has no text layer (OCR not finished?)')
            open(txt_out, 'w').write(text)
            return len(text)
        except Exception as e:
            print('   attempt %d failed: %s' % (attempt, e))
            if attempt == 2:
                raise


OCR = 'adobe'          # 'adobe' = Adobe Scan on the emulator, 'tesseract' = local Tesseract (no emulator)
OCR_LABEL = {'adobe': 'Adobe Scan (Android)', 'tesseract': 'Tesseract (local)'}


def text_path(stem):
    return os.path.join(TXT_DIR, '%s_%s.txt' % (stem, OCR))


OSD_MIN_CONF = 5.0     # trust Tesseract's orientation detector only above this confidence


def _tess(path, *args):
    lang = 'osd' if args[:2] == ('--psm', '0') else 'eng'      # orientation detection uses the osd model
    out = subprocess.run(['tesseract', path, 'stdout', '-l', lang] + list(args), capture_output=True, text=True, check=False)
    if out.returncode != 0:
        raise RuntimeError(out.stderr.strip()[-300:])
    return out.stdout


def _tess_score(path):
    # Tesseract's own view of how well it read the page (no ground truth involved): number of confidently
    # read real-looking words (>= 3 letters, confidence >= 70). Garbage from a wrong rotation scores ~0.
    tsv = _tess(path, '--psm', '3', 'tsv').splitlines()[1:]
    n = 0
    for c in (l.split('\t') for l in tsv):
        if len(c) > 11 and float(c[10]) >= 70 and sum(ch.isalpha() for ch in c[11]) >= 3:
            n += 1
    return n


def tesseract_one(image_path, stem):
    # orientation (same approach as the testing app): Tesseract OSD when it is confident,
    # otherwise OCR all four rotations and keep the one Tesseract reads with the highest word confidence.
    # PSM 1 alone was not used: its detector flipped upright crumpled pages (e.g. TC-DH-05, conf 0.22).
    from PIL import Image
    tmp_dir = os.path.join(TXT_DIR, '_tmp')
    os.makedirs(tmp_dir, exist_ok=True)
    img = Image.open(image_path).convert('RGB')
    try:
        osd = _tess(image_path, '--psm', '0')
    except RuntimeError:          # detector gives up (e.g. too few clear characters): orientation unknown
        osd = ''
    rot = int(next((l.split(':')[1] for l in osd.splitlines() if l.startswith('Rotate:')), '0'))
    conf = float(next((l.split(':')[1] for l in osd.splitlines() if l.startswith('Orientation confidence:')), '0'))
    candidates = [rot] if conf >= OSD_MIN_CONF else [0, 90, 180, 270]
    best = None
    for r in candidates:
        p = os.path.join(tmp_dir, '%s_r%d.png' % (stem, r))
        img.rotate(-r, expand=True).save(p)          # OSD "Rotate: r" = rotate clockwise by r
        score = _tess_score(p) if len(candidates) > 1 else 0
        if best is None or score > best[0]:
            best = (score, r, p)
    text = _tess(best[2], '--psm', '3')
    for r in candidates:
        os.remove(os.path.join(tmp_dir, '%s_r%d.png' % (stem, r)))
    open(text_path(stem), 'w').write(text)
    ORIENT[stem] = '%d° (%s)' % (best[1], 'OSD conf %.1f' % conf if len(candidates) == 1 else 'best of 4, OSD conf %.1f' % conf)
    return len(text)


ORIENT = {}


def score_all(cases):
    rows = []
    for c in cases:
        txt = text_path(c['stem'])
        if not os.path.exists(txt):
            continue
        s = dict(SPEC[c['base']])
        s['file'] = c['stem']
        if c['rule']:
            s['rule'] = c['rule']            # rule and context of this capture, from test_cases.csv
        if c['context_leaves']:
            s['ctx'] = c['context_leaves']
        gt = open(os.path.join(SUITE, c['gt'])).read()
        r = score_one(c['test_id'], s, gt, open(txt).read())
        r = dict(test_id=c['test_id'], base_case=c['base'], document=c['document'], augmentation=c['aug'],
                 image=c['image'], input_leaves=c['input_leaves'], context_leaves=c['context_leaves'],
                 **{k: v for k, v in r.items() if k != 'test_id'})
        r['ocr_engine'] = OCR_LABEL[OCR]
        r['previous_result'] = c['recorded']
        r['changed_vs_previous'] = 'yes' if c['recorded'] and c['recorded'] != r['result'] else ''
        rows.append(r)
    return rows


def summary(rows):
    suite_name = os.path.basename(SUITE)
    if OCR == 'tesseract':
        ver = subprocess.run(['tesseract', '--version'], capture_output=True, text=True).stdout.split('\n')[0]
        engine = '%s (eng, --psm 3; orientation: OSD when confidence >= %.0f, else best of 4 rotations)' % (ver, OSD_MIN_CONF)
    else:
        v = adb('shell', 'dumpsys', 'package', SCAN_PKG).split('versionName=')
        engine = 'Adobe Scan (Android %s)' % (v[-1].split()[0] if len(v) > 1 else '?')
    lines = ['OCR engine: %s' % engine,
             'Automated test run, %s suite - %s' % (suite_name, time.strftime('%Y-%m-%d %H:%M')), '']
    n = len(rows)
    p = sum(r['result'] == 'Pass' for r in rows)
    lines.append('Test cases scored: %d   Pass: %d   Fail: %d   Pass rate: %.1f%%' % (n, p, n - p, 100 * p / max(n, 1)))
    for sev in ('High', 'Medium', 'Low'):
        lines.append('   %s severity failures: %d' % (sev, sum(r['severity'] == sev for r in rows)))
    lines.append('')
    lines.append('By augmentation:')
    for aug in ['none', 'blur', 'dark', 'rotate', 'jpeg', 'noise']:
        rs = [r for r in rows if r['augmentation'] == aug]
        if rs:
            ca = sum(r['target_ca'] for r in rs) / len(rs)
            lines.append('   %-7s %3d cases  pass %3d  mean target CA %.1f%%' % (aug, len(rs), sum(r['result'] == 'Pass' for r in rs), ca))
    changed = [r['test_id'] for r in rows if r['changed_vs_previous']]
    lines.append('')
    lines.append('Result changed vs. previously recorded run: %d (%s)' % (len(changed), ', '.join(changed) or 'none'))
    lines.append('')
    lines.append(model.coverage(SPEC, rows))
    return '\n'.join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', help='comma-separated test ids')
    ap.add_argument('--redo', action='store_true')
    ap.add_argument('--score-only', action='store_true')
    ap.add_argument('--suite', default='documents', help='documents (default) or a suite folder')
    ap.add_argument('--ocr', choices=['adobe', 'tesseract'], default='adobe',
                    help='adobe = Adobe Scan on the emulator (default); tesseract = local Tesseract, no emulator')
    a = ap.parse_args()
    global OCR
    OCR = a.ocr
    use_suite(a.suite)
    for d in (PDF_DIR, TXT_DIR, RES_DIR):
        os.makedirs(d, exist_ok=True)

    cases = load_cases()
    if a.only:
        want = set(a.only.split(','))
        cases = [c for c in cases if c['test_id'] in want]

    if not a.score_only:
        # one scan per distinct image (TC-W8b reuses the TC-W4 image)
        todo = []
        for c in cases:
            if c['image'] not in [t['image'] for t in todo]:
                if a.redo or not os.path.exists(text_path(c['stem'])):
                    todo.append(c)
        print('%d image(s) to %s' % (len(todo), 'OCR with Tesseract' if OCR == 'tesseract' else 'scan'))
        if todo and OCR == 'tesseract':
            for i, c in enumerate(todo, 1):
                t0 = time.time()
                n = tesseract_one(os.path.join(SUITE, c['image']), c['stem'])
                print('[%d/%d] %s  ok, %d chars, rotation %s, %.1fs' % (i, len(todo), c['test_id'], n, ORIENT.get(c['stem'], ''), time.time() - t0), flush=True)
        elif todo:
            app = AdobeScan()
            failed = []
            try:
                for i, c in enumerate(todo, 1):
                    t0 = time.time()
                    print('[%d/%d] %s  (%s)' % (i, len(todo), c['test_id'], c['image']), flush=True)
                    try:
                        n = scan_one(app, os.path.join(SUITE, c['image']), c['stem'])
                        print('   ok, %d chars, %.0fs' % (n, time.time() - t0), flush=True)
                    except Exception as e:
                        # Appium's helper on the device can be killed (e.g. by another tool running
                        # "uiautomator dump"): start a fresh Appium session and retry this case once
                        if not any(k in str(e) for k in ('instrumentation process is not running', 'session', 'Session')):
                            failed.append(c['test_id'])
                            print('   FAILED: %s' % e, flush=True)
                            continue
                        print('   Appium session lost - starting a new one and retrying', flush=True)
                        try:
                            app.quit()
                        except Exception:
                            pass
                        try:
                            app = AdobeScan()
                            n = scan_one(app, os.path.join(SUITE, c['image']), c['stem'])
                            print('   ok, %d chars, %.0fs (after reconnect)' % (n, time.time() - t0), flush=True)
                        except Exception as e2:
                            failed.append(c['test_id'])
                            print('   FAILED: %s' % e2, flush=True)
            finally:
                try:
                    app.quit()
                except Exception:
                    pass
            if failed:
                print('scan failures: ' + ', '.join(failed))

    rows = score_all(cases)
    write_csv(rows, os.path.join(RES_DIR, 'results.csv'))
    text = summary(rows)
    open(os.path.join(RES_DIR, 'summary.txt'), 'w').write(text + '\n')
    print()
    for r in rows:
        print('%-14s %-4s %-6s CA %5.1f  exact %s/%s  %s' % (r['test_id'], r['result'], r['severity'], r['target_ca'],
                                                         r['exact_ok'], r['exact_total'], r['notes']))
    print()
    print(text)


if __name__ == '__main__':
    main()

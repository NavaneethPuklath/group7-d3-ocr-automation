# exports scans that already exist in Adobe Scan (no new scan is created):
# finds each document by name on the Adobe Scan home list, Share -> Send a copy -> OCR Receiver,
# and pulls the PDF to documents/adobe_existing/<name>.pdf
#
#   python3 documents/export_existing.py                       (scan1_test, scan_2, scan_3)
#   python3 documents/export_existing.py scan_3
import os, re, subprocess, sys, time
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
ADB = [os.path.expanduser('~/Library/Android/sdk/platform-tools/adb'), '-s', 'emulator-5554']
RECV = 'com.group7.ocrreceiver'
OUT = os.path.join(HERE, 'adobe_existing')
NAMES = ['scan1_test', 'scan_2', 'scan_3']


def adb(*a, binary=False):
    r = subprocess.run(ADB + list(a), capture_output=True, stdin=subprocess.DEVNULL)   # adb shell would eat terminal input
    return r.stdout if binary else r.stdout.decode(errors='replace')


def nodes():
    adb('shell', 'rm', '-f', '/sdcard/ui.xml')          # never read an old dump
    out = adb('shell', 'uiautomator', 'dump', '/sdcard/ui.xml')
    if 'dumped' not in out:
        raise RuntimeError('uiautomator dump failed: ' + out.strip())
    root = ET.fromstring(adb('exec-out', 'cat', '/sdcard/ui.xml'))
    out = []
    for n in root.iter('node'):
        x1, y1, x2, y2 = map(int, re.findall(r'\d+', n.get('bounds')))
        out.append(dict(text=n.get('text', ''), desc=n.get('content-desc', ''), box=(x1, y1, x2, y2)))
    return out


def find(ns, text=None, desc=None):
    return [n for n in ns if (text is None or n['text'] == text) and (desc is None or n['desc'] == desc)]


def tap(n):
    x1, y1, x2, y2 = n['box']
    adb('shell', 'input', 'tap', str((x1 + x2) // 2), str((y1 + y2) // 2))


def wait_for(text=None, desc=None, timeout=15):
    end = time.time() + timeout
    while time.time() < end:
        ns = nodes()
        hit = find(ns, text, desc)
        if hit:
            return hit[0], ns
        for b in ('Skip', 'No, thanks', 'Not now'):
            for n in find(ns, text=b):
                tap(n)
        time.sleep(1)
    return None, None


def home():
    # restart Adobe Scan so it opens on its Home tab with the newest scans at the top
    # (an expanded "Show more scans" list is too long to scroll back up)
    adb('shell', 'am', 'force-stop', 'com.adobe.scan.android')
    time.sleep(1)
    adb('shell', 'monkey', '-p', 'com.adobe.scan.android', '-c', 'android.intent.category.LAUNCHER', '1')
    for _ in range(5):
        hit, ns = wait_for(desc='Scan Options', timeout=4)
        if hit:
            break
        adb('shell', 'input', 'keyevent', 'BACK')
    # the app may reopen on its Files tab; the document cards live on the Home tab
    tabs = [n for n in find(nodes(), text='Home') if n['box'][1] > 2100]
    if tabs:
        tap(tabs[0])
        time.sleep(1.5)
    for _ in range(4):                                   # list back to the top
        adb('shell', 'input', 'swipe', '540', '700', '540', '1900', '250')
    time.sleep(1)


class NotFound(RuntimeError):
    """The document name is not in Adobe Scan (carries the names that are)."""
    def __init__(self, name, available):
        super().__init__('%s not found in Adobe Scan' % name)
        self.name, self.available = name, available


def show_more(ns):
    # the home list shows recent scans only; "Show more scans" at the bottom loads the rest
    more = [n for n in find(ns, text='Show more scans') if n['box'][1] < 2130]
    if more:
        tap(more[0])
        time.sleep(1.5)
        return True
    return False


def list_documents(max_swipes=6, limit=15):
    """Names of the most recent documents on Adobe Scan's Home tab (newest first)."""
    home()
    names, idle = [], 0
    for _ in range(max_swipes):
        ns = nodes()
        added = [n['desc'][:-len(', thumbnail.')] for n in ns
                 if n['desc'].endswith(', thumbnail.') and n['desc'][:-len(', thumbnail.')] not in names]
        names += added
        if len(names) >= limit or find(ns, text='Show more scans'):
            break
        idle = 0 if added else idle + 1
        if idle >= 2:
            break
        adb('shell', 'input', 'swipe', '540', '1700', '540', '900', '400')
        time.sleep(0.8)
    home()
    return names[:limit]


def share_button(name, recent_swipes=8, older_swipes=8):
    """Scroll to the card titled <name> and return its Share icon: first the recent list on Home,
    then (after "Show more scans") a limited number of older scans."""
    expanded, swipes = False, 0
    while swipes < (recent_swipes + (older_swipes if expanded else 0)):
        ns = nodes()
        titles = [n for n in find(ns, text=name) if n['box'][1] < 2050]
        for t in titles:
            y = t['box'][1]
            # card layout: either a big "Share" row next to the title (newest card) or a Share icon below it
            cand = [n for n in ns if (n['desc'] == 'Share' or n['text'] == 'Share')
                    and y - 20 <= n['box'][1] <= y + 420 and n['box'][3] < 2130]
            if cand:
                return cand[0]
        if not expanded and show_more(ns):
            expanded = True
            continue
        adb('shell', 'input', 'swipe', '540', '1700', '540', '1100', '400')
        time.sleep(0.8)
        swipes += 1
    return None


def inbox():
    return set(x for x in adb('shell', 'run-as', RECV, 'ls', 'files/inbox').split() if x.endswith('.pdf'))


def export(name):
    home()
    btn = share_button(name)
    if btn is None:
        raise NotFound(name, list_documents())
    tap(btn)
    send, _ = wait_for(text='Send a copy', timeout=15)
    if send is None:
        raise RuntimeError('share sheet did not open for %s' % name)
    before = inbox()
    tap(send)
    # the Android share sheet names the file: make sure it is the document we asked for
    shown, ns = wait_for(text=name + '.pdf', timeout=15)
    if shown is None:
        names = [n['text'] for n in (nodes() or []) if n['text'].endswith('.pdf')]
        adb('shell', 'input', 'keyevent', 'BACK')
        raise RuntimeError('share sheet shows %s, expected %s.pdf' % (names or 'no file', name))
    recv = None
    for _ in range(6):
        ns = nodes()
        hit = find(ns, text='OCR Receiver')
        if hit:
            recv = hit[0]
            break
        adb('shell', 'input', 'swipe', '540', '2200', '540', '1000', '400')
        time.sleep(1)
    if recv is None:
        raise RuntimeError('OCR Receiver not in the share sheet')
    tap(recv)
    end = time.time() + 90
    while time.time() < end:
        new = inbox() - before
        if new:
            f = sorted(new)[-1]
            data = adb('exec-out', 'run-as', RECV, 'cat', 'files/inbox/' + f, binary=True)
            os.makedirs(OUT, exist_ok=True)
            dest = os.path.join(OUT, name + '.pdf')
            open(dest, 'wb').write(data)
            adb('shell', 'run-as', RECV, 'rm', 'files/inbox/' + f)
            return dest, len(data)
        time.sleep(1)
    raise RuntimeError('no PDF arrived for %s' % name)


if __name__ == '__main__':
    # Appium's UiAutomator server blocks 'uiautomator dump'; stop it (it restarts with the next Appium session)
    adb('shell', 'am', 'force-stop', 'io.appium.uiautomator2.server')
    adb('shell', 'am', 'force-stop', 'io.appium.uiautomator2.server.test')
    for name in sys.argv[1:] or NAMES:
        dest, size = export(name)
        print('%s -> %s (%d bytes)' % (name, os.path.relpath(dest, HERE), size), flush=True)

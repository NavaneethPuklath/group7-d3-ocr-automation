#!/bin/zsh
# dump current emulator screen: clickable/text nodes with bounds + screenshot
A=~/Library/Android/sdk/platform-tools/adb
OUT=${1:-/tmp/scr}
$A exec-out screencap -p > $OUT.png
$A shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1
$A exec-out cat /sdcard/ui.xml > $OUT.xml
python3 -I - "$OUT.xml" <<'PY'
import sys, xml.etree.ElementTree as ET
r = ET.parse(sys.argv[1]).getroot()
for n in r.iter('node'):
    t, d, i = n.get('text',''), n.get('content-desc',''), n.get('resource-id','').split('/')[-1]
    c = n.get('clickable') == 'true'
    if c or t or d:
        print('%-22s %-35s t=%r d=%r id=%s%s' % (n.get('class','').split('.')[-1], n.get('bounds'), t[:40], d[:40], i, ' [tap]' if c else ''))
PY

# helper: shows the buttons on the emulator screen so we know what to tap
# 1. start appium in another terminal
# 2. python3 find_buttons.py
# 3. in the emulator, go to a screen in Adobe Scan by hand, then press Enter here
#    it prints every button (text / desc / id) and saves a screenshot in the screens folder
# 4. repeat for each screen: home, gallery, picked image, save, share
import os
import xml.etree.ElementTree as ET
from appium import webdriver
from appium.options.android import UiAutomator2Options

options = UiAutomator2Options()
options.platform_name = "Android"
options.automation_name = "UiAutomator2"
options.device_name = "emulator-5554"
options.no_reset = True
options.new_command_timeout = 900
driver = webdriver.Remote("http://127.0.0.1:4723", options=options)

os.makedirs("screens", exist_ok=True)
n = 1
while True:
    ans = input("\nOpen the screen you want in the emulator, then press Enter (q = quit): ")
    if ans.strip().lower() == "q":
        break
    root = ET.fromstring(driver.page_source)
    lines = []
    for node in root.iter():
        text = node.get("text", "")
        desc = node.get("content-desc", "")
        rid = node.get("resource-id", "")
        clickable = node.get("clickable") == "true"
        if clickable or text or desc:
            cls = node.get("class", "").split(".")[-1]
            lines.append("%-14s text='%s'  desc='%s'  id='%s'%s" % (cls, text[:40], desc[:40], rid.split("/")[-1], "  [tap]" if clickable else ""))
    name = "screens/screen_%d" % n
    open(name + ".txt", "w").write("\n".join(lines))
    driver.save_screenshot(name + ".png")
    print("\n".join(lines))
    print("\nsaved %s.txt and %s.png" % (name, name))
    n += 1

driver.quit()

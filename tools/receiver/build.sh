#!/bin/zsh
# builds and installs the OCR Receiver helper app (no Gradle needed)
set -e
cd "$(dirname "$0")"
SDK=~/Library/Android/sdk; BT=$SDK/build-tools/36.0.0; JAR=$SDK/platforms/android-37.0/android.jar
rm -rf build && mkdir -p build/classes build/dex
javac -source 11 -target 11 -classpath $JAR -d build/classes src/com/group7/ocrreceiver/*.java
$BT/d8 --lib $JAR --min-api 26 --output build/dex build/classes/com/group7/ocrreceiver/*.class
$BT/aapt2 link -I $JAR --manifest AndroidManifest.xml -o build/base.apk
(cd build/dex && zip -q ../base.apk classes.dex)
$BT/zipalign -f 4 build/base.apk build/aligned.apk
KS=~/.android/debug.keystore
[ -f $KS ] || keytool -genkeypair -keystore $KS -storepass android -keypass android -alias androiddebugkey -keyalg RSA -validity 10000 -dname "CN=Android Debug,O=Android,C=US" >/dev/null 2>&1
$BT/apksigner sign --ks $KS --ks-pass pass:android --out ocr-receiver.apk build/aligned.apk
$SDK/platform-tools/adb install -r ocr-receiver.apk

#!/bin/bash
# install, open, screenshot, and collect any crash
mkdir -p /tmp/out
adb install -r -g /tmp/alerts.apk > /tmp/out/install.txt 2>&1
adb logcat -c
adb shell am start -n com.angroup.anai.alerts/.MainActivity
sleep 12
adb exec-out screencap -p > /tmp/out/screen.png
adb shell input swipe 500 1500 500 300 300; sleep 2
adb exec-out screencap -p > /tmp/out/screen2.png
# test the voice path (must not crash)
adb shell input swipe 500 1600 500 200 200; adb shell input swipe 500 1600 500 200 200; adb shell input swipe 500 1600 500 200 200; sleep 1
adb exec-out screencap -p > /tmp/out/screen3.png
# run the background worker once (no accounts: must not crash)
adb shell cmd jobscheduler run -f com.angroup.anai.alerts 0 >/dev/null 2>&1 || true
sleep 8
adb logcat -d -b crash > /tmp/out/crash.txt 2>&1
adb logcat -d | grep -iE "anai|AndroidRuntime|FATAL" | tail -200 > /tmp/out/logcat.txt
adb shell pidof com.angroup.anai.alerts > /tmp/out/pid.txt 2>&1 || echo "not running" > /tmp/out/pid.txt
exit 0

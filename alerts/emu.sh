#!/bin/bash
mkdir -p /tmp/out
P=com.angroup.anai.alerts
adb install -r -g /tmp/alerts.apk > /tmp/out/install.txt 2>&1
adb logcat -c
adb shell am start -n $P/.MainActivity --ez anai_demo true
sleep 12
adb exec-out screencap -p > /tmp/out/screen.png
W=$(adb shell wm size | grep -o '[0-9]*x[0-9]*' | tail -1); SW=${W%x*}; SH=${W#*x}; echo "$W" > /tmp/out/size.txt
adb shell input swipe $((SW/2)) $((SH*7/10)) $((SW/2)) $((SH*2/10)) 300; sleep 2; adb exec-out screencap -p > /tmp/out/screen_scrolled.png
adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1; adb pull /sdcard/ui.xml /tmp/out/ui.xml >/dev/null 2>&1
adb shell input touchscreen swipe $((SW/2)) $((SH*6/10)) $((SW/2)) $((SH*1/10)) 600; sleep 2; adb exec-out screencap -p > /tmp/out/screen_scrolled2.png
adb shell dumpsys gfxinfo com.angroup.anai.alerts | grep -E 'Total frames|Janky|percentile' > /tmp/out/gfx.txt
adb shell am force-stop $P; sleep 1
adb shell am start -n $P/.MainActivity --es anai_tab settings
sleep 25
adb shell am force-stop $P; sleep 1
adb shell am start -n $P/.MainActivity --es anai_tab settings
sleep 6
adb exec-out screencap -p > /tmp/out/screen2.png
adb shell input swipe $((SW/2)) $((SH*7/10)) $((SW/2)) $((SH*2/10)) 300; sleep 2
adb exec-out screencap -p > /tmp/out/screen3.png
adb shell cmd jobscheduler run -f $P 0 >/dev/null 2>&1 || true
sleep 6
adb logcat -d -b crash > /tmp/out/crash.txt 2>&1
adb logcat -d | grep -iE "anai|AndroidRuntime|FATAL" | tail -200 > /tmp/out/logcat.txt
adb shell pidof $P > /tmp/out/pid.txt 2>&1 || echo "not running" > /tmp/out/pid.txt
exit 0

#!/bin/bash
mkdir -p /tmp/out
adb install -r /tmp/test.apk > /tmp/out/install.txt 2>&1
PKG=com.angroup.anai.mobile
adb logcat -c
adb shell monkey -p $PKG -c android.intent.category.LAUNCHER 1
for t in 20 45 90; do sleep 25; adb exec-out screencap -p > /tmp/out/shot_$t.png; adb shell pidof $PKG > /tmp/out/pid_$t.txt || echo "NOT RUNNING" > /tmp/out/pid_$t.txt; done
# tap Allow on the permission dialog if shown, then wait more
adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1; adb pull /sdcard/ui.xml /tmp/out/ui.xml >/dev/null 2>&1
adb shell input tap 540 1300; sleep 20
adb exec-out screencap -p > /tmp/out/shot_after.png
adb shell pidof $PKG > /tmp/out/pid_after.txt || echo "NOT RUNNING" > /tmp/out/pid_after.txt
adb logcat -d -v time | grep -iE "AndroidRuntime|FATAL|DEBUG  |libc|crash|python|flutter|flet|jnius|$PKG|notif" | grep -viE "token|password|apikey" | tail -n 600 > /tmp/out/logcat.txt
echo done

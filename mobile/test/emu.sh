#!/bin/bash
mkdir -p /tmp/out
for v in old new; do
  adb install -r /tmp/$v.apk > /tmp/out/${v}_install.txt 2>&1
  PKG=$(adb shell pm list packages -3 | sed 's/package://' | tr -d '\r' | grep -iE "angroup|anai|an_ai" | head -1)
  echo "$PKG" > /tmp/out/${v}_pkg.txt
  adb logcat -c
  adb shell monkey -p $PKG -c android.intent.category.LAUNCHER 1 >/dev/null 2>&1
  for t in 15 40; do sleep 25; adb exec-out screencap -p > /tmp/out/${v}_shot_$t.png; (adb shell pidof $PKG || echo "NOT RUNNING") > /tmp/out/${v}_pid_$t.txt; done
  # tap Allow on the Android notification permission dialog if shown
  adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1; adb pull /sdcard/ui.xml /tmp/out/${v}_ui.xml >/dev/null 2>&1
  B=$(grep -o 'text="Allow"[^>]*bounds="\[[0-9]*,[0-9]*\]\[[0-9]*,[0-9]*\]"' /tmp/out/${v}_ui.xml | grep -o '\[[0-9]*,[0-9]*\]\[[0-9]*,[0-9]*\]' | head -1)
  if [ -n "$B" ]; then X=$(echo $B | sed -E 's/\[([0-9]+),([0-9]+)\]\[([0-9]+),([0-9]+)\]/\1 \3/' | awk '{print int(($1+$2)/2)}'); Y=$(echo $B | sed -E 's/\[([0-9]+),([0-9]+)\]\[([0-9]+),([0-9]+)\]/\2 \4/' | awk '{print int(($1+$2)/2)}'); adb shell input tap $X $Y; echo "tapped Allow $X $Y" > /tmp/out/${v}_allow.txt; fi
  sleep 25
  adb exec-out screencap -p > /tmp/out/${v}_shot_after.png
  (adb shell pidof $PKG || echo "NOT RUNNING") > /tmp/out/${v}_pid_after.txt
  adb shell dumpsys notification --noredact 2>/dev/null | grep -iE "an_ai|A.N AI" | head -20 > /tmp/out/${v}_notif.txt
  adb logcat -d -v time > /tmp/all.txt
  PID=$(cat /tmp/out/${v}_pid_15.txt)
  grep -iE "FATAL|AndroidRuntime|DEBUG   |libc  |tombstone|SIGSEGV|SIGABRT|Traceback|python|flutter|flet|jnius|has died|$PKG" /tmp/all.txt | grep -viE "token|password|apikey|velour" | tail -n 400 > /tmp/out/${v}_logcat.txt
  adb uninstall $PKG >/dev/null 2>&1
done
echo done

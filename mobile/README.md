# A.N AI — mobile app (Android)

Python + Flet. Every page fits any phone (checked at 320, 360 and 393 px wide).

* **Install / update:** open `mobile/apk/` on the phone and download the `arm64` APK (most phones). Use the `arm32` APK only on very old phones.
  After that the app updates itself: it checks `mobile/latest.json` when it opens and every 6 hours and shows **Update**.
* **Sign in:** Settings → the same central account as the A.N AI web version. The database keys are read after sign-in; none are inside this app or this repository.
* **Mail every minute:** the app reads what the A.N AI desktop app has synced (bank alerts, BPCL mails) every minute and pops up new transactions at the top right. Optional: a Gmail App Password in Settings lets the phone read the mails itself.
* **Build:** any change under `mobile/app/` builds signed APKs with GitHub Actions (`.github/workflows/mobile-apk.yml`).
  The signing key lives only in the repository secrets `ANAI_KEYSTORE_B64` and `ANAI_KEYSTORE_PASSWORD` — keep the same key, or phones cannot update.

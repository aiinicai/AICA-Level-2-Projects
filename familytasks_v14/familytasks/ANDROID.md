# Android app (APK) with PWABuilder

The APK is a thin wrapper around your hosted https:// address. Host the server first (HOSTING.md).

1. Open https://www.pwabuilder.com and enter your address. It should show the manifest and service worker as OK (both are included).
2. Tap **Package for stores > Android**. Choose **Other Android** (APK, not Play Store).
3. Package ID e.g. `com.yourfamily.tasks`; keep "Notifications" on. Let PWABuilder create a new signing key. **Download and keep the zip and the signing key safely.**
4. The zip contains the `.apk` and a `assetlinks.json`-style SHA-256 fingerprint. Put the content of assetlinks.json into the server variable `ASSETLINKS_JSON` and redeploy. This removes the browser address bar inside the app.
5. Send the APK to each phone (WhatsApp/Drive), open it, allow "Install unknown apps" when asked.
6. Open the app, allow notifications, then tap the bell > "Test reminder".

Notes: updates to the website show in the app automatically; you only rebuild the APK to change its name or icon. iPhone has no APK: use Safari > Share > Add to Home Screen.

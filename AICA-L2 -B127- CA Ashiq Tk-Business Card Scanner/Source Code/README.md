# CardScan Android App

CardScan scans business cards, extracts contact details, stores contacts locally, and exports the directory to an Excel-compatible CSV file.

## Features

- OCR scanning with ML Kit
- Captures all distinct phone numbers found on a card
- Multiple phone numbers can be reviewed and edited on separate lines
- Adds all phone numbers to the native Android Contacts editor
- Local Room database for saved contacts
- Search, sorting, and contact details
- CSV export compatible with Microsoft Excel
- Export filters for company, designation, and city/address

## Open in Android Studio

1. Open this directory in Android Studio.
2. Allow Android Studio to install the requested Android SDK components.
3. Create a `.env` file only if you add API keys or other secrets. Never commit `.env`.
4. Run the `app` configuration on an Android device or emulator.

## Build from the command line

```bash
gradle :app:assembleDebug
```

The debug APK is written to `app/build/outputs/apk/debug/app-debug.apk`.

## Optimized release build

The release configuration is optimized to reduce APK size:

- R8 code shrinking is enabled.
- Resource shrinking is enabled.
- The APK is configured for `arm64-v8a` devices.
- ML Kit OCR uses the unbundled Play Services dependency, so the OCR model is downloaded on first use instead of being packaged in the APK.

Build it with a release signing key configured through:

```bash
KEYSTORE_PATH=/path/to/upload-key.jks \
STORE_PASSWORD=your-store-password \
KEY_PASSWORD=your-key-password \
gradle :app:assembleRelease
```

The release APK is written to `app/build/outputs/apk/release/app-release.apk`.

The optimized release is intended for current 64-bit Android phones. The first OCR scan may require an internet connection so Google Play Services can download the OCR model.

## GitHub safety

Do not commit `.env`, `*.jks`, `*.keystore`, `build/`, `.gradle/`, or generated APKs. The included `.env.example` contains only placeholders.

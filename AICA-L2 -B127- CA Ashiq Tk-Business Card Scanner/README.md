# CardScan

CardScan is a native Android application that converts physical business cards into organized digital contacts. It uses the phone camera or a gallery image to recognize text from a card, identify contact fields, let the user review the results, and save the contact locally.

The app is designed for professionals, students, sales teams, recruiters, event attendees, and anyone who receives multiple business cards and wants to avoid manually typing contact details.

## App Description

CardScan combines camera capture, optical character recognition, contact-field parsing, local database storage, duplicate detection, Android Contacts integration, and spreadsheet export in one workflow.

A user can scan a card, review the extracted name, phone numbers, email address, designation, company, website, and business address, correct any errors, and save the contact. The saved directory can then be searched, sorted, edited, deleted, exported, or added to the phone’s native Contacts application.

## Features

### Business-card scanning

- Capture a card with the device camera.
- Select an existing card image from the gallery.
- Process the image with Google ML Kit text recognition.

### Contact information extraction

CardScan attempts to identify:

- Full name
- All distinct phone numbers listed on the card
- Email address
- Designation or job title
- Company name
- Company website
- Business address

Multiple phone numbers are stored as separate lines so mobile, office, direct, WhatsApp, and other numbers are not silently discarded.

### Review and correction

OCR results are displayed in an editable review screen before saving. Users can correct incorrectly recognized text, verify uncertain fields, retake the scan, or enter a contact manually.

### Contact management

- Store contacts locally with Room and SQLite.
- Search by name, company, designation, phone number, email, website, or address.
- Sort by newest, name, or company.
- Open a detailed contact view.
- Edit or delete saved contacts.
- Detect possible duplicates using normalized phone numbers and email addresses.

### Phone Contacts integration

A saved or reviewed contact can be opened in the Android Contacts editor. All detected phone numbers are included, with the first number used as the primary number and the remaining numbers added as additional entries.

### Excel-compatible export

The contacts directory can be exported as a UTF-8 CSV file that opens in Microsoft Excel, Google Sheets, LibreOffice, and similar spreadsheet applications.

The export contains:

- Name
- Phone numbers
- Email
- Designation
- Company
- Website
- Address
- Creation information

Export filters are available for:

- Company
- Designation
- City or address

The user chooses the destination file through the Android file picker.

## Technology Stack

- **Language:** Kotlin
- **Platform:** Android
- **UI:** Jetpack Compose and Material 3
- **Camera:** CameraX
- **OCR:** Google ML Kit Text Recognition
- **Database:** Room over SQLite
- **Architecture:** Compose UI, ViewModel, repository, DAO, and utility layers
- **Build system:** Gradle with Kotlin DSL
- **Export format:** UTF-8 CSV compatible with Excel

## Installation

### Install the APK directly

1. Download the CardScan APK.
2. On the Android device, allow installation from the source used to download the APK if Android requests permission.
3. Open the APK and select **Install**.
4. Launch **CardScan** after installation.
5. Grant camera permission when scanning a card.

The optimized release is intended for modern 64-bit Android devices. If installing a debug APK, Android may display a warning because it is intended for testing rather than public distribution.

### Open and build the source in Android Studio

1. Download or clone the project.
2. Open the project folder in Android Studio.
3. Allow Android Studio to install or configure the requested Android SDK components.
4. Wait for Gradle synchronization to finish.
5. Connect an Android device or start an emulator.
6. Select the `app` run configuration.
7. Click **Run**.

The project requires Android API 36. The minimum supported Android version is API 24, which corresponds to Android 7.0.

### Build from the command line

From the project root, run:

```bash
gradle :app:assembleDebug
```

The debug APK is generated at:

```text
app/build/outputs/apk/debug/app-debug.apk
```

For a release build, configure a signing key through environment variables:

```bash
KEYSTORE_PATH=/path/to/upload-key.jks \
STORE_PASSWORD=your-store-password \
KEY_PASSWORD=your-key-password \
gradle :app:assembleRelease
```

The release APK is generated at:

```text
app/build/outputs/apk/release/app-release.apk
```

Never commit a real keystore, password, or `.env` file to GitHub.

## How to Use the App

### Scan and save a business card

1. Open CardScan.
2. Tap the scan option.
3. Capture the business card, or choose an image from the gallery.
4. Wait while the OCR engine processes the image.
5. Review the detected fields.
6. Check every phone number, especially when the card contains mobile and office numbers.
7. Correct any inaccurate fields.
8. Tap **Save Contact**.
9. If a possible duplicate is detected, choose whether to update the existing contact or save a separate contact.

### Add a contact to the phone

1. Open a saved contact or use the review screen.
2. Tap **Add to Phone Contacts**.
3. Review the Android Contacts editor.
4. Confirm the contact in the phone’s Contacts application.

### Search and manage contacts

1. Open the contacts directory.
2. Enter a name, company, designation, phone number, email, website, or address in the search field.
3. Use the sort options to order contacts by newest, name, or company.
4. Tap a contact to open its details.
5. Use the edit or delete actions as needed.

### Export contacts to Excel

1. Open the contacts directory.
2. Open the overflow menu.
3. Select **Export contacts to Excel**.
4. Leave all filters blank to export every saved contact, or enter a company, designation, or city/address filter.
5. Tap **Export CSV for Excel**.
6. Choose a folder and filename in the Android file picker.
7. Open the resulting CSV file in Excel or another spreadsheet application.

### Manual contact entry

1. Open the contacts directory.
2. Choose **Add manually**.
3. Enter the available contact information.
4. Save the contact.

## APK Size Optimization

The release configuration includes several size optimizations:

- R8 code shrinking removes unused code.
- Resource shrinking removes unused resources.
- The APK is configured for `arm64-v8a` devices instead of bundling every CPU architecture.
- The unbundled Google Play Services ML Kit dependency downloads the OCR model on first use rather than packaging the full model inside the APK.

The first scan may require an internet connection so Google Play Services can download the OCR model. The arm64-only configuration is intended for current 64-bit Android phones.

## Limitations

- OCR accuracy depends on image quality, lighting, focus, card layout, font style, and text contrast.
- Blurry, damaged, rotated, very dark, or highly stylized cards may produce incomplete or incorrect results.
- OCR results must be reviewed by the user before saving.
- City filtering currently searches the complete saved address rather than using a separate structured city field.
- CSV is Excel-compatible but is not a full XLSX workbook. It does not provide workbook formatting, formulas, charts, or multiple worksheets.
- The optimized APK targets `arm64-v8a`; older 32-bit-only devices may require a separate build configuration.
- The unbundled OCR model may require an internet connection during first use.
- Contacts are stored locally in the app database. Cloud synchronization and automatic backup are not included in the current version.
- The app does not guarantee perfect duplicate detection when phone numbers or email addresses are missing or recognized incorrectly.

## Future Improvements

Possible future enhancements include:

- Separate city, country, postal-code, and street-address fields.
- True XLSX export with formatting and multiple worksheets.
- Batch scanning of multiple cards.
- Support for additional languages and regional phone formats.
- Improved image enhancement and automatic cropping.
- Optional encrypted cloud backup and synchronization.
- Contact groups and CRM integration.
- More advanced duplicate merging.

## GitHub Safety

Do not commit the following files:

- `.env`
- `*.jks`
- `*.keystore`
- `build/`
- `.gradle/`
- Generated APKs or AABs

The included `.env.example` contains placeholders only.

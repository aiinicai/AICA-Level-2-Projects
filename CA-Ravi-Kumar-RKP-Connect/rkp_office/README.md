# RKP Desk (Office backoffice)

Flutter app for the office staff of R K Poddar & Associates. Runs as a web app (Firebase Hosting) and as an Android APK, from one code base.

## Main screens
- Home: KPI cards, overdue requests (48 hours), quick links
- Requests: inbox of client requests with WhatsApp / call / email / assign / status actions
- Approvals: staff replies wait for Admin approval; on approval the client gets an email or WhatsApp
- Clients (practice management): Details, Services, Recurring Services (by FY), Tasks, Documents, Renewals, Notes
- Link requests: approve a client's request to link their app account with their client record
- Settings: users and roles (Admin, Manager, Staff, Articled Assistant), request limits, import of existing clients
- Tools: all client-app calculators plus a document scanner

## Run
```bash
flutter pub get
flutter run -d chrome     # web
flutter build web
flutter test
```
Fill your own Firebase values in `lib/firebase_options.dart` before running.

/// App-wide constants. Owner-supplied values are marked TODO(owner).
class AppConfig {
  AppConfig._();

  static const appName = 'RKP Connect';
  static const firmName = 'R K Poddar & Associates';
  static const firmSubtitle = 'Chartered Accountants';
  static const tagline = 'Smart Solutions | Strong Compliance';
  static const appVersion = '1.0.23';

  static const websiteUrl = 'https://www.rkpoddar.com';
  static const websiteLabel = 'www.rkpoddar.com';

  /// Client Portal (opened in the in-app WebView). Spec section 7, #17.
  static const clientPortalUrl = 'https://client.rkpoddar.com/me/login';

  /// Only these hosts may load inside the portal WebView. Everything else
  /// opens in the system browser.
  static const portalAllowedHosts = {'client.rkpoddar.com'};

  /// Google review link (Leave Feedback).
  static const feedbackUrl = 'https://g.page/r/CVUSnLLysAciEBM/review';

  /// Office phone (E.164, used for the dialer) and how it is shown.
  static const officePhone = '+917277315403';
  static const officePhoneLabel = '+91 72773 15403';
  static const officeEmail = 'office.rkpoddar@gmail.com';

  /// WhatsApp chat with the office (country code + number, digits only).
  static const officeWhatsApp = '917277315403';

  /// Latest Updates come from this Google Sheet ("RKP Connect - Latest
  /// Updates" in the office Google Drive, shared as "Anyone with the link:
  /// Viewer"). Edit the sheet; the app shows changes on next open.
  static const updatesSheetId = '1mdi1YrGbF8m3KO8fDsscIJT7ArLkGQf8sggg1iLaaEY';

  /// Due dates (with extended dates) come from this Google Sheet ("RKP
  /// Connect - Due Dates"), shared the same way. Empty = bundled dates only.
  static const dueDatesSheetId = '1ohB-MHR_GmOHI_P1x5F6PqFKlyes4WbpePAsxXtHkxk';

  /// How To guides (steps + video links) come from this Google Sheet
  /// ("RKP Connect - How To"), shared the same way.
  static const howToSheetId = '1pVof2ihAlCZDJ7ImwbRNYCI9mWunzBiVDgk7SR8VjsI';

  /// Link sent by "Share App". Owner's rule (29 Nov 2026): no link until the
  /// app is live on the Play Store. When it is live, set this to
  /// 'https://play.google.com/store/apps/details?id=com.rkp.connect'.
  static const shareAppUrl = '';

  static const incomeTaxSlabsUrl = 'https://www.incometax.gov.in/iec/foportal/help/individual-business-profession';
  static const incomeTaxDownloadsUrl = 'https://www.incometax.gov.in/iec/foportal/downloads';
  static const incomeTaxPortalUrl = 'https://www.incometax.gov.in/iec/foportal/';

  /// Firestore collection for service requests. Spec 10.1: keep this name
  /// now; `service_requests` is the future rename. Used from Phase 2.
  static const requestsCollection = 'client_queries';
}

class PrefKeys {
  PrefKeys._();
  static const welcomeShown = 'welcomeShown';
  static const lastUserState = 'lastUserState';
}

/// RKP Desk (back office for RKP Connect) constants.
class AppConfig {
  AppConfig._();

  static const appName = 'RKP Desk';
  static const firmName = 'R K Poddar & Associates';
  static const firmSubtitle = 'Chartered Accountants';
  static const appVersion = '1.0.44';
  static const tagline = 'Smart Solutions | Strong Compliance';
  static const websiteLabel = 'www.rkpoddar.com';
  static const officeEmail = 'office.rkpoddar@gmail.com';

  /// Always Admin in RKP Desk (Ravi's rule; the office script enforces it too).
  static const adminEmails = ['admin@example.com', officeEmail];
  static const replyAuthor = 'R K Poddar & Associates';
}

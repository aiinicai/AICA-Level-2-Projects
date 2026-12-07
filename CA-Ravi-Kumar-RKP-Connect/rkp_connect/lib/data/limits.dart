/// Request limits (Ravi, 29 Nov 2026). Two tiers: normal (new user) and
/// existing client (marked by the office in RKP Desk). The office can change
/// the numbers in `app_settings/limits`; Firestore and Storage rules enforce
/// the same numbers, so these checks only give a friendly message early.
class TierLimits {
  const TierLimits({
    required this.perDay,
    required this.perMonth,
    required this.files,
    required this.fileMB,
    required this.requestMB,
    required this.totalMB,
  });

  final int perDay;
  final int perMonth;
  final int files;
  final int fileMB;
  final int requestMB;
  final int totalMB;

  static const normal = TierLimits(perDay: 3, perMonth: 10, files: 5, fileMB: 5, requestMB: 20, totalMB: 50);
  static const existing = TierLimits(perDay: 10, perMonth: 60, files: 10, fileMB: 10, requestMB: 50, totalMB: 200);

  int get fileBytes => fileMB * mb;
  int get requestBytes => requestMB * mb;
  int get totalBytes => totalMB * mb;

  static const mb = 1024 * 1024;

  factory TierLimits.from(Object? m, TierLimits def) {
    if (m is! Map) return def;
    int v(String k, int d) => (m[k] as num?)?.toInt() ?? d;
    return TierLimits(
      perDay: v('perDay', def.perDay),
      perMonth: v('perMonth', def.perMonth),
      files: v('files', def.files),
      fileMB: v('fileMB', def.fileMB),
      requestMB: v('requestMB', def.requestMB),
      totalMB: v('totalMB', def.totalMB),
    );
  }
}

/// India day number and month key, the same way the rules compute them.
int istDayKey(DateTime now) => (now.toUtc().millisecondsSinceEpoch + 19800000) ~/ 86400000;
int istMonthKey(DateTime now) {
  final t = now.toUtc().add(const Duration(hours: 5, minutes: 30));
  return t.year * 100 + t.month;
}

/// What this client may still send.
class LimitStatus {
  const LimitStatus({required this.existingClient, required this.limits, this.dayCount = 0, this.monthCount = 0, this.totalBytes = 0});

  final bool existingClient;
  final TierLimits limits;
  final int dayCount;
  final int monthCount;
  final int totalBytes;

  static const unknown = LimitStatus(existingClient: false, limits: TierLimits.normal);

  bool get dayFull => dayCount >= limits.perDay;
  bool get monthFull => monthCount >= limits.perMonth;
  int get bytesLeft => (limits.totalBytes - totalBytes).clamp(0, limits.totalBytes);
}

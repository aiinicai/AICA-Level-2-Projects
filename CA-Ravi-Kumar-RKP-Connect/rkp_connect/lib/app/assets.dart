/// Where this package's data files are. RKP Desk uses the client app's
/// tools as a package, so there the files sit under `packages/rkp_connect/`.
class AppAssets {
  AppAssets._();

  /// Set once by RKP Desk at start: `AppAssets.prefix = 'packages/rkp_connect/'`.
  static String prefix = '';

  static String data(String name) => '${prefix}assets/data/$name';
}

/// Settings for when RKP Desk shows these tools to office staff.
class SharedTools {
  SharedTools._();

  /// Due date reminder switch (client phone notifications). Off in RKP Desk.
  static bool showReminders = true;

  /// True inside RKP Desk: hide client-only actions that would open the
  /// client app's screens (request form, OTP sign in, client portal,
  /// "WhatsApp the office").
  static bool officeMode = false;
}

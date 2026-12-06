import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

/// Brand colours. Exact values from the product spec (section 2). Do not change.
class AppColors {
  AppColors._();
  static const surfaceBg = Color(0xFFFFFDFC);
  static const surfaceCard = Color(0xFFFFFFFF);
  static const brandBlue = Color(0xFF0D4B8F);
  static const brandBlueSoft = Color(0xFFEAF2FB);
  static const brandGreen = Color(0xFF148547);
  static const brandGreenSoft = Color(0xFFEAF6EE);
  static const brandOrange = Color(0xFFFF7A14);
  static const brandOrangeSoft = Color(0xFFFFF0E2);
  static const textPrimary = Color(0xFF182649);
  static const textSecondary = Color(0xFF5F6D87);
  static const textCaption = Color(0xFF74819A);
  static const cardStroke = Color(0xFFF1F3F6);

  /// Only for warnings (Overdue).
  static const alertRed = Color(0xFFD33A2C);
  static const alertRedSoft = Color(0xFFFDECEA);

  /// Darker end of the hero gradient (same blue family).
  static const brandBlueDeep = Color(0xFF0A3A70);
  static const brandBlueBright = Color(0xFF1560B0);

  /// Dark green of "R K PODDAR & ASSOCIATES" in the logo (splash screen).
  /// Used for the firm name and "RKP" everywhere.
  static const firmGreen = Color(0xFF0B5A2A);

  /// Navy of "CA INDIA" / "(CHARTERED ACCOUNTANTS)" in the logo.
  /// Used for "Chartered Accountants" and "CONNECT" everywhere.
  static const firmBlue = Color(0xFF0A3C78);

  static const heroGradient = LinearGradient(
    begin: Alignment.topLeft,
    end: Alignment.bottomRight,
    colors: [brandBlueBright, brandBlue, brandBlueDeep],
  );
}

/// Accent used by icon tiles and chips.
enum Accent { blue, green, orange, red }

extension AccentColors on Accent {
  Color get color => switch (this) {
    Accent.blue => AppColors.brandBlue,
    Accent.green => AppColors.brandGreen,
    Accent.orange => AppColors.brandOrange,
    Accent.red => AppColors.alertRed,
  };
  Color get soft => switch (this) {
    Accent.blue => AppColors.brandBlueSoft,
    Accent.green => AppColors.brandGreenSoft,
    Accent.orange => AppColors.brandOrangeSoft,
    Accent.red => AppColors.alertRedSoft,
  };
}

Accent accentFromName(String? name) => switch (name) {
  'green' => Accent.green,
  'orange' => Accent.orange,
  _ => Accent.blue,
};

/// Brand font. Used ONLY for the RKP CONNECT wordmark and selected hero
/// headings. Drop `bankgothic.ttf` into `assets/fonts/` and uncomment the
/// `fonts:` block in pubspec.yaml. Until then Flutter falls back to the
/// default sans-serif automatically.
/// Hindi (Devanagari) text uses the phone's Noto Sans Devanagari.
const kFontFallback = ['NotoSansDevanagari', 'Noto Sans Devanagari'];

const String kBrandFont = 'BankGothic';

/// Carlito Bold (OFL, Calibri-compatible): "(Chartered Accountants)" only.
const String kSubtitleFont = 'Carlito';

const SystemUiOverlayStyle kLightSystemUi = SystemUiOverlayStyle(
  statusBarColor: Colors.transparent,
  statusBarIconBrightness: Brightness.dark,
  statusBarBrightness: Brightness.light,
  systemNavigationBarColor: AppColors.surfaceCard,
  systemNavigationBarIconBrightness: Brightness.dark,
  systemNavigationBarDividerColor: AppColors.cardStroke,
);

ThemeData buildAppTheme() {
  const scheme = ColorScheme(
    brightness: Brightness.light,
    primary: AppColors.brandBlue,
    onPrimary: Colors.white,
    primaryContainer: AppColors.brandBlueSoft,
    onPrimaryContainer: AppColors.brandBlue,
    secondary: AppColors.brandGreen,
    onSecondary: Colors.white,
    secondaryContainer: AppColors.brandGreenSoft,
    onSecondaryContainer: AppColors.brandGreen,
    tertiary: AppColors.brandOrange,
    onTertiary: Colors.white,
    tertiaryContainer: AppColors.brandOrangeSoft,
    onTertiaryContainer: AppColors.brandOrange,
    error: Color(0xFFC62828),
    onError: Colors.white,
    surface: AppColors.surfaceBg,
    onSurface: AppColors.textPrimary,
    onSurfaceVariant: AppColors.textSecondary,
    outline: Color(0xFFDDE3EC),
    outlineVariant: AppColors.cardStroke,
    surfaceContainerLowest: AppColors.surfaceCard,
    surfaceContainerLow: AppColors.surfaceCard,
    surfaceContainer: AppColors.surfaceCard,
    surfaceContainerHigh: AppColors.surfaceCard,
    surfaceContainerHighest: AppColors.brandBlueSoft,
  );

  final base = ThemeData(useMaterial3: true, colorScheme: scheme, fontFamily: 'Roboto', fontFamilyFallback: kFontFallback);
  final text = base.textTheme.apply(bodyColor: AppColors.textPrimary, displayColor: AppColors.textPrimary);

  return base.copyWith(
    scaffoldBackgroundColor: AppColors.surfaceBg,
    textTheme: text.copyWith(
      titleLarge: text.titleLarge?.copyWith(fontSize: 20, fontWeight: FontWeight.w700),
      titleMedium: text.titleMedium?.copyWith(fontSize: 16, fontWeight: FontWeight.w600),
      titleSmall: text.titleSmall?.copyWith(fontSize: 14, fontWeight: FontWeight.w600),
      bodyMedium: text.bodyMedium?.copyWith(fontSize: 14, color: AppColors.textSecondary),
      bodySmall: text.bodySmall?.copyWith(fontSize: 12, color: AppColors.textCaption),
    ),
    appBarTheme: const AppBarTheme(
      backgroundColor: AppColors.surfaceBg,
      surfaceTintColor: Colors.transparent,
      foregroundColor: AppColors.textPrimary,
      elevation: 0,
      scrolledUnderElevation: 0.5,
      centerTitle: false,
      systemOverlayStyle: kLightSystemUi,
      titleTextStyle: TextStyle(
        fontFamily: 'Roboto',
        fontFamilyFallback: kFontFallback,
        fontSize: 18,
        fontWeight: FontWeight.w600,
        color: AppColors.textPrimary,
      ),
    ),
    cardTheme: CardThemeData(
      color: AppColors.surfaceCard,
      surfaceTintColor: Colors.transparent,
      elevation: 0,
      margin: EdgeInsets.zero,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(16),
        side: const BorderSide(color: AppColors.cardStroke),
      ),
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        backgroundColor: AppColors.brandBlue,
        foregroundColor: Colors.white,
        minimumSize: const Size.fromHeight(50),
        textStyle: const TextStyle(fontFamily: 'Roboto', fontFamilyFallback: kFontFallback, fontSize: 15, fontWeight: FontWeight.w600),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
      ),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        foregroundColor: AppColors.brandBlue,
        minimumSize: const Size.fromHeight(50),
        side: const BorderSide(color: AppColors.brandBlue, width: 1.2),
        textStyle: const TextStyle(fontFamily: 'Roboto', fontFamilyFallback: kFontFallback, fontSize: 15, fontWeight: FontWeight.w600),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
      ),
    ),
    textButtonTheme: TextButtonThemeData(
      style: TextButton.styleFrom(
        foregroundColor: AppColors.brandBlue,
        textStyle: const TextStyle(fontFamily: 'Roboto', fontFamilyFallback: kFontFallback, fontSize: 13, fontWeight: FontWeight.w600),
      ),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: AppColors.surfaceCard,
      contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 14),
      hintStyle: const TextStyle(color: AppColors.textCaption, fontSize: 14),
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(12),
        borderSide: const BorderSide(color: Color(0xFFDDE3EC)),
      ),
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(12),
        borderSide: const BorderSide(color: Color(0xFFDDE3EC)),
      ),
      focusedBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(12),
        borderSide: const BorderSide(color: AppColors.brandBlue, width: 1.4),
      ),
    ),
    navigationBarTheme: NavigationBarThemeData(
      backgroundColor: AppColors.surfaceCard,
      surfaceTintColor: Colors.transparent,
      indicatorColor: AppColors.brandBlueSoft,
      height: 66,
      elevation: 0,
      labelTextStyle: WidgetStateProperty.resolveWith(
        (s) => TextStyle(
          fontSize: 12,
          fontWeight: s.contains(WidgetState.selected) ? FontWeight.w600 : FontWeight.w500,
          color: s.contains(WidgetState.selected) ? AppColors.brandBlue : AppColors.textCaption,
        ),
      ),
      iconTheme: WidgetStateProperty.resolveWith(
        (s) => IconThemeData(size: 24, color: s.contains(WidgetState.selected) ? AppColors.brandBlue : AppColors.textCaption),
      ),
    ),
    dividerTheme: const DividerThemeData(color: AppColors.cardStroke, thickness: 1, space: 1),
    snackBarTheme: const SnackBarThemeData(behavior: SnackBarBehavior.floating),
    bottomSheetTheme: const BottomSheetThemeData(
      backgroundColor: AppColors.surfaceCard,
      surfaceTintColor: Colors.transparent,
      showDragHandle: true,
    ),
  );
}

import 'package:material_ui/material_ui.dart';

import '../app/config.dart';
import '../app/theme.dart';
import '../app/lang.dart';

/// "RKP CONNECT" wordmark in Bank Gothic (assets/fonts/bankgothic.ttf).
/// Brand rule (user, 29 Nov 2026): firm name and "RKP Connect" in Bank
/// Gothic (firm name and "RKP" logo green, "CONNECT" logo navy);
/// "(Chartered Accountants)" in Carlito Bold, logo navy.
class Wordmark extends StatelessWidget {
  const Wordmark({super.key, this.size = 26});

  /// Height of the "RKP" letters in logical pixels.
  final double size;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      label: 'RKP Connect',
      child: ExcludeSemantics(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.center,
          children: [
            Text(
              tr('RKP'),
              textScaler: TextScaler.noScaling,
              style: TextStyle(
                fontFamily: kBrandFont,
                fontSize: size,
                height: 1.0,
                fontWeight: FontWeight.w800,
                letterSpacing: size * 0.06,
                color: AppColors.firmGreen,
              ),
            ),
            SizedBox(height: size * 0.12),
            Text(
              tr('CONNECT'),
              textScaler: TextScaler.noScaling,
              style: TextStyle(
                fontFamily: kBrandFont,
                fontSize: size * 0.38,
                height: 1.0,
                fontWeight: FontWeight.w700,
                letterSpacing: size * 0.09,
                color: AppColors.firmBlue,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// "R K Poddar & Associates" on one line, in the splash/logo font and green.
class FirmName extends StatelessWidget {
  const FirmName({super.key, this.size = 22, this.align = Alignment.center});
  final double size;
  final AlignmentGeometry align;

  @override
  Widget build(BuildContext context) => FittedBox(
    fit: BoxFit.scaleDown,
    alignment: align,
    child: Text(
      AppConfig.firmName,
      maxLines: 1,
      softWrap: false,
      textScaler: TextScaler.noScaling,
      style: TextStyle(fontFamily: kBrandFont, fontSize: size, height: 1.15, fontWeight: FontWeight.w700, color: AppColors.firmGreen),
    ),
  );
}

/// "(Chartered Accountants)" in Carlito Bold and logo navy, one line, with
/// brackets as in the logo.
class FirmSubtitle extends StatelessWidget {
  const FirmSubtitle({super.key, this.size = 13, this.align = Alignment.center});
  final double size;
  final AlignmentGeometry align;

  @override
  Widget build(BuildContext context) => FittedBox(
    fit: BoxFit.scaleDown,
    alignment: align,
    child: Text(
      '(${AppConfig.firmSubtitle})',
      maxLines: 1,
      softWrap: false,
      textScaler: TextScaler.noScaling,
      style: TextStyle(fontFamily: kSubtitleFont, fontSize: size, height: 1.15, fontWeight: FontWeight.w700, color: AppColors.firmBlue),
    ),
  );
}

/// Firm name with "Chartered Accountants" under it (both in brand style).
class FirmSignature extends StatelessWidget {
  const FirmSignature({super.key, this.size = 18, this.align = Alignment.center, this.logo = 0});
  final double size;
  final AlignmentGeometry align;

  /// Logo size in front of the text; 0 hides it.
  final double logo;

  @override
  Widget build(BuildContext context) {
    final left = align == Alignment.centerLeft;
    final text = Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: left ? CrossAxisAlignment.start : CrossAxisAlignment.center,
      children: [
        FirmName(size: size, align: align),
        SizedBox(height: size * 0.3),
        FirmSubtitle(size: size * 0.85, align: align),
      ],
    );
    if (logo <= 0) return text;
    return Row(
      children: [
        AppLogo(size: logo),
        SizedBox(width: logo * 0.2),
        Expanded(child: text),
      ],
    );
  }
}

/// Text in which "R K Poddar & Associates" and "RKP Connect" are drawn in
/// the brand style, inside an ordinary sentence.
class BrandText extends StatelessWidget {
  const BrandText(this.text, {super.key, required this.style, this.textAlign});
  final String text;
  final TextStyle style;
  final TextAlign? textAlign;

  static final _re = RegExp(r'R K Poddar & Associates|RKP Connect');

  @override
  Widget build(BuildContext context) {
    final spans = <InlineSpan>[];
    var i = 0;
    for (final m in _re.allMatches(text)) {
      if (m.start > i) spans.add(TextSpan(text: text.substring(i, m.start)));
      final brand = TextStyle(fontFamily: kBrandFont, fontWeight: FontWeight.w700, fontSize: (style.fontSize ?? 14) * 0.95);
      if (m.group(0) == 'RKP Connect') {
        spans.add(
          TextSpan(
            text: 'RKP ',
            style: brand.copyWith(color: AppColors.firmGreen),
          ),
        );
        spans.add(
          TextSpan(
            text: 'Connect',
            style: brand.copyWith(color: AppColors.firmBlue),
          ),
        );
      } else {
        spans.add(
          TextSpan(
            text: m.group(0),
            style: brand.copyWith(color: AppColors.firmGreen),
          ),
        );
      }
      i = m.end;
    }
    if (i < text.length) spans.add(TextSpan(text: text.substring(i)));
    return Text.rich(
      TextSpan(style: style, children: spans),
      textAlign: textAlign,
    );
  }
}

/// App logo (image 1 from the brief), bundled as assets/images/logo.png.
class AppLogo extends StatelessWidget {
  const AppLogo({super.key, this.size = 160});
  final double size;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: size,
      height: size,
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(size * 0.22),
        boxShadow: [BoxShadow(color: AppColors.brandBlue.withValues(alpha: 0.10), blurRadius: size * 0.18, offset: Offset(0, size * 0.06))],
      ),
      child: ClipRRect(
        borderRadius: BorderRadius.circular(size * 0.22),
        child: Image.asset('assets/images/logo.png', fit: BoxFit.cover, semanticLabel: 'R K Poddar & Associates logo'),
      ),
    );
  }
}

/// Green and orange tricolour arcs used in splash corners.
class TricolorCorners extends StatelessWidget {
  const TricolorCorners({super.key});

  @override
  Widget build(BuildContext context) => const IgnorePointer(
    child: CustomPaint(painter: _CornerPainter(), size: Size.infinite),
  );
}

class _CornerPainter extends CustomPainter {
  const _CornerPainter();

  @override
  void paint(Canvas canvas, Size size) {
    final r = size.shortestSide * 0.30;
    Paint arc(Color c) => Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = r * 0.07
      ..strokeCap = StrokeCap.round
      ..color = c;
    // Top-left green arc and bottom-right orange arc, like the app icon.
    canvas.drawArc(Rect.fromCircle(center: Offset.zero, radius: r), 0.08, 1.41, false, arc(AppColors.brandGreen));
    canvas.drawArc(
      Rect.fromCircle(center: Offset.zero, radius: r * 0.78),
      0.12,
      1.33,
      false,
      arc(AppColors.brandGreen.withValues(alpha: 0.35)),
    );
    final br = Offset(size.width, size.height);
    canvas.drawArc(Rect.fromCircle(center: br, radius: r), 3.22, 1.41, false, arc(AppColors.brandOrange));
    canvas.drawArc(Rect.fromCircle(center: br, radius: r * 0.78), 3.26, 1.33, false, arc(AppColors.brandOrange.withValues(alpha: 0.35)));
  }

  @override
  bool shouldRepaint(covariant CustomPainter oldDelegate) => false;
}

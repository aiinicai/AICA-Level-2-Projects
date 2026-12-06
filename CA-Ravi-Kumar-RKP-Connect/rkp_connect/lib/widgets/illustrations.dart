import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';

import '../app/theme.dart';

/// Vector illustration: document with a bar chart and a shield check.
/// [onDark] renders the variant used on the blue hero.
class DocumentShieldIllustration extends StatelessWidget {
  const DocumentShieldIllustration({super.key, this.size = 110, this.onDark = true});
  final double size;
  final bool onDark;

  @override
  Widget build(BuildContext context) => SizedBox(
    width: size,
    height: size,
    child: CustomPaint(painter: _DocShieldPainter(onDark)),
  );
}

class _DocShieldPainter extends CustomPainter {
  _DocShieldPainter(this.onDark);
  final bool onDark;

  @override
  void paint(Canvas canvas, Size s) {
    final w = s.width;
    final h = s.height;

    // Soft base ellipse.
    canvas.drawOval(
      Rect.fromCenter(center: Offset(w * 0.5, h * 0.93), width: w * 0.85, height: h * 0.10),
      Paint()..color = (onDark ? Colors.white : AppColors.brandBlue).withValues(alpha: onDark ? 0.12 : 0.08),
    );

    // Back sheet.
    final back = RRect.fromRectAndRadius(Rect.fromLTWH(w * 0.30, h * 0.06, w * 0.46, h * 0.56), Radius.circular(w * 0.05));
    canvas.drawRRect(back, Paint()..color = onDark ? const Color(0xFFD7E6F8) : AppColors.brandBlueSoft);
    final linePaint = Paint()
      ..color = AppColors.brandBlue.withValues(alpha: 0.75)
      ..strokeWidth = w * 0.025
      ..strokeCap = StrokeCap.round;
    for (var i = 0; i < 3; i++) {
      final y = h * (0.14 + i * 0.07);
      canvas.drawLine(Offset(w * 0.46, y), Offset(w * 0.68, y), linePaint);
    }

    // Front document.
    final doc = RRect.fromRectAndRadius(Rect.fromLTWH(w * 0.10, h * 0.20, w * 0.50, h * 0.66), Radius.circular(w * 0.05));
    canvas.drawRRect(doc.shift(Offset(0, h * 0.015)), Paint()..color = Colors.black.withValues(alpha: 0.10));
    canvas.drawRRect(doc, Paint()..color = Colors.white);
    canvas.drawRRect(
      doc,
      Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = w * 0.02
        ..color = AppColors.brandBlue,
    );
    final grey = Paint()
      ..color = const Color(0xFFB8C6DA)
      ..strokeWidth = w * 0.022
      ..strokeCap = StrokeCap.round;
    canvas.drawLine(Offset(w * 0.18, h * 0.31), Offset(w * 0.48, h * 0.31), grey);
    canvas.drawLine(Offset(w * 0.18, h * 0.38), Offset(w * 0.42, h * 0.38), grey);

    // Bar chart.
    final barW = w * 0.065;
    final baseY = h * 0.76;
    final bars = [(0.18, 0.12, AppColors.brandBlue), (0.28, 0.22, AppColors.brandBlue), (0.38, 0.16, AppColors.brandOrange)];
    for (final b in bars) {
      canvas.drawRRect(
        RRect.fromRectAndRadius(Rect.fromLTWH(w * b.$1, baseY - h * b.$2, barW, h * b.$2), Radius.circular(barW * 0.25)),
        Paint()..color = b.$3,
      );
    }

    // Shield with check.
    final cx = w * 0.70;
    final top = h * 0.40;
    final sw = w * 0.30;
    final sh = h * 0.40;
    final shield = Path()
      ..moveTo(cx, top)
      ..lineTo(cx + sw / 2, top + sh * 0.16)
      ..lineTo(cx + sw / 2, top + sh * 0.48)
      ..quadraticBezierTo(cx + sw / 2, top + sh * 0.86, cx, top + sh)
      ..quadraticBezierTo(cx - sw / 2, top + sh * 0.86, cx - sw / 2, top + sh * 0.48)
      ..lineTo(cx - sw / 2, top + sh * 0.16)
      ..close();
    canvas.drawPath(shield.shift(Offset(0, h * 0.015)), Paint()..color = Colors.black.withValues(alpha: 0.12));
    canvas.drawPath(shield, Paint()..color = AppColors.brandGreen);
    final check = Path()
      ..moveTo(cx - sw * 0.20, top + sh * 0.50)
      ..lineTo(cx - sw * 0.03, top + sh * 0.66)
      ..lineTo(cx + sw * 0.22, top + sh * 0.36);
    canvas.drawPath(
      check,
      Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = w * 0.04
        ..strokeCap = StrokeCap.round
        ..strokeJoin = StrokeJoin.round
        ..color = Colors.white,
    );
  }

  @override
  bool shouldRepaint(covariant _DocShieldPainter old) => old.onDark != onDark;
}

/// Decorative translucent circles for the hero background.
class HeroBackdrop extends StatelessWidget {
  const HeroBackdrop({super.key});
  @override
  Widget build(BuildContext context) => const IgnorePointer(
    child: CustomPaint(painter: _BackdropPainter(), size: Size.infinite),
  );
}

class _BackdropPainter extends CustomPainter {
  const _BackdropPainter();
  @override
  void paint(Canvas canvas, Size s) {
    final p = Paint()..color = Colors.white.withValues(alpha: 0.06);
    canvas.drawCircle(Offset(s.width * 0.95, s.height * 0.05), s.height * 0.75, p);
    canvas.drawCircle(Offset(s.width * 0.80, s.height * 1.15), s.height * 0.45, p);
    final arc = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1
      ..color = Colors.white.withValues(alpha: 0.10);
    canvas.drawArc(
      Rect.fromCircle(center: Offset(s.width * 0.1, s.height * 1.2), radius: s.height * 0.8),
      -math.pi / 2,
      math.pi / 2,
      false,
      arc,
    );
  }

  @override
  bool shouldRepaint(covariant CustomPainter oldDelegate) => false;
}

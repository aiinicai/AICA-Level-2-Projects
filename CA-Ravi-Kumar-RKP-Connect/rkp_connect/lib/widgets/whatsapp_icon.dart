import 'package:material_ui/material_ui.dart';

import '../app/lang.dart';
import '../app/theme.dart';

const kWhatsAppGreen = Color(0xFF25D366);
const kWhatsAppDark = Color(0xFF128C7E);

/// WhatsApp-style badge: green circle with a white chat bubble (with a
/// tail) and a handset inside, so it reads as "chat", not "call".
class WhatsAppIcon extends StatelessWidget {
  const WhatsAppIcon({super.key, this.size = 22, this.onGreen = false});
  final double size;

  /// Draw only the white bubble (for use on a green button).
  final bool onGreen;

  @override
  Widget build(BuildContext context) => SizedBox(
    width: size,
    height: size,
    child: CustomPaint(painter: _WaPainter(onGreen)),
  );
}

class _WaPainter extends CustomPainter {
  _WaPainter(this.onGreen);
  final bool onGreen;

  @override
  void paint(Canvas canvas, Size s) {
    final w = s.width;
    final c = Offset(w / 2, w / 2);
    if (!onGreen) canvas.drawCircle(c, w / 2, Paint()..color = kWhatsAppGreen);
    final white = Paint()
      ..color = Colors.white
      ..style = PaintingStyle.stroke
      ..strokeWidth = w * 0.075
      ..strokeJoin = StrokeJoin.round
      ..strokeCap = StrokeCap.round;
    final r = w * (onGreen ? 0.40 : 0.29);
    // Bubble: circle open at the lower-left, closed by a small tail.
    final bubble = Path()
      ..addArc(Rect.fromCircle(center: c, radius: r), 2.45, 5.5)
      ..lineTo(c.dx - r * 1.12, c.dy + r * 1.12)
      ..close();
    canvas.drawPath(bubble, white);
    // Handset.
    final hs = r * 1.05;
    canvas.save();
    canvas.translate(c.dx, c.dy);
    canvas.rotate(-0.15);
    final phone = Path()
      ..moveTo(-hs * 0.48, -hs * 0.40)
      ..quadraticBezierTo(-hs * 0.55, hs * 0.05, -hs * 0.05, hs * 0.45)
      ..quadraticBezierTo(hs * 0.30, hs * 0.62, hs * 0.48, hs * 0.38)
      ..lineTo(hs * 0.22, hs * 0.14)
      ..lineTo(hs * 0.05, hs * 0.26)
      ..quadraticBezierTo(-hs * 0.18, hs * 0.10, -hs * 0.26, -hs * 0.04)
      ..lineTo(-hs * 0.14, -hs * 0.22)
      ..close();
    canvas.drawPath(phone, Paint()..color = Colors.white);
    canvas.restore();
  }

  @override
  bool shouldRepaint(_WaPainter old) => old.onGreen != onGreen;
}

/// "Chat on WhatsApp" card for dashboards.
class WhatsAppCard extends StatelessWidget {
  const WhatsAppCard({super.key, required this.onTap});
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Material(
      color: const Color(0xFFE9F9EF),
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(16),
        side: BorderSide(color: kWhatsAppGreen.withValues(alpha: 0.35)),
      ),
      child: InkWell(
        borderRadius: BorderRadius.circular(16),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.fromLTRB(14, 12, 10, 12),
          child: Row(
            children: [
              const WhatsAppIcon(size: 40),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      tr('Chat on WhatsApp'),
                      style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w700, color: kWhatsAppDark),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      tr('Questions? Message our office directly.'),
                      style: const TextStyle(fontSize: 12.5, height: 1.3, color: AppColors.textSecondary),
                    ),
                  ],
                ),
              ),
              const Icon(Icons.chevron_right, color: kWhatsAppDark),
            ],
          ),
        ),
      ),
    );
  }
}

import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../app/theme.dart';

/// Small message card at the top centre that goes away by itself, like
/// Practive ("Status updated", "Task verified"). Used instead of snack bars.
class Toaster {
  Toaster(this._overlay);
  final OverlayState? _overlay;

  static Toaster of(BuildContext context) => Toaster(Overlay.maybeOf(context, rootOverlay: true));

  static final _live = <OverlayEntry>[];

  void show(String message, {bool? error}) {
    final overlay = _overlay;
    if (overlay == null || !overlay.mounted) return;
    final bad = error ?? _looksBad(message);
    late final OverlayEntry entry;
    void remove() {
      if (_live.remove(entry)) {
        entry.remove();
        for (final e in _live) {
          e.markNeedsBuild();
        }
      }
    }

    entry = OverlayEntry(
      builder: (context) {
        final i = _live.indexOf(entry);
        return Positioned(
          top: 12 + (i < 0 ? 0 : i) * 62.0,
          left: 0,
          right: 0,
          child: Center(
            child: _ToastCard(message: message, error: bad, onClose: remove),
          ),
        );
      },
    );
    _live.add(entry);
    while (_live.length > 3) {
      _live.first.remove();
      _live.removeAt(0);
    }
    overlay.insert(entry);
    Timer(Duration(milliseconds: bad ? 4500 : 2600), remove);
  }

  static bool _looksBad(String m) {
    final s = m.toLowerCase();
    return s.startsWith('could not') || s.contains('failed') || s.contains('error') || s.startsWith('please ');
  }
}

void showToast(BuildContext context, String message, {bool? error}) => Toaster.of(context).show(message, error: error);

class _ToastCard extends StatelessWidget {
  const _ToastCard({required this.message, required this.error, required this.onClose});
  final String message;
  final bool error;
  final VoidCallback onClose;

  @override
  Widget build(BuildContext context) => TweenAnimationBuilder<double>(
    tween: Tween(begin: 0, end: 1),
    duration: const Duration(milliseconds: 180),
    builder: (context, v, child) => Opacity(
      opacity: v,
      child: Transform.translate(offset: Offset(0, -10 * (1 - v)), child: child),
    ),
    child: Material(
      color: Colors.white,
      elevation: 6,
      shadowColor: Colors.black26,
      borderRadius: BorderRadius.circular(8),
      child: ConstrainedBox(
        constraints: const BoxConstraints(minWidth: 260, maxWidth: 420),
        child: Padding(
          padding: const EdgeInsets.fromLTRB(14, 10, 6, 10),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(error ? Icons.error : Icons.check_circle, size: 20, color: error ? AppColors.alertRed : const Color(0xFF2E9E5B)),
              const SizedBox(width: 10),
              Flexible(
                child: Text(message, style: const TextStyle(fontSize: 13.5, color: AppColors.textPrimary)),
              ),
              const SizedBox(width: 6),
              InkWell(
                onTap: onClose,
                borderRadius: BorderRadius.circular(12),
                child: const Padding(
                  padding: EdgeInsets.all(4),
                  child: Icon(Icons.close, size: 16, color: AppColors.textCaption),
                ),
              ),
            ],
          ),
        ),
      ),
    ),
  );
}

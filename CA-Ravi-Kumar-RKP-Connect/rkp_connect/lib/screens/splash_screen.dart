import 'package:material_ui/material_ui.dart';

import '../app/config.dart';
import '../app/prefs.dart';
import '../app/theme.dart';
import '../widgets/brand.dart';
import 'shell.dart';
import 'welcome_screen.dart';
import '../app/lang.dart';

/// Spec 5.1: 2-3 s animated logo + tagline, then route.
class SplashScreen extends StatefulWidget {
  const SplashScreen({super.key});
  @override
  State<SplashScreen> createState() => _SplashScreenState();
}

class _SplashScreenState extends State<SplashScreen> with SingleTickerProviderStateMixin {
  late final AnimationController _c = AnimationController(vsync: this, duration: const Duration(milliseconds: 1900))..forward();

  /// Logo: spins in (about 1.25 turns) while growing, then settles upright
  /// with a small overshoot.
  late final Animation<double> _logo = CurvedAnimation(
    parent: _c,
    curve: const Interval(0, 0.7, curve: Curves.easeOutBack),
  );
  late final Animation<double> _fade = CurvedAnimation(
    parent: _c,
    curve: const Interval(0, 0.25, curve: Curves.easeOut),
  );
  late final Animation<double> _text = CurvedAnimation(
    parent: _c,
    curve: const Interval(0.6, 1, curve: Curves.easeOut),
  );

  @override
  void initState() {
    super.initState();
    _route();
  }

  Future<void> _route() async {
    final results = await Future.wait([AppPrefs.welcomeShown(), Future.delayed(const Duration(milliseconds: 2700))]);
    if (!mounted) return;
    final welcomeShown = results[0] as bool;
    // Phase 2+: pick the dashboard from the Firebase session state.
    final next = welcomeShown ? const AppShell() : const WelcomeScreen();
    Navigator.of(context).pushReplacement(
      PageRouteBuilder(
        transitionDuration: const Duration(milliseconds: 450),
        pageBuilder: (_, _, _) => next,
        transitionsBuilder: (_, a, _, child) => FadeTransition(opacity: a, child: child),
      ),
    );
  }

  @override
  void dispose() {
    _c.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final w = MediaQuery.sizeOf(context).width;
    final logoSize = (w * 0.46).clamp(140.0, 210.0);
    return Scaffold(
      backgroundColor: AppColors.surfaceBg,
      body: Stack(
        children: [
          const Positioned.fill(child: TricolorCorners()),
          SizedBox.expand(
            child: SafeArea(
              child: Column(
                children: [
                  const Spacer(flex: 3),
                  FadeTransition(
                    opacity: _fade,
                    child: AnimatedBuilder(
                      animation: _logo,
                      builder: (_, child) => Transform.rotate(
                        angle: (1 - _logo.value) * -2.5 * 3.14159265,
                        child: Transform.scale(scale: 0.35 + 0.65 * _logo.value, child: child),
                      ),
                      child: AppLogo(size: logoSize),
                    ),
                  ),
                  const SizedBox(height: 28),
                  FadeTransition(
                    opacity: _text,
                    child: SlideTransition(
                      position: Tween(begin: const Offset(0, 0.25), end: Offset.zero).animate(_text),
                      child: Column(
                        children: [
                          const Wordmark(size: 40),
                          const SizedBox(height: 14),
                          Text.rich(
                            TextSpan(
                              style: const TextStyle(fontSize: 14, color: AppColors.textSecondary, letterSpacing: 0.2),
                              children: [
                                TextSpan(text: tr('Smart Solutions ')),
                                const TextSpan(
                                  text: '|',
                                  style: TextStyle(color: AppColors.brandOrange, fontWeight: FontWeight.w700),
                                ),
                                TextSpan(text: tr(' Strong Compliance')),
                              ],
                            ),
                            semanticsLabel: AppConfig.tagline,
                          ),
                        ],
                      ),
                    ),
                  ),
                  const Spacer(flex: 3),
                  _Dots(controller: _c),
                  const SizedBox(height: 28),
                  const Text(AppConfig.websiteLabel, style: TextStyle(fontSize: 12, color: AppColors.textCaption)),
                  const SizedBox(height: 20),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _Dots extends StatefulWidget {
  const _Dots({required this.controller});
  final AnimationController controller;
  @override
  State<_Dots> createState() => _DotsState();
}

class _DotsState extends State<_Dots> with SingleTickerProviderStateMixin {
  late final AnimationController _p = AnimationController(vsync: this, duration: const Duration(milliseconds: 900))..repeat();

  @override
  void dispose() {
    _p.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    const colors = [AppColors.brandBlue, AppColors.brandGreen, AppColors.brandOrange];
    return AnimatedBuilder(
      animation: _p,
      builder: (_, _) => Row(
        mainAxisSize: MainAxisSize.min,
        children: List.generate(3, (i) {
          final active = (_p.value * 3).floor() == i;
          return AnimatedContainer(
            duration: const Duration(milliseconds: 200),
            margin: const EdgeInsets.symmetric(horizontal: 4),
            width: 8,
            height: 8,
            decoration: BoxDecoration(
              shape: BoxShape.circle,
              color: colors[i].withValues(alpha: active ? 1 : 0.35),
            ),
          );
        }),
      ),
    );
  }
}

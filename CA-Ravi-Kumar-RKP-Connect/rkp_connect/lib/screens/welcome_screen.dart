import 'package:material_ui/material_ui.dart';

import '../app/config.dart';
import '../app/links.dart';
import '../app/prefs.dart';
import '../app/theme.dart';
import '../widgets/brand.dart';
import '../widgets/illustrations.dart';
import 'portal_webview_screen.dart';
import 'shell.dart';
import '../app/lang.dart';
import '../widgets/lang_switch.dart';

/// Spec 5.2: first launch only.
class WelcomeScreen extends StatelessWidget {
  const WelcomeScreen({super.key});

  Future<void> _continue(BuildContext context, {bool openSignIn = false}) async {
    await AppPrefs.markWelcomeShown();
    if (!context.mounted) return;
    final nav = Navigator.of(context);
    nav.pushReplacement(MaterialPageRoute(builder: (_) => const AppShell()));
    if (openSignIn) {
      nav.push(MaterialPageRoute(builder: (_) => const PortalWebViewScreen(title: 'Existing Client Sign In')));
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: LayoutBuilder(
          builder: (context, c) => SingleChildScrollView(
            child: ConstrainedBox(
              constraints: BoxConstraints(minHeight: c.maxHeight),
              child: IntrinsicHeight(
                child: Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 24),
                  child: Column(
                    children: [
                      const SizedBox(height: 12),
                      const Align(alignment: Alignment.centerRight, child: LanguageToggle()),
                      const SizedBox(height: 4),
                      const Wordmark(size: 30),
                      const Spacer(),
                      const SizedBox(height: 24),
                      Container(
                        width: 190,
                        height: 170,
                        alignment: Alignment.center,
                        child: const DocumentShieldIllustration(size: 170, onDark: false),
                      ),
                      const SizedBox(height: 24),
                      Text(tr('Welcome to'), style: TextStyle(fontSize: 15, color: AppColors.textSecondary)),
                      const SizedBox(height: 4),
                      const FirmName(size: 24),
                      const SizedBox(height: 4),
                      const FirmSubtitle(size: 17),
                      const SizedBox(height: 16),
                      Text(
                        tr('Access services, manage compliance needs, and stay updated in one place.'),
                        textAlign: TextAlign.center,
                        style: TextStyle(fontSize: 14, height: 1.5, color: AppColors.textSecondary),
                      ),
                      const Spacer(),
                      const SizedBox(height: 28),
                      FilledButton(onPressed: () => _continue(context), child: Text(tr('Continue to Dashboard'))),
                      const SizedBox(height: 12),
                      OutlinedButton.icon(
                        onPressed: () => _continue(context, openSignIn: true),
                        icon: const Icon(Icons.verified_user_outlined, size: 20),
                        label: Text(tr('Existing Client Sign In')),
                      ),
                      const SizedBox(height: 10),
                      Wrap(
                        alignment: WrapAlignment.center,
                        children: [
                          TextButton.icon(
                            onPressed: () => openWebsite(context),
                            icon: const Icon(Icons.language, size: 16),
                            label: const Text(AppConfig.websiteLabel),
                          ),
                          TextButton.icon(
                            onPressed: () => openFeedback(context),
                            icon: const Icon(Icons.star_border, size: 16, color: AppColors.brandOrange),
                            label: Text(tr('Leave Feedback')),
                          ),
                        ],
                      ),
                      const SizedBox(height: 8),
                    ],
                  ),
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

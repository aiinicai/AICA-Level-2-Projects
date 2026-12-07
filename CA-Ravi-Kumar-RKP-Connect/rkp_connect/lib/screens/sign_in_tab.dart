import 'package:material_ui/material_ui.dart';

import '../app/theme.dart';
import '../widgets/brand.dart';
import '../widgets/common.dart';
import 'portal_webview_screen.dart';
import 'shell.dart';
import '../app/lang.dart';
import '../backend/session.dart';
import 'account/otp_screen.dart';

/// Public "Sign In" tab. Phase 1: Existing Client Sign In opens the
/// Client Portal login in the in-app WebView. Phase 2 adds mobile OTP here.
class SignInTab extends StatelessWidget {
  const SignInTab({super.key});

  void _openPortal(BuildContext context) =>
      Navigator.of(context).push(MaterialPageRoute(builder: (_) => const PortalWebViewScreen(title: 'Existing Client Sign In')));

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.only(bottom: 24),
      children: [
        const TabTitle('Sign In'),
        if (Session.instance.available) ...[
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16),
            child: AppCard(
              padding: const EdgeInsets.all(20),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const IconTile(icon: Icons.phone_android, accent: Accent.orange, size: 52),
                  const SizedBox(height: 14),
                  Text(
                    tr('Sign in with mobile or Google'),
                    style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700, color: AppColors.textPrimary),
                  ),
                  const SizedBox(height: 6),
                  Text(
                    tr('Verify your mobile with an OTP to send requests, track replies and get notifications.'),
                    style: const TextStyle(fontSize: 14, height: 1.5, color: AppColors.textSecondary),
                  ),
                  const SizedBox(height: 18),
                  FilledButton(onPressed: () => ensureSignedIn(context), child: Text(tr('Continue with OTP'))),
                  const SizedBox(height: 10),
                  GoogleButton(
                    onPressed: () =>
                        Navigator.of(context).push<bool>(MaterialPageRoute(builder: (_) => const OtpScreen(startWithGoogle: true))),
                  ),
                  const SizedBox(height: 8),
                  Text(
                    tr('With Google, mobile OTP is needed only the first time.'),
                    style: const TextStyle(fontSize: 12.5, height: 1.4, color: AppColors.textCaption),
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 14),
        ],
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: 16),
          child: AppCard(
            padding: const EdgeInsets.all(20),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const IconTile(icon: Icons.verified_user_outlined, accent: Accent.blue, size: 52),
                const SizedBox(height: 14),
                Text(
                  tr('Existing Client Sign In'),
                  style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700, color: AppColors.textPrimary),
                ),
                const SizedBox(height: 6),
                BrandText(
                  tr(
                    'Already a client of R K Poddar & Associates? Sign in to the Client Portal to see your documents, invoices and compliance updates.',
                  ),
                  style: TextStyle(fontSize: 14, height: 1.5, color: AppColors.textSecondary),
                ),
                const SizedBox(height: 18),
                (Session.instance.available ? OutlinedButton.new : FilledButton.new)(
                  onPressed: () => _openPortal(context),
                  child: Text(tr('Continue to Client Portal')),
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 14),
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: 16),
          child: AppCard(
            color: AppColors.brandBlueSoft,
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  tr('New here?'),
                  style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700, color: AppColors.brandBlue),
                ),
                const SizedBox(height: 6),
                Text(
                  tr('You can browse every service and use all the tools without signing in.'),
                  style: TextStyle(fontSize: 13.5, height: 1.5, color: AppColors.textSecondary),
                ),
                const SizedBox(height: 12),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    ActionChip(
                      avatar: const Icon(Icons.business_center_outlined, size: 18, color: AppColors.brandBlue),
                      label: Text(tr('Services & Support')),
                      onPressed: () => ShellScope.maybeOf(context)?.goTo(PublicTab.services),
                    ),
                    ActionChip(
                      avatar: const Icon(Icons.handyman_outlined, size: 18, color: AppColors.brandBlue),
                      label: Text(tr('Tools')),
                      onPressed: () => ShellScope.maybeOf(context)?.goTo(PublicTab.resources),
                    ),
                  ],
                ),
              ],
            ),
          ),
        ),
        const FooterLinks(),
      ],
    );
  }
}

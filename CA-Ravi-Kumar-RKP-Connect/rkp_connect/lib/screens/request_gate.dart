import 'package:material_ui/material_ui.dart';

import '../app/links.dart';
import '../app/theme.dart';
import '../data/account_models.dart';
import '../data/models.dart';
import '../widgets/common.dart';
import 'portal_webview_screen.dart';
import '../app/lang.dart';
import '../app/assets.dart';
import '../widgets/whatsapp_icon.dart';
import '../backend/session.dart';
import 'account/otp_screen.dart';
import 'account/request_form_screen.dart';

/// Entry point for every "Request Assistance" / "Request" tap.
///
/// Spec 6.4: a guest must verify their mobile (OTP) first, then land on the
/// form with [service] preselected. Without Firebase (no config) the old
/// sheet with WhatsApp / Contact Office is shown instead.
Future<void> startRequestAssistance(BuildContext context, {ServiceItem? service, List<PickedAttachment> files = const []}) async {
  // RKP Desk never opens the client app's request / sign-in screens.
  if (SharedTools.officeMode) return;
  if (Session.instance.available) {
    final ok = await ensureSignedIn(
      context,
      reason: 'Verify your mobile number to send a request. We will send a one-time password (OTP) by SMS.',
    );
    if (ok && context.mounted) {
      await Navigator.of(context).push(
        MaterialPageRoute(
          builder: (_) => RequestFormScreen(service: service, initialFiles: files),
        ),
      );
    }
    return;
  }
  if (!context.mounted) return;
  return showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    builder: (ctx) => SafeArea(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 16),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const IconTile(icon: Icons.edit_note, accent: Accent.orange, size: 48),
            const SizedBox(height: 14),
            Text(
              tr('Request Assistance'),
              style: TextStyle(fontSize: 20, fontWeight: FontWeight.w700, color: AppColors.textPrimary),
            ),
            const SizedBox(height: 8),
            Text(
              service == null
                  ? tr(
                      'You will soon be able to verify your mobile number and send a request right here, then track replies from our team.',
                    )
                  : l10n(
                      'You will soon be able to verify your mobile number and send a request for ${service.title} right here, then track replies from our team.',
                      'जल्द ही आप यहीं अपना मोबाइल नंबर वेरिफाई करके ${service.title} के लिए अनुरोध भेज पाएंगे, और हमारी टीम के जवाब भी यहीं देख पाएंगे।',
                    ),
              style: const TextStyle(fontSize: 14, height: 1.5, color: AppColors.textSecondary),
            ),
            const SizedBox(height: 6),
            Text(
              tr('Until then, please reach the office directly.'),
              style: TextStyle(fontSize: 14, height: 1.5, color: AppColors.textSecondary),
            ),
            const SizedBox(height: 20),
            FilledButton.icon(
              onPressed: () {
                Navigator.pop(ctx);
                openWhatsApp(context, topic: service?.title);
              },
              style: FilledButton.styleFrom(backgroundColor: kWhatsAppDark),
              icon: const WhatsAppIcon(size: 22, onGreen: true),
              label: Text(tr('Chat on WhatsApp')),
            ),
            const SizedBox(height: 10),
            OutlinedButton.icon(
              onPressed: () {
                Navigator.pop(ctx);
                showContactOffice(context);
              },
              icon: const Icon(Icons.call_outlined, size: 20),
              label: Text(tr('Contact Office')),
            ),
            const SizedBox(height: 10),
            OutlinedButton.icon(
              onPressed: () {
                Navigator.pop(ctx);
                Navigator.of(context).push(MaterialPageRoute(builder: (_) => const PortalWebViewScreen(title: 'Existing Client Sign In')));
              },
              icon: const Icon(Icons.verified_user_outlined, size: 20),
              label: Text(tr('Existing Client Sign In')),
            ),
          ],
        ),
      ),
    ),
  );
}

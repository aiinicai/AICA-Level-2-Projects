import 'package:material_ui/material_ui.dart';
import 'package:share_plus/share_plus.dart';
import 'package:url_launcher/url_launcher.dart';

import '../widgets/whatsapp_icon.dart';
import 'config.dart';
import 'lang.dart';

/// Opens [url] in the system browser / external app. Shows a snackbar when
/// the link is not configured yet or cannot be opened.
Future<void> openExternal(BuildContext context, String url, {String? missingLabel, String? failMessage}) async {
  final messenger = ScaffoldMessenger.maybeOf(context);
  if (url.trim().isEmpty) {
    messenger?.showSnackBar(SnackBar(content: Text(l10n('${missingLabel ?? 'This link'} will be added soon.', 'यह जल्द जोड़ा जाएगा।'))));
    return;
  }
  var ok = false;
  try {
    ok = await launchUrl(Uri.parse(url), mode: LaunchMode.externalApplication);
  } catch (_) {}
  if (!ok) {
    messenger?.showSnackBar(SnackBar(content: Text(tr(failMessage ?? 'Could not open the link.'))));
  }
}

Future<void> openWebsite(BuildContext context) => openExternal(context, AppConfig.websiteUrl);

Future<void> openFeedback(BuildContext context) => openExternal(context, AppConfig.feedbackUrl, missingLabel: 'The feedback link');

/// Opens a WhatsApp chat with the office. [topic] (e.g. a service name)
/// pre-fills the first message.
Future<void> openWhatsApp(BuildContext context, {String? topic}) {
  final text = topic == null
      ? l10n('Hello R K Poddar & Associates, I need some help.', 'नमस्ते R K Poddar & Associates, मुझे कुछ मदद चाहिए।')
      : l10n('Hello R K Poddar & Associates, I need help with $topic.', 'नमस्ते R K Poddar & Associates, मुझे $topic में मदद चाहिए।');
  final url = 'https://wa.me/${AppConfig.officeWhatsApp}?text=${Uri.encodeComponent(text)}';
  return openExternal(context, url, failMessage: 'Could not open WhatsApp.');
}

/// System share sheet with a short message and the app link.
Future<void> shareApp(BuildContext context) async {
  final link = AppConfig.shareAppUrl.isEmpty ? '' : '\n${AppConfig.shareAppUrl}';
  final text = l10n(
    'Try the RKP Connect app by R K Poddar & Associates, Chartered Accountants: free GST and tax calculators, HSN finder, due dates and direct help from our office.$link',
    'R K Poddar & Associates (Chartered Accountants) का RKP Connect ऐप देखें: फ्री GST और टैक्स कैलकुलेटर, HSN कोड, ड्यू डेट्स और ऑफिस से सीधी मदद।$link',
  );
  final box = context.findRenderObject() as RenderBox?;
  try {
    await SharePlus.instance.share(
      ShareParams(
        text: text,
        subject: AppConfig.appName,
        sharePositionOrigin: box == null ? null : box.localToGlobal(Offset.zero) & box.size,
      ),
    );
  } catch (_) {}
}

/// Contact Office: bottom sheet with WhatsApp / call / email / website.
Future<void> showContactOffice(BuildContext context) {
  return showModalBottomSheet<void>(
    context: context,
    builder: (ctx) {
      Widget tile(Widget icon, String title, String subtitle, VoidCallback onTap) =>
          ListTile(leading: icon, title: Text(title), subtitle: Text(subtitle), onTap: onTap);
      final primary = Theme.of(ctx).colorScheme.primary;
      return SafeArea(
        child: Padding(
          padding: const EdgeInsets.only(bottom: 12),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 0, 20, 8),
                child: Text(tr('Contact Office'), style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700)),
              ),
              tile(const WhatsAppIcon(size: 24), tr('Chat on WhatsApp'), AppConfig.officePhoneLabel, () {
                Navigator.pop(ctx);
                openWhatsApp(context);
              }),
              tile(
                Icon(Icons.call_outlined, color: primary),
                tr('Call the office'),
                AppConfig.officePhone.isEmpty ? tr('Number will be added soon') : AppConfig.officePhoneLabel,
                () {
                  Navigator.pop(ctx);
                  openExternal(
                    context,
                    AppConfig.officePhone.isEmpty ? '' : 'tel:${AppConfig.officePhone}',
                    missingLabel: 'The office phone number',
                  );
                },
              ),
              tile(
                Icon(Icons.mail_outline, color: primary),
                tr('Email us'),
                AppConfig.officeEmail.isEmpty ? tr('Email will be added soon') : AppConfig.officeEmail,
                () {
                  Navigator.pop(ctx);
                  openExternal(
                    context,
                    AppConfig.officeEmail.isEmpty ? '' : 'mailto:${AppConfig.officeEmail}',
                    missingLabel: 'The office email',
                  );
                },
              ),
              tile(Icon(Icons.language, color: primary), tr('Visit website'), AppConfig.websiteLabel, () {
                Navigator.pop(ctx);
                openWebsite(context);
              }),
            ],
          ),
        ),
      );
    },
  );
}

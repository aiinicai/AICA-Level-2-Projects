import 'package:flutter/foundation.dart';
import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import 'whatsapp_pref_stub.dart' if (dart.library.js_interop) 'whatsapp_pref_web.dart' as pref;

/// Opens a WhatsApp chat with [digits] (country code + number), optionally
/// with [text] typed in.
///
/// Phone: wa.me, so Android offers WhatsApp or WhatsApp Business.
/// Web (office PC): the WhatsApp Desktop app if the user chose it, else
/// WhatsApp Web. The first time, it asks which one and remembers it on this
/// computer. Pass [ask] true (long-press / right-click) to change the choice.
Future<void> openWhatsApp(BuildContext context, String digits, {String? text, bool ask = false}) async {
  final t = text == null || text.isEmpty ? '' : '&text=${Uri.encodeComponent(text)}';
  if (!kIsWeb) {
    final q = t.isEmpty ? '' : '?${t.substring(1)}';
    await launchUrl(Uri.parse('https://wa.me/$digits$q'), mode: LaunchMode.externalApplication);
    return;
  }
  var mode = pref.read();
  if (ask || mode == null) {
    mode = await showDialog<String>(
      context: context,
      builder: (c) => SimpleDialog(
        title: const Text('Open WhatsApp in'),
        children: [
          SimpleDialogOption(
            onPressed: () => Navigator.pop(c, 'app'),
            child: const ListTile(
              leading: Icon(Icons.desktop_windows_outlined),
              title: Text('WhatsApp Desktop app'),
              subtitle: Text('If WhatsApp is installed on this computer'),
            ),
          ),
          SimpleDialogOption(
            onPressed: () => Navigator.pop(c, 'web'),
            child: const ListTile(
              leading: Icon(Icons.language),
              title: Text('WhatsApp Web'),
              subtitle: Text('Opens web.whatsapp.com in a new tab'),
            ),
          ),
          const Padding(
            padding: EdgeInsets.fromLTRB(24, 4, 24, 8),
            child: Text(
              'Your choice is remembered on this computer. To change it, right-click or long-press the WhatsApp icon.',
              style: TextStyle(fontSize: 12),
            ),
          ),
        ],
      ),
    );
    if (mode == null) return;
    pref.write(mode);
  }
  if (mode == 'app') {
    pref.openAppLink('whatsapp://send?phone=$digits$t');
  } else {
    await launchUrl(Uri.parse('https://web.whatsapp.com/send?phone=$digits$t'), webOnlyWindowName: 'rkp_whatsapp');
  }
}

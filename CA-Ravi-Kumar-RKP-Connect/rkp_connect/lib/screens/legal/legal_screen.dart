import 'dart:convert';

import 'package:flutter/services.dart' show rootBundle;
import 'package:material_ui/material_ui.dart';

import '../../app/lang.dart';
import '../../app/theme.dart';
import '../../widgets/brand.dart';
import '../../widgets/common.dart';
import '../../app/assets.dart';

enum LegalDoc { privacy, terms }

class LegalSection {
  const LegalSection(this.heading, this.paragraphs);
  final String heading;
  final List<String> paragraphs;
}

class LegalText {
  const LegalText({required this.title, required this.intro, required this.updated, required this.sections});
  final String title;
  final String intro;
  final String updated;
  final List<LegalSection> sections;

  static Map<String, dynamic>? _cache;

  static LegalText parse(Map<String, dynamic> j, LegalDoc doc) {
    final d = j[doc == LegalDoc.privacy ? 'privacy' : 'terms'] as Map<String, dynamic>;
    return LegalText(
      title: d['title'] as String,
      intro: d['intro'] as String,
      updated: j['updated'] as String? ?? '',
      sections: [
        for (final s in d['sections'] as List) LegalSection((s as Map)['h'] as String, [for (final p in s['p'] as List) p as String]),
      ],
    );
  }

  static Future<LegalText> load(LegalDoc doc) async {
    _cache ??= jsonDecode(await rootBundle.loadString(AppAssets.data('legal.json'))) as Map<String, dynamic>;
    return parse(_cache!, doc);
  }
}

/// In-app Privacy Policy / Terms & Conditions (text in assets/data/legal.json).
class LegalScreen extends StatelessWidget {
  const LegalScreen({super.key, required this.doc});
  final LegalDoc doc;

  static Future<void> open(BuildContext context, LegalDoc doc) =>
      Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => LegalScreen(doc: doc)));

  @override
  Widget build(BuildContext context) {
    return InnerScaffold(
      title: doc == LegalDoc.privacy ? 'Privacy Policy' : 'Terms & Conditions',
      body: FutureBuilder<LegalText>(
        future: LegalText.load(doc),
        builder: (context, snap) {
          final t = snap.data;
          if (t == null) return const Center(child: CircularProgressIndicator());
          return ListView(
            padding: const EdgeInsets.fromLTRB(16, 16, 16, 28),
            children: [
              AppCard(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('${tr('Last updated')}: ${t.updated}', style: const TextStyle(fontSize: 12.5, color: AppColors.textCaption)),
                    const SizedBox(height: 8),
                    BrandText(t.intro, style: const TextStyle(fontSize: 14, height: 1.55, color: AppColors.textPrimary)),
                    for (var i = 0; i < t.sections.length; i++) ...[
                      const SizedBox(height: 18),
                      Text(
                        '${i + 1}. ${t.sections[i].heading}',
                        style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w700, color: AppColors.brandBlue),
                      ),
                      for (final p in t.sections[i].paragraphs) ...[
                        const SizedBox(height: 6),
                        Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Padding(
                              padding: EdgeInsets.only(top: 7, right: 8),
                              child: Icon(Icons.circle, size: 5, color: AppColors.textSecondary),
                            ),
                            Expanded(
                              child: BrandText(p, style: const TextStyle(fontSize: 13.5, height: 1.5, color: AppColors.textSecondary)),
                            ),
                          ],
                        ),
                      ],
                    ],
                  ],
                ),
              ),
            ],
          );
        },
      ),
    );
  }
}

/// Small "Privacy Policy · Terms & Conditions" link row.
class LegalLinks extends StatelessWidget {
  const LegalLinks({super.key});

  @override
  Widget build(BuildContext context) => Wrap(
    alignment: WrapAlignment.center,
    crossAxisAlignment: WrapCrossAlignment.center,
    children: [
      TextButton(onPressed: () => LegalScreen.open(context, LegalDoc.privacy), child: Text(tr('Privacy Policy'))),
      const Text('·', style: TextStyle(color: AppColors.textCaption)),
      TextButton(onPressed: () => LegalScreen.open(context, LegalDoc.terms), child: Text(tr('Terms & Conditions'))),
    ],
  );
}

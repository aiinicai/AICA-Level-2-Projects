import 'package:material_ui/material_ui.dart';
import 'package:share_plus/share_plus.dart';

import '../../app/config.dart';
import '../../app/lang.dart';
import '../../app/assets.dart';
import '../../app/links.dart';
import '../../app/theme.dart';
import '../../data/models.dart';
import '../../data/repository.dart';
import '../../widgets/common.dart';
import '../../widgets/inputs.dart';
import '../../widgets/whatsapp_icon.dart';

/// Papers needed for common work (ITR, GST, company, PAN...). Items can be
/// ticked while collecting them; ticks are kept only while the screen is open.
class DocChecklistScreen extends StatefulWidget {
  const DocChecklistScreen({super.key, this.initiallyOpen});
  final String? initiallyOpen;

  @override
  State<DocChecklistScreen> createState() => _DocChecklistScreenState();
}

class _DocChecklistScreenState extends State<DocChecklistScreen> {
  late String? _open = widget.initiallyOpen;
  final Map<String, Set<int>> _ticked = {};

  @override
  Widget build(BuildContext context) {
    return InnerScaffold(
      title: 'Document Checklist',
      body: FutureBuilder<List<DocChecklist>>(
        future: Repo.instance.docChecklists(),
        builder: (context, snap) {
          final lists = snap.data;
          if (lists == null) return const Center(child: CircularProgressIndicator());
          return ListView(
            padding: const EdgeInsets.fromLTRB(16, 16, 16, 24),
            children: [
              const NoteText('Tap a work to see the papers needed. Tick each one as you collect it.'),
              const SizedBox(height: 12),
              for (final c in lists) ...[
                _ChecklistCard(
                  list: c,
                  open: _open == c.id,
                  ticked: _ticked[c.id] ?? const {},
                  onToggleOpen: () => setState(() => _open = _open == c.id ? null : c.id),
                  onTick: (i) => setState(() {
                    final s = _ticked.putIfAbsent(c.id, () => <int>{});
                    s.contains(i) ? s.remove(i) : s.add(i);
                  }),
                ),
                const SizedBox(height: 10),
              ],
              const SizedBox(height: 6),
              const NoteText(
                'This is a general list. Depending on your case we may ask for a few more papers. '
                'Send clear photos or PDFs on WhatsApp or bring them to the office.',
              ),
            ],
          );
        },
      ),
    );
  }
}

class _ChecklistCard extends StatelessWidget {
  const _ChecklistCard({required this.list, required this.open, required this.ticked, required this.onToggleOpen, required this.onTick});
  final DocChecklist list;
  final bool open;
  final Set<int> ticked;
  final VoidCallback onToggleOpen;
  final ValueChanged<int> onTick;

  Future<void> _share(BuildContext context) async {
    final items = list.items;
    final text = StringBuffer()
      ..writeln(l10n('${list.title}: documents needed', '${list.title}: ज़रूरी डॉक्यूमेंट'))
      ..writeln();
    for (var i = 0; i < items.length; i++) {
      text.writeln('${ticked.contains(i) ? '✅' : '▫️'} ${items[i]}');
    }
    text
      ..writeln()
      ..write('${AppConfig.firmName} · ${AppConfig.officePhoneLabel}');
    final box = context.findRenderObject() as RenderBox?;
    try {
      await SharePlus.instance.share(
        ShareParams(text: text.toString(), sharePositionOrigin: box == null ? null : box.localToGlobal(Offset.zero) & box.size),
      );
    } catch (_) {}
  }

  @override
  Widget build(BuildContext context) {
    final items = list.items;
    final done = ticked.length;
    return AppCard(
      padding: EdgeInsets.zero,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          InkWell(
            borderRadius: BorderRadius.circular(16),
            onTap: onToggleOpen,
            child: Padding(
              padding: const EdgeInsets.fromLTRB(14, 12, 10, 12),
              child: Row(
                children: [
                  IconTile(icon: iconForKey(list.iconKey), accent: Accent.orange, size: 40),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          list.title,
                          style: const TextStyle(fontSize: 14.5, fontWeight: FontWeight.w700, color: AppColors.textPrimary),
                        ),
                        const SizedBox(height: 2),
                        Text(
                          done == 0
                              ? l10n('${items.length} documents', '${items.length} डॉक्यूमेंट')
                              : l10n('$done of ${items.length} ready', '${items.length} में से $done तैयार'),
                          style: TextStyle(fontSize: 12, color: done == items.length ? AppColors.brandGreen : AppColors.textCaption),
                        ),
                      ],
                    ),
                  ),
                  Icon(open ? Icons.expand_less : Icons.expand_more, color: AppColors.textCaption),
                ],
              ),
            ),
          ),
          if (open) ...[
            const Divider(height: 1),
            for (var i = 0; i < items.length; i++)
              InkWell(
                onTap: () => onTick(i),
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(8, 2, 14, 2),
                  child: Row(
                    children: [
                      Checkbox(
                        value: ticked.contains(i),
                        onChanged: (_) => onTick(i),
                        activeColor: AppColors.brandGreen,
                        visualDensity: VisualDensity.compact,
                      ),
                      Expanded(
                        child: Padding(
                          padding: const EdgeInsets.symmetric(vertical: 8),
                          child: Text(
                            items[i],
                            style: TextStyle(
                              fontSize: 13.5,
                              height: 1.35,
                              color: ticked.contains(i) ? AppColors.textCaption : AppColors.textPrimary,
                              decoration: ticked.contains(i) ? TextDecoration.lineThrough : null,
                            ),
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            Padding(
              padding: const EdgeInsets.fromLTRB(14, 4, 14, 14),
              child: Row(
                children: [
                  Expanded(
                    child: Builder(
                      builder: (ctx) => OutlinedButton.icon(
                        onPressed: () => _share(ctx),
                        icon: const Icon(Icons.share_outlined, size: 18),
                        label: Text(tr('Share'), maxLines: 1, overflow: TextOverflow.ellipsis),
                      ),
                    ),
                  ),
                  if (!SharedTools.officeMode) const SizedBox(width: 10),
                  if (!SharedTools.officeMode)
                    Expanded(
                      child: FilledButton.icon(
                        onPressed: () => openWhatsApp(context, topic: list.title),
                        style: FilledButton.styleFrom(backgroundColor: kWhatsAppDark),
                        icon: const WhatsAppIcon(size: 20, onGreen: true),
                        label: const Text('WhatsApp', maxLines: 1, overflow: TextOverflow.ellipsis),
                      ),
                    ),
                ],
              ),
            ),
          ],
        ],
      ),
    );
  }
}

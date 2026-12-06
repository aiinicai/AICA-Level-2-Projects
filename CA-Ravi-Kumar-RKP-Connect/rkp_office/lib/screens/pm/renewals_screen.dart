import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:material_ui/material_ui.dart';

import '../../app/theme.dart';
import '../../data/models.dart';
import '../../data/pm_models.dart';
import '../../data/pm_repo.dart';
import '../../widgets/common.dart';
import '../../widgets/pm_widgets.dart';
import '../shell.dart';
import 'clients_screen.dart';

/// Renewals page (DSC, licences…), soonest expiry first.
class RenewalsScreen extends StatelessWidget {
  const RenewalsScreen({super.key, required this.me});
  final OfficeUser me;

  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    children: [
      PageHeader(
        title: 'Renewals',
        trailing: me.can('renewal.manage')
            ? HeaderAction(icon: Icons.add, tooltip: 'Add renewal', primary: true, onPressed: () => editRenewal(context, me))
            : null,
      ),
      Expanded(child: RenewalsList(me: me)),
    ],
  );
}

/// List of renewals, all or for one [client].
class RenewalsList extends StatelessWidget {
  const RenewalsList({super.key, required this.me, this.client});
  final OfficeUser me;
  final Client? client;

  @override
  Widget build(BuildContext context) => StreamBuilder<List<Renewal>>(
    stream: Pm.instance.renewals(),
    builder: (context, s) {
      var list = s.data ?? const <Renewal>[];
      if (client != null) list = list.where((r) => r.clientId == client!.id).toList();
      return ListView(
        padding: const EdgeInsets.all(16),
        children: [
          if (client != null && me.can('renewal.manage'))
            Align(
              alignment: Alignment.centerLeft,
              child: FilledButton.tonalIcon(
                style: compactButton,
                onPressed: () => editRenewal(context, me, client: client),
                icon: const Icon(Icons.add),
                label: const Text('Add renewal'),
              ),
            ),
          const SizedBox(height: 8),
          if (s.hasError) Text('Could not load renewals: ${s.error}', style: const TextStyle(color: AppColors.alertRed)),
          if (s.hasData && list.isEmpty)
            const EmptyState(icon: Icons.event_repeat, title: 'No renewals', message: 'Add DSC and licence expiry dates to get reminders.'),
          for (final r in list)
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: AppCard(
                padding: const EdgeInsets.fromLTRB(14, 12, 8, 12),
                onTap: me.can('renewal.manage') ? () => editRenewal(context, me, r: r) : null,
                child: Row(
                  children: [
                    IconTile(
                      icon: r.type == 'DSC' ? Icons.key_outlined : Icons.verified_outlined,
                      accent: r.due ? Accent.red : Accent.blue,
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            [r.type, if (r.holder.isNotEmpty) r.holder].join(' · '),
                            style: const TextStyle(fontWeight: FontWeight.w700),
                          ),
                          if (client == null) Text(r.clientName, style: const TextStyle(color: AppColors.brandBlue)),
                          Text(
                            r.renewed ? 'Renewed' : 'Expires ${dateLabel(r.expiry)} · ${_left(r.daysLeft)}',
                            style: TextStyle(fontSize: 12.5, color: r.due ? AppColors.alertRed : AppColors.textSecondary),
                          ),
                        ],
                      ),
                    ),
                    if (r.due && me.can('renewal.manage'))
                      TextButton(onPressed: () => Pm.instance.saveRenewal(r.id, {'renewed': true}), child: const Text('Mark renewed')),
                  ],
                ),
              ),
            ),
        ],
      );
    },
  );

  static String _left(int? d) {
    if (d == null) return '';
    if (d < 0) return 'expired ${-d} days ago';
    if (d == 0) return 'expires today';
    return 'in $d days';
  }
}

/// Add or edit a renewal (Admin).
Future<void> editRenewal(BuildContext context, OfficeUser me, {Renewal? r, Client? client}) async {
  Client? c = client;
  var type = r?.type ?? 'DSC';
  final holder = TextEditingController(text: r?.holder ?? '');
  final note = TextEditingController(text: r?.note ?? '');
  final remind = TextEditingController(text: '${r?.remindDays ?? 30}');
  DateTime? expiry = r?.expiry;
  final clients = c == null && r == null ? await Pm.instance.clients(me).first : const <Client>[];
  if (!context.mounted) return;
  final ok = await showDialog<bool>(
    context: context,
    builder: (d) => StatefulBuilder(
      builder: (d, set) => AlertDialog(
        title: Text(r == null ? 'Add renewal' : 'Edit renewal'),
        content: SizedBox(
          width: 420,
          child: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                if (r == null && client == null)
                  ListTile(
                    contentPadding: EdgeInsets.zero,
                    title: Text(c?.name ?? 'Choose client'),
                    trailing: const Icon(Icons.search),
                    onTap: () async {
                      final x = await pickClient(d, clients);
                      if (x != null) set(() => c = x);
                    },
                  )
                else
                  ListTile(contentPadding: EdgeInsets.zero, title: Text(c?.name ?? r!.clientName)),
                DropdownButtonFormField<String>(
                  initialValue: renewalTypes.contains(type) ? type : 'Other',
                  decoration: const InputDecoration(labelText: 'Type'),
                  items: [for (final t in renewalTypes) DropdownMenuItem(value: t, child: Text(t))],
                  onChanged: (v) => set(() => type = v ?? type),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: holder,
                  decoration: const InputDecoration(labelText: 'Holder / licence no.'),
                ),
                const SizedBox(height: 10),
                DateField(label: 'Expiry date', value: expiry, onChanged: (v) => set(() => expiry = v)),
                const SizedBox(height: 10),
                TextField(
                  controller: remind,
                  keyboardType: TextInputType.number,
                  decoration: const InputDecoration(labelText: 'Remind days before'),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: note,
                  decoration: const InputDecoration(labelText: 'Note'),
                ),
              ],
            ),
          ),
        ),
        actions: [
          if (r != null)
            TextButton(
              onPressed: () async {
                await Pm.instance.deleteRenewal(r.id);
                if (d.mounted) Navigator.pop(d, false);
              },
              child: const Text('Delete', style: TextStyle(color: AppColors.alertRed)),
            ),
          TextButton(onPressed: () => Navigator.pop(d, false), child: const Text('Cancel')),
          FilledButton(style: compactButton, onPressed: () => Navigator.pop(d, true), child: const Text('Save')),
        ],
      ),
    ),
  );
  if (ok != true) return;
  if (r == null && c == null) return;
  await Pm.instance.saveRenewal(r?.id, {
    if (r == null) 'clientId': c!.id,
    if (r == null) 'clientName': c!.name,
    'type': type,
    'holder': holder.text.trim(),
    'expiry': expiry == null ? null : Timestamp.fromDate(expiry!),
    'remindDays': int.tryParse(remind.text.trim()) ?? 30,
    'note': note.text.trim(),
    'renewed': false,
  });
}

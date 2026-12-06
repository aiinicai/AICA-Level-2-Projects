import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../../app/theme.dart';
import '../../data/pm_models.dart';
import '../../data/pm_repo.dart';
import '../../data/repo.dart';
import '../../widgets/common.dart';
import '../../widgets/pm_widgets.dart';
import 'clients_screen.dart';
import '../../widgets/toast.dart';

/// Admin: clients who asked in the app to be linked to their office record.
class LinkRequestsScreen extends StatelessWidget {
  const LinkRequestsScreen({super.key});

  @override
  Widget build(BuildContext context) => InnerScaffold(
    title: 'Client app access',
    body: StreamBuilder<List<LinkRequest>>(
      stream: Pm.instance.linkRequests(),
      builder: (context, s) {
        final list = s.data ?? const <LinkRequest>[];
        if (!s.hasData) return const Center(child: CircularProgressIndicator());
        return ListView(
          padding: const EdgeInsets.all(16),
          children: [
            const _Suggested(),
            const SectionHeader(title: 'Requests from the app'),
            if (list.isEmpty)
              const AppCard(
                child: Text('No pending link requests.', style: TextStyle(color: AppColors.textSecondary)),
              ),
            for (final r in list)
              Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: _RequestCard(r: r),
              ),
          ],
        );
      },
    ),
  );
}

class _RequestCard extends StatelessWidget {
  const _RequestCard({required this.r});
  final LinkRequest r;

  Future<void> _approve(BuildContext context) async {
    final me = await Repo.instance.watchMe().firstWhere((u) => u != null);
    if (!context.mounted || me == null) return;
    final all = await Pm.instance.clients(me).first;
    if (!context.mounted) return;
    // Suggest records with the same mobile or PAN first.
    final match = all.where((c) => (c.mobile10.isNotEmpty && c.mobile10 == r.phone10) || (r.pan.isNotEmpty && c.pan == r.pan)).toList();
    final c = await pickClient(context, [...match, ...all.where((x) => !match.contains(x))]);
    if (c == null || !context.mounted) return;
    final ok = await showDialog<bool>(
      context: context,
      builder: (d) => AlertDialog(
        title: const Text('Link this app user?'),
        content: Text(
          '${r.name.isEmpty ? 'The app user' : r.name} (${r.phone}) will see the work status and documents of ${c.name} in RKP Connect.'
          '${c.mobile10 != r.phone10 ? '\n\nNote: the client record\'s mobile (${c.mobile.isEmpty ? 'none' : c.mobile}) is different from the verified mobile.' : ''}',
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(d, false), child: const Text('Cancel')),
          FilledButton(style: compactButton, onPressed: () => Navigator.pop(d, true), child: const Text('Link')),
        ],
      ),
    );
    if (ok == true) await Pm.instance.link(c.id, r.uid, requestId: r.id, name: c.name);
  }

  @override
  Widget build(BuildContext context) => AppCard(
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(r.name.isEmpty ? 'App user' : r.name, style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 16)),
        const SizedBox(height: 4),
        Text(
          ['Verified mobile ${r.phone}', if (r.pan.isNotEmpty) 'PAN ${r.pan}', 'Asked ${dateLabel(r.createdAt)}'].join(' · '),
          style: const TextStyle(color: AppColors.textSecondary),
        ),
        if (r.note.isNotEmpty) ...[const SizedBox(height: 6), Text(r.note)],
        const SizedBox(height: 10),
        Row(
          children: [
            FilledButton.icon(
              style: compactButton,
              onPressed: () => _approve(context),
              icon: const Icon(Icons.link),
              label: const Text('Choose client and link'),
            ),
            const SizedBox(width: 8),
            TextButton(onPressed: () => Pm.instance.rejectLink(r.id), child: const Text('Reject')),
          ],
        ),
      ],
    ),
  );
}

/// App users whose verified mobile matches a client record: link in one tap.
class _Suggested extends StatefulWidget {
  const _Suggested();

  @override
  State<_Suggested> createState() => _SuggestedState();
}

class _SuggestedState extends State<_Suggested> {
  late Future<List<({String uid, String name, String phone, Client client})>> _f = _load();
  final _done = <String>{};

  /// Admin page: reads all clients once from the server (no live stream),
  /// with a time limit so a failure shows a message, not an endless spinner.
  Future<List<({String uid, String name, String phone, Client client})>> _load() async {
    final clients = await Pm.instance.allClientsOnce().timeout(const Duration(seconds: 30));
    return Pm.instance.suggestedLinks(clients).timeout(const Duration(seconds: 30));
  }

  @override
  Widget build(BuildContext context) => FutureBuilder(
    future: _f,
    builder: (context, s) {
      final list = (s.data ?? const []).where((m) => !_done.contains('${m.uid}|${m.client.id}')).toList();
      return Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          SectionHeader(title: 'Mobile number matches', actionLabel: 'Refresh', onAction: () => setState(() => _f = _load())),
          const Padding(
            padding: EdgeInsets.only(bottom: 8),
            child: Text(
              'A verified mobile that matches a client\'s Mobile or Second mobile is linked automatically within 10 minutes. '
              'Listed here: matches not linked yet, for example just signed in, or a link you removed. '
              'Linking lets them see that client\'s work status and shared documents in the app.',
              style: TextStyle(fontSize: 13, height: 1.45, color: AppColors.textSecondary),
            ),
          ),
          if (s.hasError)
            AppCard(
              child: Text(
                s.error is TimeoutException
                    ? 'Could not check: no reply from the server. Please press Refresh.'
                    : 'Could not check: ${s.error}',
                style: const TextStyle(color: AppColors.alertRed),
              ),
            ),
          if (!s.hasData && !s.hasError)
            const Padding(
              padding: EdgeInsets.all(12),
              child: Center(child: CircularProgressIndicator()),
            ),
          if (s.hasData && list.isEmpty)
            const AppCard(
              child: Text('No new matches.', style: TextStyle(color: AppColors.textSecondary)),
            ),
          for (final m in list)
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: AppCard(
                child: Row(
                  children: [
                    const Icon(Icons.verified_user_outlined, color: Color(0xFF2E7D32)),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(m.client.name, style: const TextStyle(fontWeight: FontWeight.w700)),
                          Text(
                            'App user ${m.name.isEmpty ? '' : '${m.name} '}· verified mobile ${m.phone}',
                            style: const TextStyle(fontSize: 12.5, color: AppColors.textSecondary),
                          ),
                        ],
                      ),
                    ),
                    FilledButton(
                      style: compactButton,
                      onPressed: () async {
                        await Pm.instance.link(m.client.id, m.uid, name: m.client.name);
                        setState(() => _done.add('${m.uid}|${m.client.id}'));
                        if (context.mounted) {
                          showToast(context, 'Linked to ${m.client.name}.');
                        }
                      },
                      child: const Text('Link'),
                    ),
                  ],
                ),
              ),
            ),
        ],
      );
    },
  );
}

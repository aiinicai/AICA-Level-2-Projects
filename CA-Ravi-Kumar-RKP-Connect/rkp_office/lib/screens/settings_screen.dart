import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../app/theme.dart';
import '../data/models.dart';
import '../data/repo.dart';
import '../widgets/common.dart';
import 'pm/import_screen.dart';
import 'pm/link_requests_screen.dart';
import 'roles_screen.dart';
import 'shell.dart';
import '../widgets/toast.dart';

/// Settings page: grouped sections, each item with an icon, a title and a
/// one-line description (Practive style, Ravi 29 Nov 2026).
class SettingsScreen extends StatelessWidget {
  const SettingsScreen({super.key, required this.me});
  final OfficeUser me;

  @override
  Widget build(BuildContext context) {
    final nav = DeskNav.maybeOf(context);
    void push(Widget w) => Navigator.of(context).push(MaterialPageRoute(builder: (_) => w));
    final sections = <(String, List<_Item>)>[
      (
        'User',
        [
          _Item(
            Icons.account_circle_outlined,
            'Users',
            'Add or edit team members, their role, disable or delete',
            () => nav?.go(DeskTab.staff),
          ),
          _Item(
            Icons.manage_accounts_outlined,
            'User Roles',
            'Create or edit roles and what each role may do',
            () => push(const UserRolesPage()),
          ),
          _Item(Icons.person_outline, 'My profile', 'Your photo, name and sign out', () => nav?.go(DeskTab.profile)),
        ],
      ),
      (
        'Client',
        [
          _Item(
            Icons.link,
            'Client app access',
            'Which RKP Connect app users can see a client\'s work and documents',
            () => push(const LinkRequestsScreen()),
          ),
          _Item(
            Icons.upload_file_outlined,
            'Import clients',
            'Bring clients from a Practive Excel or CSV export',
            () => push(ImportClientsScreen(me: me)),
          ),
          _Item(
            Icons.table_view_outlined,
            'Existing clients sheet',
            'Clients who get the higher request limits in RKP Connect',
            () => launchUrl(Uri.parse(existingClientsSheet), mode: LaunchMode.externalApplication),
          ),
          _Item(
            Icons.tune,
            'Requests and storage',
            'Request limits, file sizes, how long files are kept',
            () => push(const RequestLimitsScreen()),
          ),
        ],
      ),
      (
        'Services and Renewals',
        [
          _Item(
            Icons.design_services_outlined,
            'Services',
            'Recurring work, due dates, checklists and fees',
            () => nav?.go(DeskTab.services),
          ),
          _Item(
            Icons.playlist_add,
            'Import services',
            'Bring services from the Practive Services report',
            () => push(const ImportServicesScreen()),
          ),
          _Item(Icons.event_repeat_outlined, 'Renewals', 'DSC and licence expiry reminders', () => nav?.go(DeskTab.renewals)),
        ],
      ),
      (
        'Billing',
        [
          _Item(
            Icons.account_balance_outlined,
            'Billing accounts',
            'Firms, GST, invoice series and banks (coming in the next update)',
            null,
          ),
        ],
      ),
    ];
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const PageHeader(title: 'Settings'),
        Expanded(
          child: LayoutBuilder(
            builder: (context, c) {
              final cols = c.maxWidth >= 1100 ? 3 : (c.maxWidth >= 680 ? 2 : 1);
              final w = (c.maxWidth - 32 - 40 - 12 * (cols - 1)) / cols;
              return ListView(
                padding: const EdgeInsets.fromLTRB(16, 0, 16, 32),
                children: [
                  AppCard(
                    padding: const EdgeInsets.fromLTRB(20, 4, 20, 16),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        for (final (title, items) in sections) ...[
                          Padding(
                            padding: const EdgeInsets.only(top: 16, bottom: 10),
                            child: Text(title, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
                          ),
                          Wrap(
                            spacing: 12,
                            runSpacing: 8,
                            children: [for (final it in items) SizedBox(width: w, child: _tile(it))],
                          ),
                        ],
                      ],
                    ),
                  ),
                ],
              );
            },
          ),
        ),
      ],
    );
  }

  Widget _tile(_Item it) => Opacity(
    opacity: it.onTap == null ? 0.55 : 1,
    child: InkWell(
      borderRadius: BorderRadius.circular(10),
      onTap: it.onTap,
      child: Padding(
        padding: const EdgeInsets.all(8),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Container(
              width: 44,
              height: 44,
              decoration: BoxDecoration(color: AppColors.brandBlueSoft, borderRadius: BorderRadius.circular(10)),
              child: Icon(it.icon, color: AppColors.brandBlue, size: 22),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(it.title, style: const TextStyle(fontWeight: FontWeight.w600)),
                  const SizedBox(height: 2),
                  Text(it.text, style: const TextStyle(fontSize: 12.5, color: AppColors.textSecondary, height: 1.35)),
                ],
              ),
            ),
          ],
        ),
      ),
    ),
  );
}

class _Item {
  const _Item(this.icon, this.title, this.text, this.onTap);
  final IconData icon;
  final String title;
  final String text;
  final VoidCallback? onTap;
}

/// Admin settings (Ravi, 29 Nov 2026): request limits for new users and
/// existing clients, how long files of closed requests are kept, storage
/// usage, and the Existing Clients sheet.
class RequestLimitsScreen extends StatefulWidget {
  const RequestLimitsScreen({super.key});

  @override
  State<RequestLimitsScreen> createState() => _RequestLimitsScreenState();
}

const existingClientsSheet = 'https://docs.google.com/spreadsheets/d/YOUR_EXISTING_CLIENTS_SHEET_ID/edit';

class _RequestLimitsScreenState extends State<RequestLimitsScreen> {
  static const _keys = [
    ('perDay', 'Requests per day'),
    ('perMonth', 'Requests per month'),
    ('files', 'Files per request'),
    ('fileMB', 'One file, MB'),
    ('requestMB', 'One request, MB'),
    ('totalMB', 'Total per client, MB'),
  ];
  static const _defaults = {
    'normal': {'perDay': 3, 'perMonth': 10, 'files': 5, 'fileMB': 5, 'requestMB': 20, 'totalMB': 50},
    'existing': {'perDay': 10, 'perMonth': 60, 'files': 10, 'fileMB': 10, 'requestMB': 50, 'totalMB': 200},
  };

  final _ctl = <String, TextEditingController>{};
  final _retention = TextEditingController();
  bool _retentionDrive = false;
  bool _loaded = false;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    for (final t in ['normal', 'existing']) {
      for (final k in _keys) {
        _ctl['$t.${k.$1}'] = TextEditingController();
      }
    }
    Repo.instance.limitsDoc.get().then((s) {
      final d = s.data() ?? const <String, dynamic>{};
      if (!mounted) return;
      setState(() {
        for (final t in ['normal', 'existing']) {
          final m = d[t] is Map ? d[t] as Map : const {};
          for (final k in _keys) {
            _ctl['$t.${k.$1}']!.text = '${m[k.$1] ?? _defaults[t]![k.$1]}';
          }
        }
        _retention.text = '${d['retentionMonths'] ?? 12}';
        _retentionDrive = d['retentionDrive'] == true;
        _loaded = true;
      });
    });
  }

  @override
  void dispose() {
    for (final c in _ctl.values) {
      c.dispose();
    }
    _retention.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    final data = <String, dynamic>{};
    for (final t in ['normal', 'existing']) {
      final m = <String, int>{};
      for (final k in _keys) {
        final v = int.tryParse(_ctl['$t.${k.$1}']!.text.trim());
        if (v == null || v < 0) {
          _snack('Please enter whole numbers only.');
          return;
        }
        m[k.$1] = v;
      }
      data[t] = m;
    }
    data['retentionMonths'] = int.tryParse(_retention.text.trim()) ?? 12;
    data['retentionDrive'] = _retentionDrive;
    setState(() => _busy = true);
    try {
      await Repo.instance.saveSettings(data);
      _snack('Settings saved. They apply to the next request.');
    } catch (e) {
      _snack('Could not save: $e');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _snack(String t) => showToast(context, t);

  Widget _tierCard(String tier, String title) => AppCard(
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          title,
          style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 15, color: AppColors.brandBlue),
        ),
        const SizedBox(height: 10),
        Wrap(
          spacing: 12,
          runSpacing: 12,
          children: [
            for (final k in _keys)
              SizedBox(
                width: 150,
                child: TextField(
                  controller: _ctl['$tier.${k.$1}'],
                  keyboardType: TextInputType.number,
                  decoration: InputDecoration(labelText: k.$2, isDense: true),
                ),
              ),
          ],
        ),
      ],
    ),
  );

  @override
  Widget build(BuildContext context) {
    return InnerScaffold(
      title: 'Requests and storage',
      body: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Expanded(
            child: !_loaded
                ? const Center(child: CircularProgressIndicator())
                : ListView(
                    padding: const EdgeInsets.fromLTRB(16, 8, 16, 32),
                    children: [
                      const SectionHeader(title: 'Storage used'),
                      StreamBuilder<Map<String, dynamic>>(
                        stream: Repo.instance.usage(),
                        builder: (context, s) {
                          final u = s.data ?? const {};
                          int n(String k) => (u[k] as num?)?.toInt() ?? 0;
                          final at = asDate(u['at']);
                          return AppCard(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text('App storage (Firebase): ${sizeLabel(n('storageBytes'))} in ${n('storageFiles')} files'),
                                const SizedBox(height: 4),
                                Text('Office Drive folder: ${sizeLabel(n('driveBytes'))} in ${n('driveFiles')} files'),
                                const SizedBox(height: 4),
                                Text('Existing clients in the sheet: ${n('existingClientsInSheet')}'),
                                const SizedBox(height: 6),
                                Text(
                                  at == null ? 'Updated once a day.' : 'Updated ${dateTimeLabel(at)} (once a day).',
                                  style: const TextStyle(fontSize: 12, color: AppColors.textCaption),
                                ),
                              ],
                            ),
                          );
                        },
                      ),
                      const SectionHeader(title: 'Existing clients'),
                      AppCard(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Text(
                              'Add your existing clients to the Google Sheet (Name, Mobile, Email, PAN, Type, Staff Email, Notes). You can paste from Excel. '
                              'When a client with that mobile number uses RKP Connect, they become an existing client automatically (within 5 minutes). '
                              'You can also switch it on or off on any request.',
                              style: TextStyle(height: 1.5),
                            ),
                            const SizedBox(height: 10),
                            OutlinedButton.icon(
                              onPressed: () => launchUrl(Uri.parse(existingClientsSheet), mode: LaunchMode.externalApplication),
                              icon: const Icon(Icons.table_view_outlined),
                              label: const Text('Open Existing Clients sheet'),
                            ),
                          ],
                        ),
                      ),
                      const SectionHeader(title: 'Request limits'),
                      _tierCard('normal', 'New users'),
                      const SizedBox(height: 10),
                      _tierCard('existing', 'Existing clients'),
                      const SectionHeader(title: 'Keep files of closed requests'),
                      AppCard(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            SizedBox(
                              width: 220,
                              child: TextField(
                                controller: _retention,
                                keyboardType: TextInputType.number,
                                decoration: const InputDecoration(labelText: 'Months after closing (0 = keep)', isDense: true),
                              ),
                            ),
                            SwitchListTile(
                              contentPadding: EdgeInsets.zero,
                              value: _retentionDrive,
                              onChanged: (v) => setState(() => _retentionDrive = v),
                              title: const Text('Also remove the Drive copy'),
                              subtitle: const Text('Off: only the app copy is removed; the office Drive folder stays.'),
                            ),
                          ],
                        ),
                      ),
                      const SizedBox(height: 16),
                      Align(
                        alignment: Alignment.centerRight,
                        child: FilledButton(onPressed: _busy ? null : _save, child: const Text('Save settings')),
                      ),
                    ],
                  ),
          ),
        ],
      ),
    );
  }
}

import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../app/theme.dart';
import '../../data/models.dart';
import '../../data/pm_models.dart';
import '../../data/pm_repo.dart';
import '../../data/repo.dart';
import '../../widgets/common.dart';
import '../../app/whatsapp.dart';
import '../../widgets/whatsapp_logo.dart';

enum _AdoptionFilter { all, loggedIn, notLoggedIn }

class _PhoneReportRow {
  _PhoneReportRow(this.phone);
  final String phone;
  final Map<String, Client> clients = {};
  final Map<String, Map<String, dynamic>> users = {};

  bool get loggedIn => users.isNotEmpty;
  bool get linked =>
      clients.values.any((c) => c.linkedUids.any(users.containsKey));
}

/// Admin report: existing Desk client phone numbers and verified app logins.
/// Grouping is by normalized phone, so one phone covering several businesses
/// appears once with all those client records underneath it.
class ClientAppReportScreen extends StatefulWidget {
  const ClientAppReportScreen({super.key, required this.me});
  final OfficeUser me;

  @override
  State<ClientAppReportScreen> createState() => _ClientAppReportScreenState();
}

class _ClientAppReportScreenState extends State<ClientAppReportScreen> {
  final _search = TextEditingController();
  final _storeLink = TextEditingController();
  _AdoptionFilter _filter = _AdoptionFilter.all;
  bool _settingsLoaded = false;
  bool _savingLink = false;

  @override
  void dispose() {
    _search.dispose();
    _storeLink.dispose();
    super.dispose();
  }

  String _phoneKey(String value) {
    final digits = value.replaceAll(RegExp(r'\D'), '');
    if (digits.length < 10) return '';
    return digits.substring(digits.length - 10);
  }

  DateTime? _date(dynamic value) => switch (value) {
    Timestamp t => t.toDate(),
    DateTime d => d,
    String s => DateTime.tryParse(s),
    _ => null,
  };

  List<_PhoneReportRow> _rows(
    List<Client> clients,
    List<QueryDocumentSnapshot<Map<String, dynamic>>> appUsers,
  ) {
    final rows = <String, _PhoneReportRow>{};
    for (final c in clients.where((c) => c.active)) {
      for (final raw in [c.mobile, c.mobile2]) {
        final phone = _phoneKey(raw);
        if (phone.isEmpty) continue;
        (rows[phone] ??= _PhoneReportRow(phone)).clients[c.id] = c;
      }
    }
    final uidToUser = <String, Map<String, dynamic>>{};
    for (final u in appUsers) {
      final d = u.data();
      uidToUser[u.id] = d;
      final phone = _phoneKey('${d['phone'] ?? ''}');
      if (phone.isNotEmpty && rows.containsKey(phone))
        rows[phone]!.users[u.id] = d;
    }
    // Keep an already linked account visible even if the client changed the
    // contact number after the first app sign-in.
    for (final row in rows.values) {
      for (final c in row.clients.values) {
        for (final uid in c.linkedUids) {
          final d = uidToUser[uid];
          if (d == null) continue;
          final verifiedPhone = _phoneKey('${d['phone'] ?? ''}');
          if (verifiedPhone == row.phone ||
              (!rows.containsKey(verifiedPhone) &&
                  row.phone == _phoneKey(c.mobile))) {
            row.users[uid] = d;
          }
        }
      }
    }
    return rows.values.toList()..sort((a, b) {
      if (a.loggedIn != b.loggedIn) return a.loggedIn ? -1 : 1;
      return a.clients.values.first.name.toLowerCase().compareTo(
        b.clients.values.first.name.toLowerCase(),
      );
    });
  }

  Future<void> _saveLink() async {
    final link = _storeLink.text.trim();
    if (link.isNotEmpty) {
      final uri = Uri.tryParse(link);
      if (uri == null || uri.scheme != 'https' || uri.host.isEmpty) {
        _toast('Enter a valid HTTPS Play Store link.');
        return;
      }
    }
    setState(() => _savingLink = true);
    try {
      await Repo.instance.saveClientAppPlayStoreLink(link);
      _toast(
        link.isEmpty ? 'Play Store link cleared.' : 'Play Store link saved.',
      );
    } catch (e) {
      _toast('Could not save the link: $e');
    } finally {
      if (mounted) setState(() => _savingLink = false);
    }
  }

  void _toast(String text) =>
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));

  String _displayPhone(String phone) => '+91 $phone';

  @override
  Widget build(BuildContext context) => InnerScaffold(
    title: 'Client app logins',
    body: StreamBuilder<List<Client>>(
      stream: Pm.instance.clients(widget.me),
      builder: (context, clientsSnap) =>
          StreamBuilder<QuerySnapshot<Map<String, dynamic>>>(
            stream: FirebaseFirestore.instance
                .collection('app_users')
                .snapshots(),
            builder: (context, usersSnap) => StreamBuilder<Map<String, dynamic>>(
              stream: Repo.instance.clientAppSettings(),
              builder: (context, settingsSnap) {
                if (!_settingsLoaded && settingsSnap.hasData) {
                  _settingsLoaded = true;
                  _storeLink.text =
                      '${settingsSnap.data?['playStoreUrl'] ?? ''}';
                }
                if (clientsSnap.hasError || usersSnap.hasError) {
                  return const EmptyState(
                    icon: Icons.cloud_off_outlined,
                    title: 'Could not load the report',
                    message: 'Check the connection and Admin permissions, then reopen this report.',
                  );
                }
                if (!clientsSnap.hasData || !usersSnap.hasData) {
                  return const Center(child: CircularProgressIndicator());
                }
                final allRows = _rows(clientsSnap.data!, usersSnap.data!.docs);
                final total = allRows.length;
                final logged = allRows.where((r) => r.loggedIn).length;
                final pending = total - logged;
                final query = _search.text.trim().toLowerCase();
                final rows = allRows.where((r) {
                  if (_filter == _AdoptionFilter.loggedIn && !r.loggedIn)
                    return false;
                  if (_filter == _AdoptionFilter.notLoggedIn && r.loggedIn)
                    return false;
                  if (query.isEmpty) return true;
                  return r.phone.contains(query) ||
                      r.clients.values.any(
                        (c) =>
                            '${c.name} ${c.contactPerson} ${c.pan} ${c.gstin}'
                                .toLowerCase()
                                .contains(query),
                      );
                }).toList();
                return ListView(
                  padding: const EdgeInsets.fromLTRB(16, 8, 16, 32),
                  children: [
                    Text(
                      'See which existing client contacts have signed in to RKP Connect. Businesses sharing one mobile number are grouped together.',
                      style: const TextStyle(color: AppColors.textSecondary),
                    ),
                    const SizedBox(height: 14),
                    Wrap(
                      spacing: 10,
                      runSpacing: 10,
                      children: [
                        _countCard(
                          'Client numbers',
                          total,
                          Icons.people_outline,
                          filter: _AdoptionFilter.all,
                        ),
                        _countCard(
                          'Logged in',
                          logged,
                          Icons.check_circle_outline,
                          color: AppColors.brandGreen,
                          filter: _AdoptionFilter.loggedIn,
                        ),
                        _countCard(
                          'Not logged in',
                          pending,
                          Icons.person_add_alt_1_outlined,
                          color: AppColors.brandOrange,
                          filter: _AdoptionFilter.notLoggedIn,
                        ),
                      ],
                    ),
                    const SizedBox(height: 14),
                    AppCard(
                      child: ExpansionTile(
                        tilePadding: EdgeInsets.zero,
                        childrenPadding: EdgeInsets.zero,
                        leading: const Icon(
                          Icons.link,
                          color: AppColors.brandBlue,
                        ),
                        title: const Text(
                          'Play Store link for WhatsApp',
                          style: TextStyle(fontWeight: FontWeight.w700),
                        ),
                        subtitle: const Text(
                          'Optional. Leave blank to keep Send link disabled.',
                        ),
                        children: [
                          TextField(
                            controller: _storeLink,
                            keyboardType: TextInputType.url,
                            decoration: const InputDecoration(
                              labelText: 'RKP Connect Play Store URL',
                              hintText: 'https://play.google.com/store/apps/details?id=…',
                              prefixIcon: Icon(Icons.link),
                            ),
                          ),
                          const SizedBox(height: 10),
                          Align(
                            alignment: Alignment.centerRight,
                            child: FilledButton.icon(
                              onPressed: _savingLink ? null : _saveLink,
                              icon: _savingLink
                                  ? const SizedBox(
                                      width: 16,
                                      height: 16,
                                      child: CircularProgressIndicator(
                                        strokeWidth: 2,
                                      ),
                                    )
                                  : const Icon(Icons.save_outlined),
                              label: const Text('Save link'),
                            ),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 14),
                    TextField(
                      controller: _search,
                      onChanged: (_) => setState(() {}),
                      decoration: InputDecoration(
                        prefixIcon: const Icon(Icons.search),
                        hintText: 'Search client or mobile',
                        suffixIcon: _search.text.isEmpty
                            ? null
                            : IconButton(
                                tooltip: 'Clear search',
                                onPressed: () {
                                  _search.clear();
                                  setState(() {});
                                },
                                icon: const Icon(Icons.close),
                              ),
                        border: const OutlineInputBorder(),
                        isDense: true,
                      ),
                    ),
                    const SizedBox(height: 10),
                    const SizedBox(height: 10),
                    if (rows.isEmpty)
                      const EmptyState(
                        icon: Icons.search_off,
                        title: 'No clients found',
                      )
                    else
                      for (final row in rows) _phoneCard(row),
                  ],
                );
              },
            ),
          ),
    ),
  );

  Widget _countCard(
    String title,
    int count,
    IconData icon, {
    Color color = AppColors.brandBlue,
    required _AdoptionFilter filter,
  }) => SizedBox(
    width: 190,
    child: InkWell(
      borderRadius: BorderRadius.circular(14),
      onTap: () => setState(() => _filter = filter),
      child: AppCard(
        child: Row(
          children: [
            Icon(icon, color: color),
            const SizedBox(width: 10),
            Expanded(
              child: Text(
                title,
                style: const TextStyle(color: AppColors.textSecondary),
              ),
            ),
            Text(
              '$count',
              style: TextStyle(
                fontSize: 20,
                fontWeight: FontWeight.w700,
                color: color,
              ),
            ),
          ],
        ),
      ),
    ),
  );

  Widget _phoneCard(_PhoneReportRow row) {
    final storeLink = _storeLink.text.trim();
    final isLinked = row.linked;
    final latest = row.users.values
        .map((u) => _date(u['lastLoginAt']) ?? _date(u['createdAt']))
        .whereType<DateTime>()
        .fold<DateTime?>(null, (a, b) => a == null || b.isAfter(a) ? b : a);
    final first = row.users.values
        .map((u) => _date(u['createdAt']))
        .whereType<DateTime>()
        .fold<DateTime?>(null, (a, b) => a == null || b.isBefore(a) ? b : a);
    final mobile = row.phone.length == 10 ? '91${row.phone}' : row.phone;
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: AppCard(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                CircleAvatar(
                  backgroundColor: row.loggedIn
                      ? AppColors.brandGreenSoft
                      : AppColors.brandBlueSoft,
                  child: Icon(
                    row.loggedIn ? Icons.phone_android : Icons.person_outline,
                    color: row.loggedIn
                        ? AppColors.brandGreen
                        : AppColors.brandBlue,
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        _displayPhone(row.phone),
                        style: const TextStyle(
                          fontWeight: FontWeight.w700,
                          fontSize: 16,
                        ),
                      ),
                      const SizedBox(height: 3),
                      Text(
                        !row.loggedIn
                            ? 'No verified app login found'
                            : isLinked
                            ? 'App login · linked'
                            : 'App login · linking pending',
                        style: TextStyle(
                          fontSize: 12,
                          color: !row.loggedIn
                              ? AppColors.brandOrange
                              : isLinked
                              ? AppColors.brandGreen
                              : AppColors.brandBlue,
                        ),
                      ),
                    ],
                  ),
                ),
                IconButton(
                  tooltip: 'Call client',
                  onPressed: () => launchUrl(Uri.parse('tel:+$mobile')),
                  icon: const Icon(
                    Icons.call_outlined,
                    color: AppColors.brandBlue,
                  ),
                ),
                if (!row.loggedIn)
                  IconButton(
                    tooltip: storeLink.isEmpty
                        ? 'Add Play Store link in this report to enable'
                        : 'Send app link on WhatsApp',
                    onPressed: storeLink.isEmpty
                        ? null
                        : () => openWhatsApp(
                            context,
                            mobile,
                            text:
                                'Please download RKP Connect and sign in with this mobile number: $storeLink',
                          ),
                    icon: const WhatsAppLogo(size: 19),
                  ),
              ],
            ),
            const Divider(height: 20),
            for (final c in row.clients.values)
              Padding(
                padding: const EdgeInsets.only(bottom: 5),
                child: Row(
                  children: [
                    const Icon(
                      Icons.business_outlined,
                      size: 18,
                      color: AppColors.textSecondary,
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        c.name,
                        style: const TextStyle(fontWeight: FontWeight.w600),
                      ),
                    ),
                    if (c.linkedUids.any(row.users.containsKey))
                      const StatusBadge(label: 'Linked', grey: false),
                  ],
                ),
              ),
            if (row.loggedIn) ...[
              const SizedBox(height: 6),
              Text(
                'First sign-in: ${first == null ? '—' : dateTimeLabel(first)}',
                style: const TextStyle(
                  fontSize: 12,
                  color: AppColors.textCaption,
                ),
              ),
              Text(
                'Last sign-in:  ${latest == null ? '—' : dateTimeLabel(latest)}',
                style: const TextStyle(
                  fontSize: 12,
                  color: AppColors.textCaption,
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

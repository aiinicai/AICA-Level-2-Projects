import 'package:file_picker/file_picker.dart';
import 'package:material_ui/material_ui.dart';

import '../../app/theme.dart';
import '../../data/client_import.dart';
import '../../data/models.dart';
import '../../data/periods.dart';
import '../../data/pm_models.dart';
import '../../data/pm_repo.dart';
import '../../data/service_import.dart';
import '../../data/sheet_reader.dart';
import '../../widgets/common.dart';
import '../../widgets/pm_widgets.dart';
import '../../widgets/toast.dart';
import 'client_edit_screen.dart' show fyChoices;

export '../../data/client_import.dart' show importFields;

/// Settings > Import clients: the Practive client report (or any Excel/CSV),
/// columns matched by name. Imports client details, team, opening balance,
/// billing profile and recurring services. Shows what will happen before
/// anything is written. Clients already in Desk get only their empty fields
/// filled and the file's services added, so importing twice is safe.
class ImportClientsScreen extends StatefulWidget {
  const ImportClientsScreen({super.key, required this.me});
  final OfficeUser me;

  @override
  State<ImportClientsScreen> createState() => _ImportClientsScreenState();
}

class _ImportClientsScreenState extends State<ImportClientsScreen> {
  String _file = '';
  List<String> _head = const [];
  List<List<String>> _rows = const [];
  Map<String, int?> _map = {};
  bool _onlyFirst = true;
  bool _busy = false;
  bool _loading = true;
  String _result = '';
  String _progress = '';
  String _fy = fyOf(DateTime.now());

  List<Client> _existing = const [];
  List<Service> _services = const [];
  ClientImportPlan? _plan;

  @override
  void initState() {
    super.initState();
    Team.start();
    Team.users.addListener(_replan);
    _load();
  }

  @override
  void dispose() {
    Team.users.removeListener(_replan);
    super.dispose();
  }

  Future<void> _load() async {
    try {
      final r = await Future.wait([Pm.instance.allClientsOnce(), Pm.instance.services().first]);
      _existing = r[0] as List<Client>;
      _services = r[1] as List<Service>;
    } catch (e) {
      if (mounted) showToast(context, 'Could not read the clients in RKP Desk: $e');
    }
    if (mounted) {
      setState(() => _loading = false);
      _replan();
    }
  }

  void _replan() {
    if (!mounted || _rows.isEmpty) return;
    setState(() {
      _plan = planClientImport(_parsed(), _existing, {for (final s in _services) serviceKey(s.name)});
    });
  }

  List<ImportedClient> _parsed() => [for (final r in _rows) importedClient(r, _map, Team.users.value, _file)];

  Future<void> _pick() async {
    final files = await FilePicker.pickFiles(type: FileType.custom, allowedExtensions: const ['xlsx', 'csv']);
    if (files.isEmpty) return;
    final f = files.first;
    try {
      final rows = readSheet(f.name, await f.xFile.readAsBytes());
      // Header = first of the top rows that has a "name" column.
      var h = 0;
      for (var i = 0; i < rows.length && i < 6; i++) {
        if (rows[i].any((c) => importFields.first.$3.contains(normHead(c)))) {
          h = i;
          break;
        }
      }
      if (rows.length <= h + 1) throw const FormatException('The file has no client rows.');
      setState(() {
        _file = f.name;
        _head = rows[h];
        _rows = [
          for (final r in rows.sublist(h + 1))
            if (r.any((c) => c.trim().isNotEmpty)) r,
        ];
        _result = '';
        _map = matchColumns(_head);
      });
      _replan();
    } catch (e) {
      if (mounted) {
        showToast(context, e is FormatException ? e.message : 'Could not read the file: $e');
      }
    }
  }

  Future<void> _import() async {
    final plan = _plan;
    if (_map['name'] == null || plan == null) {
      showToast(context, 'Choose which column has the client name.');
      return;
    }
    setState(() {
      _busy = true;
      _progress = '';
    });
    var created = 0;
    try {
      // Fresh copy, in case someone changed clients while this page was open.
      _existing = await Pm.instance.allClientsOnce();
      _services = await Pm.instance.services().first;
      final p = planClientImport(_parsed(), _existing, {for (final s in _services) serviceKey(s.name)});
      final adds = _onlyFirst ? p.toAdd.take(1).toList() : p.toAdd;
      final updates = _onlyFirst ? (adds.isEmpty ? p.toUpdate.take(1).toList() : const <(ImportedClient, Client)>[]) : p.toUpdate;

      // Services named in the file but missing in Desk.
      final serviceIds = {for (final s in _services) serviceKey(s.name): s.id};
      for (final c in [...adds, for (final (n, _) in updates) n]) {
        for (final s in c.services) {
          if (serviceIds.containsKey(serviceKey(s))) continue;
          serviceIds[serviceKey(s)] = await Pm.instance.createService(s);
          created++;
        }
      }

      final ids = {for (final c in adds) c: Pm.instance.newClientId()};
      final byName = <String, String>{
        for (final c in _existing) nameKey(c.name): c.id,
        for (final e in ids.entries) nameKey(e.key.name): e.value,
      };
      String billTo(ImportedClient c, String selfId) {
        final id = c.billTo.isEmpty ? null : byName[nameKey(c.billTo)];
        return id == null || id == selfId ? '' : id;
      }

      final serviceClients = <String, Map<String, String>>{};
      void addServices(ImportedClient c, String id) {
        for (final s in c.services) {
          (serviceClients[serviceIds[serviceKey(s)]!] ??= {})[id] = _fy;
        }
      }

      final addData = <String, Map<String, dynamic>>{};
      for (final e in ids.entries) {
        addData[e.value] = {...e.key.data, 'billToClientId': billTo(e.key, e.value)};
        addServices(e.key, e.value);
      }
      final fills = <String, Map<String, dynamic>>{};
      for (final (n, c) in updates) {
        final bt = billTo(n, c.id);
        fills[c.id] = {...ClientImportPlan.fillFor(n, c), if (c.billToClientId.isEmpty && bt.isNotEmpty) 'billToClientId': bt};
        addServices(n, c.id);
      }
      final total = addData.length + fills.values.where((f) => f.isNotEmpty).length;
      await Pm.instance.importClients(
        adds: addData,
        fills: fills,
        serviceClients: serviceClients,
        progress: (d) {
          if (mounted) setState(() => _progress = 'Saved $d of $total clients…');
        },
      );
      final filled = fills.values.where((f) => f.isNotEmpty).length;
      final withSvc = [...adds, for (final (n, _) in updates) n].where((c) => c.services.isNotEmpty).length;
      _existing = await Pm.instance.allClientsOnce();
      _services = await Pm.instance.services().first;
      setState(() {
        _result = [
          '${adds.length} new client${adds.length == 1 ? '' : 's'} added.',
          if (updates.isNotEmpty) '${updates.length} already in RKP Desk: $filled got missing details, the rest had nothing missing.',
          if (withSvc > 0) '$withSvc clients got their recurring services (from FY $_fy).',
          if (created > 0) '$created new services were created. Open Services and set their due dates.',
          if (_onlyFirst && (p.toAdd.length + p.toUpdate.length) > 1)
            'Check this client in Clients. If it looks right, switch off "Only the first client" and import again.',
        ].join(' ');
        _progress = '';
      });
      _replan();
    } catch (e) {
      setState(() => _result = 'Stopped: $e. Importing again is safe; clients already saved are not added twice.');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Widget _planCard(ClientImportPlan p) {
    final inactive = p.toAdd.where((c) => c.data['active'] == false).length;
    final balances = [...p.toAdd, for (final (c, _) in p.toUpdate) c].where((c) => c.data['openingBalance'] != null).length;
    final billTo = [...p.toAdd, for (final (c, _) in p.toUpdate) c].where((c) => c.billTo.isNotEmpty).length;
    Widget line(IconData icon, String text, {Color? color}) => Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, size: 18, color: color ?? AppColors.brandBlue),
          const SizedBox(width: 8),
          Expanded(child: Text(text, style: const TextStyle(height: 1.4))),
        ],
      ),
    );
    const warn = Color(0xFFB45309);
    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          line(Icons.person_add_alt, '${p.toAdd.length} new clients will be added${inactive > 0 ? ' ($inactive of them inactive)' : ''}.'),
          if (p.toUpdate.isNotEmpty)
            line(
              Icons.published_with_changes,
              '${p.toUpdate.length} are already in RKP Desk: only their empty fields are filled and the file\'s services added.',
            ),
          if (p.repeated > 0)
            line(
              Icons.merge_type,
              '${p.repeated} rows repeat a client above (same PAN and same GSTIN, or no PAN and same name and mobile) and are merged into it.',
            ),
          if (p.blank > 0) line(Icons.remove_circle_outline, '${p.blank} rows without a name are skipped.'),
          line(Icons.autorenew, '${p.withServices} clients get recurring services from the file.'),
          if (balances > 0)
            line(Icons.account_balance_wallet_outlined, '$balances clients get an opening balance (positive = client owes, Dr).'),
          if (billTo > 0) line(Icons.receipt_long_outlined, '$billTo clients have a billing profile (bills go to another client).'),
          if (p.missingServices.isNotEmpty)
            line(
              Icons.add_circle_outline,
              'Not in Services yet, will be created: ${p.missingServices.join(', ')}. Better: import the Practive services report first.',
              color: warn,
            ),
          if (p.unknownUsers.isNotEmpty)
            line(
              Icons.group_off_outlined,
              'Not in Team, so not assigned: ${p.unknownUsers.toSet().join(', ')}. Add them in Team first if they should be.',
              color: warn,
            ),
          if (p.unknownBillTo.isNotEmpty)
            line(Icons.help_outline, 'Billing profile not found as a client, left empty: ${p.unknownBillTo.join(', ')}.', color: warn),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final p = _plan;
    final count = p == null ? 0 : p.toAdd.length + p.toUpdate.length;
    return InnerScaffold(
      title: 'Import clients',
      body: Align(
        alignment: Alignment.topLeft,
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 900),
          child: ListView(
            padding: const EdgeInsets.all(16),
            children: [
              AppCard(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text(
                      'In Practive, open Reports > Client report and export it to Excel or CSV. Choose that file here. '
                      'Client details, team members, opening balance, billing profile and recurring services are imported '
                      '(task counts are not). Columns are matched by their names; you can change any match below. '
                      'Same PAN with a different GSTIN is a separate client. Clients already in RKP Desk are not added twice, so importing again is safe.',
                      style: TextStyle(height: 1.5),
                    ),
                    const SizedBox(height: 12),
                    FilledButton.icon(
                      style: compactButton,
                      onPressed: _busy || _loading ? null : _pick,
                      icon: const Icon(Icons.upload_file),
                      label: Text(_loading ? 'Loading…' : (_file.isEmpty ? 'Choose file' : 'Choose another file')),
                    ),
                    if (_file.isNotEmpty) ...[
                      const SizedBox(height: 8),
                      Text('$_file · ${_rows.length} rows', style: const TextStyle(color: AppColors.textSecondary)),
                    ],
                  ],
                ),
              ),
              if (_head.isNotEmpty) ...[
                if (p != null) ...[const SectionHeader(title: 'What will happen'), _planCard(p)],
                const SectionHeader(title: 'Match columns'),
                AppCard(
                  child: Wrap(
                    spacing: 12,
                    runSpacing: 12,
                    children: [
                      for (final (key, label, _) in importFields)
                        SizedBox(
                          width: 260,
                          child: DropdownButtonFormField<int?>(
                            initialValue: _map[key],
                            isExpanded: true,
                            decoration: InputDecoration(labelText: label, isDense: true),
                            items: [
                              const DropdownMenuItem<int?>(value: null, child: Text('Not in file')),
                              for (var i = 0; i < _head.length; i++)
                                DropdownMenuItem<int?>(value: i, child: Text(_head[i].isEmpty ? 'Column ${i + 1}' : _head[i])),
                            ],
                            onChanged: (v) {
                              _map[key] = v;
                              _replan();
                            },
                          ),
                        ),
                    ],
                  ),
                ),
                const SectionHeader(title: 'Preview'),
                AppCard(
                  padding: const EdgeInsets.symmetric(vertical: 4),
                  child: Column(
                    children: [
                      for (final d in [for (final r in _rows.take(5)) importedClient(r, _map, Team.users.value, _file)])
                        ListTile(
                          dense: true,
                          title: Text(d.name.isEmpty ? '(no name)' : d.name, style: const TextStyle(fontWeight: FontWeight.w600)),
                          subtitle: Text(
                            [
                              [
                                d.data['type'],
                                d.pan,
                                d.gstin,
                                d.mobile,
                                d.data['email'],
                                d.data['group'],
                              ].where((e) => '$e'.isNotEmpty).join(' · '),
                              if (d.services.isNotEmpty) 'Recurring: ${d.services.join(', ')}',
                            ].join('\n'),
                          ),
                        ),
                    ],
                  ),
                ),
                const SizedBox(height: 8),
                SizedBox(
                  width: 320,
                  child: DropdownButtonFormField<String>(
                    initialValue: _fy,
                    isExpanded: true,
                    decoration: const InputDecoration(labelText: 'Recurring services start from FY', isDense: true),
                    items: [for (final f in fyChoices()) DropdownMenuItem(value: f, child: Text(f))],
                    onChanged: (v) => setState(() => _fy = v ?? _fy),
                  ),
                ),
                const Padding(
                  padding: EdgeInsets.only(top: 6),
                  child: Text(
                    'Tasks of recurring services are made automatically from this FY (periods of the last 60 days onwards). '
                    'Choose next year\'s FY if you do not want tasks for the current year in RKP Desk yet.',
                    style: TextStyle(color: AppColors.textSecondary, fontSize: 13, height: 1.4),
                  ),
                ),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  value: _onlyFirst,
                  onChanged: (v) => setState(() => _onlyFirst = v),
                  title: const Text('Only the first client (test)'),
                  subtitle: const Text('Import one client first and check it. Then switch this off to import all.'),
                ),
                const SizedBox(height: 8),
                Align(
                  alignment: Alignment.centerRight,
                  child: FilledButton(
                    style: compactButton,
                    onPressed: _busy || p == null || count == 0 ? null : _import,
                    child: Text(_busy ? 'Importing…' : (_onlyFirst ? 'Import first client' : 'Import $count clients')),
                  ),
                ),
                if (_progress.isNotEmpty) ...[const SizedBox(height: 8), Text(_progress)],
                if (_result.isNotEmpty) ...[const SizedBox(height: 12), AppCard(child: Text(_result, style: const TextStyle(height: 1.5)))],
              ],
            ],
          ),
        ),
      ),
    );
  }
}

/// Settings > Import services: the Practive "Services report" (Excel or
/// CSV). Reads only Service, Status, Recurring, Frequency, SAC, GST Rate and
/// Default Billing Rate. Services already in RKP Desk (same name) are skipped.
class ImportServicesScreen extends StatefulWidget {
  const ImportServicesScreen({super.key});

  @override
  State<ImportServicesScreen> createState() => _ImportServicesScreenState();
}

class _ImportServicesScreenState extends State<ImportServicesScreen> {
  String _file = '';
  List<ImportedService> _list = const [];

  /// Services already in Desk, by [serviceKey] -> id.
  Map<String, String> _have = const {};
  bool _busy = false;
  bool _updateExisting = true;
  String _result = '';

  @override
  void initState() {
    super.initState();
    Pm.instance.services().first.then((l) {
      if (mounted) setState(() => _have = {for (final s in l) serviceKey(s.name): s.id});
    });
  }

  bool _exists(ImportedService s) => _have.containsKey(s.key);

  /// New services the user unticked (e.g. an old name of a service that
  /// was renamed later).
  final Set<String> _skip = {};
  Iterable<ImportedService> get _toAdd => _list.where((s) => !_exists(s) && !_skip.contains(s.key));

  /// Existing services the file can give a due-date schedule or checklist.
  List<ImportedService> get _updatable => _list.where((s) => _exists(s) && s.scheduleData().isNotEmpty).toList();

  Future<void> _pick() async {
    final files = await FilePicker.pickFiles(type: FileType.custom, allowedExtensions: const ['xlsx', 'csv']);
    if (files.isEmpty) return;
    final f = files.first;
    try {
      final list = servicesFromSheet(readSheet(f.name, await f.xFile.readAsBytes()));
      setState(() {
        _file = f.name;
        _list = list;
        _skip.clear();
        _result = '';
      });
    } catch (e) {
      if (mounted) {
        showToast(context, e is FormatException ? e.message : 'Could not read the file: $e');
      }
    }
  }

  Future<void> _import() async {
    setState(() => _busy = true);
    var added = 0, updated = 0;
    try {
      final upd = _updateExisting ? _updatable : const <ImportedService>[];
      for (final s in upd) {
        await Pm.instance.updateService(_have[s.key]!, s.scheduleData());
        updated++;
      }
      for (final s in _toAdd.toList()) {
        final id = await Pm.instance.createService(s.name);
        await Pm.instance.updateService(id, s.toData());
        _have = {..._have, s.key: id};
        added++;
      }
      final skipped = _list.length - added - updated;
      final dated = _list.any((s) => s.schedule != null);
      setState(
        () => _result = [
          '$added service${added == 1 ? '' : 's'} added.',
          if (updated > 0) '$updated existing service${updated == 1 ? '' : 's'} got the due dates and checklist from the file.',
          if (skipped > 0) '$skipped already in RKP Desk, left as they are.',
          dated
              ? 'Choose the clients of each recurring service (client form or the service\'s Clients tab). Tasks are made only for those clients.'
              : 'Open each recurring service to set its due date and choose its clients. Tasks are made only for the clients you choose.',
        ].join(' '),
      );
    } catch (e) {
      setState(() => _result = 'Stopped after $added services: $e');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  String _line(ImportedService s) => [
    s.recurring ? 'Recurring, ${s.frequency}' : 'One-time',
    if (s.schedule != null) 'Due dates set',
    if (s.checklist.isNotEmpty) '${s.checklist.length} checklist steps',
    if (s.sac.isNotEmpty) 'SAC ${s.sac}',
    'GST ${s.gstPct.toStringAsFixed(0)}%',
    if (s.rate != null) 'Rate ₹ ${s.rate!.toStringAsFixed(0)}',
    if (!s.enabled) 'Inactive',
  ].join(' · ');

  @override
  Widget build(BuildContext context) {
    final newOnes = _toAdd.length;
    return InnerScaffold(
      title: 'Import services',
      body: Align(
        alignment: Alignment.topLeft,
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 900),
          child: ListView(
            padding: const EdgeInsets.all(16),
            children: [
              AppCard(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text(
                      'Choose the Practive Services report (.xlsx or .csv), or the services import sheet you filled for Practive. '
                      'Name, status, recurring, frequency, SAC, GST rate and billing rate are imported. The import sheet also gives '
                      'each recurring service its creation and due dates, checklist and document request. '
                      'Task counts and clients are not imported. Services already in RKP Desk are not added twice.',
                      style: TextStyle(height: 1.5),
                    ),
                    const SizedBox(height: 12),
                    FilledButton.icon(
                      style: compactButton,
                      onPressed: _busy ? null : _pick,
                      icon: const Icon(Icons.upload_file),
                      label: Text(_file.isEmpty ? 'Choose file' : 'Choose another file'),
                    ),
                    if (_file.isNotEmpty) ...[
                      const SizedBox(height: 8),
                      Text('$_file · ${_list.length} services, $newOnes new', style: const TextStyle(color: AppColors.textSecondary)),
                    ],
                  ],
                ),
              ),
              if (_list.isNotEmpty) ...[
                if (_updatable.isNotEmpty)
                  CheckboxListTile(
                    contentPadding: EdgeInsets.zero,
                    value: _updateExisting,
                    onChanged: (v) => setState(() => _updateExisting = v ?? true),
                    title: Text(
                      'Also give the ${_updatable.length} services already in RKP Desk their due dates and checklist from this file',
                    ),
                    subtitle: const Text('Name, rate, clients and everything else stay as they are.'),
                  ),
                const SizedBox(height: 12),
                Align(
                  alignment: Alignment.centerRight,
                  child: FilledButton(
                    style: compactButton,
                    onPressed: _busy || (newOnes == 0 && (!_updateExisting || _updatable.isEmpty)) ? null : _import,
                    child: Text(
                      _busy
                          ? 'Importing…'
                          : [
                              if (newOnes > 0 || !_updateExisting || _updatable.isEmpty) 'Import $newOnes new',
                              if (_updateExisting && _updatable.isNotEmpty) 'update ${_updatable.length}',
                            ].join(', '),
                    ),
                  ),
                ),
                if (_result.isNotEmpty) ...[const SizedBox(height: 12), AppCard(child: Text(_result, style: const TextStyle(height: 1.5)))],
                const SizedBox(height: 12),
                AppCard(
                  padding: const EdgeInsets.symmetric(vertical: 4),
                  child: Column(
                    children: [
                      for (final s in _list)
                        ListTile(
                          dense: true,
                          leading: Icon(
                            _exists(s) ? Icons.check_circle_outline : (s.recurring ? Icons.autorenew : Icons.design_services_outlined),
                            color: _exists(s) ? AppColors.textCaption : AppColors.brandBlue,
                          ),
                          title: Text(s.name, style: const TextStyle(fontWeight: FontWeight.w600)),
                          trailing: _exists(s)
                              ? null
                              : Checkbox(
                                  value: !_skip.contains(s.key),
                                  onChanged: (v) => setState(() => v == true ? _skip.remove(s.key) : _skip.add(s.key)),
                                ),
                          subtitle: Text(
                            _exists(s)
                                ? (_updateExisting && s.scheduleData().isNotEmpty
                                      ? 'Already in RKP Desk · due dates will be updated'
                                      : 'Already in RKP Desk')
                                : _line(s),
                          ),
                        ),
                    ],
                  ),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

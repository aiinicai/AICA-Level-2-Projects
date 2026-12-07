import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../../app/theme.dart';
import '../../data/periods.dart';
import '../../data/pm_models.dart';
import '../../data/pm_repo.dart';
import '../../widgets/common.dart';
import '../../widgets/pm_widgets.dart';
import '../top_bar.dart';
import 'clients_screen.dart';
import 'gst_lookup.dart';
import '../../widgets/toast.dart';

/// FY choices for "recurring from": three years back to one ahead.
List<String> fyChoices([DateTime? now]) {
  final y = fyStartYear(fyOf(now ?? DateTime.now()));
  return [for (var i = y - 3; i <= y + 1; i++) '$i-${((i + 1) % 100).toString().padLeft(2, '0')}'];
}

/// Add or edit a client (Admin), Practive layout: Basic Details, Contact
/// Details, Opening Balance, Recurring Services and Custom Fields. The same
/// form is used for New and Edit. Returns the client id on save.
class ClientEditScreen extends StatefulWidget {
  const ClientEditScreen({super.key, this.client});
  final Client? client;

  @override
  State<ClientEditScreen> createState() => _ClientEditScreenState();
}

class _ClientEditScreenState extends State<ClientEditScreen> {
  final _form = GlobalKey<FormState>();
  late final Map<String, TextEditingController> _t;
  late String _type;
  late bool _active, _allowLogin, _opening;
  late String _openingType;
  late String _billTo;
  late List<String> _users;
  late List<String> _tags;
  List<Service>? _services;

  /// Recurring services switched on for this client: service id -> FY.
  final Map<String, String> _on = {};
  bool _busy = false;

  static const _fields = [
    'name', 'contactPerson', 'pan', 'gstin', 'cin', 'tan', 'mobile', 'mobile2', 'email', 'address', 'city', 'pincode', //
    'state', 'group', 'fileNo', 'dob', 'openingBalance',
  ];

  @override
  void initState() {
    super.initState();
    final c = widget.client;
    final v = {
      'name': c?.name,
      'contactPerson': c?.contactPerson,
      'pan': c?.pan,
      'gstin': c?.gstin,
      'cin': c?.cin,
      'tan': c?.tan,
      'mobile': c?.mobile,
      'mobile2': c?.mobile2,
      'email': c?.email,
      'address': c?.address,
      'city': c?.city,
      'pincode': c?.pincode,
      'state': c?.state,
      'group': c?.group,
      'fileNo': c?.fileNo,
      'dob': c?.dob,
      'openingBalance': c?.openingBalance == null ? '' : c!.openingBalance!.toStringAsFixed(2),
    };
    _t = {for (final f in _fields) f: TextEditingController(text: v[f] ?? '')};
    _type = c?.type ?? 'Individual';
    _active = c?.active ?? true;
    _allowLogin = c?.allowLogin ?? false;
    _opening = c?.openingBalance != null;
    _openingType = c?.openingBalanceType ?? 'Dr';
    _billTo = c?.billToClientId ?? '';
    _users = [...?c?.assignedUsers];
    _tags = [...?c?.tags];
    _t['gstin']!.addListener(_onGstin);
    Pm.instance
        .services()
        .first
        .then((all) {
          if (!mounted) return;
          final list = all.where((s) => s.recurring && (s.enabled || (c != null && s.clientIds.contains(c.id)))).toList();
          setState(() {
            _services = list;
            if (c != null) {
              for (final s in list) {
                if (s.clientIds.contains(c.id)) _on[s.id] = s.clientFrom[c.id] ?? fyOf(DateTime.now());
              }
            }
          });
        })
        .catchError((_) {
          if (mounted) setState(() => _services = const []);
        });
  }

  @override
  void dispose() {
    for (final c in _t.values) {
      c.dispose();
    }
    super.dispose();
  }

  /// GSTIN typed: PAN and state come from the number itself.
  void _onGstin() {
    final f = gstinFacts(_t['gstin']!.text);
    if (f == null) return;
    if (_t['pan']!.text.trim().isEmpty) _t['pan']!.text = f.pan;
    if (_t['state']!.text.trim().isEmpty && f.state.isNotEmpty) _t['state']!.text = f.state;
  }

  Future<void> _fetchGst() async {
    final g = _t['gstin']!.text.trim().toUpperCase();
    if (gstinFacts(g) == null) {
      showToast(context, 'Enter a valid 15-character GSTIN first.');
      return;
    }
    final r = await showGstLookup(context, g);
    if (r == null || !mounted) return;
    setState(() {
      if (r.legalName.isNotEmpty) _t['name']!.text = r.tradeName.isNotEmpty && _t['name']!.text.trim().isEmpty ? r.tradeName : r.legalName;
      if (r.address.isNotEmpty) _t['address']!.text = r.address;
      if (r.state.isNotEmpty) _t['state']!.text = r.state;
      final t = gstTypeToClientType(r.constitution);
      if (t != null) _type = t;
    });
  }

  Future<void> _pickDob() async {
    final cur = DateTime.tryParse(_t['dob']!.text.trim());
    final d = await showDatePicker(
      context: context,
      initialDate: cur ?? DateTime(1985),
      firstDate: DateTime(1900),
      lastDate: DateTime.now(),
      helpText: 'Date of birth / incorporation',
    );
    if (d != null) setState(() => _t['dob']!.text = '${d.year}-${_two(d.month)}-${_two(d.day)}');
  }

  static String _two(int n) => n.toString().padLeft(2, '0');

  String? _check(String f, String v) {
    v = v.trim().toUpperCase();
    if (f == 'name' && v.isEmpty) return 'Enter the client name';
    if (v.isEmpty) return null;
    final phone = RegExp(r'^(\+?91)?[6-9]\d{9}$');
    return switch (f) {
      'pan' => validPan(v) ? null : 'PAN looks wrong (e.g. ABCDE1234F)',
      'gstin' => gstinFacts(v) != null ? null : 'GSTIN looks wrong (15 characters)',
      'tan' => validTan(v) ? null : 'TAN looks wrong (e.g. PTNA12345B)',
      'mobile' || 'mobile2' => phone.hasMatch(v.replaceAll(RegExp(r'[\s-]'), '')) ? null : 'Enter a 10-digit mobile',
      'email' => RegExp(r'^[^@\s]+@[^@\s]+\.[^@\s]+$').hasMatch(v) ? null : 'Email looks wrong',
      'pincode' => RegExp(r'^\d{6}$').hasMatch(v) ? null : 'Pincode has 6 digits',
      'openingBalance' => double.tryParse(v.replaceAll(',', '')) == null ? 'Enter an amount' : null,
      _ => null,
    };
  }

  Future<void> _save() async {
    if (!_form.currentState!.validate()) return;
    setState(() => _busy = true);
    try {
      final ob = _opening ? double.tryParse(_t['openingBalance']!.text.replaceAll(',', '').trim()) : null;
      final id = await Pm.instance.saveClient(widget.client?.id, {
        for (final f in _fields)
          if (f != 'openingBalance') f: _t[f]!.text.trim(),
        'mobile': _t['mobile']!.text.replaceAll(RegExp(r'[\s-]'), ''),
        'mobile2': _t['mobile2']!.text.replaceAll(RegExp(r'[\s-]'), ''),
        'type': _type,
        'active': _active,
        'allowLogin': _allowLogin,
        'assignedUsers': _users,
        'tags': _tags,
        'openingBalance': ob,
        'openingBalanceType': _openingType,
        'billToClientId': _billTo == widget.client?.id ? '' : _billTo,
      });
      final services = _services;
      if (services != null) await Pm.instance.setClientServices(id, services, _on);
      if (mounted) {
        showToast(context, widget.client == null ? 'Client added' : 'Client saved');
        Navigator.of(context).pop(id);
      }
    } catch (e) {
      if (mounted) showToast(context, 'Could not save: $e', error: true);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Widget _field(
    String f,
    String label, {
    TextInputType? kb,
    bool caps = false,
    int lines = 1,
    Widget? suffix,
    int? max,
    bool readOnly = false,
    VoidCallback? onTap,
  }) => TextFormField(
    controller: _t[f],
    keyboardType: kb,
    maxLines: lines,
    maxLength: max,
    readOnly: readOnly,
    onTap: onTap,
    textCapitalization: caps ? TextCapitalization.characters : TextCapitalization.words,
    inputFormatters: caps ? [UpperCaseFormatter()] : null,
    validator: (v) => _check(f, v ?? ''),
    decoration: InputDecoration(labelText: label, suffixIcon: suffix, counterText: ''),
  );

  /// Lays fields out two (or three) per row on a wide screen, one per row
  /// on a phone.
  Widget _grid(List<Widget> items, {int cols = 2}) => LayoutBuilder(
    builder: (context, c) {
      final n = c.maxWidth >= 640 ? cols : 1;
      final w = (c.maxWidth - 16 * (n - 1)) / n;
      return Wrap(
        spacing: 16,
        runSpacing: 14,
        children: [for (final i in items) SizedBox(width: w, child: i)],
      );
    },
  );

  Widget _card(String title, List<Widget> children, {Widget? trailing}) => Padding(
    padding: const EdgeInsets.only(bottom: 14),
    child: AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(title, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
              ),
              ?trailing,
            ],
          ),
          const SizedBox(height: 14),
          ...children,
        ],
      ),
    ),
  );

  Widget _basic() => _card(
    'Basic Details',
    [
      Row(
        children: [
          CircleAvatar(
            radius: 30,
            backgroundColor: AppColors.brandBlueSoft,
            child: Text(
              _t['name']!.text.trim().isEmpty ? '?' : _t['name']!.text.trim()[0].toUpperCase(),
              style: const TextStyle(fontSize: 24, fontWeight: FontWeight.w700, color: AppColors.brandBlue),
            ),
          ),
          const SizedBox(width: 14),
          Expanded(child: _field('name', 'Client name *')),
        ],
      ),
      const SizedBox(height: 14),
      _grid([
        _field('fileNo', 'File no.'),
        DropdownButtonFormField<String>(
          initialValue: clientTypes.contains(_type) ? _type : 'Other',
          decoration: const InputDecoration(labelText: 'Client type *'),
          items: [for (final t in clientTypes) DropdownMenuItem(value: t, child: Text(t))],
          onChanged: (v) => setState(() => _type = v ?? _type),
        ),
        _field('group', 'Group'),
        _field('pan', 'PAN', caps: true, max: 10),
        _field(
          'gstin',
          'GSTIN',
          caps: true,
          max: 15,
          suffix: TextButton(onPressed: _fetchGst, child: const Text('Fetch details')),
        ),
        _field('contactPerson', 'Contact person'),
        _billToField(),
        _field(
          'dob',
          'Date of birth / incorporation',
          readOnly: true,
          onTap: _pickDob,
          suffix: const Icon(Icons.calendar_today_outlined, size: 18),
        ),
      ]),
      const SizedBox(height: 14),
      StaffPicker(selected: _users, label: 'Users', onChanged: (u) => setState(() => _users = u)),
      const SizedBox(height: 12),
      TagEditor(tags: _tags, onChanged: (t) => setState(() => _tags = t)),
      const SizedBox(height: 6),
      SwitchListTile(
        contentPadding: EdgeInsets.zero,
        title: const Text('Allow login in RKP Connect'),
        subtitle: const Text('The client can see their work status and documents after linking.'),
        value: _allowLogin,
        onChanged: (v) => setState(() => _allowLogin = v),
      ),
    ],
    trailing: Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Text(_active ? 'Active' : 'Inactive', style: const TextStyle(color: AppColors.textSecondary)),
        Switch(value: _active, onChanged: (v) => setState(() => _active = v)),
      ],
    ),
  );

  /// Billing profile (Bill to): type to search all clients and pick one.
  Widget _billToField() {
    final all = ClientCache.clients.value;
    final cur = all.where((c) => c.id == _billTo).firstOrNull;
    return InputDecorator(
      decoration: InputDecoration(
        labelText: 'Billing profile (bill to)',
        helperText: 'Whose name the invoices carry. Leave empty to bill this client.',
        suffixIcon: _billTo.isEmpty
            ? const Icon(Icons.search, size: 20)
            : IconButton(tooltip: 'Clear', icon: const Icon(Icons.close, size: 18), onPressed: () => setState(() => _billTo = '')),
      ),
      child: InkWell(
        onTap: () async {
          final list = all.where((c) => c.id != widget.client?.id).toList();
          final x = await pickClient(context, list);
          if (x != null) setState(() => _billTo = x.id);
        },
        child: Text(
          cur != null ? clientLabel(cur) : (_billTo.isEmpty ? 'Same client' : 'Selected client'),
          style: TextStyle(color: cur == null ? AppColors.textCaption : null),
        ),
      ),
    );
  }

  Widget _contact() => _card('Contact Details', [
    _grid([
      _field('mobile', 'Mobile', kb: TextInputType.phone),
      _field('mobile2', 'Secondary mobile', kb: TextInputType.phone),
      _field('email', 'Email', kb: TextInputType.emailAddress),
    ], cols: 3),
    const SizedBox(height: 14),
    _field('address', 'Address', lines: 2),
    const SizedBox(height: 14),
    _grid([_field('city', 'City'), _field('pincode', 'Pincode', kb: TextInputType.number, max: 6), _field('state', 'State')], cols: 3),
  ]);

  Widget _openingCard() => _card('Opening Balance', [
    if (!_opening)
      const Text('Turn on to enter the balance carried forward in this client\'s ledger.', style: TextStyle(color: AppColors.textSecondary))
    else
      _grid([
        _field('openingBalance', 'Amount (₹)', kb: const TextInputType.numberWithOptions(decimal: true)),
        DropdownButtonFormField<String>(
          initialValue: _openingType,
          decoration: const InputDecoration(labelText: 'Type'),
          items: const [
            DropdownMenuItem(value: 'Dr', child: Text('Receivable (Dr)')),
            DropdownMenuItem(value: 'Cr', child: Text('Advance received (Cr)')),
          ],
          onChanged: (v) => setState(() => _openingType = v ?? 'Dr'),
        ),
      ]),
  ], trailing: Switch(value: _opening, onChanged: (v) => setState(() => _opening = v)));

  Widget _recurring() {
    final list = _services;
    final fys = fyChoices();
    return _card('Recurring Services', [
      const Text(
        'Switch on the services this client takes. Their tasks are then created automatically from the chosen financial year.',
        style: TextStyle(color: AppColors.textSecondary, height: 1.4),
      ),
      const SizedBox(height: 8),
      if (list == null)
        const Padding(
          padding: EdgeInsets.all(12),
          child: Center(child: CircularProgressIndicator()),
        )
      else if (list.isEmpty)
        const Text('No recurring services yet. Add them under Services.')
      else ...[
        const Padding(
          padding: EdgeInsets.symmetric(vertical: 6),
          child: Row(
            children: [
              Expanded(child: Text('SERVICE', style: _head)),
              SizedBox(width: 130, child: Text('FROM FY', style: _head)),
              SizedBox(
                width: 64,
                child: Text('ENABLE', style: _head, textAlign: TextAlign.center),
              ),
            ],
          ),
        ),
        const Divider(height: 1),
        for (final s in list)
          Container(
            decoration: const BoxDecoration(
              border: Border(bottom: BorderSide(color: AppColors.cardStroke)),
            ),
            padding: const EdgeInsets.symmetric(vertical: 2),
            child: Row(
              children: [
                Expanded(
                  child: Text.rich(
                    TextSpan(
                      text: s.name,
                      children: [
                        TextSpan(
                          text: '  ${s.frequencyLabel}',
                          style: const TextStyle(fontSize: 12, color: AppColors.textCaption),
                        ),
                      ],
                    ),
                  ),
                ),
                SizedBox(
                  width: 130,
                  child: _on.containsKey(s.id)
                      ? DropdownButton<String>(
                          value: fys.contains(_on[s.id]) ? _on[s.id] : null,
                          hint: Text(_on[s.id] ?? ''),
                          isDense: true,
                          underline: const SizedBox.shrink(),
                          items: [for (final f in fys) DropdownMenuItem(value: f, child: Text('FY $f'))],
                          onChanged: (v) => setState(() => _on[s.id] = v ?? _on[s.id]!),
                        )
                      : const SizedBox.shrink(),
                ),
                SizedBox(
                  width: 64,
                  child: Switch(
                    value: _on.containsKey(s.id),
                    onChanged: (v) => setState(() => v ? _on[s.id] = fyOf(DateTime.now()) : _on.remove(s.id)),
                  ),
                ),
              ],
            ),
          ),
      ],
    ]);
  }

  static const _head = TextStyle(fontSize: 11.5, fontWeight: FontWeight.w700, color: AppColors.textCaption, letterSpacing: 0.4);

  Widget _custom() => _card('Custom Fields', [
    _grid([_field('cin', 'CIN / LLPIN', caps: true, max: 21), _field('tan', 'TAN', caps: true, max: 10)]),
  ]);

  @override
  Widget build(BuildContext context) => InnerScaffold(
    title: widget.client == null ? 'New Client' : 'Edit Client',
    actions: [
      Padding(
        padding: const EdgeInsets.only(right: 12),
        child: FilledButton(style: compactButton, onPressed: _busy ? null : _save, child: Text(_busy ? 'Saving…' : 'Save')),
      ),
    ],
    body: Form(
      key: _form,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 980),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  _basic(),
                  _contact(),
                  _openingCard(),
                  _recurring(),
                  _custom(),
                  Align(
                    alignment: Alignment.centerRight,
                    child: FilledButton(onPressed: _busy ? null : _save, child: Text(_busy ? 'Saving…' : 'Save')),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    ),
  );
}

class UpperCaseFormatter extends TextInputFormatter {
  @override
  TextEditingValue formatEditUpdate(TextEditingValue oldValue, TextEditingValue newValue) =>
      newValue.copyWith(text: newValue.text.toUpperCase());
}

class TagEditor extends StatefulWidget {
  const TagEditor({super.key, required this.tags, required this.onChanged});
  final List<String> tags;
  final ValueChanged<List<String>> onChanged;

  @override
  State<TagEditor> createState() => _TagEditorState();
}

class _TagEditorState extends State<TagEditor> {
  final _c = TextEditingController();

  @override
  void dispose() {
    _c.dispose();
    super.dispose();
  }

  void _add() {
    final t = _c.text.trim();
    if (t.isEmpty || widget.tags.contains(t)) return;
    widget.onChanged([...widget.tags, t]);
    _c.clear();
  }

  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      TextField(
        controller: _c,
        decoration: InputDecoration(
          labelText: 'Tags',
          hintText: 'Type a tag and press Enter',
          suffixIcon: IconButton(icon: const Icon(Icons.add), onPressed: _add),
        ),
        onSubmitted: (_) => _add(),
      ),
      if (widget.tags.isNotEmpty) ...[
        const SizedBox(height: 6),
        Wrap(
          spacing: 6,
          runSpacing: 6,
          children: [
            for (final t in widget.tags) InputChip(label: Text(t), onDeleted: () => widget.onChanged([...widget.tags]..remove(t))),
          ],
        ),
      ],
    ],
  );
}

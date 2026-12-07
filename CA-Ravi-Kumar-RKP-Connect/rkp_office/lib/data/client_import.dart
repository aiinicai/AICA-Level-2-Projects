import 'models.dart';
import 'pm_models.dart';
import 'service_import.dart' show serviceKey;

/// Client fields that can be filled from an import, with the column names
/// Practive and common Excel sheets use for them.
const importFields = <(String, String, List<String>)>[
  ('name', 'Client name', ['client name', 'name', 'display name', 'business name', 'legal name', 'trade name', 'company name', 'client']),
  ('type', 'Type', ['type', 'client type', 'entity type', 'constitution', 'constitution of business']),
  ('contactPerson', 'Contact person', ['contact person', 'contact name', 'authorised person', 'authorized person']),
  ('pan', 'PAN', ['pan', 'pan no', 'pan number']),
  ('gstin', 'GSTIN', ['gstin', 'gst', 'gst no', 'gst number', 'gstin uin', 'gstin no']),
  ('cin', 'CIN / LLPIN', ['cin', 'cin no', 'llpin', 'cin llpin']),
  ('tan', 'TAN', ['tan', 'tan no', 'tan number']),
  (
    'mobile',
    'Mobile',
    ['mobile', 'mobile no', 'mobile number', 'phone', 'phone no', 'phone number', 'contact no', 'contact number', 'whatsapp'],
  ),
  ('mobile2', 'Second mobile', ['sec mobile', 'secondary mobile', 'alternate mobile', 'mobile 2', 'other mobile']),
  ('email', 'Email', ['email', 'email id', 'e mail', 'email address', 'mail']),
  ('address', 'Address', ['address', 'billing address', 'full address']),
  ('city', 'City', ['city', 'town']),
  ('pincode', 'Pincode', ['pincode', 'pin code', 'pin', 'postal code']),
  ('state', 'State', ['state', 'state name']),
  ('dob', 'Date of birth', ['dob', 'date of birth', 'birth date']),
  ('status', 'Status', ['status', 'client status']),
  ('users', 'Team members', ['users', 'team', 'team members', 'assigned to', 'staff']),
  ('group', 'Group', ['group', 'client group', 'group name']),
  ('fileNo', 'File no.', ['file no', 'file number', 'file', 'client code', 'code', 'client id']),
  ('tags', 'Tags', ['tags', 'tag', 'labels']),
  ('services', 'Recurring services', ['recurring services', 'recurring service']),
  ('availed', 'Availed services', ['availed services', 'services', 'availed service']),
  ('balance', 'Balance', ['balance', 'opening balance', 'closing balance', 'outstanding']),
  ('billTo', 'Billing profile', ['billing profile', 'bill to', 'billed to']),
];

/// Keys of [importFields] that are not plain text fields of a client.
const _special = {'type', 'tags', 'mobile', 'mobile2', 'status', 'users', 'services', 'availed', 'balance', 'billTo'};

/// Plain text client fields that an import may fill on a client already in
/// Desk when they are empty there.
const fillableFields = [
  'contactPerson', 'pan', 'gstin', 'cin', 'tan', 'mobile', 'mobile2', 'email', 'address', 'city', //
  'pincode', 'state', 'dob', 'group', 'fileNo',
];

String normHead(String s) => s.toLowerCase().replaceAll(RegExp(r'[^a-z0-9]+'), ' ').trim();

/// Name for matching: case, spaces and punctuation ignored.
String nameKey(String s) => s.toLowerCase().replaceAll(RegExp(r'[^a-z0-9]'), '');

String mobile10(String raw) {
  final d = raw.replaceAll(RegExp(r'\D'), '');
  return d.length > 10 ? d.substring(d.length - 10) : d;
}

/// Matches each [importFields] key to a column of [head] by its name.
Map<String, int?> matchColumns(List<String> head) {
  final map = <String, int?>{};
  final used = <int>{};
  for (final (key, _, names) in importFields) {
    for (var i = 0; i < head.length; i++) {
      if (!used.contains(i) && names.contains(normHead(head[i]))) {
        map[key] = i;
        used.add(i);
        break;
      }
    }
  }
  return map;
}

String guessClientType(String raw) {
  final s = normHead(raw);
  for (final t in clientTypes) {
    if (normHead(t) == s) return t;
  }
  if (s.contains('llp')) return 'LLP';
  if (s.contains('partner')) return 'Partnership Firm';
  if (s.contains('propriet')) return 'Proprietorship';
  if (s.contains('opc') || s.contains('one person')) return 'One Person Company';
  if (s.contains('private')) return 'Private Limited';
  if (s.contains('public') || s.contains('limited company')) return 'Public Limited';
  for (final t in clientTypes) {
    if (s.isNotEmpty && normHead(t).contains(s)) return t;
  }
  return s == 'other' && clientTypes.contains('Other') ? 'Other' : 'Individual';
}

List<String> _list(String s) => [
  for (final t in s.split(RegExp('[,;]')))
    if (t.trim().isNotEmpty) t.trim().replaceAll(RegExp(r'\s+'), ' '),
];

/// One client row of the file.
class ImportedClient {
  ImportedClient({
    required this.data,
    required this.services,
    required this.billTo,
    required this.unknownUsers,
  });

  /// Client fields as saved by Pm.saveClient.
  final Map<String, dynamic> data;

  /// Names of the recurring services this client takes.
  final List<String> services;

  /// Billing profile: name of the client the bills go to ('' = itself).
  String billTo;

  /// Team names in the file that match no team member.
  final List<String> unknownUsers;

  String get name => '${data['name']}';
  String get pan => '${data['pan']}';
  String get gstin => '${data['gstin']}';
  String get mobile => '${data['mobile']}';

  /// Folds a repeated row of the same client into this one: empty fields
  /// filled, services and tags added.
  void absorb(ImportedClient o) {
    for (final k in fillableFields) {
      if ('${data[k] ?? ''}'.isEmpty && '${o.data[k] ?? ''}'.isNotEmpty) data[k] = o.data[k];
    }
    for (final s in o.services) {
      if (!services.any((x) => serviceKey(x) == serviceKey(s))) services.add(s);
    }
    for (final k in ['tags', 'assignedUsers']) {
      final l = data[k] as List<String>;
      for (final t in o.data[k] as List<String>) {
        if (!l.contains(t)) l.add(t);
      }
    }
    if (data['openingBalance'] == null && o.data['openingBalance'] != null) {
      data['openingBalance'] = o.data['openingBalance'];
      data['openingBalanceType'] = o.data['openingBalanceType'];
    }
    if (billTo.isEmpty && o.billTo.isNotEmpty) billTo = o.billTo;
  }
}

/// Reads one row. [team] is used to turn Practive user names into team
/// member emails.
ImportedClient importedClient(List<String> r, Map<String, int?> map, List<OfficeUser> team, String file) {
  String cell(String key) {
    final i = map[key];
    return i == null || i >= r.length ? '' : r[i].trim();
  }

  final status = normHead(cell('status'));
  final users = <String>[];
  final unknown = <String>[];
  for (final n in _list(cell('users'))) {
    final key = normHead(n);
    OfficeUser? hit;
    for (final u in team) {
      final names = {normHead(u.name), normHead(u.email), normHead(u.email.split('@').first)};
      if (names.contains(key) || names.any((x) => x.isNotEmpty && (x.contains(key) || key.contains(x)))) {
        hit = u;
        break;
      }
    }
    if (hit == null) {
      unknown.add(n);
    } else if (!users.contains(hit.email)) {
      users.add(hit.email);
    }
  }
  // Practive: positive balance = client owes (Dr), negative = advance (Cr).
  final bal = double.tryParse(cell('balance').replaceAll(RegExp(r'[^0-9.\-]'), ''));
  // The Recurring Services column is the client's recurring list in
  // Practive; Availed Services is used only when there is no such column.
  final services = _list(map['services'] != null ? cell('services') : cell('availed'));
  final seen = <String>{};
  services.retainWhere((s) => seen.add(serviceKey(s)));
  return ImportedClient(
    data: {
      for (final (k, _, _) in importFields)
        if (!_special.contains(k)) k: k == 'name' ? cell(k).replaceAll(RegExp(r'\s+'), ' ') : cell(k),
      'pan': cell('pan').toUpperCase(),
      'gstin': cell('gstin').toUpperCase(),
      'type': guessClientType(cell('type')),
      'mobile': mobile10(cell('mobile')),
      'mobile2': mobile10(cell('mobile2')),
      'tags': _list(cell('tags')),
      'active': status.isEmpty || status == 'active',
      'allowLogin': false,
      'assignedUsers': users,
      'openingBalance': bal == null || bal == 0 ? null : bal.abs(),
      'openingBalanceType': bal != null && bal < 0 ? 'Cr' : 'Dr',
      'importedFrom': file,
    },
    services: services,
    billTo: cell('billTo').replaceAll(RegExp(r'\s+'), ' '),
    unknownUsers: unknown,
  );
}

/// The facts used to tell whether two rows are the same client.
class ClientKey {
  ClientKey(String name, String pan, String gstin, String mobile)
    : name = nameKey(name),
      pan = pan.trim().toUpperCase(),
      gstin = gstin.trim().toUpperCase(),
      mobile = mobile10(mobile);
  factory ClientKey.of(ImportedClient c) => ClientKey(c.name, c.pan, c.gstin, c.mobile);
  factory ClientKey.ofClient(Client c) => ClientKey(c.name, c.pan, c.gstin, c.mobile);
  final String name, pan, gstin, mobile;

  /// Ravi's rule (30 Nov 2026): with a PAN on both sides, the same client
  /// only when PAN and GSTIN are both the same (two rows without GSTIN count
  /// as the same GSTIN); a different GSTIN, or GSTIN on one side only, is a
  /// separate client. Same GSTIN is always the same client. Without PAN:
  /// same name and mobile. Several clients can share one mobile (a family),
  /// so mobile alone never makes a duplicate.
  bool same(ClientKey o) {
    if (gstin.isNotEmpty && gstin == o.gstin) return true;
    if (pan.isNotEmpty && o.pan.isNotEmpty) return pan == o.pan && gstin == o.gstin;
    if (gstin.isNotEmpty && o.gstin.isNotEmpty) return false;
    if (name != o.name) return false;
    return mobile == o.mobile || mobile.isEmpty || o.mobile.isEmpty;
  }
}

/// What an import will do, worked out before anything is written.
class ClientImportPlan {
  /// New clients (repeated rows already folded in).
  final List<ImportedClient> toAdd = [];

  /// Rows that match a client already in Desk, with that client.
  final List<(ImportedClient, Client)> toUpdate = [];

  int repeated = 0, blank = 0;

  /// Service names in the file that are not in Desk (created on import).
  final Set<String> missingServices = {};
  final Set<String> unknownUsers = {};

  /// Billing profile names that match no client.
  final Set<String> unknownBillTo = {};

  int get withServices => [...toAdd, for (final (c, _) in toUpdate) c].where((c) => c.services.isNotEmpty).length;

  /// For a client already in Desk: the fields the import fills (only ones
  /// that are empty there).
  static Map<String, dynamic> fillFor(ImportedClient n, Client c) {
    final have = {
      'contactPerson': c.contactPerson, 'pan': c.pan, 'gstin': c.gstin, 'cin': c.cin, 'tan': c.tan, //
      'mobile': c.mobile, 'mobile2': c.mobile2, 'email': c.email, 'address': c.address, 'city': c.city,
      'pincode': c.pincode, 'state': c.state, 'dob': c.dob, 'group': c.group, 'fileNo': c.fileNo,
    };
    return {
      for (final k in fillableFields)
        if ((have[k] ?? '').isEmpty && '${n.data[k] ?? ''}'.isNotEmpty) k: n.data[k],
      if (c.tags.isEmpty && (n.data['tags'] as List).isNotEmpty) 'tags': n.data['tags'],
      if (c.assignedUsers.isEmpty && (n.data['assignedUsers'] as List).isNotEmpty) 'assignedUsers': n.data['assignedUsers'],
      if (c.openingBalance == null && n.data['openingBalance'] != null) ...{
        'openingBalance': n.data['openingBalance'],
        'openingBalanceType': n.data['openingBalanceType'],
      },
    };
  }
}

/// [serviceKeys]: services already in Desk, by serviceKey(name).
ClientImportPlan planClientImport(List<ImportedClient> rows, List<Client> existing, Set<String> serviceKeys) {
  final plan = ClientImportPlan();
  final have = [for (final c in existing) (ClientKey.ofClient(c), c)];
  final added = <(ClientKey, ImportedClient)>[];
  final updated = <String, ImportedClient>{};
  for (final r in rows) {
    if (r.name.trim().isEmpty) {
      plan.blank++;
      continue;
    }
    plan.unknownUsers.addAll(r.unknownUsers);
    for (final s in r.services) {
      if (!serviceKeys.contains(serviceKey(s))) plan.missingServices.add(s);
    }
    final k = ClientKey.of(r);
    final old = have.where((h) => h.$1.same(k)).firstOrNull;
    if (old != null) {
      final prev = updated[old.$2.id];
      if (prev != null) {
        prev.absorb(r);
        plan.repeated++;
      } else {
        updated[old.$2.id] = r;
        plan.toUpdate.add((r, old.$2));
      }
      continue;
    }
    final twin = added.where((a) => a.$1.same(k)).firstOrNull;
    if (twin != null) {
      twin.$2.absorb(r);
      plan.repeated++;
      continue;
    }
    added.add((k, r));
    plan.toAdd.add(r);
  }
  final names = {for (final c in existing) nameKey(c.name), for (final c in plan.toAdd) nameKey(c.name)};
  for (final r in [...plan.toAdd, for (final (c, _) in plan.toUpdate) c]) {
    if (r.billTo.isNotEmpty && !names.contains(nameKey(r.billTo))) plan.unknownBillTo.add(r.billTo);
  }
  return plan;
}

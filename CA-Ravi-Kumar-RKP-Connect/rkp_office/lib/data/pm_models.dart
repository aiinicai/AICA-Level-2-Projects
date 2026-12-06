import 'dart:ui' show Color;

import 'package:cloud_firestore/cloud_firestore.dart';

import '../app/theme.dart';
import 'periods.dart';

/// Practice management (Phase 4A): clients, services, tasks, renewals.

DateTime? _date(Object? v) => switch (v) {
  Timestamp t => t.toDate(),
  DateTime d => d,
  String s when s.isNotEmpty => DateTime.tryParse(s),
  _ => null,
};

List<String> _strings(Object? v) =>
    v is List ? [for (final e in v) '$e'] : const [];
String _s(Map<String, dynamic> d, String k) => '${d[k] ?? ''}'.trim();
int _i(Object? v, [int def = 0]) =>
    v is num ? v.toInt() : int.tryParse('${v ?? ''}') ?? def;
double? _n(Object? v) =>
    v is num ? v.toDouble() : double.tryParse('${v ?? ''}');

// ---------------------------------------------------------------- Clients

const clientTypes = [
  'Individual',
  'Proprietorship',
  'Partnership Firm',
  'LLP',
  'Private Limited',
  'Public Limited',
  'One Person Company',
  'HUF',
  'Trust',
  'Society',
  'AOP / BOI',
  'Government',
  'Other',
];

class Client {
  Client(this.id, Map<String, dynamic> d)
    : type = _s(d, 'type').isEmpty ? 'Individual' : _s(d, 'type'),
      name = _s(d, 'name'),
      contactPerson = _s(d, 'contactPerson'),
      pan = _s(d, 'pan').toUpperCase(),
      gstin = _s(d, 'gstin').toUpperCase(),
      cin = _s(d, 'cin').toUpperCase(),
      tan = _s(d, 'tan').toUpperCase(),
      mobile = _s(d, 'mobile'),
      mobile2 = _s(d, 'mobile2'),
      city = _s(d, 'city'),
      pincode = _s(d, 'pincode'),
      dob = _s(d, 'dob'),
      email = _s(d, 'email'),
      alternateEmail = _s(d, 'alternateEmail'),
      address = _s(d, 'address'),
      state = _s(d, 'state'),
      group = _s(d, 'group'),
      fileNo = _s(d, 'fileNo'),
      tags = _strings(d['tags']),
      assignedUsers = _strings(d['assignedUsers']),
      active = d['active'] != false,
      allowLogin = d['allowLogin'] == true,
      linkedUids = _strings(d['linkedUids']),
      driveFolderId = _s(d, 'driveFolderId'),
      billToClientId = _s(d, 'billToClientId'),
      openingBalance = (d['openingBalance'] as num?)?.toDouble(),
      openingBalanceType = _s(d, 'openingBalanceType').isEmpty
          ? 'Dr'
          : _s(d, 'openingBalanceType'),
      createdAt = _date(d['createdAt']);

  final String id;
  final String type,
      name,
      contactPerson,
      pan,
      gstin,
      cin,
      tan,
      mobile,
      email,
      alternateEmail,
      address,
      state,
      group,
      fileNo;
  final String mobile2, city, pincode, dob;
  final List<String> tags, assignedUsers, linkedUids;
  final bool active, allowLogin;
  final String driveFolderId;

  /// Billing profile: the client whose name goes on this client's invoices
  /// (e.g. one firm for a whole group). Empty = bill this client itself.
  final String billToClientId;

  /// Opening balance for the ledger; null when not set. Dr = client owes.
  final double? openingBalance;
  final String openingBalanceType;
  final DateTime? createdAt;

  String get searchText => [
    name,
    contactPerson,
    pan,
    gstin,
    cin,
    tan,
    mobile,
    email,
    group,
    fileNo,
    ...tags,
  ].join(' ').toLowerCase();

  /// 10-digit mobile for matching app users (+91 dropped).
  String get mobile10 {
    final d = mobile.replaceAll(RegExp(r'\D'), '');
    return d.length > 10 ? d.substring(d.length - 10) : d;
  }

  static Map<String, dynamic> blank() => {
    'active': true,
    'allowLogin': false,
    'type': 'Individual',
  };
}

/// GSTIN facts that need no lookup: PAN is characters 3-12, state from the
/// first two digits. Returns null when the format is wrong.
({String pan, String state})? gstinFacts(String gstin) {
  final g = gstin.trim().toUpperCase();
  if (!RegExp(r'^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$').hasMatch(g))
    return null;
  return (pan: g.substring(2, 12), state: gstStates[g.substring(0, 2)] ?? '');
}

const gstStates = {
  '01': 'Jammu and Kashmir',
  '02': 'Himachal Pradesh',
  '03': 'Punjab',
  '04': 'Chandigarh',
  '05': 'Uttarakhand', //
  '06': 'Haryana',
  '07': 'Delhi',
  '08': 'Rajasthan',
  '09': 'Uttar Pradesh',
  '10': 'Bihar',
  '11': 'Sikkim',
  '12': 'Arunachal Pradesh',
  '13': 'Nagaland',
  '14': 'Manipur',
  '15': 'Mizoram',
  '16': 'Tripura',
  '17': 'Meghalaya',
  '18': 'Assam',
  '19': 'West Bengal',
  '20': 'Jharkhand',
  '21': 'Odisha',
  '22': 'Chhattisgarh',
  '23': 'Madhya Pradesh',
  '24': 'Gujarat',
  '26': 'Dadra and Nagar Haveli and Daman and Diu',
  '27': 'Maharashtra',
  '29': 'Karnataka',
  '30': 'Goa',
  '31': 'Lakshadweep',
  '32': 'Kerala',
  '33': 'Tamil Nadu',
  '34': 'Puducherry',
  '35': 'Andaman and Nicobar Islands',
  '36': 'Telangana',
  '37': 'Andhra Pradesh',
  '38': 'Ladakh',
  '97': 'Other Territory',
};

bool validPan(String s) =>
    RegExp(r'^[A-Z]{5}\d{4}[A-Z]$').hasMatch(s.trim().toUpperCase());
bool validTan(String s) =>
    RegExp(r'^[A-Z]{4}\d{5}[A-Z]$').hasMatch(s.trim().toUpperCase());
bool validCin(String s) =>
    RegExp(r'^[LUFu]\d{5}[A-Z]{2}\d{4}[A-Z]{3}\d{6}$')
        .hasMatch(s.trim().toUpperCase()) ||
    RegExp(r'^[A-Z]{3}-\d{4}$').hasMatch(s.trim().toUpperCase());

// ---------------------------------------------------------------- Services

class CustomField {
  const CustomField(this.name, {this.type = 'text', this.options = const []});
  final String name;

  /// text | number | date | select
  final String type;
  final List<String> options;

  static CustomField from(Object? v) {
    final m = v is Map ? v.cast<String, dynamic>() : const <String, dynamic>{};
    return CustomField(
      _s(m, 'name'),
      type: _s(m, 'type').isEmpty ? 'text' : _s(m, 'type'),
      options: _strings(m['options']),
    );
  }

  Map<String, dynamic> toMap() => {
    'name': name,
    'type': type,
    'options': options,
  };
}

class SupportingFile {
  const SupportingFile(this.name, this.url);
  final String name, url;
  static SupportingFile from(Object? v) {
    final m = v is Map ? v.cast<String, dynamic>() : const <String, dynamic>{};
    return SupportingFile(_s(m, 'name'), _s(m, 'url'));
  }

  Map<String, dynamic> toMap() => {'name': name, 'url': url};
}

class Service {
  Service(this.id, Map<String, dynamic> d)
    : name = _s(d, 'name'),
      enabled = d['enabled'] != false,
      checklistRequired = d['checklistRequired'] == true,
      recurring = d['recurring'] == true,
      frequency = frequencyFrom(d['frequency'] as String?),
      forCompletedPeriod = d['forCompletedPeriod'] != false,
      creationDay = _i(d['creationDay'], 1),
      creationMonthOffset = _i(d['creationMonthOffset']),
      dueDay = _i(d['dueDay'], 1),
      dueMonthOffset = _i(d['dueMonthOffset']),
      targetDays = _i(d['targetDays']),
      assignToClientUsers = d['assignToClientUsers'] == true,
      autoAssign = _strings(d['autoAssign']),
      sac = _s(d, 'sac'),
      gstPct = _n(d['gstPct']) ?? 18,
      rate = _n(d['rate']),
      billable = d['billable'] != false,
      checklist = _strings(d['checklist']),
      subtasks = _strings(d['subtasks']),
      customFields = [
        for (final f in (d['customFields'] as List? ?? const []))
          CustomField.from(f),
      ],
      supportingFiles = [
        for (final f in (d['supportingFiles'] as List? ?? const []))
          SupportingFile.from(f),
      ],
      docRequestAuto = d['docRequestAuto'] == true,
      docRequestText = _s(d, 'docRequestText'),
      clientIds = _strings(d['clientIds']),
      clientFrom = {
        for (final e in ((d['clientFrom'] as Map?) ?? const {}).entries)
          '${e.key}': '${e.value}',
      },
      activeFrom = _date(d['activeFrom']);

  final String id, name;
  final bool enabled,
      checklistRequired,
      recurring,
      forCompletedPeriod,
      assignToClientUsers,
      billable,
      docRequestAuto;
  final Frequency frequency;
  final int creationDay,
      creationMonthOffset,
      dueDay,
      dueMonthOffset,
      targetDays;
  final List<String> autoAssign, checklist, subtasks, clientIds;

  /// Per client: the financial year (e.g. 2025-26) its recurring tasks start
  /// from. Missing means from whenever the client was added.
  final Map<String, String> clientFrom;
  final String sac, docRequestText;
  final double gstPct;
  final double? rate;
  final List<CustomField> customFields;
  final List<SupportingFile> supportingFiles;

  /// Auto tasks are made only for periods created on or after this date.
  final DateTime? activeFrom;

  Schedule get schedule => Schedule(
    frequency: frequency,
    forCompletedPeriod: forCompletedPeriod,
    creationDay: creationDay,
    creationMonthOffset: creationMonthOffset,
    dueDay: dueDay,
    dueMonthOffset: dueMonthOffset,
    targetDays: targetDays,
  );

  String get frequencyLabel => !recurring
      ? 'One time'
      : switch (frequency) {
          Frequency.monthly => 'Monthly',
          Frequency.quarterly => 'Quarterly',
          Frequency.yearly => 'Yearly',
        };
}

// ---------------------------------------------------------------- Tasks

/// Internal (office) status.
const taskStatuses = ['pending', 'in_progress', 'hold', 'completed'];
String taskStatusLabel(String s) => switch (s) {
  'in_progress' => 'In Progress',
  'hold' => 'Hold',
  'completed' => 'Completed',
  _ => 'Pending',
};

/// Practive colours: Pending amber, In Progress blue, Hold red, Completed green.
Color taskStatusColor(String s) => switch (s) {
  'in_progress' => const Color(0xFF2F6FE4),
  'hold' => const Color(0xFFE5484D),
  'completed' => const Color(0xFF2E9E5B),
  _ => const Color(0xFFE29A1A),
};

/// One line of a task's history (Task History tab).
class TaskEvent {
  const TaskEvent({
    required this.activity,
    required this.detail,
    required this.by,
    required this.at,
    this.status = '',
  });
  final String activity, detail, by, status;
  final DateTime at;

  static TaskEvent from(Object? v) {
    final m = v is Map ? v.cast<String, dynamic>() : const <String, dynamic>{};
    return TaskEvent(
      activity: _s(m, 'a'),
      detail: _s(m, 'd'),
      by: _s(m, 'by'),
      status: _s(m, 's'),
      at: _date(m['at']) ?? DateTime(2000),
    );
  }
}

Accent taskStatusAccent(String s) => switch (s) {
  'in_progress' => Accent.orange,
  'hold' => Accent.red,
  'completed' => Accent.green,
  _ => Accent.blue,
};

/// What the client sees in the app (never internal notes, fees, staff names).
const clientStatuses = [
  'assigned',
  'documents_awaited',
  'in_progress',
  'filed',
  'completed',
  'completed_invoiced',
];
String clientStatusLabel(String s) => switch (s) {
  'documents_awaited' => 'Documents Awaited',
  'in_progress' => 'In Progress',
  'filed' => 'Filed',
  'completed' => 'Completed',
  'completed_invoiced' => 'Completed & Invoiced',
  _ => 'Assigned',
};

class CheckItem {
  const CheckItem(this.text, {this.done = false, this.by = '', this.at});
  final String text;
  final bool done;
  final String by;
  final DateTime? at;
  static CheckItem from(Object? v) {
    final m = v is Map ? v.cast<String, dynamic>() : const <String, dynamic>{};
    return CheckItem(
      _s(m, 'text'),
      done: m['done'] == true,
      by: _s(m, 'by'),
      at: _date(m['at']),
    );
  }

  Map<String, dynamic> toMap() => {
    'text': text,
    'done': done,
    'by': by,
    'at': ?at,
  };
}

class PmTask {
  PmTask(this.id, Map<String, dynamic> d)
    : clientId = _s(d, 'clientId'),
      clientName = _s(d, 'clientName'),
      serviceId = _s(d, 'serviceId'),
      serviceName = _s(d, 'serviceName'),
      title = _s(d, 'title'),
      periodKey = _s(d, 'periodKey'),
      periodLabel = _s(d, 'periodLabel'),
      fy = _s(d, 'fy'),
      assignees = _strings(d['assignees']),
      createdOn = _date(d['createdOn']),
      dueDate = _date(d['dueDate']),
      targetDate = _date(d['targetDate']),
      completedDate = _date(d['completedDate']),
      status = taskStatuses.contains(d['status'])
          ? d['status'] as String
          : 'pending',
      clientStatus = clientStatuses.contains(d['clientStatus'])
          ? d['clientStatus'] as String
          : 'assigned',
      checklist = [
        for (final c in (d['checklist'] as List? ?? const []))
          CheckItem.from(c),
      ],
      subtasks = [
        for (final c in (d['subtasks'] as List? ?? const [])) CheckItem.from(c),
      ],
      customValues =
          (d['customValues'] as Map?)?.map(
            (k, v) => MapEntry('$k', '${v ?? ''}'),
          ) ??
          const {},
      note = _s(d, 'note'),
      clientNote = _s(d, 'clientNote'),
      billable = d['billable'] != false,
      fee = _n(d['fee']),
      feeReceived = d['feeReceived'] == true,
      feeReceiptDate = _date(d['feeReceiptDate']),
      feeReceiptMode = _s(d, 'feeReceiptMode'),
      auto = d['auto'] == true,
      clientVisible = d['clientVisible'] != false,
      driveFolderId = _s(d, 'driveFolderId'),
      tags = _strings(d['tags']),
      description = _s(d, 'description'),
      verified = d['verified'] == true,
      verifiedAt = _date(d['verifiedAt']),
      verifiedBy = _s(d, 'verifiedBy'),
      createdBy = _s(d, 'createdBy'),
      history = [
        for (final h in (d['history'] as List? ?? const [])) TaskEvent.from(h),
      ]..sort((a, b) => b.at.compareTo(a.at)),
      updatedAt = _date(d['updatedAt']);

  final String id,
      clientId,
      clientName,
      serviceId,
      serviceName,
      title,
      periodKey,
      periodLabel,
      fy,
      status,
      clientStatus,
      note;

  /// Message the client sees in RKP Connect (e.g. documents needed).
  final String clientNote;
  final List<String> assignees;
  final DateTime? createdOn, dueDate, targetDate, completedDate, updatedAt;
  final List<CheckItem> checklist, subtasks;
  final Map<String, String> customValues;
  final bool billable, feeReceived, auto, clientVisible;
  final double? fee;
  final DateTime? feeReceiptDate;
  final String feeReceiptMode;
  final String driveFolderId;
  final List<String> tags;
  final String description;

  /// Admin checked the work. A verified task cannot be changed until an
  /// Admin un-verifies it (Firestore rules enforce this).
  final bool verified;
  final DateTime? verifiedAt;
  final String verifiedBy, createdBy;

  /// Newest first.
  final List<TaskEvent> history;

  /// When the task last entered [status] (from history), for the timeline.
  DateTime? enteredOn(String status) {
    for (final h in history) {
      if (h.status == status) return h.at;
    }
    if (status == 'completed') return completedDate;
    return null;
  }

  String get name => title.isNotEmpty ? title : serviceName;
  bool get open => status != 'completed';

  /// Days from today to the due date (negative = overdue).
  int? get daysLeft {
    final d = dueDate;
    if (d == null) return null;
    final t = DateTime.now();
    return DateTime(
      d.year,
      d.month,
      d.day,
    ).difference(DateTime(t.year, t.month, t.day)).inDays;
  }

  bool get overdue => open && (daysLeft ?? 1) < 0;
  int get checklistDone => checklist.where((c) => c.done).length;
  String get searchText => [
    clientName,
    serviceName,
    title,
    periodLabel,
    fy,
    ...assignees,
  ].join(' ').toLowerCase();
}

// ---------------------------------------------------------------- Renewals

const renewalTypes = [
  'DSC',
  'Trade Licence',
  'FSSAI',
  'Shop & Establishment',
  'Insurance',
  'Professional Tax',
  'Other',
];

class Renewal {
  Renewal(this.id, Map<String, dynamic> d)
    : clientId = _s(d, 'clientId'),
      clientName = _s(d, 'clientName'),
      type = _s(d, 'type').isEmpty ? 'DSC' : _s(d, 'type'),
      holder = _s(d, 'holder'),
      expiry = _date(d['expiry']),
      remindDays = _i(d['remindDays'], 30),
      note = _s(d, 'note'),
      renewed = d['renewed'] == true;

  final String id, clientId, clientName, type, holder, note;
  final DateTime? expiry;
  final int remindDays;
  final bool renewed;

  int? get daysLeft {
    final e = expiry;
    if (e == null) return null;
    final t = DateTime.now();
    return DateTime(
      e.year,
      e.month,
      e.day,
    ).difference(DateTime(t.year, t.month, t.day)).inDays;
  }

  bool get due => !renewed && (daysLeft ?? 9999) <= remindDays;
}

// ---------------------------------------------------------------- Linking

/// A client asks from the app to be linked to their office record.
class LinkRequest {
  LinkRequest(this.id, Map<String, dynamic> d)
    : uid = _s(d, 'uid'),
      name = _s(d, 'name'),
      phone = _s(d, 'phone'),
      pan = _s(d, 'pan').toUpperCase(),
      note = _s(d, 'note'),
      status = _s(d, 'status').isEmpty ? 'pending' : _s(d, 'status'),
      createdAt = _date(d['createdAt']);
  final String id, uid, name, phone, pan, note, status;
  final DateTime? createdAt;

  String get phone10 {
    final d = phone.replaceAll(RegExp(r'\D'), '');
    return d.length > 10 ? d.substring(d.length - 10) : d;
  }
}

// ---------------------------------------------------------------- Notifications

/// "A task / request was assigned to you" (bell in the top bar).
class DeskNote {
  DeskNote(this.id, Map<String, dynamic> d)
    : kind = _s(d, 'kind'),
      refId = _s(d, 'refId'),
      title = _s(d, 'title'),
      by = _s(d, 'by'),
      at = _date(d['at']) ?? DateTime.now();
  final String id, kind, refId, title, by;
  final DateTime at;
}

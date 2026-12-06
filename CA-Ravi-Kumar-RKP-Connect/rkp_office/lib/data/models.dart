import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:material_ui/material_ui.dart';

import '../app/theme.dart';
import '../app/config.dart';

DateTime? asDate(Object? v) => switch (v) {
  Timestamp t => t.toDate(),
  DateTime d => d,
  String s => DateTime.tryParse(s),
  _ => null,
};

/// `office_users/{email}`: who may open RKP Desk, and their role.
class OfficeUser {
  const OfficeUser({
    required this.email,
    required this.displayName,
    required this.role,
    required this.active,
    this.photoUrl,
    this.roleId = 'staff',
    this.mobile = '',
    this.perms = const {},
  });
  final String email;
  final String displayName;
  final String role; // admin | staff
  final bool active;
  final String? photoUrl;

  /// User Role (roles/{roleId}) for a non-Admin. Default: Staff.
  final String roleId;
  final String mobile;

  /// Permissions of that role: key -> 'all' (Everything) or 'assigned'
  /// (only clients/tasks assigned to this user). Missing = not allowed.
  final Map<String, String> perms;

  bool get isAdmin => role == 'admin';

  /// May do [key] at all (on at least the assigned clients/tasks).
  bool can(String key) => isAdmin || perms.containsKey(key);

  /// May do [key] on every client/task.
  bool canAll(String key) => isAdmin || perms[key] == 'all';

  /// May do [key] on one item; [assigned] = the item is assigned to me.
  bool canOn(String key, bool assigned) =>
      isAdmin || perms[key] == 'all' || (perms[key] != null && assigned);

  OfficeUser withPerms(Map<String, String> p) => OfficeUser(
    email: email,
    displayName: displayName,
    role: role,
    active: active,
    photoUrl: photoUrl,
    roleId: roleId,
    mobile: mobile,
    perms: p,
  );

  /// Changes whenever anything shown from this user changes.
  String get signature {
    final p = (perms.entries.map((e) => '${e.key}=${e.value}').toList()..sort())
        .join(',');
    return '$email|$displayName|$role|$active|$photoUrl|$roleId|$mobile|$p';
  }

  String get name =>
      displayName.trim().isEmpty ? email.split('@').first : displayName;

  static OfficeUser fromDoc(DocumentSnapshot<Map<String, dynamic>> s) {
    final d = s.data() ?? const <String, dynamic>{};
    return OfficeUser(
      email: s.id,
      displayName: '${d['displayName'] ?? ''}',
      // Ravi's rule: carkpoddar and the office account are always Admin.
      role:
          '${d['role'] ?? ''}'.trim().toLowerCase() == 'admin' ||
              AppConfig.adminEmails.contains(s.id.toLowerCase())
          ? 'admin'
          : 'staff',
      active: d['active'] == true,
      photoUrl: (d['photoUrl'] as String?)?.isNotEmpty == true
          ? d['photoUrl'] as String
          : null,
      roleId: '${d['roleId'] ?? ''}'.trim().isEmpty
          ? 'staff'
          : '${d['roleId']}'.trim(),
      mobile: '${d['mobile'] ?? ''}',
    );
  }
}

/// One permission a User Role can grant. [scoped] ones can be limited to
/// the clients/tasks assigned to the user ("Assigned only").
class PermDef {
  const PermDef(this.key, this.label, {this.scoped = false});
  final String key, label;
  final bool scoped;
}

/// Only what RKP Desk really enforces (Firestore rules check the same keys).
/// Every team member always sees and works on their own assigned clients and
/// tasks; these permissions add to that.
const permGroups = <(String, List<PermDef>)>[
  ('Documents', [PermDef('document.delete', 'Delete client documents')]),
  (
    'Client',
    [
      PermDef(
        'client.viewAll',
        'View all clients (assigned clients are always visible)',
      ),
      PermDef('client.create', 'Create client'),
      PermDef('client.edit', 'Edit clients', scoped: true),
    ],
  ),
  (
    'Task',
    [
      PermDef(
        'task.viewAll',
        'View all tasks (assigned tasks are always visible)',
      ),
      PermDef('task.create', 'Create task'),
      PermDef(
        'task.edit',
        'Edit tasks (name, description, tags)',
        scoped: true,
      ),
      PermDef('task.dates', 'Update due date and target date', scoped: true),
      PermDef('task.assign', 'Assign tasks to other users'),
      PermDef('task.delete', 'Delete tasks', scoped: true),
      PermDef('task.verify', 'Verify tasks'),
      PermDef('task.billing', 'View or edit billing (fee, billable)'),
    ],
  ),
  (
    'Doc. In-Out / Renewals',
    [PermDef('renewal.manage', 'Create, edit and delete renewals')],
  ),
  ('Settings', [PermDef('settings.masters', 'Manage services')]),
  ('Others', [PermDef('data.export', 'Export data (CSV)')]),
];

/// Roles made the first time an Admin opens User Roles.
const defaultRoles = <String, (String, Map<String, String>)>{
  'manager': (
    'Manager',
    {
      'client.viewAll': 'all',
      'client.create': 'all',
      'client.edit': 'all',
      'task.viewAll': 'all',
      'task.create': 'all',
      'task.edit': 'all',
      'task.dates': 'all',
      'task.assign': 'all',
      'task.delete': 'assigned',
      'renewal.manage': 'all',
      'data.export': 'all',
    },
  ),
  // Same as before roles existed; Admin can tick more.
  'staff': ('Staff', {'data.export': 'all'}),
  'articled': ('Articled Assistant', {}),
};

/// `roles/{id}`: a User Role.
class UserRole {
  UserRole(this.id, Map<String, dynamic> d)
    : name = '${d['name'] ?? ''}',
      perms = {
        for (final e in ((d['perms'] as Map?) ?? const {}).entries)
          '${e.key}': '${e.value}' == 'assigned' ? 'assigned' : 'all',
      };
  const UserRole.blank(this.id, this.name, this.perms);
  final String id, name;
  final Map<String, String> perms;
}

/// Status values shared with the client app (spec section 9).
class ReqStatus {
  ReqStatus._();
  static const values = [
    'new',
    'assigned',
    'under_review',
    'awaiting_document',
    'approved_reply_sent',
    'closed',
  ];

  /// Folds old/internal values into the six main statuses.
  static String key(String? v) => switch (v) {
    'draft_reply_pending_approval' ||
    'pending_admin_approval' => 'under_review',
    'reply_sent' => 'approved_reply_sent',
    'assigned' ||
    'under_review' ||
    'awaiting_document' ||
    'approved_reply_sent' ||
    'closed' => v!,
    _ => 'new',
  };

  static String label(String? v) => switch (v) {
    'assigned' => 'Assigned',
    'under_review' ||
    'draft_reply_pending_approval' ||
    'pending_admin_approval' => 'Under Review',
    'awaiting_document' => 'Awaiting Document',
    'approved_reply_sent' || 'reply_sent' => 'Reply Sent',
    'closed' => 'Closed',
    _ => 'New',
  };

  /// Blue = new / assigned, orange = in progress / waiting,
  /// green = answered / closed (same colours as the KPI cards).
  static Accent accent(String? v) => switch (v) {
    'under_review' ||
    'draft_reply_pending_approval' ||
    'pending_admin_approval' ||
    'awaiting_document' => Accent.orange,
    'approved_reply_sent' || 'reply_sent' || 'closed' => Accent.green,
    _ => Accent.blue,
  };

  /// What the client is told when the office sets this status.
  static const clientText = {
    'assigned': (
      'request_assigned',
      'Request assigned',
      'Your request {id} is now with our team member.',
    ),
    'awaiting_document': (
      'document_requested',
      'Document needed',
      'Please share the documents asked for in request {id}.',
    ),
    'closed': (
      'request_closed',
      'Request closed',
      'Your request {id} has been closed. Thank you for choosing us.',
    ),
  };
}

class StatusEvent {
  const StatusEvent({
    required this.status,
    required this.at,
    this.note,
    this.by,
  });
  final String status;
  final DateTime at;
  final String? note;
  final String? by;
}

/// `client_queries/{id}` as the office sees it.
class OfficeRequest {
  OfficeRequest(this.id, Map<String, dynamic> d)
    : requestId = '${d['requestId'] ?? ''}',
      appUserId = '${d['appUserId'] ?? ''}',
      clientName = '${d['clientName'] ?? ''}',
      clientPhone = '${d['clientPhone'] ?? ''}',
      clientEmail = '${d['clientEmail'] ?? ''}',
      serviceTitle = '${d['serviceTitle'] ?? ''}',
      subject = '${d['subject'] ?? ''}',
      message = '${d['message'] ?? ''}',
      preferredContact = '${d['preferredContact'] ?? ''}',
      priority = '${d['priority'] ?? 'Normal'}',
      status = '${d['status'] ?? 'new'}',
      createdAt = asDate(d['createdAt']) ?? DateTime.now(),
      attachmentFileName = '${d['attachmentFileName'] ?? ''}',
      attachmentStoragePath = '${d['attachmentStoragePath'] ?? ''}',
      driveFileUrl = '${d['driveFileUrl'] ?? ''}',
      filesRemoved = d['filesRemoved'] == true,
      files = [
        if (d['attachments'] is List)
          for (final a in d['attachments'] as List)
            if (a is Map && '${a['storagePath'] ?? ''}'.isNotEmpty)
              (
                '${a['fileName'] ?? 'File'}',
                '${a['storagePath']}',
                (a['sizeBytes'] as num?)?.toInt() ?? 0,
              ),
        if (d['attachments'] is! List &&
            '${d['attachmentStoragePath'] ?? ''}'.isNotEmpty)
          (
            '${d['attachmentFileName'] ?? 'File'}',
            '${d['attachmentStoragePath']}',
            (d['attachmentSizeBytes'] as num?)?.toInt() ?? 0,
          ),
      ],
      assignedTo = '${d['assignedTo'] ?? ''}',
      assignedToName = '${d['assignedToName'] ?? ''}',
      replyApprovalStatus = '${d['replyApprovalStatus'] ?? ''}',
      deleteRequested = d['deleteRequested'] == true,
      clientFollowUp = d['clientFollowUp'] == true,
      history = [
        if (d['statusHistory'] is List)
          for (final e in d['statusHistory'] as List)
            if (e is Map && asDate(e['at']) != null)
              StatusEvent(
                status: '${e['status'] ?? ''}',
                at: asDate(e['at'])!,
                note: e['note'] as String?,
                by: e['by'] as String?,
              ),
      ]..sort((a, b) => a.at.compareTo(b.at));

  final String id;
  final String requestId;
  final String appUserId;
  final String clientName;
  final String clientPhone;
  final String clientEmail;
  final String serviceTitle;
  final String subject;
  final String message;
  final String preferredContact;
  final String priority;
  final String status;
  final DateTime createdAt;
  final String attachmentFileName;
  final String attachmentStoragePath;
  final String driveFileUrl;

  /// (file name, Storage path, size) for every attachment.
  final List<(String, String, int)> files;

  /// Files were removed after the retention period (Drive copy may remain).
  final bool filesRemoved;
  final String assignedTo;
  final String assignedToName;
  final String replyApprovalStatus;
  final bool deleteRequested;
  final List<StatusEvent> history;

  String get displayId => requestId.isNotEmpty
      ? requestId
      : 'RKP-${id.substring(0, id.length < 6 ? id.length : 6).toUpperCase()}';
  bool get hasAttachment => files.isNotEmpty;

  /// The client wrote again on this request and the office has not replied yet.
  final bool clientFollowUp;

  bool get awaitingApproval => replyApprovalStatus == 'pending';

  /// Still waiting on the office (not answered or closed).
  bool get isPending => const [
    'new',
    'assigned',
    'under_review',
    'awaiting_document',
  ].contains(ReqStatus.key(status));

  /// Waiting on the office for 2 days or more since it came in.
  bool get isOverdue =>
      isPending &&
      status != 'awaiting_document' &&
      DateTime.now().difference(createdAt).inHours >= 48;

  /// Mobile number for wa.me (adds 91 to a 10-digit number).
  String get waDigits {
    final d = clientPhone.replaceAll(RegExp(r'\D'), '');
    return d.length == 10 ? '91$d' : d;
  }

  bool get prefersWhatsApp => preferredContact.toLowerCase() == 'whatsapp';
}

class ReplyDraft {
  ReplyDraft(this.id, Map<String, dynamic> d)
    : body = '${d['body'] ?? ''}',
      authorEmail = '${d['authorEmail'] ?? ''}',
      authorName = '${d['authorName'] ?? ''}',
      status = '${d['status'] ?? 'pending'}',
      rejectNote = d['rejectNote'] as String?,
      createdAt = asDate(d['createdAt']) ?? DateTime.now();
  final String id;
  final String body;
  final String authorEmail;
  final String authorName;
  final String status; // pending | approved | rejected
  final String? rejectNote;
  final DateTime createdAt;
}

class SentReply {
  SentReply(Map<String, dynamic> d, {this.fromClient = false})
    : body = '${d['body'] ?? d['message'] ?? ''}',
      approvedBy = '${d['approvedBy'] ?? ''}',
      createdAt = asDate(d['createdAt']) ?? DateTime.now();
  final String body;
  final String approvedBy;
  final DateTime createdAt;

  /// A follow-up message written by the client in RKP Connect.
  final bool fromClient;
}

String dateTimeLabel(DateTime d) {
  final l = d.toLocal();
  const months = [
    'Jan',
    'Feb',
    'Mar',
    'Apr',
    'May',
    'Jun',
    'Jul',
    'Aug',
    'Sep',
    'Oct',
    'Nov',
    'Dec',
  ];
  final h = l.hour % 12 == 0 ? 12 : l.hour % 12;
  return '${l.day} ${months[l.month - 1]} ${l.year}, $h:${l.minute.toString().padLeft(2, '0')} ${l.hour < 12 ? 'AM' : 'PM'}';
}

Color statusColor(String s) => ReqStatus.accent(s).color;

String sizeLabel(int bytes) {
  if (bytes >= 1024 * 1024 * 1024)
    return '${(bytes / (1024 * 1024 * 1024)).toStringAsFixed(2)} GB';
  if (bytes >= 1024 * 1024)
    return '${(bytes / (1024 * 1024)).toStringAsFixed(1)} MB';
  if (bytes >= 1024) return '${(bytes / 1024).round()} KB';
  return '$bytes B';
}

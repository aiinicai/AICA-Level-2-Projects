import '../app/theme.dart';

/// Spec 6.1 user states.
enum UserState { public, verified, linked }

/// `app_users/{uid}` (spec 10.2). `portalEligible` and `clientRecordId` are
/// set by backend code only; the app just reads them.
class AppUser {
  const AppUser({
    required this.uid,
    required this.phone,
    this.name = '',
    this.email = '',
    this.portalEligible = false,
    this.clientRecordId,
    this.createdAt,
    this.notificationsEnabled = true,
    this.photoUrl = '',
  });

  final String uid;
  final String phone; // E.164, e.g. +919876543210
  final String name;
  final String email;
  final bool portalEligible;
  final String? clientRecordId;
  final DateTime? createdAt;
  final bool notificationsEnabled;

  /// Optional profile photo (download URL in Storage), '' when none.
  final String photoUrl;

  UserState get state => portalEligible && (clientRecordId ?? '').isNotEmpty
      ? UserState.linked
      : UserState.verified;

  /// "+91 98765 43210"
  String get phoneLabel {
    final d = phone.replaceAll(RegExp(r'\D'), '');
    if (d.length == 12 && d.startsWith('91'))
      return '+91 ${d.substring(2, 7)} ${d.substring(7)}';
    return phone;
  }

  String get displayName => name.trim().isEmpty ? phoneLabel : name.trim();

  String get initials {
    final parts = name
        .trim()
        .split(RegExp(r'\s+'))
        .where((p) => p.isNotEmpty)
        .toList();
    if (parts.isEmpty) return '';
    if (parts.length == 1) return parts.first.substring(0, 1).toUpperCase();
    return (parts.first.substring(0, 1) + parts.last.substring(0, 1))
        .toUpperCase();
  }

  AppUser copyWith({
    String? name,
    String? email,
    bool? notificationsEnabled,
    String? photoUrl,
  }) => AppUser(
    uid: uid,
    phone: phone,
    name: name ?? this.name,
    email: email ?? this.email,
    portalEligible: portalEligible,
    clientRecordId: clientRecordId,
    createdAt: createdAt,
    notificationsEnabled: notificationsEnabled ?? this.notificationsEnabled,
    photoUrl: photoUrl ?? this.photoUrl,
  );
}

/// Request status (spec 9). Internal value -> client label and colour.
/// `draft_reply_pending_approval` is shown as Under Review so the client
/// never sees the internal approval state.
class RequestStatus {
  const RequestStatus._(
    this.value,
    this.label,
    this.accent, {
    this.grey = false,
    this.step = 0,
  });
  final String value;
  final String label;
  final Accent accent;
  final bool grey;

  /// Position on the timeline: 0 submitted, 1 assigned, 2 in progress (under review,
  /// awaiting document, answered), 3 closed. A reply is not a separate step,
  /// so the client can keep writing on the same request (Ravi, 29 Nov 2026).
  final int step;

  static const newRequest = RequestStatus._('new', 'New', Accent.blue);
  static const assigned = RequestStatus._(
    'assigned',
    'Assigned',
    Accent.orange,
    step: 1,
  );
  static const underReview = RequestStatus._(
    'under_review',
    'Under Review',
    Accent.green,
    step: 2,
  );
  static const awaitingDocument = RequestStatus._(
    'awaiting_document',
    'Awaiting Document',
    Accent.orange,
    step: 2,
  );
  static const replySent = RequestStatus._(
    'approved_reply_sent',
    'Answered',
    Accent.green,
    step: 2,
  );
  static const closed = RequestStatus._(
    'closed',
    'Closed',
    Accent.blue,
    grey: true,
    step: 3,
  );

  /// Filters shown on My Requests.
  static const filters = [
    newRequest,
    assigned,
    underReview,
    awaitingDocument,
    replySent,
    closed,
  ];

  static RequestStatus from(String? v) => switch (v) {
    'assigned' => assigned,
    'under_review' ||
    'draft_reply_pending_approval' ||
    'pending_admin_approval' => underReview,
    'awaiting_document' => awaitingDocument,
    'approved_reply_sent' || 'reply_sent' => replySent,
    'closed' => closed,
    _ => newRequest,
  };
}

/// Attachment metadata on a request (spec 10.3).
class RequestAttachment {
  const RequestAttachment({
    required this.fileName,
    required this.sizeBytes,
    this.contentType = '',
    this.storagePath = '',
  });
  final String fileName;
  final int sizeBytes;
  final String contentType;
  final String storagePath;

  Map<String, dynamic> toMap() => {
    'storagePath': storagePath,
    'fileName': fileName,
    'contentType': contentType,
    'sizeBytes': sizeBytes,
    'scanStatus': 'pending', // Virus scanning is not wired yet (spec 13).
  };

  static RequestAttachment? fromMap(Object? m) {
    if (m is! Map) return null;
    return RequestAttachment(
      fileName: '${m['fileName'] ?? 'Attachment'}',
      sizeBytes: (m['sizeBytes'] as num?)?.toInt() ?? 0,
      contentType: '${m['contentType'] ?? ''}',
      storagePath: '${m['storagePath'] ?? ''}',
    );
  }
}

/// A client request (`client_queries/{id}`).
class ClientRequest {
  const ClientRequest({
    required this.id,
    required this.serviceTitle,
    required this.subject,
    required this.message,
    required this.createdAt,
    this.requestId,
    this.serviceId = '',
    this.preferredContact = 'Call',
    this.statusValue,
    this.updatedAt,
    this.attachment,
    this.attachments = const [],
    this.history = const [],
  });

  final String id;
  final String? requestId; // Human ID (REQ-2026-0001), set by the backend.
  final String serviceId;
  final String serviceTitle;
  final String subject;
  final String message;
  final String preferredContact;
  final String? statusValue;
  final DateTime createdAt;
  final DateTime? updatedAt;
  final RequestAttachment? attachment;

  /// All files on the request (new requests can have several).
  final List<RequestAttachment> attachments;

  List<RequestAttachment> get files =>
      attachments.isNotEmpty ? attachments : [?attachment];

  /// Timeline written by the office backend (`statusHistory`), oldest first.
  final List<StatusEvent> history;

  RequestStatus get status => RequestStatus.from(statusValue);

  /// When the request reached timeline [step] (latest entry), if known.
  DateTime? reachedAt(int step) {
    for (final e in history.reversed) {
      if (RequestStatus.from(e.status).step == step) return e.at;
    }
    return step == 0 ? createdAt : null;
  }

  /// The office's note on the current status (for example which document to send).
  String? get officeNote {
    if (history.isEmpty) return null;
    final last = history.last;
    if (last.status != statusValue) return null;
    final n = (last.note ?? '').trim();
    return n.isEmpty ? null : n;
  }

  /// Shown to the client. Until the backend assigns REQ-YYYY-NNNN, a short
  /// form of the document id is used.
  String get displayId => (requestId ?? '').isNotEmpty
      ? requestId!
      : 'RKP-${id.substring(0, id.length < 6 ? id.length : 6).toUpperCase()}';
}

/// One entry of a request's status timeline.
class StatusEvent {
  const StatusEvent({required this.status, required this.at, this.note});
  final String status;
  final DateTime at;
  final String? note;
}

/// An approved office reply. Drafts are never readable by the client.
class RequestReply {
  const RequestReply({
    required this.body,
    required this.createdAt,
    this.author = 'R K Poddar & Associates',
    this.fromClient = false,
  });
  final String body;
  final DateTime createdAt;
  final String author;

  /// A follow-up message the client wrote on this request.
  final bool fromClient;
}

/// `user_notifications/{id}` (spec 10.2).
class AppNotification {
  const AppNotification({
    required this.id,
    required this.type,
    required this.title,
    required this.body,
    required this.createdAt,
    this.requestId,
    this.isRead = false,
  });
  final String id;
  final String type;
  final String title;
  final String body;
  final String? requestId;
  final bool isRead;
  final DateTime createdAt;
}

/// What the Request Assistance form submits.
class RequestDraft {
  const RequestDraft({
    required this.name,
    required this.email,
    required this.serviceId,
    required this.serviceTitle,
    required this.subject,
    required this.message,
    required this.preferredContact,
    this.files = const [],
  });
  final String name;
  final String email;
  final String serviceId;
  final String serviceTitle;
  final String subject;
  final String message;
  final String preferredContact;
  final List<PickedAttachment> files;
}

/// A file picked on the form, validated client-side.
class PickedAttachment {
  const PickedAttachment({
    required this.name,
    required this.sizeBytes,
    required this.contentType,
    required this.readBytes,
    this.path,
  });
  final String name;
  final int sizeBytes;
  final String contentType;
  final String? path;
  final Future<List<int>> Function() readBytes;
}

/// Attachment rules (spec 7 #9): pdf, doc/docx, xls/xlsx, images; max 10 MB.
class AttachmentRules {
  AttachmentRules._();
  static const maxBytes = 10 * 1024 * 1024;
  static const extensions = [
    'pdf',
    'doc',
    'docx',
    'xls',
    'xlsx',
    'jpg',
    'jpeg',
    'png',
    'webp',
    'heic',
  ];

  static String contentTypeFor(String name) => switch (name
      .split('.')
      .last
      .toLowerCase()) {
    'pdf' => 'application/pdf',
    'doc' => 'application/msword',
    'docx' =>
      'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    'xls' => 'application/vnd.ms-excel',
    'xlsx' =>
      'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    'jpg' || 'jpeg' => 'image/jpeg',
    'png' => 'image/png',
    'webp' => 'image/webp',
    'heic' => 'image/heic',
    _ => '',
  };

  /// Null when OK, else the English error (translated with tr()).
  static String? validate(String name, int sizeBytes) {
    final ext = name.contains('.') ? name.split('.').last.toLowerCase() : '';
    if (!extensions.contains(ext))
      return 'This file type is not allowed. Please attach a PDF, Word, Excel or image file.';
    if (sizeBytes > maxBytes)
      return 'This file is larger than 10 MB. Please attach a smaller file.';
    if (sizeBytes <= 0)
      return 'This file is empty. Please choose another file.';
    return null;
  }

  static String sizeLabel(int bytes) {
    if (bytes >= 1024 * 1024)
      return '${(bytes / (1024 * 1024)).toStringAsFixed(1)} MB';
    if (bytes >= 1024) return '${(bytes / 1024).round()} KB';
    return '$bytes B';
  }
}

/// Client records this app user is linked to (`client_links/{uid}`, written
/// only by the office). Only ids and names: the app never reads the office
/// client record itself.
class ClientLinks {
  const ClientLinks({this.ids = const [], this.names = const {}});
  final List<String> ids;
  final Map<String, String> names;

  bool get isLinked => ids.isNotEmpty;
  String nameOf(String id) =>
      (names[id] ?? '').trim().isEmpty ? 'Client record' : names[id]!.trim();
}

/// The user's latest "link my account" request (`link_requests`).
class LinkRequestInfo {
  const LinkRequestInfo({required this.status, this.createdAt});
  final String status; // pending | approved | rejected
  final DateTime? createdAt;
}

/// One task of a linked client, as the office shares it (`portal_tasks`).
/// Holds no fees, internal notes or staff names.
class PortalTask {
  const PortalTask({
    required this.id,
    required this.clientId,
    this.clientName = '',
    required this.name,
    this.serviceName = '',
    this.periodLabel = '',
    this.fy = '',
    this.status = 'assigned',
    this.note = '',
    this.dueDate,
    this.completedDate,
    this.updatedAt,
  });
  final String id,
      clientId,
      clientName,
      name,
      serviceName,
      periodLabel,
      fy,
      status,
      note;
  final DateTime? dueDate, completedDate, updatedAt;

  bool get done =>
      const ['filed', 'completed', 'completed_invoiced'].contains(status);
  String get title =>
      [name, periodLabel].where((e) => e.trim().isNotEmpty).join(' · ');
}

/// Client-visible task statuses (Phase 4, Ravi).
const portalStatuses = [
  'assigned',
  'documents_awaited',
  'in_progress',
  'filed',
  'completed',
  'completed_invoiced',
];
String portalStatusLabel(String s) => switch (s) {
  'documents_awaited' => 'Documents Awaited',
  'in_progress' => 'In Progress',
  'filed' => 'Filed',
  'completed' => 'Completed',
  'completed_invoiced' => 'Completed & Invoiced',
  _ => 'Assigned',
};

/// A document the office shared with a linked client (`portal_docs`).
class PortalDoc {
  const PortalDoc({
    required this.id,
    required this.clientId,
    this.taskId = '',
    this.taskName = '',
    required this.name,
    this.folderName = '',
    this.folderPath = '',
    this.sizeBytes = 0,
    required this.storagePath,
    this.createdAt,
  });
  final String id,
      clientId,
      taskId,
      taskName,
      name,
      folderName,
      folderPath,
      storagePath;
  final int sizeBytes;
  final DateTime? createdAt;
}

/// A client-safe folder path copied from Desk / Drive metadata.
class PortalFolder {
  const PortalFolder({
    required this.id,
    required this.clientId,
    required this.name,
    this.parentId = '',
    this.path = '',
  });
  final String id, clientId, name, parentId, path;
}

/// A document sent by the client in response to a task request.
class PortalTaskUpload {
  const PortalTaskUpload({
    required this.id,
    required this.clientId,
    required this.taskId,
    required this.name,
    required this.storagePath,
    this.sizeBytes = 0,
    this.createdAt,
  });
  final String id, clientId, taskId, name, storagePath;
  final int sizeBytes;
  final DateTime? createdAt;
}

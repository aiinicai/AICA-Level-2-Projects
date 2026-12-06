import 'dart:async';
import 'dart:typed_data';

import '../data/account_models.dart';
import '../data/limits.dart';

/// Result of asking for an OTP.
sealed class OtpStart {
  const OtpStart();
}

/// SMS sent; the user types the 6-digit code.
class OtpCodeSent extends OtpStart {
  const OtpCodeSent(this.verificationId, {this.resendToken});
  final String verificationId;
  final int? resendToken;
}

/// Android verified the number by itself (auto-read SMS). Already signed in.
class OtpAutoVerified extends OtpStart {
  const OtpAutoVerified();
}

/// A friendly error for the OTP screens. [message] is English; show with tr().
class BackendError implements Exception {
  const BackendError(this.message);
  final String message;
  @override
  String toString() => message;
}

/// The Gmail already has its own login (for example the same Gmail is a
/// staff login in RKP Desk). The two are joined by signing in with Google
/// and verifying the mobile once; the client's requests stay.
class GmailInUse extends BackendError {
  const GmailInUse() : super('This Gmail already has a login.');
}

/// A request or upload limit was reached. The app shows the office call /
/// WhatsApp buttons with this message.
class LimitReachedError extends BackendError {
  const LimitReachedError(super.message);
}

/// Everything the verified-user features need from the server. The app talks
/// only to this interface: [FirebaseBackend] in the app, [DemoBackend] in tests.
abstract class Backend {
  /// Signed-in uid, or null.
  String? get currentUid;

  /// Fires on sign in / sign out.
  Stream<String?> authChanges();

  Future<OtpStart> sendOtp(String phoneE164, {int? resendToken});

  /// Google sign-in. Returns the Gmail when the account still needs its
  /// one-time mobile OTP, or null when it is already fully signed in.
  /// Throws [BackendError] (cancelled or failed).
  Future<String?> signInWithGoogle();

  /// Signed-in client: add Google so later logins need no SMS.
  /// Returns the linked Gmail.
  Future<String> linkGoogle();

  /// Gmail linked to this account, or null.
  String? get googleEmail;
  Future<void> verifyOtp(String verificationId, String code);
  Future<void> signOut();

  /// Reads `app_users/{uid}`, creating it on first sign in (allowed fields only).
  Future<AppUser> loadOrCreateUser();
  Stream<AppUser?> watchUser();
  Future<void> updateProfile({
    required String name,
    required String email,
    bool? notificationsEnabled,
  });

  /// Uploads an optional profile photo (JPG/PNG/WEBP, up to 5 MB) and saves
  /// its URL in `app_users/{uid}.photoUrl`. Returns the URL.
  Future<String> uploadProfilePhoto(Uint8List bytes, String contentType);

  /// This client's tier, limits and usage (for messages before sending).
  Future<LimitStatus> myLimits();

  /// Uploads the attachments (if any) and creates the request. Returns the request.
  Future<ClientRequest> submitRequest(
    RequestDraft draft, {
    void Function(double progress)? onProgress,
  });

  /// Only the signed-in user's own requests, newest first.
  Stream<List<ClientRequest>> myRequests();
  Stream<ClientRequest?> watchRequest(String id);

  /// Approved replies only.
  Stream<List<RequestReply>> replies(String requestId);

  /// The client's own follow-up messages on a request.
  Stream<List<RequestReply>> clientMessages(String requestId);

  /// Writes a follow-up on the same request. Reopens it for the office
  /// (status Under Review) if it was answered, waiting for documents or closed.
  Future<void> sendFollowUp(ClientRequest r, String text);

  Stream<List<AppNotification>> notifications();
  Future<void> markNotificationRead(String id);
  Future<void> markAllNotificationsRead(List<String> ids);

  /// Clients this user is linked to (set by the office; auto-link by the
  /// OTP-verified mobile, or Admin approval of a link request).
  Stream<ClientLinks> myLinks();

  /// Latest link request of this user, or null.
  Stream<LinkRequestInfo?> myLinkRequest();

  /// Asks the office to link this account to their client record.
  Future<void> sendLinkRequest({
    required String name,
    required String pan,
    required String note,
  });

  /// Saves this phone's FCM token in `user_devices`.
  Future<void> registerDevice(
    String token, {
    required String platform,
    required String appVersion,
  });

  /// Client portal: tasks of a linked client (newest change first).
  Stream<List<PortalTask>> portalTasks(String clientId);

  /// Client portal: documents the office shared with a linked client.
  Stream<List<PortalDoc>> portalDocs(String clientId);

  /// Client-visible folders synced from Desk / Drive.
  Stream<List<PortalFolder>> portalFolders(String clientId);

  /// Files sent by a client for a task.
  Stream<List<PortalTaskUpload>> portalTaskUploads(
    String clientId,
    String taskId,
  );

  /// Uploads a document requested by the office on a task.
  Future<void> uploadPortalTaskDocument(
    String clientId,
    PortalTask task,
    PickedAttachment file, {
    void Function(double progress)? onProgress,
  });

  Future<String> portalTaskUploadUrl(PortalTaskUpload file);

  /// A download link for a shared document.
  Future<String> portalDocUrl(PortalDoc d);
}

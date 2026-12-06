import 'dart:async';
import 'dart:typed_data';

import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../app/config.dart';
import '../data/account_models.dart';
import 'backend.dart';

/// App-wide sign-in state (spec 6.1). [backend] is null when Firebase is not
/// configured; then the app behaves as the public Phase 1 app.
class Session extends ChangeNotifier {
  Session._();
  static final Session instance = Session._();

  Backend? backend;
  AppUser? user;
  StreamSubscription<AppUser?>? _userSub;
  StreamSubscription<String?>? _authSub;

  /// Called after sign in (e.g. to register the FCM token).
  Future<void> Function()? onSignedIn;

  bool get available => backend != null;
  bool get signedIn => user != null;
  UserState get state => user?.state ?? UserState.public;

  Future<void> init(Backend? b) async {
    // Not awaited: a cancelled stream from an old backend may never finish.
    unawaited(_userSub?.cancel());
    unawaited(_authSub?.cancel());
    _userSub = null;
    _authSub = null;
    backend = b;
    user = null;
    if (b == null) return;
    if (b.currentUid != null) {
      try {
        await _attach();
      } catch (_) {
        // Offline at start: keep the last known state so the dashboard
        // stays the same; streams fill in when back online.
      }
    }
    _authSub = b.authChanges().listen((uid) async {
      if (uid == null && user != null) {
        user = null;
        await _userSub?.cancel();
        await _saveState();
        notifyListeners();
      }
    });
    notifyListeners();
  }

  Future<void> _attach() async {
    final b = backend!;
    user = await b.loadOrCreateUser();
    await _userSub?.cancel();
    _userSub = b.watchUser().listen((u) {
      if (u != null) {
        user = u;
        notifyListeners();
      }
    });
    await _saveState();
    notifyListeners();
  }

  /// After a successful OTP.
  Future<void> completeSignIn() async {
    await _attach();
    final hook = onSignedIn;
    if (hook != null) unawaited(hook().catchError((_) {}));
  }

  Future<void> signOut() async {
    await _userSub?.cancel();
    await backend?.signOut();
    user = null;
    await _saveState();
    notifyListeners();
  }

  Future<void> updateProfile({required String name, required String email}) async {
    await backend!.updateProfile(name: name, email: email);
    user = user?.copyWith(name: name.trim(), email: email.trim());
    notifyListeners();
  }

  /// Optional profile photo. Throws [BackendError] when it could not be saved.
  Future<void> setPhoto(Uint8List bytes, String contentType) async {
    final url = await backend!.uploadProfilePhoto(bytes, contentType);
    if (url.isNotEmpty) user = user?.copyWith(photoUrl: url);
    notifyListeners();
  }

  Future<void> _saveState() async {
    try {
      final p = await SharedPreferences.getInstance();
      await p.setString(PrefKeys.lastUserState, switch (state) {
        UserState.public => 'public',
        UserState.verified => 'verified_user',
        UserState.linked => 'linked_client',
      });
    } catch (_) {}
  }

  /// For tests: replaces the backend and signs in when it already has a user.
  @visibleForTesting
  Future<void> useForTest(Backend? b) => init(b);
}

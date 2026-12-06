import 'package:firebase_auth/firebase_auth.dart';
import 'package:material_ui/material_ui.dart';

import '../app/theme.dart';
import '../data/repo.dart';
import '../widgets/brand.dart';

class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key});
  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> with WidgetsBindingObserver {
  bool _busy = false;
  String? _error;
  int _attempt = 0;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  /// On Android the Google page opens in the browser. If the person comes
  /// back without the sign-in finishing, the button must not stay busy.
  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state != AppLifecycleState.resumed || !_busy) return;
    final attempt = _attempt;
    Future.delayed(const Duration(seconds: 6), () {
      if (!mounted || !_busy || attempt != _attempt) return;
      if (FirebaseAuth.instance.currentUser != null) return;
      setState(() {
        _busy = false;
        _error = 'Sign-in did not finish. Please tap Sign in with Google again.';
      });
    });
  }

  Future<void> _signIn() async {
    final attempt = ++_attempt;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await Repo.instance.signInWithGoogle().timeout(const Duration(minutes: 3));
    } on FirebaseAuthException catch (e) {
      if (e.code != 'popup-closed-by-user' && e.code != 'web-context-canceled' && e.code != 'cancelled-popup-request') {
        _error = 'Could not sign in (${e.code}). Please try again.';
      }
    } catch (_) {
      _error = 'Could not sign in. Please try again.';
    }
    if (mounted && attempt == _attempt) setState(() => _busy = false);
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    body: Center(
      child: SingleChildScrollView(
        padding: const EdgeInsets.all(24),
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 420),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const AppLogo(size: 120),
              const SizedBox(height: 24),
              const Wordmark(size: 34),
              const SizedBox(height: 22),
              const FirmSignature(size: 20),
              const SizedBox(height: 28),
              const Text(
                'Back office for RKP Connect requests.\nFor our team only.',
                textAlign: TextAlign.center,
                style: TextStyle(fontSize: 14.5, height: 1.5, color: AppColors.textSecondary),
              ),
              const SizedBox(height: 24),
              FilledButton.icon(
                onPressed: _busy ? null : _signIn,
                icon: _busy
                    ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                    : const Icon(Icons.login),
                label: const Text('Sign in with Google'),
              ),
              if (_error != null) ...[
                const SizedBox(height: 12),
                Text(
                  _error!,
                  textAlign: TextAlign.center,
                  style: const TextStyle(color: Color(0xFFC62828)),
                ),
              ],
            ],
          ),
        ),
      ),
    ),
  );
}

/// Signed in with Google, but the account is not on the staff list.
class NoAccessScreen extends StatelessWidget {
  const NoAccessScreen({super.key, required this.email});
  final String email;

  @override
  Widget build(BuildContext context) => Scaffold(
    body: Center(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 420),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Wordmark(size: 30),
              const SizedBox(height: 24),
              const Icon(Icons.lock_outline, size: 44, color: AppColors.brandOrange),
              const SizedBox(height: 12),
              const Text('No access', style: TextStyle(fontSize: 20, fontWeight: FontWeight.w700)),
              const SizedBox(height: 8),
              Text(
                '$email is not on the RKP Desk team list, or has been disabled. Please ask the admin to add you.',
                textAlign: TextAlign.center,
                style: const TextStyle(height: 1.5, color: AppColors.textSecondary),
              ),
              const SizedBox(height: 20),
              OutlinedButton(onPressed: Repo.instance.signOut, child: const Text('Use another account')),
            ],
          ),
        ),
      ),
    ),
  );
}

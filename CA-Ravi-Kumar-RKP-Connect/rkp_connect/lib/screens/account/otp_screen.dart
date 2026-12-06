import 'dart:async';

import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../../app/lang.dart';
import '../../app/theme.dart';
import '../../backend/backend.dart';
import '../../backend/session.dart';
import '../../widgets/common.dart';
import '../../widgets/inputs.dart';
import 'profile_screen.dart';
import '../legal/legal_screen.dart';

/// Makes sure the user has verified their mobile. Returns true when signed in.
Future<bool> ensureSignedIn(BuildContext context, {String? reason}) async {
  final s = Session.instance;
  if (s.signedIn) return true;
  final ok = await Navigator.of(context)
      .push<bool>(MaterialPageRoute(builder: (_) => OtpScreen(reason: reason)));
  return ok == true && s.signedIn;
}

/// Spec 7 #6: +91 mobile -> OTP (6 digits, resend timer) -> name (first time).
class OtpScreen extends StatefulWidget {
  const OtpScreen({
    super.key,
    this.reason,
    this.prefillMobile,
    this.startWithGoogle = false,
  });
  final String? reason;
  final String? prefillMobile;

  /// Opens the Google account picker straight away (Sign In tab button).
  final bool startWithGoogle;

  @override
  State<OtpScreen> createState() => _OtpScreenState();
}

enum _Step { phone, code, name }

class _OtpScreenState extends State<OtpScreen> {
  final _phone = TextEditingController();
  final _code = TextEditingController();
  final _name = TextEditingController();
  final _email = TextEditingController();
  _Step _step = _Step.phone;
  bool _busy = false;
  String? _error;
  String? _verificationId;
  int? _resendToken;
  int _secondsLeft = 0;
  Timer? _timer;

  /// Gmail of a Google login that still needs its one-time mobile OTP.
  String? _gmail;

  /// Ravi (29 Nov 2026): wait 2 minutes before Resend OTP.
  static const resendSeconds = 120;

  @override
  void initState() {
    super.initState();
    _phone.text = widget.prefillMobile ?? '';
    if (widget.startWithGoogle)
      WidgetsBinding.instance.addPostFrameCallback((_) => _google());
  }

  Future<void> _google() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final gmail = await Session.instance.backend!.signInWithGoogle();
      if (!mounted) return;
      if (gmail == null) {
        await _afterVerified();
      } else {
        setState(() => _gmail = gmail);
        if (_email.text.trim().isEmpty) _email.text = gmail;
      }
    } on BackendError catch (e) {
      if (mounted) setState(() => _error = e.message);
    } catch (_) {
      if (mounted)
        setState(
          () => _error =
              'Could not sign in with Google right now. Please try again.',
        );
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  static String _mmss(int s) =>
      '${s ~/ 60}:${(s % 60).toString().padLeft(2, '0')}';

  @override
  void dispose() {
    _timer?.cancel();
    _phone.dispose();
    _code.dispose();
    _name.dispose();
    _email.dispose();
    super.dispose();
  }

  String get _e164 => '+91${_phone.text.replaceAll(RegExp(r'\D'), '')}';

  void _startTimer() {
    _timer?.cancel();
    setState(() => _secondsLeft = resendSeconds);
    _timer = Timer.periodic(const Duration(seconds: 1), (t) {
      if (!mounted) return t.cancel();
      setState(() => _secondsLeft--);
      if (_secondsLeft <= 0) t.cancel();
    });
  }

  Future<void> _send({bool resend = false}) async {
    final digits = _phone.text.replaceAll(RegExp(r'\D'), '');
    if (!RegExp(r'^[6-9]\d{9}$').hasMatch(digits)) {
      setState(() => _error = 'Please enter a valid 10-digit mobile number.');
      return;
    }
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final r = await Session.instance.backend!.sendOtp(
        _e164,
        resendToken: resend ? _resendToken : null,
      );
      if (!mounted) return;
      switch (r) {
        case OtpCodeSent(:final verificationId, :final resendToken):
          _verificationId = verificationId;
          _resendToken = resendToken;
          _code.clear();
          setState(() => _step = _Step.code);
          _startTimer();
        case OtpAutoVerified():
          await _afterVerified();
      }
    } on BackendError catch (e) {
      if (mounted) setState(() => _error = e.message);
    } catch (e) {
      if (mounted)
        setState(
          () => _error =
              'Could not verify right now. Please try again. (Error: $e)',
        );
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _verify() async {
    if (_code.text.length != 6) {
      setState(() => _error = 'Please enter the 6-digit OTP.');
      return;
    }
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await Session.instance.backend!.verifyOtp(_verificationId!, _code.text);
      await _afterVerified();
    } on BackendError catch (e) {
      if (mounted) setState(() => _error = e.message);
    } catch (e) {
      if (mounted)
        setState(
          () => _error =
              'Could not verify right now. Please try again. (Error: $e)',
        );
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _afterVerified() async {
    await Session.instance.completeSignIn();
    if (!mounted) return;
    // After the first phone verification, offer to link Google to this same
    // Firebase user. Existing phone-only users see the same opt-in once they
    // sign in with OTP again; linked users go straight to the app.
    final backend = Session.instance.backend;
    if (backend != null && backend.googleEmail == null) {
      final connect = await showDialog<bool>(
        context: context,
        barrierDismissible: false,
        builder: (ctx) => AlertDialog(
          title: Text(
            l10n('Make next sign-in easier', 'अगली बार साइन इन आसान करें'),
          ),
          content: Text(
            l10n(
              'Connect a Google account to this verified mobile login. Next time you can sign in with Google instead of receiving an OTP.',
              'Google account को इस सत्यापित मोबाइल लॉगिन से जोड़ें। अगली बार OTP के बजाय Google से साइन इन कर सकेंगे।',
            ),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx, false),
              child: Text(l10n('Later', 'बाद में')),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(ctx, true),
              child: Text(l10n('Connect Google', 'Google जोड़ें')),
            ),
          ],
        ),
      );
      if (!mounted) return;
      if (connect == true) {
        try {
          await backend.linkGoogle();
        } on GmailInUse {
          if (mounted)
            setState(
              () => _error = l10n(
                'This Gmail already belongs to another login. Open Profile > Google sign in to follow the account-linking steps.',
                'यह Gmail दूसरे लॉगिन से जुड़ा है। Profile > Google sign in में दिए गए steps अपनाएँ।',
              ),
            );
        } on BackendError catch (e) {
          if (mounted) setState(() => _error = e.message);
        }
      }
    }
    if (!mounted) return;
    final u = Session.instance.user;
    if (u != null && u.name.trim().isEmpty) {
      setState(() => _step = _Step.name);
    } else {
      Navigator.of(context).pop(true);
    }
  }

  Future<void> _saveName() async {
    if (_name.text.trim().length < 2) {
      setState(() => _error = 'Please enter your name.');
      return;
    }
    final email = _email.text.trim();
    if (email.isNotEmpty &&
        !RegExp(r'^[^@\s]+@[^@\s]+\.[^@\s]+$').hasMatch(email)) {
      setState(
        () => _error = 'Please enter a valid email address, or leave it empty.',
      );
      return;
    }
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await Session.instance.updateProfile(name: _name.text, email: email);
      if (mounted) Navigator.of(context).pop(true);
    } catch (_) {
      if (mounted)
        setState(
          () => _error =
              'Could not save. Please check your internet and try again.',
        );
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final (title, body) = switch (_step) {
      _Step.phone => (
        'Verify your mobile number',
        _gmail != null
            ? 'One-time step: verify your mobile number. Next time just sign in with Google, no OTP needed.'
            : widget.reason ?? 'We will send a one-time password (OTP) by SMS.',
      ),
      _Step.code => ('Enter OTP', ''),
      _Step.name => (
        'Your details',
        'Tell us your name so our team knows who is writing.',
      ),
    };
    return PopScope(
      canPop: _step != _Step.name,
      child: InnerScaffold(
        title: 'Sign In',
        body: ListView(
          padding: const EdgeInsets.fromLTRB(20, 24, 20, 24),
          children: [
            if (_step == _Step.name)
              Row(
                children: [
                  const ProfilePhotoPicker(size: 72),
                  const SizedBox(width: 14),
                  Expanded(
                    child: Text(
                      tr('Tap to add your photo (optional)'),
                      style: const TextStyle(
                        fontSize: 13.5,
                        height: 1.4,
                        color: AppColors.textSecondary,
                      ),
                    ),
                  ),
                ],
              )
            else
              const IconTile(icon: Icons.sms_outlined, size: 56),
            const SizedBox(height: 16),
            Text(
              tr(title),
              style: const TextStyle(
                fontSize: 22,
                fontWeight: FontWeight.w700,
                color: AppColors.textPrimary,
              ),
            ),
            const SizedBox(height: 6),
            Text(
              _step == _Step.code
                  ? l10n(
                      'OTP sent to +91 ${_phone.text}.',
                      '+91 ${_phone.text} पर OTP भेजा गया है।',
                    )
                  : tr(body),
              style: const TextStyle(
                fontSize: 14,
                height: 1.5,
                color: AppColors.textSecondary,
              ),
            ),
            const SizedBox(height: 22),
            ...switch (_step) {
              _Step.phone => _phoneStep(),
              _Step.code => _codeStep(),
              _Step.name => _nameStep(),
            },
            if (_error != null) ...[
              const SizedBox(height: 12),
              Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Icon(
                    Icons.error_outline,
                    size: 18,
                    color: Color(0xFFC62828),
                  ),
                  const SizedBox(width: 6),
                  Expanded(
                    child: Text(
                      tr(_error!),
                      style: const TextStyle(
                        color: Color(0xFFC62828),
                        fontSize: 13.5,
                      ),
                    ),
                  ),
                ],
              ),
            ],
            const SizedBox(height: 22),
            FilledButton(
              onPressed: _busy
                  ? null
                  : switch (_step) {
                      _Step.phone => _send,
                      _Step.code => _verify,
                      _Step.name => _saveName,
                    },
              child: _busy
                  ? const SizedBox(
                      width: 22,
                      height: 22,
                      child: CircularProgressIndicator(
                        strokeWidth: 2.5,
                        color: Colors.white,
                      ),
                    )
                  : Text(
                      tr(switch (_step) {
                        _Step.phone => 'Send OTP',
                        _Step.code => 'Verify',
                        _Step.name => 'Continue',
                      }),
                    ),
            ),
            if (_step == _Step.phone && _gmail == null) ...[
              const SizedBox(height: 14),
              Row(
                children: [
                  const Expanded(child: Divider()),
                  Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 10),
                    child: Text(
                      tr('or'),
                      style: const TextStyle(color: AppColors.textCaption),
                    ),
                  ),
                  const Expanded(child: Divider()),
                ],
              ),
              const SizedBox(height: 14),
              GoogleButton(onPressed: _busy ? null : _google),
            ],
            if (_step == _Step.phone) ...[
              const SizedBox(height: 16),
              NoteText(
                tr(
                  'Standard SMS rates may apply. Your number is used only to contact you about your requests.',
                ),
              ),
              const SizedBox(height: 4),
              NoteText(
                tr(
                  'By continuing you agree to our Privacy Policy and Terms & Conditions.',
                ),
              ),
              const LegalLinks(),
            ],
          ],
        ),
      ),
    );
  }

  List<Widget> _phoneStep() => [
    if (_gmail != null) ...[
      AppCard(
        color: const Color(0xFFE8F5E9),
        padding: const EdgeInsets.all(12),
        child: Row(
          children: [
            const Icon(Icons.check_circle, color: Color(0xFF2E7D32)),
            const SizedBox(width: 10),
            Expanded(
              child: Text(
                l10n('Google account: $_gmail', 'Google खाता: $_gmail'),
                style: const TextStyle(
                  fontSize: 13.5,
                  fontWeight: FontWeight.w600,
                  color: AppColors.textPrimary,
                ),
              ),
            ),
          ],
        ),
      ),
      const SizedBox(height: 16),
    ],
    FieldLabel(tr('Mobile number')),
    TextField(
      key: const ValueKey('phone'),
      controller: _phone,
      autofocus: true,
      keyboardType: TextInputType.phone,
      maxLength: 10,
      inputFormatters: [FilteringTextInputFormatter.digitsOnly],
      style: const TextStyle(fontSize: 18, letterSpacing: 1.2),
      decoration: InputDecoration(
        counterText: '',
        hintText: '98765 43210',
        prefixIcon: Padding(
          padding: const EdgeInsets.only(left: 14, right: 8),
          child: Center(
            widthFactor: 1,
            child: Text(
              '+91',
              style: const TextStyle(
                fontSize: 18,
                fontWeight: FontWeight.w600,
                color: AppColors.textPrimary,
              ),
            ),
          ),
        ),
      ),
      onSubmitted: (_) => _send(),
    ),
  ];

  List<Widget> _codeStep() => [
    FieldLabel(tr('6-digit OTP')),
    TextField(
      key: const ValueKey('code'),
      controller: _code,
      autofocus: true,
      keyboardType: TextInputType.number,
      maxLength: 6,
      textAlign: TextAlign.center,
      autofillHints: const [AutofillHints.oneTimeCode],
      inputFormatters: [FilteringTextInputFormatter.digitsOnly],
      style: const TextStyle(
        fontSize: 24,
        letterSpacing: 10,
        fontWeight: FontWeight.w600,
      ),
      decoration: const InputDecoration(counterText: '', hintText: '••••••'),
      onChanged: (v) {
        if (v.length == 6) _verify();
      },
    ),
    const SizedBox(height: 8),
    Row(
      children: [
        TextButton(
          onPressed: _busy ? null : () => setState(() => _step = _Step.phone),
          child: Text(tr('Change number')),
        ),
        const Spacer(),
        _secondsLeft > 0
            ? Text(
                l10n(
                  'Resend OTP in ${_mmss(_secondsLeft)}',
                  '${_mmss(_secondsLeft)} में दोबारा OTP',
                ),
                style: const TextStyle(
                  color: AppColors.textCaption,
                  fontSize: 13,
                ),
              )
            : TextButton(
                onPressed: _busy ? null : () => _send(resend: true),
                child: Text(tr('Resend OTP')),
              ),
      ],
    ),
  ];

  List<Widget> _nameStep() => [
    FieldLabel(tr('Full name')),
    TextField(
      // A new key gives a fresh keyboard connection, so the number pad
      // from the OTP step is replaced by the normal text keyboard.
      key: const ValueKey('name'),
      controller: _name,
      autofocus: true,
      keyboardType: TextInputType.name,
      textCapitalization: TextCapitalization.words,
      maxLength: 80,
      decoration: const InputDecoration(counterText: ''),
    ),
    const SizedBox(height: 14),
    FieldLabel(tr('Email (optional)')),
    TextField(
      key: const ValueKey('email'),
      controller: _email,
      keyboardType: TextInputType.emailAddress,
      maxLength: 120,
      decoration: const InputDecoration(counterText: ''),
    ),
  ];
}

/// "Continue with Google" button with the Google G.
class GoogleButton extends StatelessWidget {
  const GoogleButton({
    super.key,
    required this.onPressed,
    this.label = 'Continue with Google',
  });
  final VoidCallback? onPressed;
  final String label;

  @override
  Widget build(BuildContext context) => OutlinedButton(
    onPressed: onPressed,
    child: Row(
      mainAxisAlignment: MainAxisAlignment.center,
      children: [
        Container(
          width: 22,
          height: 22,
          alignment: Alignment.center,
          decoration: BoxDecoration(
            shape: BoxShape.circle,
            border: Border.all(color: const Color(0xFFDADCE0)),
          ),
          child: const Text(
            'G',
            style: TextStyle(
              fontSize: 14,
              fontWeight: FontWeight.w800,
              color: Color(0xFF4285F4),
              height: 1,
            ),
          ),
        ),
        const SizedBox(width: 10),
        Flexible(child: Text(tr(label), overflow: TextOverflow.ellipsis)),
      ],
    ),
  );
}

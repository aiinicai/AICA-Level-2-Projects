import 'dart:typed_data';

import 'package:file_picker/file_picker.dart';
import 'package:material_ui/material_ui.dart';

import '../../app/config.dart';
import '../../app/lang.dart';
import '../../app/theme.dart';
import '../../backend/backend.dart';
import '../../backend/push.dart';
import '../../backend/session.dart';
import '../../data/account_models.dart';
import '../../widgets/brand.dart';
import '../../widgets/common.dart';
import '../../widgets/inputs.dart';
import '../../widgets/lang_switch.dart';
import '../portal_webview_screen.dart';
import 'my_work_screen.dart';
import 'otp_screen.dart';
import 'photo_crop_screen.dart';
import 'requests_screens.dart';

/// Round avatar: profile photo if set, else initials.
class UserAvatar extends StatelessWidget {
  const UserAvatar({super.key, required this.user, this.size = 40});
  final AppUser? user;
  final double size;

  @override
  Widget build(BuildContext context) {
    final i = user?.initials ?? '';
    final url = user?.photoUrl ?? '';
    final fallback = i.isEmpty
        ? Icon(Icons.person, color: AppColors.brandBlue, size: size * 0.55)
        : Text(
            i,
            style: TextStyle(
              color: AppColors.brandBlue,
              fontWeight: FontWeight.w700,
              fontSize: size * 0.38,
            ),
          );
    return CircleAvatar(
      radius: size / 2,
      backgroundColor: AppColors.brandBlueSoft,
      child: url.isEmpty
          ? fallback
          : ClipOval(
              child: Image.network(
                url,
                width: size,
                height: size,
                fit: BoxFit.cover,
                errorBuilder: (_, _, _) => fallback,
              ),
            ),
    );
  }
}

/// Avatar with a camera badge. Tap to choose an optional profile photo.
class ProfilePhotoPicker extends StatefulWidget {
  const ProfilePhotoPicker({super.key, this.size = 84});
  final double size;

  @override
  State<ProfilePhotoPicker> createState() => _ProfilePhotoPickerState();
}

class _ProfilePhotoPickerState extends State<ProfilePhotoPicker> {
  bool _busy = false;
  Uint8List? _local;

  static const _maxBytes = 25 * 1024 * 1024;

  Future<void> _pick() async {
    final messenger = ScaffoldMessenger.of(context);
    void say(String m) =>
        messenger.showSnackBar(SnackBar(content: Text(tr(m))));
    try {
      final files = await FilePicker.pickFiles(type: FileType.image);
      if (files.isEmpty) return;
      final f = files.first;
      final raw = await f.xFile.readAsBytes();
      if (raw.length > _maxBytes)
        return say('Please choose a photo smaller than 25 MB.');
      if (!mounted) return;
      // Square crop, then saved as a small 512 x 512 JPEG.
      final bytes = await PhotoCropScreen.open(context, raw);
      if (bytes == null || !mounted) return;
      const type = 'image/jpeg';
      setState(() {
        _busy = true;
        _local = bytes;
      });
      await Session.instance.setPhoto(bytes, type);
      say('Photo saved.');
    } on BackendError catch (e) {
      if (mounted) setState(() => _local = null);
      say(e.message);
    } catch (_) {
      if (mounted) setState(() => _local = null);
      say('Could not open this file. Please choose another file.');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final s = widget.size;
    return ListenableBuilder(
      listenable: Session.instance,
      builder: (context, _) => Semantics(
        button: true,
        label: tr('Add photo (optional)'),
        child: InkWell(
          customBorder: const CircleBorder(),
          onTap: _busy ? null : _pick,
          child: SizedBox(
            width: s,
            height: s,
            child: Stack(
              children: [
                _local != null
                    ? CircleAvatar(
                        radius: s / 2,
                        backgroundImage: MemoryImage(_local!),
                      )
                    : UserAvatar(user: Session.instance.user, size: s),
                if (_busy)
                  Positioned.fill(
                    child: CircleAvatar(
                      backgroundColor: Colors.black26,
                      child: SizedBox(
                        width: s * 0.3,
                        height: s * 0.3,
                        child: const CircularProgressIndicator(
                          strokeWidth: 2.5,
                          color: Colors.white,
                        ),
                      ),
                    ),
                  ),
                Positioned(
                  right: 0,
                  bottom: 0,
                  child: Container(
                    padding: EdgeInsets.all(s * 0.06),
                    decoration: BoxDecoration(
                      color: AppColors.brandBlue,
                      shape: BoxShape.circle,
                      border: Border.all(color: Colors.white, width: 2),
                    ),
                    child: Icon(
                      Icons.photo_camera,
                      size: s * 0.18,
                      color: Colors.white,
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// Green "Verified User" / "Linked Client" chip.
class UserStateChip extends StatelessWidget {
  const UserStateChip({super.key, required this.state, this.onDark = false});
  final UserState state;
  final bool onDark;

  @override
  Widget build(BuildContext context) {
    final label = state == UserState.linked ? 'Linked Client' : 'Verified User';
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 4),
      decoration: BoxDecoration(
        color: onDark ? Colors.white : AppColors.brandGreenSoft,
        borderRadius: BorderRadius.circular(20),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          const Icon(Icons.verified, size: 14, color: AppColors.brandGreen),
          const SizedBox(width: 4),
          Text(
            tr(label),
            style: const TextStyle(
              fontSize: 11.5,
              fontWeight: FontWeight.w700,
              color: AppColors.brandGreen,
            ),
          ),
        ],
      ),
    );
  }
}

/// Spec 7 #14: Profile tab.
class ProfileTab extends StatelessWidget {
  const ProfileTab({super.key});

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: Session.instance,
      builder: (context, _) {
        final u = Session.instance.user;
        if (u == null) return const SizedBox.shrink();
        return ListView(
          padding: const EdgeInsets.only(bottom: 24),
          children: [
            const TabTitle('Profile'),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16),
              child: AppCard(
                padding: const EdgeInsets.all(18),
                child: Row(
                  children: [
                    const ProfilePhotoPicker(size: 64),
                    const SizedBox(width: 14),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            u.displayName,
                            style: const TextStyle(
                              fontSize: 18,
                              fontWeight: FontWeight.w700,
                              color: AppColors.textPrimary,
                            ),
                          ),
                          const SizedBox(height: 2),
                          Text(
                            u.phoneLabel,
                            style: const TextStyle(
                              color: AppColors.textSecondary,
                            ),
                          ),
                          const SizedBox(height: 8),
                          UserStateChip(state: u.state),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
            ),
            SectionHeader(
              title: 'Personal information',
              actionLabel: 'Edit',
              onAction: () => _editProfile(context, u),
            ),
            _InfoCard(
              rows: [
                ('Name', u.name.isEmpty ? '—' : u.name),
                ('Mobile', u.phoneLabel),
                ('Email', u.email.isEmpty ? '—' : u.email),
              ],
            ),
            SectionHeader(title: tr('Language')),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16),
              child: AppCard(
                child: Row(
                  children: [
                    const Icon(Icons.translate, color: AppColors.brandBlue),
                    const SizedBox(width: 10),
                    Expanded(child: Text(tr('Language'))),
                    const LanguageToggle(),
                  ],
                ),
              ),
            ),
            const SectionHeader(title: 'Google sign in'),
            const Padding(
              padding: EdgeInsets.symmetric(horizontal: 16),
              child: GoogleLinkCard(),
            ),
            const SectionHeader(title: 'Account information'),
            StreamBuilder<ClientLinks>(
              stream:
                  Session.instance.backend?.myLinks() ??
                  Stream.value(const ClientLinks()),
              builder: (context, ls) => _InfoCard(
                rows: [
                  (
                    'User type',
                    tr(
                      (ls.data?.isLinked ?? false) ||
                              u.state == UserState.linked
                          ? 'Linked Client'
                          : 'Verified User',
                    ),
                  ),
                  if (u.createdAt != null)
                    ('Member since', dateLabel(u.createdAt!)),
                  ('Status', tr('Active')),
                ],
              ),
            ),
            const SectionHeader(title: 'Account linking'),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16),
              child: ClientLinkCard(user: u),
            ),
            const SectionHeader(title: 'Notification settings'),
            const Padding(
              padding: EdgeInsets.symmetric(horizontal: 16),
              child: DueReminderCard(),
            ),
            const SizedBox(height: 18),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16),
              child: OutlinedButton.icon(
                onPressed: () => confirmSignOut(context),
                icon: const Icon(Icons.logout, size: 20),
                label: Text(tr('Logout')),
              ),
            ),
            const SizedBox(height: 10),
            Center(
              child: Text(
                '${tr('App Version')} ${AppConfig.appVersion}',
                style: const TextStyle(
                  fontSize: 12,
                  color: AppColors.textCaption,
                ),
              ),
            ),
          ],
        );
      },
    );
  }

  static Future<void> _editProfile(BuildContext context, AppUser u) async {
    final name = TextEditingController(text: u.name);
    final email = TextEditingController(text: u.email);
    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      builder: (ctx) => Padding(
        padding: EdgeInsets.fromLTRB(
          20,
          0,
          20,
          20 + MediaQuery.of(ctx).viewInsets.bottom,
        ),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(
              tr('Edit details'),
              style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700),
            ),
            const SizedBox(height: 16),
            FieldLabel('Full name'),
            TextField(
              controller: name,
              textCapitalization: TextCapitalization.words,
              maxLength: 80,
            ),
            FieldLabel('Email (optional)'),
            TextField(
              controller: email,
              keyboardType: TextInputType.emailAddress,
              maxLength: 120,
            ),
            const SizedBox(height: 8),
            FilledButton(
              onPressed: () async {
                if (name.text.trim().length < 2) return;
                try {
                  await Session.instance.updateProfile(
                    name: name.text,
                    email: email.text,
                  );
                  if (ctx.mounted) Navigator.pop(ctx);
                } catch (_) {
                  if (ctx.mounted) {
                    ScaffoldMessenger.of(ctx).showSnackBar(
                      SnackBar(
                        content: Text(
                          tr(
                            'Could not save. Please check your internet and try again.',
                          ),
                        ),
                      ),
                    );
                  }
                }
              },
              child: Text(tr('Save')),
            ),
          ],
        ),
      ),
    );
  }
}

Future<void> confirmSignOut(BuildContext context) async {
  final ok = await showDialog<bool>(
    context: context,
    builder: (ctx) => AlertDialog(
      title: Text(tr('Logout?')),
      content: Text(
        tr('You can sign in again any time with your mobile number.'),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(ctx, false),
          child: Text(tr('Cancel')),
        ),
        FilledButton(
          onPressed: () => Navigator.pop(ctx, true),
          child: Text(tr('Logout')),
        ),
      ],
    ),
  );
  if (ok == true) await Session.instance.signOut();
}

class _InfoCard extends StatelessWidget {
  const _InfoCard({required this.rows});
  final List<(String, String)> rows;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(horizontal: 16),
    child: AppCard(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 6),
      child: Column(
        children: [
          for (final (k, v) in rows)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 9),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  SizedBox(
                    width: 120,
                    child: Text(
                      tr(k),
                      style: const TextStyle(
                        color: AppColors.textSecondary,
                        fontSize: 13.5,
                      ),
                    ),
                  ),
                  Expanded(
                    child: Text(
                      v,
                      style: const TextStyle(
                        fontWeight: FontWeight.w600,
                        fontSize: 13.5,
                        color: AppColors.textPrimary,
                      ),
                    ),
                  ),
                ],
              ),
            ),
        ],
      ),
    ),
  );
}

/// On/off switch for due date reminders (works with or without login).
class DueReminderCard extends StatefulWidget {
  const DueReminderCard({super.key});

  @override
  State<DueReminderCard> createState() => _DueReminderCardState();
}

class _DueReminderCardState extends State<DueReminderCard> {
  bool _on = false;

  @override
  void initState() {
    super.initState();
    Push.remindersOn().then((v) {
      if (mounted) setState(() => _on = v);
    });
  }

  @override
  Widget build(BuildContext context) {
    return AppCard(
      padding: const EdgeInsets.fromLTRB(14, 8, 8, 8),
      child: Row(
        children: [
          const IconTile(icon: Icons.alarm, accent: Accent.orange, size: 40),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  tr('Due date reminders'),
                  style: const TextStyle(
                    fontWeight: FontWeight.w700,
                    color: AppColors.textPrimary,
                  ),
                ),
                const SizedBox(height: 2),
                Text(
                  tr('3 days before and on the due date'),
                  style: const TextStyle(
                    fontSize: 12.5,
                    color: AppColors.textSecondary,
                  ),
                ),
              ],
            ),
          ),
          Switch(
            value: _on,
            onChanged: (v) async {
              final ok = await Push.setReminders(v);
              if (!mounted) return;
              if (!ok) {
                ScaffoldMessenger.of(this.context).showSnackBar(
                  SnackBar(
                    content: Text(
                      tr(
                        'Please allow notifications for RKP Connect in your phone settings.',
                      ),
                    ),
                  ),
                );
                return;
              }
              setState(() => _on = v);
            },
          ),
        ],
      ),
    );
  }
}

/// Shows the linked Gmail, or lets a mobile user add Google so that later
/// sign ins (new phone, reinstall) need no SMS OTP.
class GoogleLinkCard extends StatefulWidget {
  const GoogleLinkCard({super.key});

  @override
  State<GoogleLinkCard> createState() => _GoogleLinkCardState();
}

class _GoogleLinkCardState extends State<GoogleLinkCard> {
  bool _busy = false;

  Future<void> _link() async {
    final messenger = ScaffoldMessenger.of(context);
    setState(() => _busy = true);
    try {
      final gmail = await Session.instance.backend!.linkGoogle();
      messenger.showSnackBar(
        SnackBar(
          content: Text(
            l10n('Google linked: $gmail', 'Google जुड़ गया: $gmail'),
          ),
        ),
      );
    } on GmailInUse {
      if (mounted) await _joinExisting();
    } on BackendError catch (e) {
      messenger.showSnackBar(SnackBar(content: Text(tr(e.message))));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  /// The Gmail already has a login (e.g. staff in RKP Desk): sign out, then
  /// "Continue with Google" with that Gmail and verify this mobile once.
  Future<void> _joinExisting() async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (d) => AlertDialog(
        title: Text(
          l10n(
            'This Gmail already has a login',
            'इस Gmail से पहले से लॉगिन है',
          ),
        ),
        content: Text(
          l10n(
            'This Gmail is already used for another login, for example as staff in RKP Desk. You can use it here too.\n\n'
                '1. Tap "Sign out and continue".\n2. Tap "Continue with Google" and choose this Gmail.\n3. Verify this same mobile number with OTP.\n\n'
                'Your requests and documents stay as they are. RKP Desk keeps working with the same Gmail.',
            'यह Gmail पहले से किसी दूसरे लॉगिन में है, जैसे RKP Desk में स्टाफ के रूप में। आप इसे यहाँ भी इस्तेमाल कर सकते हैं।\n\n'
                '1. "साइन आउट करें और आगे बढ़ें" पर टैप करें।\n2. "Google से जारी रखें" पर टैप करें और यही Gmail चुनें।\n3. यही मोबाइल नंबर OTP से सत्यापित करें।\n\n'
                'आपके अनुरोध और दस्तावेज़ वैसे ही रहेंगे। RKP Desk उसी Gmail से चलता रहेगा।',
          ),
          style: const TextStyle(height: 1.45),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(d, false),
            child: Text(tr('Cancel')),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(d, true),
            child: Text(
              l10n('Sign out and continue', 'साइन आउट करें और आगे बढ़ें'),
            ),
          ),
        ],
      ),
    );
    if (ok == true) await Session.instance.signOut();
  }

  @override
  Widget build(BuildContext context) {
    final gmail = Session.instance.backend?.googleEmail;
    return AppCard(
      child: gmail != null
          ? Row(
              children: [
                const Icon(Icons.check_circle, color: Color(0xFF2E7D32)),
                const SizedBox(width: 10),
                Expanded(
                  child: Text(
                    l10n(
                      'Linked: $gmail. Sign in with Google next time, no OTP needed.',
                      'जुड़ा है: $gmail। अगली बार Google से साइन इन करें, OTP की ज़रूरत नहीं।',
                    ),
                    style: const TextStyle(
                      fontSize: 13.5,
                      height: 1.45,
                      color: AppColors.textSecondary,
                    ),
                  ),
                ),
              ],
            )
          : Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(
                  tr(
                    'Link your Gmail to sign in with Google next time, without OTP.',
                  ),
                  style: const TextStyle(
                    fontSize: 13.5,
                    height: 1.45,
                    color: AppColors.textSecondary,
                  ),
                ),
                const SizedBox(height: 10),
                GoogleButton(
                  onPressed: _busy ? null : _link,
                  label: 'Link Google account',
                ),
              ],
            ),
    );
  }
}

/// Profile > Account linking: the client records this login is linked to
/// (with a switcher when there are several), or a "Link request" for the
/// office to approve. Linking is done only by the office: automatically when
/// the OTP-verified mobile matches the client's mobile, or by Admin.
class ClientLinkCard extends StatefulWidget {
  const ClientLinkCard({super.key, required this.user});
  final AppUser user;

  @override
  State<ClientLinkCard> createState() => _ClientLinkCardState();
}

class _ClientLinkCardState extends State<ClientLinkCard> {
  String? _active;

  @override
  void initState() {
    super.initState();
    ActiveClient.load(widget.user.uid).then((v) {
      if (mounted) setState(() => _active = v);
    });
  }

  void _pick(String id) {
    setState(() => _active = id);
    ActiveClient.save(widget.user.uid, id);
  }

  Future<void> _request(BuildContext context) async {
    final name = TextEditingController(text: widget.user.name);
    final pan = TextEditingController();
    final note = TextEditingController();
    final ok = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      builder: (c) => Padding(
        padding: EdgeInsets.fromLTRB(
          20,
          20,
          20,
          MediaQuery.viewInsetsOf(c).bottom + 20,
        ),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(
              tr('Link request'),
              style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700),
            ),
            const SizedBox(height: 6),
            Text(
              tr(
                'The office checks your details and links your account to your client record.',
              ),
              style: const TextStyle(
                color: AppColors.textSecondary,
                height: 1.4,
              ),
            ),
            const SizedBox(height: 14),
            TextField(
              controller: name,
              decoration: InputDecoration(
                labelText: tr('Name of the client (person or firm)'),
              ),
            ),
            const SizedBox(height: 10),
            TextField(
              controller: pan,
              textCapitalization: TextCapitalization.characters,
              maxLength: 10,
              decoration: InputDecoration(
                labelText: tr('PAN (optional)'),
                counterText: '',
              ),
            ),
            const SizedBox(height: 10),
            TextField(
              controller: note,
              maxLines: 2,
              maxLength: 300,
              decoration: InputDecoration(
                labelText: tr('Note for the office (optional)'),
              ),
            ),
            const SizedBox(height: 10),
            FilledButton(
              onPressed: () => Navigator.pop(c, true),
              child: Text(tr('Send request')),
            ),
          ],
        ),
      ),
    );
    if (ok != true || !context.mounted) return;
    final messenger = ScaffoldMessenger.of(context);
    if (name.text.trim().isEmpty) {
      messenger.showSnackBar(
        SnackBar(content: Text(tr('Please enter the client name.'))),
      );
      return;
    }
    try {
      await Session.instance.backend!.sendLinkRequest(
        name: name.text,
        pan: pan.text,
        note: note.text,
      );
      messenger.showSnackBar(
        SnackBar(
          content: Text(
            tr('Link request sent. The office will link your account.'),
          ),
        ),
      );
    } on BackendError catch (e) {
      messenger.showSnackBar(SnackBar(content: Text(tr(e.message))));
    }
  }

  @override
  Widget build(BuildContext context) {
    final b = Session.instance.backend;
    return StreamBuilder<ClientLinks>(
      stream: b?.myLinks() ?? Stream.value(const ClientLinks()),
      builder: (context, ls) {
        final links = ls.data ?? const ClientLinks();
        if (links.isLinked) return _linked(links);
        return StreamBuilder<LinkRequestInfo?>(
          stream: b?.myLinkRequest() ?? Stream.value(null),
          builder: (context, rs) => _notLinked(context, rs.data),
        );
      },
    );
  }

  Widget _linked(ClientLinks links) {
    final active = links.ids.contains(_active) ? _active! : links.ids.first;
    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(Icons.verified, color: AppColors.brandGreen),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  links.ids.length == 1
                      ? tr('Linked to your client record')
                      : tr('Linked to these client records'),
                  style: const TextStyle(fontWeight: FontWeight.w700),
                ),
              ),
            ],
          ),
          const SizedBox(height: 8),
          if (links.ids.length == 1)
            Text(
              tr(links.nameOf(links.ids.first)),
              style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w600),
            )
          else ...[
            Text(
              tr('Choose whose work to see:'),
              style: const TextStyle(color: AppColors.textSecondary),
            ),
            for (final id in links.ids)
              InkWell(
                onTap: () => _pick(id),
                child: Padding(
                  padding: const EdgeInsets.symmetric(vertical: 6),
                  child: Row(
                    children: [
                      Icon(
                        id == active
                            ? Icons.radio_button_checked
                            : Icons.radio_button_off,
                        color: AppColors.brandBlue,
                      ),
                      const SizedBox(width: 10),
                      Expanded(
                        child: Text(
                          tr(links.nameOf(id)),
                          style: const TextStyle(fontSize: 15),
                        ),
                      ),
                    ],
                  ),
                ),
              ),
          ],
          const SizedBox(height: 8),
          Text(
            tr(
              'See the status of your work and documents from the office in My Work.',
            ),
            style: const TextStyle(
              fontSize: 13,
              color: AppColors.textSecondary,
              height: 1.4,
            ),
          ),
          const SizedBox(height: 10),
          FilledButton.icon(
            onPressed: () => Navigator.of(context)
                .push(MaterialPageRoute(builder: (_) => const MyWorkScreen())),
            icon: const Icon(Icons.work_outline),
            label: Text(tr('Open My Work')),
          ),
        ],
      ),
    );
  }

  Widget _notLinked(BuildContext context, LinkRequestInfo? r) => AppCard(
    color: AppColors.brandBlueSoft,
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          tr('You are not linked with any client'),
          style: const TextStyle(
            fontWeight: FontWeight.w700,
            color: AppColors.brandBlue,
          ),
        ),
        const SizedBox(height: 6),
        BrandText(
          tr(
            'Already a client of R K Poddar & Associates? Your account is linked automatically when your verified mobile number is in our client records. Otherwise, send a link request.',
          ),
          style: const TextStyle(
            fontSize: 13.5,
            height: 1.5,
            color: AppColors.textSecondary,
          ),
        ),
        const SizedBox(height: 10),
        if (r != null && r.status == 'pending')
          Row(
            children: [
              const Icon(
                Icons.hourglass_top,
                size: 18,
                color: AppColors.brandOrange,
              ),
              const SizedBox(width: 6),
              Expanded(
                child: Text(
                  r.createdAt == null
                      ? tr('Link request sent. Waiting for the office.')
                      : '${tr('Link request sent on')} ${dateLabel(r.createdAt!)}. ${tr('Waiting for the office.')}',
                  style: const TextStyle(fontWeight: FontWeight.w600),
                ),
              ),
            ],
          )
        else ...[
          if (r != null && r.status == 'rejected')
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Text(
                tr(
                  'Your last link request was not approved. Please call the office, or send a new request with more details.',
                ),
                style: const TextStyle(
                  fontSize: 13,
                  color: AppColors.textSecondary,
                ),
              ),
            ),
          FilledButton.icon(
            onPressed: () => _request(context),
            icon: const Icon(Icons.link),
            label: Text(tr('Send link request')),
          ),
        ],
        const SizedBox(height: 8),
        OutlinedButton(
          onPressed: () => Navigator.of(context).push(
            MaterialPageRoute(
              builder: (_) =>
                  const PortalWebViewScreen(title: 'Existing Client Sign In'),
            ),
          ),
          child: Text(tr('Open Client Portal')),
        ),
      ],
    ),
  );
}

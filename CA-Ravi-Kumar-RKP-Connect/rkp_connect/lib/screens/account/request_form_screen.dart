import 'package:file_picker/file_picker.dart';
import 'package:material_ui/material_ui.dart';

import '../../app/lang.dart';
import '../../app/links.dart';
import '../../app/theme.dart';
import '../../backend/backend.dart';
import '../../backend/scanner.dart';
import '../../backend/session.dart';
import '../../data/account_models.dart';
import '../../data/limits.dart';
import '../../data/models.dart';
import '../../data/repository.dart';
import '../../widgets/common.dart';
import '../../widgets/inputs.dart';
import 'request_detail_screen.dart';

/// Spec 7 #9: Request Assistance form (signed-in users only).
class RequestFormScreen extends StatefulWidget {
  const RequestFormScreen({super.key, this.service, this.initialFiles = const []});
  final ServiceItem? service;

  /// Files from the Document Scanner tool.
  final List<PickedAttachment> initialFiles;

  @override
  State<RequestFormScreen> createState() => _RequestFormScreenState();
}

class _RequestFormScreenState extends State<RequestFormScreen> {
  final _form = GlobalKey<FormState>();
  late final _name = TextEditingController(text: Session.instance.user?.name ?? '');
  late final _email = TextEditingController(text: Session.instance.user?.email ?? '');
  final _subject = TextEditingController();
  final _message = TextEditingController();
  List<ServiceItem> _services = const [];
  String? _serviceId;
  String _contact = 'Call';
  late final List<PickedAttachment> _files = [...widget.initialFiles];
  LimitStatus _limits = LimitStatus.unknown;
  bool _limitHit = false;
  String? _fileError;
  String? _error;
  bool _busy = false;
  double _progress = 0;

  static const _general = 'general';

  @override
  void initState() {
    super.initState();
    _serviceId = widget.service?.id;
    if (widget.service != null) _services = [widget.service!];
    Repo.instance.services().then((s) {
      if (mounted) setState(() => _services = s);
    });
    Session.instance.backend?.myLimits().then((l) {
      if (mounted) setState(() => _limits = l);
    });
  }

  @override
  void dispose() {
    for (final c in [_name, _email, _subject, _message]) {
      c.dispose();
    }
    super.dispose();
  }

  TierLimits get _l => _limits.limits;
  int get _filesBytes => _files.fold(0, (a, f) => a + f.sizeBytes);

  /// Checks one more file against the limits. Returns an error, or null.
  String? _checkAdd(String name, int size) {
    final err = AttachmentRules.validate(name, size);
    if (err != null) return err;
    if (_files.length >= _l.files) {
      return l10n('You can attach up to ${_l.files} files.', 'आप ज़्यादा से ज़्यादा ${_l.files} फ़ाइलें लगा सकते हैं।');
    }
    if (size > _l.fileBytes) {
      return l10n(
        'This file is larger than ${_l.fileMB} MB. Please attach a smaller file or use the scanner.',
        'यह फ़ाइल ${_l.fileMB} MB से बड़ी है। छोटी फ़ाइल लगाएँ या स्कैनर इस्तेमाल करें।',
      );
    }
    if (_filesBytes + size > _l.requestBytes) {
      return l10n(
        'Files in one request can be up to ${_l.requestMB} MB in total.',
        'एक request में कुल ${_l.requestMB} MB तक की फ़ाइलें लग सकती हैं।',
      );
    }
    return null;
  }

  Future<void> _pickFile() async {
    setState(() => _fileError = null);
    try {
      final files = await FilePicker.pickFiles(type: FileType.custom, allowedExtensions: AttachmentRules.extensions);
      for (final f in files) {
        final size = await f.xFile.length();
        final err = _checkAdd(f.name, size);
        if (err != null) {
          setState(() => _fileError = err);
          break;
        }
        setState(
          () => _files.add(
            PickedAttachment(
              name: f.name,
              sizeBytes: size,
              contentType: AttachmentRules.contentTypeFor(f.name),
              path: f.path,
              readBytes: () => f.xFile.readAsBytes(),
            ),
          ),
        );
      }
    } catch (_) {
      setState(() => _fileError = 'Could not open this file. Please choose another file.');
    }
  }

  /// Scan pages and attach them as one PDF.
  Future<void> _scan() async {
    setState(() => _fileError = null);
    try {
      final pages = await DocScanner.scan();
      if (pages == null || pages.isEmpty) return;
      final pdf = await DocScanner.toPdf(pages);
      final err = _checkAdd('scan.pdf', pdf.length);
      if (err != null) {
        setState(() => _fileError = err);
        return;
      }
      final f = await DocScanner.asAttachment(pdf, 'Scan_${DocScanner.fileStamp()}.pdf', 'application/pdf');
      setState(() => _files.add(f));
    } catch (_) {
      setState(() => _fileError = 'Scanner could not start on this phone. Please attach a photo or PDF instead.');
    }
  }

  Future<void> _submit() async {
    setState(() => _error = null);
    if (!_form.currentState!.validate()) return;
    final service = _services.where((s) => s.id == _serviceId).firstOrNull;
    setState(() {
      _busy = true;
      _progress = 0;
    });
    try {
      // Keep the email on the profile too, so the office can always reply.
      final u = Session.instance.user;
      final email = _email.text.trim();
      if (u != null && u.email.trim().isEmpty) {
        try {
          await Session.instance.updateProfile(name: u.name.trim().isEmpty ? _name.text : u.name, email: email);
        } catch (_) {}
      }
      final r = await Session.instance.backend!.submitRequest(
        RequestDraft(
          name: _name.text,
          email: _email.text,
          serviceId: service?.id ?? _general,
          serviceTitle: service?.titleEn ?? 'General query',
          subject: _subject.text,
          message: _message.text,
          preferredContact: _contact,
          files: _files,
        ),
        onProgress: (p) {
          if (mounted) setState(() => _progress = p);
        },
      );
      if (!mounted) return;
      Navigator.of(context).pushReplacement(MaterialPageRoute(builder: (_) => RequestSubmittedScreen(request: r)));
    } on BackendError catch (e) {
      if (mounted) {
        setState(() {
          _error = e.message;
          _limitHit = e is LimitReachedError || e.message.contains('72773');
        });
      }
    } catch (_) {
      if (mounted) setState(() => _error = 'Could not send your request. Please try again.');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  String? _required(String? v, {int min = 2}) => (v ?? '').trim().length < min ? tr('Please fill this in.') : null;

  @override
  Widget build(BuildContext context) {
    final user = Session.instance.user;
    return InnerScaffold(
      title: 'Request Assistance',
      bottom: FilledButton(
        onPressed: _busy ? null : _submit,
        child: _busy
            ? Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2.5, color: Colors.white)),
                  const SizedBox(width: 12),
                  Text(_files.isNotEmpty && _progress < 1 ? '${tr('Uploading')} ${(_progress * 100).round()}%' : tr('Sending...')),
                ],
              )
            : Text(tr('Submit Request')),
      ),
      body: Form(
        key: _form,
        child: ListView(
          padding: const EdgeInsets.fromLTRB(16, 16, 16, 24),
          children: [
            FieldLabel('Name'),
            TextFormField(
              controller: _name,
              textCapitalization: TextCapitalization.words,
              maxLength: 80,
              decoration: const InputDecoration(counterText: ''),
              validator: _required,
            ),
            const SizedBox(height: 14),
            FieldLabel('Mobile'),
            TextFormField(
              initialValue: user?.phoneLabel ?? '',
              readOnly: true,
              enabled: false,
              decoration: InputDecoration(
                suffixIcon: const Icon(Icons.verified, color: AppColors.brandGreen, size: 20),
                helperText: tr('Verified by OTP'),
              ),
            ),
            const SizedBox(height: 14),
            FieldLabel('Email'),
            TextFormField(
              controller: _email,
              keyboardType: TextInputType.emailAddress,
              maxLength: 120,
              decoration: InputDecoration(counterText: '', helperText: tr('Our reply also comes to this email.')),
              validator: (v) {
                final e = (v ?? '').trim();
                if (e.isEmpty) return tr('Please enter your email address.');
                if (RegExp(r'^[^@\s]+@[^@\s]+\.[^@\s]+$').hasMatch(e)) return null;
                return tr('Please enter a valid email address.');
              },
            ),
            const SizedBox(height: 14),
            FieldLabel('Service'),
            DropdownButtonFormField<String>(
              key: ValueKey(_services.length),
              initialValue: _services.any((s) => s.id == _serviceId) || _serviceId == _general ? _serviceId : null,
              isExpanded: true,
              hint: Text(tr('Select a service')),
              items: [
                for (final s in _services)
                  DropdownMenuItem(
                    value: s.id,
                    child: Text(s.title, overflow: TextOverflow.ellipsis),
                  ),
                DropdownMenuItem(value: _general, child: Text(tr('Other / General query'))),
              ],
              onChanged: (v) => setState(() => _serviceId = v),
              validator: (v) => v == null ? tr('Please select a service.') : null,
            ),
            const SizedBox(height: 14),
            FieldLabel('Subject'),
            TextFormField(
              controller: _subject,
              maxLength: 120,
              decoration: InputDecoration(counterText: '', hintText: tr('e.g. GST return for October')),
              validator: (v) => _required(v, min: 4),
            ),
            const SizedBox(height: 14),
            FieldLabel('Message'),
            TextFormField(
              controller: _message,
              minLines: 4,
              maxLines: 8,
              maxLength: 2000,
              decoration: InputDecoration(hintText: tr('Tell us what you need help with.')),
              validator: (v) => (v ?? '').trim().length < 10 ? tr('Please write at least 10 characters.') : null,
            ),
            const SizedBox(height: 10),
            FieldLabel('Attachments (optional)'),
            _AttachmentBox(
              files: _files,
              limits: _l,
              error: _fileError,
              onPick: _busy || _files.length >= _l.files ? null : _pickFile,
              onScan: _busy || _files.length >= _l.files ? null : _scan,
              onRemove: (i) => setState(() => _files.removeAt(i)),
            ),
            if (_limits.dayFull || _limits.monthFull) ...[
              const SizedBox(height: 12),
              _LimitCard(
                message: _limits.dayFull
                    ? l10n(
                        'You have sent ${_l.perDay} requests today, which is the daily limit.',
                        'आज आप ${_l.perDay} request भेज चुके हैं, जो एक दिन की सीमा है।',
                      )
                    : l10n(
                        'You have sent ${_l.perMonth} requests this month, which is the monthly limit.',
                        'इस महीने आप ${_l.perMonth} request भेज चुके हैं, जो महीने की सीमा है।',
                      ),
              ),
            ],
            const SizedBox(height: 18),
            FieldLabel('Preferred contact method'),
            Wrap(
              spacing: 8,
              children: [
                for (final c in const ['Call', 'WhatsApp', 'Email'])
                  ChoiceChip(label: Text(tr(c)), selected: _contact == c, onSelected: (_) => setState(() => _contact = c)),
              ],
            ),
            if (_error != null) ...[
              const SizedBox(height: 16),
              if (_limitHit) _LimitCard(message: tr(_error!)) else Text(tr(_error!), style: const TextStyle(color: Color(0xFFC62828))),
            ],
          ],
        ),
      ),
    );
  }
}

class _AttachmentBox extends StatelessWidget {
  const _AttachmentBox({
    required this.files,
    required this.limits,
    required this.error,
    required this.onPick,
    required this.onScan,
    required this.onRemove,
  });
  final List<PickedAttachment> files;
  final TierLimits limits;
  final String? error;
  final VoidCallback? onPick;
  final VoidCallback? onScan;
  final void Function(int index) onRemove;

  @override
  Widget build(BuildContext context) {
    final total = files.fold<int>(0, (a, f) => a + f.sizeBytes);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        for (var i = 0; i < files.length; i++)
          Padding(
            padding: const EdgeInsets.only(bottom: 8),
            child: AppCard(
              padding: const EdgeInsets.fromLTRB(12, 8, 4, 8),
              child: Row(
                children: [
                  IconTile(
                    icon: files[i].contentType == 'application/pdf' ? Icons.picture_as_pdf_outlined : Icons.insert_drive_file_outlined,
                    size: 36,
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          files[i].name,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(fontWeight: FontWeight.w600, color: AppColors.textPrimary),
                        ),
                        Text(
                          AttachmentRules.sizeLabel(files[i].sizeBytes),
                          style: const TextStyle(fontSize: 12, color: AppColors.textSecondary),
                        ),
                      ],
                    ),
                  ),
                  IconButton(tooltip: tr('Remove'), icon: const Icon(Icons.close), onPressed: () => onRemove(i)),
                ],
              ),
            ),
          ),
        Row(
          children: [
            Expanded(
              child: OutlinedButton.icon(
                onPressed: onScan,
                icon: const Icon(Icons.document_scanner_outlined, size: 20),
                label: Text(tr('Scan document')),
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: OutlinedButton.icon(onPressed: onPick, icon: const Icon(Icons.attach_file, size: 20), label: Text(tr('Attach file'))),
            ),
          ],
        ),
        const SizedBox(height: 6),
        Text(
          l10n(
            'PDF, Word, Excel or image. Up to ${limits.files} files, ${limits.fileMB} MB each, ${limits.requestMB} MB in total.${files.isEmpty ? '' : ' Added: ${AttachmentRules.sizeLabel(total)}.'}',
            'PDF, Word, Excel या फोटो। ज़्यादा से ज़्यादा ${limits.files} फ़ाइलें, हर फ़ाइल ${limits.fileMB} MB, कुल ${limits.requestMB} MB।${files.isEmpty ? '' : ' लगी हैं: ${AttachmentRules.sizeLabel(total)}।'}',
          ),
          style: const TextStyle(fontSize: 12.5, color: AppColors.textSecondary),
        ),
        if (error != null) ...[const SizedBox(height: 6), Text(tr(error!), style: const TextStyle(color: Color(0xFFC62828), fontSize: 13))],
      ],
    );
  }
}

/// Limit reached: ask the client to call or WhatsApp the office.
class _LimitCard extends StatelessWidget {
  const _LimitCard({required this.message});
  final String message;

  @override
  Widget build(BuildContext context) => AppCard(
    color: const Color(0xFFFDF1E7),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(message, style: const TextStyle(fontSize: 13.5, height: 1.5, color: AppColors.textPrimary)),
        const SizedBox(height: 10),
        Row(
          children: [
            Expanded(
              child: OutlinedButton.icon(
                onPressed: () => showContactOffice(context),
                icon: const Icon(Icons.call_outlined, size: 18),
                label: Text(tr('Call office')),
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: FilledButton.icon(
                onPressed: () => openWhatsApp(context),
                icon: const Icon(Icons.chat_outlined, size: 18),
                label: Text(tr('WhatsApp')),
              ),
            ),
          ],
        ),
      ],
    ),
  );
}

/// Success screen with the request ID.
class RequestSubmittedScreen extends StatelessWidget {
  const RequestSubmittedScreen({super.key, required this.request});
  final ClientRequest request;

  @override
  Widget build(BuildContext context) {
    return InnerScaffold(
      title: 'Request Submitted',
      body: ListView(
        padding: const EdgeInsets.fromLTRB(24, 40, 24, 24),
        children: [
          const Center(
            child: IconTile(icon: Icons.check_circle_outline, accent: Accent.green, size: 84),
          ),
          const SizedBox(height: 20),
          Text(
            tr('Request submitted'),
            textAlign: TextAlign.center,
            style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w700, color: AppColors.textPrimary),
          ),
          const SizedBox(height: 8),
          Text(
            tr('Our team will review it and get back to you soon. You can track it in My Requests.'),
            textAlign: TextAlign.center,
            style: const TextStyle(fontSize: 14, height: 1.5, color: AppColors.textSecondary),
          ),
          const SizedBox(height: 24),
          AppCard(
            child: Column(
              children: [
                Text(tr('Request ID'), style: const TextStyle(color: AppColors.textSecondary, fontSize: 13)),
                const SizedBox(height: 4),
                SelectableText(
                  request.displayId,
                  style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w700, color: AppColors.brandBlue, letterSpacing: 0.5),
                ),
                const SizedBox(height: 6),
                Text(request.serviceTitle, style: const TextStyle(color: AppColors.textSecondary)),
              ],
            ),
          ),
          const SizedBox(height: 24),
          FilledButton(
            onPressed: () =>
                Navigator.of(context).pushReplacement(MaterialPageRoute(builder: (_) => RequestDetailScreen(requestId: request.id))),
            child: Text(tr('View Request')),
          ),
          const SizedBox(height: 10),
          OutlinedButton(onPressed: () => Navigator.of(context).pop(), child: Text(tr('Done'))),
        ],
      ),
    );
  }
}

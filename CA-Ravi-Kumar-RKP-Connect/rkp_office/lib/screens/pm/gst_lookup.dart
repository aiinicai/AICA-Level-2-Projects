import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;
import 'package:material_ui/material_ui.dart';

import '../../app/theme.dart';
import '../../widgets/pm_widgets.dart';

/// GSTIN details from the GST portal's public "Search Taxpayer" page.
/// The portal asks for a captcha: we show its picture and the staff member
/// types it (no automatic captcha solving). Works in the Android app; a
/// browser blocks calls to the GST portal from another website (CORS), so on
/// the web the staff member types the details instead.
class GstDetails {
  const GstDetails({
    this.legalName = '',
    this.tradeName = '',
    this.constitution = '',
    this.status = '',
    this.address = '',
    this.state = '',
    this.registeredOn = '',
  });
  final String legalName, tradeName, constitution, status, address, state, registeredOn;
}

String? gstTypeToClientType(String constitution) {
  final c = constitution.toLowerCase();
  if (c.isEmpty) return null;
  if (c.contains('proprietor')) return 'Proprietorship';
  if (c.contains('limited liability')) return 'LLP';
  if (c.contains('partnership')) return 'Partnership Firm';
  if (c.contains('one person')) return 'One Person Company';
  if (c.contains('private limited')) return 'Private Limited';
  if (c.contains('public limited')) return 'Public Limited';
  if (c.contains('hindu undivided')) return 'HUF';
  if (c.contains('trust')) return 'Trust';
  if (c.contains('society')) return 'Society';
  if (c.contains('association') || c.contains('body of individuals')) return 'AOP / BOI';
  if (c.contains('government') || c.contains('local authority')) return 'Government';
  return null;
}

class _Portal {
  static const _base = 'https://services.gst.gov.in/services';
  final _client = http.Client();
  String _cookie = '';

  Future<Uint8List> captcha() async {
    final r = await _client.get(Uri.parse('$_base/captcha?rnd=${DateTime.now().millisecondsSinceEpoch}'));
    if (r.statusCode != 200) throw Exception('GST portal did not answer (${r.statusCode}).');
    final set = r.headers['set-cookie'] ?? '';
    _cookie = [for (final part in set.split(RegExp(r',(?=[^ ;]+=)'))) part.split(';').first.trim()]
        .where((p) => p.contains('='))
        .join('; ');
    return r.bodyBytes;
  }

  Future<GstDetails> search(String gstin, String captcha) async {
    final r = await _client.post(
      Uri.parse('$_base/api/search/taxpayerDetails'),
      headers: {'Content-Type': 'application/json', 'Cookie': _cookie},
      body: jsonEncode({'gstin': gstin, 'captcha': captcha}),
    );
    final Map<String, dynamic> j;
    try {
      j = jsonDecode(r.body) as Map<String, dynamic>;
    } catch (_) {
      throw Exception('GST portal sent an unexpected reply (${r.statusCode}).');
    }
    if (j['errorCode'] != null || j['error'] != null || j['lgnm'] == null) {
      final code = '${j['errorCode'] ?? ''}';
      throw Exception(
        code.contains('CAPTCHA') || code == 'SWEB_9000'
            ? 'The captcha was not correct. Please try again.'
            : 'GSTIN not found or the portal is busy.',
      );
    }
    final pr = (j['pradr'] as Map?)?.cast<String, dynamic>() ?? const {};
    final a = ((pr['addr'] ?? pr['adr']) is Map) ? (pr['addr'] as Map).cast<String, dynamic>() : const <String, dynamic>{};
    final address = pr['adr'] is String
        ? pr['adr'] as String
        : [
            a['bno'],
            a['flno'],
            a['bnm'],
            a['st'],
            a['loc'],
            a['dst'],
            a['stcd'],
            a['pncd'],
          ].map((e) => '${e ?? ''}'.trim()).where((e) => e.isNotEmpty).join(', ');
    return GstDetails(
      legalName: '${j['lgnm'] ?? ''}',
      tradeName: '${j['tradeNam'] ?? ''}',
      constitution: '${j['ctb'] ?? ''}',
      status: '${j['sts'] ?? ''}',
      address: address,
      state: '${a['stcd'] ?? ''}',
      registeredOn: '${j['rgdt'] ?? ''}',
    );
  }

  void close() => _client.close();
}

/// Shows the captcha, fetches and shows the details; returns them on "Use".
Future<GstDetails?> showGstLookup(BuildContext context, String gstin) {
  if (kIsWeb) {
    return showDialog<GstDetails>(
      context: context,
      builder: (c) => AlertDialog(
        title: const Text('Fetch details'),
        content: const Text(
          'The GST portal does not allow other websites to read its data, so this works only in the RKP Desk Android app. '
          'On the website, please type the details.',
        ),
        actions: [TextButton(onPressed: () => Navigator.pop(c), child: const Text('OK'))],
      ),
    );
  }
  return showDialog<GstDetails>(
    context: context,
    builder: (_) => _GstDialog(gstin: gstin),
  );
}

class _GstDialog extends StatefulWidget {
  const _GstDialog({required this.gstin});
  final String gstin;

  @override
  State<_GstDialog> createState() => _GstDialogState();
}

class _GstDialogState extends State<_GstDialog> {
  final _portal = _Portal();
  final _code = TextEditingController();
  Uint8List? _img;
  String _step = 'Connecting to the GST portal…';
  String? _error;
  GstDetails? _result;
  bool _busy = true;

  @override
  void initState() {
    super.initState();
    _loadCaptcha();
  }

  @override
  void dispose() {
    _portal.close();
    _code.dispose();
    super.dispose();
  }

  Future<void> _loadCaptcha() async {
    setState(() {
      _busy = true;
      _error = null;
      _step = 'Connecting to the GST portal…';
    });
    try {
      final img = await _portal.captcha();
      if (!mounted) return;
      setState(() {
        _img = img;
        _code.clear();
        _busy = false;
      });
    } catch (e) {
      if (mounted) {
        setState(() {
          _busy = false;
          _error = 'Could not reach the GST portal. Please type the details instead.';
        });
      }
    }
  }

  Future<void> _fetch() async {
    if (_code.text.trim().isEmpty) return;
    setState(() {
      _busy = true;
      _error = null;
      _step = 'Fetching details…';
    });
    try {
      final r = await _portal.search(widget.gstin, _code.text.trim());
      if (!mounted) return;
      setState(() => _step = 'Checking details…');
      await Future<void>.delayed(const Duration(milliseconds: 300));
      if (mounted) {
        setState(() {
          _result = r;
          _busy = false;
        });
      }
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = '$e'.replaceFirst('Exception: ', ''));
      await _loadCaptcha();
    }
  }

  @override
  Widget build(BuildContext context) {
    final r = _result;
    return AlertDialog(
      title: Text('GSTIN ${widget.gstin}'),
      content: SizedBox(
        width: 420,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            if (r != null) ...[
              for (final (l, v) in [
                ('Legal name', r.legalName),
                ('Trade name', r.tradeName),
                ('Constitution', r.constitution),
                ('Status', r.status),
                ('Registered on', r.registeredOn),
                ('Address', r.address),
              ])
                if (v.isNotEmpty)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 6),
                    child: Text.rich(
                      TextSpan(
                        children: [
                          TextSpan(
                            text: '$l: ',
                            style: const TextStyle(color: AppColors.textSecondary),
                          ),
                          TextSpan(
                            text: v,
                            style: const TextStyle(fontWeight: FontWeight.w600),
                          ),
                        ],
                      ),
                    ),
                  ),
            ] else if (_busy) ...[
              const SizedBox(height: 8),
              const LinearProgressIndicator(),
              const SizedBox(height: 10),
              Text(_step, textAlign: TextAlign.center),
            ] else if (_img != null) ...[
              const Text('Type the characters shown in the picture:'),
              const SizedBox(height: 10),
              Center(child: Image.memory(_img!, height: 56, gaplessPlayback: true)),
              TextButton.icon(onPressed: _loadCaptcha, icon: const Icon(Icons.refresh, size: 18), label: const Text('New picture')),
              TextField(
                controller: _code,
                autofocus: true,
                decoration: const InputDecoration(labelText: 'Captcha'),
                onSubmitted: (_) => _fetch(),
              ),
            ],
            if (_error != null) ...[const SizedBox(height: 10), Text(_error!, style: const TextStyle(color: AppColors.alertRed))],
          ],
        ),
      ),
      actions: [
        TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cancel')),
        if (r != null)
          FilledButton(style: compactButton, onPressed: () => Navigator.pop(context, r), child: const Text('Use these details'))
        else if (_img != null)
          FilledButton(style: compactButton, onPressed: _busy ? null : _fetch, child: const Text('Fetch details')),
      ],
    );
  }
}

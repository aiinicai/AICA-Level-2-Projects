import 'package:material_ui/material_ui.dart';

import '../../app/format.dart';
import '../../widgets/common.dart';
import '../../widgets/inputs.dart';
import '../services_screen.dart' show FilterPill;
import 'interest_calc.dart';
import '../../app/lang.dart';

/// Interest and late fee for GST, Income Tax and TDS delays.
class InterestLateFeeScreen extends StatefulWidget {
  const InterestLateFeeScreen({super.key});
  @override
  State<InterestLateFeeScreen> createState() => _InterestLateFeeScreenState();
}

class _InterestLateFeeScreenState extends State<InterestLateFeeScreen> {
  int _tab = 0;

  @override
  Widget build(BuildContext context) {
    return InnerScaffold(
      title: 'Interest & Late Fee',
      body: ListView(
        keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
        padding: const EdgeInsets.fromLTRB(16, 16, 16, 24),
        children: [
          Row(
            children: [
              for (final (i, l) in [(0, 'GST'), (1, 'Income Tax'), (2, 'TDS')]) ...[
                if (i > 0) const SizedBox(width: 8),
                FilterPill(label: l, selected: _tab == i, onTap: () => setState(() => _tab = i)),
              ],
            ],
          ),
          const SizedBox(height: 16),
          switch (_tab) {
            0 => const _GstPane(),
            1 => const _ItrPane(),
            _ => const _TdsPane(),
          },
        ],
      ),
    );
  }
}

DateTime _today() {
  final n = DateTime.now();
  return DateTime(n.year, n.month, n.day);
}

Widget _two(Widget a, Widget b) => Row(
  crossAxisAlignment: CrossAxisAlignment.start,
  children: [
    Expanded(child: a),
    const SizedBox(width: 10),
    Expanded(child: b),
  ],
);

Widget _labelled(String l, Widget w) => Column(crossAxisAlignment: CrossAxisAlignment.start, children: [FieldLabel(l), w]);

// ---------------- GST ----------------
class _GstPane extends StatefulWidget {
  const _GstPane();
  @override
  State<_GstPane> createState() => _GstPaneState();
}

class _GstPaneState extends State<_GstPane> {
  final _tax = TextEditingController(text: formatIndianNumber(50000));
  double _taxV = 50000;
  late DateTime _due = DateTime(_today().year, _today().month, 20);
  late DateTime _paid = _today();
  bool _nil = false;
  GstTurnover _turnover = GstTurnover.upTo1_5Cr;

  @override
  void dispose() {
    _tax.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final days = daysLate(_due, _paid);
    final interest = gstInterest(_taxV, days);
    final fee = gstLateFee(days: days, nil: _nil, turnover: _turnover);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        _labelled('Tax paid late (net cash liability)', AmountField(controller: _tax, onChanged: (v) => setState(() => _taxV = v))),
        const SizedBox(height: 14),
        _two(
          _labelled('Due date (GSTR-3B)', DateField(value: _due, onChanged: (d) => setState(() => _due = d))),
          _labelled('Paid / filed on', DateField(value: _paid, onChanged: (d) => setState(() => _paid = d))),
        ),
        const SizedBox(height: 14),
        const FieldLabel('Return type and turnover (for late fee)'),
        Wrap(
          spacing: 8,
          runSpacing: 8,
          children: [
            FilterPill(label: 'Nil return', selected: _nil, onTap: () => setState(() => _nil = !_nil)),
            for (final (t, l) in [
              (GstTurnover.upTo1_5Cr, 'Up to ₹1.5 Cr'),
              (GstTurnover.upTo5Cr, '₹1.5 to 5 Cr'),
              (GstTurnover.above5Cr, 'Above ₹5 Cr'),
            ])
              FilterPill(
                label: l,
                selected: !_nil && _turnover == t,
                onTap: () => setState(() {
                  _nil = false;
                  _turnover = t;
                }),
              ),
          ],
        ),
        const SizedBox(height: 18),
        HighlightFigure(
          label: 'Interest + late fee',
          value: formatInr(interest + fee),
          caption: l10n('$days day${days == 1 ? '' : 's'} late', '$days दिन देर'),
        ),
        const SizedBox(height: 12),
        ResultCard(
          rows: [
            ('Interest @ 18% p.a. (sec 50)', formatInr2(interest)),
            ('Late fee CGST', formatInr(fee / 2)),
            ('Late fee SGST', formatInr(fee / 2)),
            ('Total payable', formatInr2(interest + fee)),
          ],
        ),
        const SizedBox(height: 12),
        NoteText(
          tr(
            'Late fee for GSTR-3B / GSTR-1: ₹50 a day (₹20 for nil returns), capped at ₹500 for nil returns and ₹2,000, ₹5,000 or '
            '₹10,000 by turnover (Notifications 19 and 20/2021-CT). Interest is on tax paid in cash, for the days of delay. '
            'Interest at 24% for excess ITC claimed is not covered here.',
          ),
        ),
      ],
    );
  }
}

// ---------------- Income Tax ----------------
class _ItrPane extends StatefulWidget {
  const _ItrPane();
  @override
  State<_ItrPane> createState() => _ItrPaneState();
}

class _ItrPaneState extends State<_ItrPane> {
  final _tax = TextEditingController(text: formatIndianNumber(25000));
  double _taxV = 25000;
  DateTime _due = DateTime(2026, 9, 15);
  late DateTime _filed = _today();
  bool _upTo5L = false;

  @override
  void dispose() {
    _tax.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final months = monthsOrPartAfter(_due, _filed);
    final i234a = interest234A(_taxV, _due, _filed);
    final fee = itrLateFee(late: _filed.isAfter(_due), incomeUpTo5L: _upTo5L);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        _labelled(
          'Tax still payable (after TDS and advance tax)',
          AmountField(controller: _tax, onChanged: (v) => setState(() => _taxV = v)),
        ),
        const SizedBox(height: 14),
        _two(
          _labelled('ITR due date', DateField(value: _due, onChanged: (d) => setState(() => _due = d))),
          _labelled('Filed on', DateField(value: _filed, onChanged: (d) => setState(() => _filed = d))),
        ),
        const SizedBox(height: 14),
        const FieldLabel('Total income'),
        Wrap(
          spacing: 8,
          runSpacing: 8,
          children: [
            FilterPill(label: 'Up to ₹5 lakh', selected: _upTo5L, onTap: () => setState(() => _upTo5L = true)),
            FilterPill(label: 'Above ₹5 lakh', selected: !_upTo5L, onTap: () => setState(() => _upTo5L = false)),
          ],
        ),
        const SizedBox(height: 18),
        HighlightFigure(
          label: 'Interest + late fee',
          value: formatInr(i234a + fee),
          caption: months == 0
              ? tr('Filed on time')
              : l10n(
                  '$months month${months == 1 ? '' : 's'} late (part month counts as full)',
                  '$months महीने देर (महीने का हिस्सा भी पूरा गिना जाता है)',
                ),
        ),
        const SizedBox(height: 12),
        ResultCard(
          rows: [
            ('Interest u/s 234A @ 1% per month', formatInr(i234a)),
            ('Late fee u/s 234F', formatInr(fee)),
            ('Total', formatInr(i234a + fee)),
          ],
        ),
        const SizedBox(height: 12),
        NoteText(
          tr(
            '234F: ₹5,000 for a return filed after the due date, ₹1,000 if total income is up to ₹5 lakh. '
            '234A: 1% a month or part of a month on unpaid tax. Interest u/s 234B and 234C (advance tax) is not included; ask us for an exact working.',
          ),
        ),
      ],
    );
  }
}

// ---------------- TDS ----------------
class _TdsPane extends StatefulWidget {
  const _TdsPane();
  @override
  State<_TdsPane> createState() => _TdsPaneState();
}

class _TdsPaneState extends State<_TdsPane> {
  final _tds = TextEditingController(text: formatIndianNumber(20000));
  double _tdsV = 20000;
  late DateTime _deductible = DateTime(_today().year, _today().month, 1);
  late DateTime _deducted = _deductible;
  late DateTime _paid = _today();
  late DateTime _returnDue = DateTime(_today().year, 1, 31);
  late DateTime _returnFiled = _returnDue;

  @override
  void dispose() {
    _tds.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final mLate = _deducted.isAfter(_deductible) ? calendarMonths(_deductible, _deducted) : 0;
    final depositDue = tdsDepositDue(_deducted);
    final mPay = _paid.isAfter(depositDue) ? calendarMonths(_deducted, _paid) : 0;
    final iLate = _tdsV * 0.01 * mLate;
    final iPay = _tdsV * 0.015 * mPay;
    final feeDays = daysLate(_returnDue, _returnFiled);
    final fee = fee234E(feeDays, _tdsV);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        _labelled('TDS amount', AmountField(controller: _tds, onChanged: (v) => setState(() => _tdsV = v))),
        const SizedBox(height: 14),
        _two(
          _labelled('Should have deducted on', DateField(value: _deductible, onChanged: (d) => setState(() => _deductible = d))),
          _labelled('Actually deducted on', DateField(value: _deducted, onChanged: (d) => setState(() => _deducted = d))),
        ),
        const SizedBox(height: 14),
        _labelled('Deposited to government on', DateField(value: _paid, onChanged: (d) => setState(() => _paid = d))),
        const SizedBox(height: 6),
        NoteText(
          l10n(
            'Deposit due date for this deduction: ${formatDate(depositDue)}',
            'इस कटौती को जमा करने की ड्यू डेट: ${formatDate(depositDue)}',
          ),
        ),
        const SizedBox(height: 14),
        _two(
          _labelled('TDS return due date', DateField(value: _returnDue, onChanged: (d) => setState(() => _returnDue = d))),
          _labelled('Return filed on', DateField(value: _returnFiled, onChanged: (d) => setState(() => _returnFiled = d))),
        ),
        const SizedBox(height: 18),
        HighlightFigure(label: 'Interest + late fee', value: formatInr(iLate + iPay + fee)),
        const SizedBox(height: 12),
        ResultCard(
          rows: [
            (l10n('Late deduction @ 1% × $mLate month${mLate == 1 ? '' : 's'}', 'देर से कटौती @ 1% × $mLate महीने'), formatInr(iLate)),
            (l10n('Late deposit @ 1.5% × $mPay month${mPay == 1 ? '' : 's'}', 'देर से जमा @ 1.5% × $mPay महीने'), formatInr(iPay)),
            (
              l10n(
                'Late return fee u/s 234E ($feeDays day${feeDays == 1 ? '' : 's'} × ₹200)',
                'देर से रिटर्न फीस u/s 234E ($feeDays दिन × ₹200)',
              ),
              formatInr(fee),
            ),
            ('Total', formatInr(iLate + iPay + fee)),
          ],
        ),
        const SizedBox(height: 12),
        NoteText(
          tr(
            'Interest u/s 201(1A): 1% a month from when tax was deductible to when it was deducted, and 1.5% a month from deduction '
            'to deposit when deposited after the due date. Months are counted as calendar months, with part of a month as a full month, '
            'as TRACES does. 234E fee is ₹200 a day, up to the TDS amount. Penalty u/s 271H is not included.',
          ),
        ),
      ],
    );
  }
}

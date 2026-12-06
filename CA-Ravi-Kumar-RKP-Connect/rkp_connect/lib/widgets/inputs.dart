import 'package:flutter/services.dart';
import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';

import '../app/format.dart';
import '../app/theme.dart';
import 'common.dart';
import '../app/lang.dart';

/// Formats digits as Indian grouping (15,00,000) while typing.
class IndianGroupingFormatter extends TextInputFormatter {
  @override
  TextEditingValue formatEditUpdate(TextEditingValue oldValue, TextEditingValue newValue) {
    final digits = newValue.text.replaceAll(',', '');
    if (digits.isEmpty) return newValue.copyWith(text: '');
    final n = int.tryParse(digits);
    if (n == null) return oldValue;
    final text = formatIndianNumber(n);
    return TextEditingValue(
      text: text,
      selection: TextSelection.collapsed(offset: text.length),
    );
  }
}

double parseAmount(String s) => double.tryParse(s.replaceAll(',', '')) ?? 0;

class FieldLabel extends StatelessWidget {
  const FieldLabel(this.text, {super.key});
  final String text;
  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: 8),
    child: Text(tr(text), style: const TextStyle(fontSize: 13, color: AppColors.textSecondary)),
  );
}

/// Rupee amount input with Indian digit grouping.
class AmountField extends StatelessWidget {
  const AmountField({super.key, required this.controller, required this.onChanged, this.large = false, this.hint = 'Enter amount'});
  final TextEditingController controller;
  final ValueChanged<double> onChanged;
  final bool large;
  final String hint;

  @override
  Widget build(BuildContext context) {
    final size = large ? 22.0 : 17.0;
    return TextField(
      controller: controller,
      keyboardType: TextInputType.number,
      inputFormatters: [FilteringTextInputFormatter.digitsOnly, LengthLimitingTextInputFormatter(12), IndianGroupingFormatter()],
      style: TextStyle(fontSize: size, fontWeight: FontWeight.w600, color: AppColors.textPrimary),
      decoration: InputDecoration(
        prefixIcon: Padding(
          padding: const EdgeInsets.only(left: 14, right: 6),
          child: Text(
            '₹',
            style: TextStyle(fontSize: size, color: AppColors.textSecondary),
          ),
        ),
        prefixIconConstraints: const BoxConstraints(minWidth: 0, minHeight: 0),
        hintText: tr(hint),
      ),
      onChanged: (v) => onChanged(parseAmount(v)),
    );
  }
}

/// Plain number input (rate, months) with optional suffix.
class NumberField extends StatelessWidget {
  const NumberField({super.key, required this.controller, required this.onChanged, this.suffix, this.decimals = true});
  final TextEditingController controller;
  final ValueChanged<double> onChanged;
  final String? suffix;
  final bool decimals;

  @override
  Widget build(BuildContext context) => TextField(
    controller: controller,
    keyboardType: TextInputType.numberWithOptions(decimal: decimals),
    inputFormatters: [FilteringTextInputFormatter.allow(RegExp(decimals ? r'^\d{0,6}(\.\d{0,2})?' : r'^\d{0,6}'))],
    style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w600, color: AppColors.textPrimary),
    decoration: InputDecoration(suffixText: suffix),
    onChanged: (v) => onChanged(double.tryParse(v) ?? 0),
  );
}

final DateFormat _df = DateFormat('dd MMM yyyy');

/// Date picker field (DD MMM YYYY).
class DateField extends StatelessWidget {
  const DateField({super.key, required this.value, required this.onChanged, this.first, this.last});
  final DateTime value;
  final ValueChanged<DateTime> onChanged;
  final DateTime? first;
  final DateTime? last;

  @override
  Widget build(BuildContext context) {
    return InkWell(
      borderRadius: BorderRadius.circular(12),
      onTap: () async {
        final d = await showDatePicker(
          context: context,
          initialDate: value,
          firstDate: first ?? DateTime(2017, 7, 1),
          lastDate: last ?? DateTime(2035, 12, 31),
        );
        if (d != null) onChanged(d);
      },
      child: InputDecorator(
        decoration: const InputDecoration(
          contentPadding: EdgeInsets.symmetric(horizontal: 12, vertical: 14),
          suffixIcon: Padding(
            padding: EdgeInsets.only(right: 10),
            child: Icon(Icons.calendar_today_outlined, size: 16, color: AppColors.textCaption),
          ),
          suffixIconConstraints: BoxConstraints(minWidth: 0, minHeight: 0),
        ),
        child: Text(
          _df.format(value),
          maxLines: 1,
          softWrap: false,
          overflow: TextOverflow.fade,
          style: const TextStyle(fontSize: 14.5, fontWeight: FontWeight.w600, color: AppColors.textPrimary),
        ),
      ),
    );
  }
}

/// Card with label/value rows; the last row can be bold (total).
class ResultCard extends StatelessWidget {
  const ResultCard({super.key, this.title, required this.rows, this.boldLast = true});
  final String? title;
  final List<(String, String)> rows;
  final bool boldLast;

  @override
  Widget build(BuildContext context) {
    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          if (title != null) ...[
            Text(
              tr(title!),
              style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w700, color: AppColors.textPrimary),
            ),
            const SizedBox(height: 4),
          ],
          for (var i = 0; i < rows.length; i++)
            Container(
              padding: const EdgeInsets.symmetric(vertical: 9),
              decoration: BoxDecoration(
                border: i == rows.length - 1 ? null : const Border(bottom: BorderSide(color: AppColors.cardStroke)),
              ),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Expanded(
                    child: Text(
                      tr(rows[i].$1),
                      style: TextStyle(
                        fontSize: 13.5,
                        fontWeight: boldLast && i == rows.length - 1 ? FontWeight.w700 : FontWeight.w400,
                        color: boldLast && i == rows.length - 1 ? AppColors.textPrimary : AppColors.textSecondary,
                      ),
                    ),
                  ),
                  const SizedBox(width: 12),
                  Text(
                    rows[i].$2,
                    style: TextStyle(
                      fontSize: 13.5,
                      fontWeight: boldLast && i == rows.length - 1 ? FontWeight.w700 : FontWeight.w500,
                      color: AppColors.textPrimary,
                    ),
                  ),
                ],
              ),
            ),
        ],
      ),
    );
  }
}

/// Big highlighted figure (e.g. total or EMI).
class HighlightFigure extends StatelessWidget {
  const HighlightFigure({super.key, required this.label, required this.value, this.caption});
  final String label;
  final String value;
  final String? caption;

  @override
  Widget build(BuildContext context) => Container(
    width: double.infinity,
    padding: const EdgeInsets.all(18),
    decoration: BoxDecoration(gradient: AppColors.heroGradient, borderRadius: BorderRadius.circular(16)),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(tr(label), style: TextStyle(fontSize: 13, color: Colors.white.withValues(alpha: 0.85))),
        const SizedBox(height: 4),
        FittedBox(
          fit: BoxFit.scaleDown,
          alignment: Alignment.centerLeft,
          child: Text(
            value,
            style: const TextStyle(fontSize: 28, fontWeight: FontWeight.w800, color: Colors.white),
          ),
        ),
        if (caption != null) ...[
          const SizedBox(height: 2),
          Text(tr(caption!), style: TextStyle(fontSize: 12.5, color: Colors.white.withValues(alpha: 0.8))),
        ],
      ],
    ),
  );
}

class NoteText extends StatelessWidget {
  const NoteText(this.text, {super.key});
  final String text;
  @override
  Widget build(BuildContext context) => Text(tr(text), style: const TextStyle(fontSize: 12, height: 1.5, color: AppColors.textCaption));
}

/// Two-line selectable segment (e.g. Add GST / Remove GST).
class ChoiceSegment extends StatelessWidget {
  const ChoiceSegment({super.key, required this.label, required this.sub, required this.selected, required this.onTap});
  final String label;
  final String sub;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) => Material(
    color: selected ? AppColors.brandBlueSoft : AppColors.surfaceCard,
    shape: RoundedRectangleBorder(
      borderRadius: BorderRadius.circular(12),
      side: BorderSide(color: selected ? AppColors.brandBlue : const Color(0xFFDDE3EC), width: selected ? 1.5 : 1),
    ),
    child: InkWell(
      borderRadius: BorderRadius.circular(12),
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              tr(label),
              style: TextStyle(fontSize: 14.5, fontWeight: FontWeight.w700, color: selected ? AppColors.brandBlue : AppColors.textPrimary),
            ),
            const SizedBox(height: 2),
            Text(tr(sub), style: const TextStyle(fontSize: 12, color: AppColors.textCaption)),
          ],
        ),
      ),
    ),
  );
}

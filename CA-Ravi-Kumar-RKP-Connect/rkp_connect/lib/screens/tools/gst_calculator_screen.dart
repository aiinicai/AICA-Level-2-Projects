import 'package:material_ui/material_ui.dart';

import '../../app/format.dart';
import '../../widgets/common.dart';
import '../../widgets/inputs.dart';
import '../services_screen.dart' show FilterPill;
import '../../app/lang.dart';

/// GST calculator: add GST to a price, or take GST out of an inclusive price.
class GstCalculatorScreen extends StatefulWidget {
  const GstCalculatorScreen({super.key});
  @override
  State<GstCalculatorScreen> createState() => _GstCalculatorScreenState();
}

class _GstCalculatorScreenState extends State<GstCalculatorScreen> {
  /// Common GST rates after the September 2025 rate changes. 12% and 28%
  /// remain for a few items. Any other rate can be typed in.
  static const _rates = [0.25, 3.0, 5.0, 12.0, 18.0, 28.0, 40.0];

  final _amount = TextEditingController(text: formatIndianNumber(10000));
  final _custom = TextEditingController();
  double _value = 10000;
  double _rate = 18;
  bool _inclusive = false;
  bool _interState = false;

  @override
  void dispose() {
    _amount.dispose();
    _custom.dispose();
    super.dispose();
  }

  String _pct(double r) => r == r.roundToDouble() ? '${r.toInt()}%' : '$r%';

  String _money(double v) => formatInr2(v);

  @override
  Widget build(BuildContext context) {
    final base = _inclusive ? _value * 100 / (100 + _rate) : _value;
    final gst = _inclusive ? _value - base : _value * _rate / 100;
    final total = base + gst;
    final half = gst / 2;

    return InnerScaffold(
      title: 'GST Calculator',
      body: ListView(
        keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
        padding: const EdgeInsets.fromLTRB(16, 16, 16, 24),
        children: [
          Row(
            children: [
              Expanded(
                child: ChoiceSegment(
                  label: 'Add GST',
                  sub: 'Price is before GST',
                  selected: !_inclusive,
                  onTap: () => setState(() => _inclusive = false),
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: ChoiceSegment(
                  label: 'Remove GST',
                  sub: 'Price includes GST',
                  selected: _inclusive,
                  onTap: () => setState(() => _inclusive = true),
                ),
              ),
            ],
          ),
          const SizedBox(height: 16),
          FieldLabel(_inclusive ? 'Amount including GST' : 'Amount before GST'),
          AmountField(controller: _amount, large: true, onChanged: (v) => setState(() => _value = v)),
          const SizedBox(height: 16),
          const FieldLabel('GST rate'),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              for (final r in _rates)
                FilterPill(
                  label: _pct(r),
                  selected: _rate == r && _custom.text.isEmpty,
                  onTap: () => setState(() {
                    _custom.clear();
                    _rate = r;
                  }),
                ),
              SizedBox(
                width: 96,
                height: 36,
                child: TextField(
                  controller: _custom,
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                  style: const TextStyle(fontSize: 13),
                  decoration: InputDecoration(hintText: tr('Other %'), contentPadding: EdgeInsets.symmetric(horizontal: 12, vertical: 8)),
                  onChanged: (v) => setState(() {
                    final r = double.tryParse(v);
                    if (r != null && r >= 0 && r <= 100) _rate = r;
                    if (v.isEmpty) _rate = 18;
                  }),
                ),
              ),
            ],
          ),
          const SizedBox(height: 16),
          const FieldLabel('Type of supply'),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              FilterPill(label: 'Within state (CGST + SGST)', selected: !_interState, onTap: () => setState(() => _interState = false)),
              FilterPill(label: 'Other state (IGST)', selected: _interState, onTap: () => setState(() => _interState = true)),
            ],
          ),
          const SizedBox(height: 18),
          HighlightFigure(
            label: _inclusive ? 'Amount before GST' : 'Total including GST',
            value: _money(_inclusive ? base : total),
            caption: 'GST ${_pct(_rate)}: ${_money(gst)}',
          ),
          const SizedBox(height: 12),
          ResultCard(
            rows: [
              ('Taxable value', _money(base)),
              if (_interState)
                ('IGST @ ${_pct(_rate)}', _money(gst))
              else ...[
                ('CGST @ ${_pct(_rate / 2)}', _money(half)),
                ('SGST / UTGST @ ${_pct(_rate / 2)}', _money(half)),
              ],
              ('Total GST', _money(gst)),
              ('Invoice value', _money(total)),
            ],
          ),
          const SizedBox(height: 12),
          NoteText(
            tr(
              'Rates shown are the common slabs after the GST rate changes effective 22 September 2025. '
              'Compensation cess, where it applies, is not included. Check your item\'s rate with the HSN Code Finder or ask us.',
            ),
          ),
        ],
      ),
    );
  }
}

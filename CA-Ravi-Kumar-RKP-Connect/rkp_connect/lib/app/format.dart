import 'package:intl/intl.dart';

/// Indian formats: ₹ with lakh grouping, DD MMM YYYY dates.
final NumberFormat _inr = NumberFormat.currency(locale: 'en_IN', symbol: '₹', decimalDigits: 0);
final NumberFormat _plain = NumberFormat.decimalPattern('en_IN');

String formatInr(num v) => _inr.format(v.round());
String formatIndianNumber(num v) => _plain.format(v.round());
String formatDate(DateTime d) => DateFormat('dd MMM yyyy').format(d);

/// ₹ with paise when not a whole rupee: ₹1,234.50
String formatInr2(num v) {
  final paise = (v * 100).round();
  final rupees = paise ~/ 100;
  final rem = (paise % 100).abs();
  final whole = _inr.format(rupees);
  return rem == 0 ? whole : '$whole.${rem.toString().padLeft(2, '0')}';
}

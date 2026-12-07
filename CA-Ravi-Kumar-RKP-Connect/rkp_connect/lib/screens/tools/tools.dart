import 'package:material_ui/material_ui.dart';

import '../../app/lang.dart';
import '../../app/theme.dart';
import 'doc_checklist_screen.dart';
import 'doc_scanner_screen.dart';
import 'due_date_calendar_screen.dart';
import 'emi_calculator_screen.dart';
import 'gst_calculator_screen.dart';
import 'how_to_screen.dart';
import 'hsn_finder_screen.dart';
import 'interest_late_fee_screen.dart';
import 'latest_updates_screen.dart';
import 'tax_calculator_screen.dart';
import 'tds_rates_screen.dart';

/// Tools.
enum ToolKind {
  howTo,
  docScanner,
  taxCalculator,
  docChecklist,
  gstCalculator,
  hsnFinder,
  dueDates,
  tdsRates,
  interestLateFee,
  emiCalculator,
  latestUpdates,
}

/// Tools on the Home dashboard row, in the order the firm asked for.
const homeTools = [ToolKind.taxCalculator, ToolKind.gstCalculator, ToolKind.hsnFinder, ToolKind.dueDates, ToolKind.latestUpdates];

/// Tools in the Tools grid.
const hubTools = [
  ToolKind.howTo,
  ToolKind.docScanner,
  ToolKind.taxCalculator,
  ToolKind.gstCalculator,
  ToolKind.hsnFinder,
  ToolKind.dueDates,
  ToolKind.tdsRates,
  ToolKind.interestLateFee,
  ToolKind.emiCalculator,
  ToolKind.docChecklist,
  ToolKind.latestUpdates,
];

extension ToolKindInfo on ToolKind {
  String get title => tr(_titleEn);
  String get shortLabel => tr(_shortEn);
  String get subtitle => tr(_subtitleEn);
  String get _titleEn => switch (this) {
    ToolKind.howTo => 'How To Guides',
    ToolKind.docScanner => 'Document Scanner',
    ToolKind.taxCalculator => 'Tax Calculator',
    ToolKind.gstCalculator => 'GST Calculator',
    ToolKind.hsnFinder => 'HSN Code & Rate',
    ToolKind.dueDates => 'Due Date Calendar',
    ToolKind.tdsRates => 'TDS Rate Finder',
    ToolKind.interestLateFee => 'Interest & Late Fee',
    ToolKind.emiCalculator => 'EMI / Loan Calculator',
    ToolKind.docChecklist => 'Document Checklist',
    ToolKind.latestUpdates => 'Latest Updates',
  };
  String get _shortEn => switch (this) {
    ToolKind.howTo => 'How To',
    ToolKind.docScanner => 'Scanner',
    ToolKind.hsnFinder => 'HSN & Rate',
    ToolKind.dueDates => 'Due Dates',
    ToolKind.emiCalculator => 'EMI Calculator',
    _ => _titleEn,
  };
  String get _subtitleEn => switch (this) {
    ToolKind.howTo => 'Pay tax, GST and more: steps and videos',
    ToolKind.docScanner => 'Scan papers to a clear PDF or image',
    ToolKind.taxCalculator => 'Simple or advanced, old vs new regime',
    ToolKind.gstCalculator => 'Add or remove GST, CGST/SGST/IGST',
    ToolKind.hsnFinder => 'HSN code with GST rate',
    ToolKind.dueDates => 'GST, TDS, Income Tax, ROC',
    ToolKind.tdsRates => 'Section-wise rates and limits',
    ToolKind.interestLateFee => 'GST, Income Tax and TDS delays',
    ToolKind.emiCalculator => 'Monthly EMI and total interest',
    ToolKind.docChecklist => 'Papers needed for ITR, GST and more',
    ToolKind.latestUpdates => 'Firm and official updates',
  };
  IconData get icon => switch (this) {
    ToolKind.howTo => Icons.ondemand_video_outlined,
    ToolKind.docScanner => Icons.document_scanner_outlined,
    ToolKind.taxCalculator => Icons.calculate_outlined,
    ToolKind.gstCalculator => Icons.percent,
    ToolKind.hsnFinder => Icons.search,
    ToolKind.dueDates => Icons.calendar_month_outlined,
    ToolKind.tdsRates => Icons.receipt_long_outlined,
    ToolKind.interestLateFee => Icons.timer_outlined,
    ToolKind.emiCalculator => Icons.account_balance_outlined,
    ToolKind.docChecklist => Icons.checklist_rtl,
    ToolKind.latestUpdates => Icons.notifications_none,
  };
  Accent get accent => switch (this) {
    ToolKind.howTo => Accent.orange,
    ToolKind.docScanner => Accent.blue,
    ToolKind.taxCalculator => Accent.green,
    ToolKind.gstCalculator => Accent.blue,
    ToolKind.hsnFinder => Accent.blue,
    ToolKind.dueDates => Accent.orange,
    ToolKind.tdsRates => Accent.green,
    ToolKind.interestLateFee => Accent.orange,
    ToolKind.emiCalculator => Accent.blue,
    ToolKind.docChecklist => Accent.orange,
    ToolKind.latestUpdates => Accent.green,
  };
}

void openTool(BuildContext context, ToolKind t) {
  final Widget page = switch (t) {
    ToolKind.howTo => const HowToScreen(),
    ToolKind.docScanner => const DocScannerScreen(),
    ToolKind.taxCalculator => const TaxCalculatorScreen(),
    ToolKind.gstCalculator => const GstCalculatorScreen(),
    ToolKind.hsnFinder => const HsnFinderScreen(),
    ToolKind.dueDates => const DueDateCalendarScreen(),
    ToolKind.tdsRates => const TdsRatesScreen(),
    ToolKind.interestLateFee => const InterestLateFeeScreen(),
    ToolKind.emiCalculator => const EmiCalculatorScreen(),
    ToolKind.docChecklist => const DocChecklistScreen(),
    ToolKind.latestUpdates => const LatestUpdatesScreen(),
  };
  Navigator.of(context).push(MaterialPageRoute(builder: (_) => page));
}

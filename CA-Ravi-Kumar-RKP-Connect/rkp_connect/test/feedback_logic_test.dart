// Unit tests for the 28 Nov 2026 feedback changes: GST rates, How To feed,
// advanced tax calculator.
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:rkp_connect/data/gst_rates.dart';
import 'package:rkp_connect/data/howto_feed.dart';
import 'package:rkp_connect/screens/tools/tax_engine.dart';
import 'package:rkp_connect/screens/tools/tax_engine_advanced.dart';

void main() {
  group('GST rates', () {
    final r = GstRates.parse(File('assets/data/gst_rates.json').readAsStringSync());

    test('condensed milk 0402 is 5%', () => expect(r.forCode('04029910').rates, [5]));
    test('cement 2523 is 18%', () => expect(r.forCode('25232930').rates, contains(18)));
    test('mobile phones 8517 is 18%', () => expect(r.forCode('85171300').rates, [18]));
    test('services are not covered', () => expect(r.forCode('998221').rates, isEmpty));
    test('every code gets at least one rate', () {
      for (final c in ['0101', '090931', '61091000', '87032110', '30049099']) {
        expect(r.forCode(c).rates, isNotEmpty, reason: c);
      }
    });
  });

  test('How To sheet CSV is parsed (multi-line steps, hide, links)', () {
    const csv =
        'show,order,category,title,steps,video_link,site_link,title_hindi,steps_hindi\n'
        'yes,2,GST,Pay GST,"Open portal\nCreate challan\nPay",https://youtu.be/abcdefghijk,https://payment.gst.gov.in/payment/,GST भरें,\n'
        'no,1,GST,Hidden,x,,,,\n';
    final items = HowToFeed.parseCsv(csv);
    expect(items.length, 1);
    expect(items.first.steps, ['Open portal', 'Create challan', 'Pay']);
    expect(items.first.youTubeId, 'abcdefghijk');
    expect(items.first.siteUrl, 'https://payment.gst.gov.in/payment/');
  });

  group('Advanced tax', () {
    test('salary only matches the simple calculator after standard deduction', () {
      const i = TaxInputs(salary: 1575000);
      final n = computeAdvanced(i, newRegime: true);
      expect(n.totalIncome, 1500000);
      expect(n.total, computeNewRegime(1500000).total);
      final o = computeAdvanced(i, newRegime: false);
      expect(o.totalIncome, 1525000);
      expect(o.total, computeOldRegime(1525000, AgeGroup.below60).total);
    });

    test('salary of 12.75 lakh is tax free in the new regime', () {
      expect(computeAdvanced(const TaxInputs(salary: 1275000), newRegime: true).total, 0);
    });

    test('old regime deductions are capped and not given in the new regime', () {
      const i = TaxInputs(salary: 1000000, d80C: 300000, d80DSelf: 40000);
      expect(computeAdvanced(i, newRegime: false).deductions, 150000 + 25000);
      expect(computeAdvanced(i, newRegime: true).deductions, 0);
    });

    test('self-occupied home loan interest: old regime only, max 2 lakh', () {
      const i = TaxInputs(salary: 1500000, houseType: HouseType.selfOccupied, homeLoanInterest: 300000);
      expect(computeAdvanced(i, newRegime: false).house, -200000);
      expect(computeAdvanced(i, newRegime: true).house, 0);
    });

    test('equity LTCG: 1.25 lakh exempt, 12.5% on the rest', () {
      const i = TaxInputs(salary: 2000000, ltcgEquity: 225000);
      final n = computeAdvanced(i, newRegime: true);
      expect(n.cgTax, 12500);
    });

    test('unused basic exemption is set against STCG on equity', () {
      const i = TaxInputs(stcgEquity: 500000);
      final n = computeAdvanced(i, newRegime: true);
      expect(n.cgTax, 100000 * 0.20);
    });
  });
}

import 'package:flutter_test/flutter_test.dart';
import 'package:rkp_connect/data/hsn_search.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  late HsnIndex idx;
  setUpAll(() async => idx = await HsnIndex.load());

  List<String> codes(String q, {HsnKind? kind}) => idx.search(q, kind: kind).units.map((u) => u.code).toList();

  void expectFirst(String q, String prefix) {
    final r = codes(q);
    // ignore: avoid_print
    print('$q -> ${r.take(5).join(', ')} (${r.length})');
    expect(r, isNotEmpty, reason: q);
    expect(r.first.startsWith(prefix), isTrue, reason: '$q gave ${r.take(5)}');
  }

  test('everyday, Hindi and Hinglish names', () {
    expectFirst('cold drinks', '2202');
    expectFirst('cold drink', '2202');
    expectFirst('soft drink', '2202');
    expectFirst('corn', '1005');
    expectFirst('maize', '1005');
    expectFirst('cumin', '0909');
    expectFirst('jeera', '0909');
    expectFirst('Jeera powder', '0909');
    expectFirst('जीरा', '0909');
    expectFirst('jeeraa', '0909');
    expectFirst('haldi', '091030');
    expectFirst('mobile', '8517');
    expectFirst('cement', '2523');
    expectFirst('sariya', '721');
    expectFirst('CA services', '9982');
    expectFirst('atta', '1101');
    expectFirst('paneer', '0406');
  });

  test('codes and plain words', () {
    expectFirst('0909', '0909');
    expectFirst('090931', '0909');
    expectFirst('8517 13', '851713');
    expectFirst('basmati rice', '1006');
    expectFirst('cashew', '0801');
    expectFirst('cumni', '0909'); // typo
    expectFirst('refrigerator', '8418');
    expectFirst('smartphones', '851713');
    expect(codes('legal', kind: HsnKind.services).first.startsWith('99'), isTrue);
  });
}

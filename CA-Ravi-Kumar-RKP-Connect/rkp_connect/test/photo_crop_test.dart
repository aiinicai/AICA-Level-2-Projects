import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:image/image.dart' as img;
import 'package:rkp_connect/screens/account/photo_crop_screen.dart';

void main() {
  test('crop output is a small 512 px JPEG', () {
    const n = PhotoCropScreen.outputSize;
    final rgba = Uint8List(n * n * 4);
    for (var i = 0; i < rgba.length; i += 4) {
      rgba[i] = (i ~/ 4) % 256;
      rgba[i + 1] = 90;
      rgba[i + 2] = 160;
      rgba[i + 3] = 255;
    }
    final jpg = PhotoCropScreen.encodeJpeg(rgba, n, n);
    expect(jpg.length, lessThan(200 * 1024));
    final back = img.decodeJpg(jpg)!;
    expect(back.width, n);
    expect(back.height, n);
  });

  testWidgets('crop screen lays out a portrait photo', (t) async {
    final png = Uint8List.fromList(img.encodePng(img.Image(width: 300, height: 600)));
    await t.runAsync(() async {
      await t.pumpWidget(MaterialApp(home: PhotoCropScreen(bytes: png)));
      await Future<void>.delayed(const Duration(milliseconds: 300));
    });
    await t.pump();
    expect(t.takeException(), isNull);
    expect(find.text('Done'), findsOneWidget);
  });
}

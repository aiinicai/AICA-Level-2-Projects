import 'dart:typed_data';
import 'dart:ui' as ui;

import 'package:flutter/rendering.dart';
import 'package:image/image.dart' as img;
import 'package:material_ui/material_ui.dart';

import '../../app/lang.dart';
import '../../app/theme.dart';

/// Square crop for the profile photo: pinch to zoom, drag to move, then the
/// visible square is saved as a 512 x 512 JPEG (about 50 to 120 KB).
class PhotoCropScreen extends StatefulWidget {
  const PhotoCropScreen({super.key, required this.bytes});
  final Uint8List bytes;

  static const outputSize = 512;

  /// Returns the cropped JPEG, or null if the user cancels.
  static Future<Uint8List?> open(BuildContext context, Uint8List bytes) =>
      Navigator.of(context).push<Uint8List>(MaterialPageRoute(fullscreenDialog: true, builder: (_) => PhotoCropScreen(bytes: bytes)));

  /// Encodes raw RGBA pixels as a JPEG.
  static Uint8List encodeJpeg(Uint8List rgba, int width, int height, {int quality = 82}) {
    final image = img.Image.fromBytes(width: width, height: height, bytes: rgba.buffer, numChannels: 4, order: img.ChannelOrder.rgba);
    return Uint8List.fromList(img.encodeJpg(image, quality: quality));
  }

  @override
  State<PhotoCropScreen> createState() => _PhotoCropScreenState();
}

class _PhotoCropScreenState extends State<PhotoCropScreen> {
  final _boundary = GlobalKey();
  final _controller = TransformationController();
  bool _saving = false;
  double? _aspect; // width / height of the picked photo
  bool _centred = false;

  @override
  void initState() {
    super.initState();
    () async {
      try {
        final codec = await ui.instantiateImageCodec(widget.bytes, targetWidth: 400);
        final frame = await codec.getNextFrame();
        final a = frame.image.width / frame.image.height;
        frame.image.dispose();
        if (mounted) setState(() => _aspect = a);
      } catch (_) {
        if (mounted) setState(() => _aspect = 1);
      }
    }();
  }

  Future<void> _done() async {
    setState(() => _saving = true);
    try {
      final box = _boundary.currentContext!.findRenderObject()! as RenderRepaintBoundary;
      final ui.Image shot = await box.toImage(pixelRatio: PhotoCropScreen.outputSize / box.size.width);
      final data = await shot.toByteData(format: ui.ImageByteFormat.rawRgba);
      final jpeg = PhotoCropScreen.encodeJpeg(data!.buffer.asUint8List(), shot.width, shot.height);
      shot.dispose();
      if (mounted) Navigator.of(context).pop(jpeg);
    } catch (_) {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: Colors.black,
      appBar: AppBar(
        backgroundColor: Colors.black,
        foregroundColor: Colors.white,
        title: Text(tr('Crop photo')),
        actions: [
          TextButton(
            onPressed: _saving ? null : _done,
            child: _saving
                ? const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                : Text(
                    tr('Done'),
                    style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w700, fontSize: 16),
                  ),
          ),
        ],
      ),
      body: SafeArea(
        child: Column(
          children: [
            Expanded(
              child: LayoutBuilder(
                builder: (context, c) {
                  final side = (c.maxWidth < c.maxHeight ? c.maxWidth : c.maxHeight) - 32;
                  final a = _aspect;
                  if (a == null) return const Center(child: CircularProgressIndicator(color: Colors.white));
                  // The photo covers the square; the longer side can be dragged.
                  final w = a >= 1 ? side * a : side;
                  final h = a >= 1 ? side : side / a;
                  if (!_centred) {
                    _centred = true;
                    _controller.value = Matrix4.translationValues(-(w - side) / 2, -(h - side) / 2, 0);
                  }
                  return Center(
                    child: SizedBox(
                      width: side,
                      height: side,
                      child: Stack(
                        children: [
                          RepaintBoundary(
                            key: _boundary,
                            child: ClipRect(
                              child: InteractiveViewer(
                                transformationController: _controller,
                                minScale: 1,
                                maxScale: 6,
                                boundaryMargin: EdgeInsets.zero,
                                constrained: false,
                                child: SizedBox(
                                  width: w,
                                  height: h,
                                  child: Image.memory(widget.bytes, fit: BoxFit.fill, cacheWidth: 1600, gaplessPlayback: true),
                                ),
                              ),
                            ),
                          ),
                          // Circle guide (only a guide: the saved photo is the whole square).
                          IgnorePointer(
                            child: CustomPaint(size: Size(side, side), painter: _CircleGuide()),
                          ),
                        ],
                      ),
                    ),
                  );
                },
              ),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(24, 8, 24, 20),
              child: Text(
                tr('Pinch to zoom and drag to move. The photo is made smaller automatically before upload.'),
                textAlign: TextAlign.center,
                style: const TextStyle(color: Colors.white70, fontSize: 13.5, height: 1.4),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _CircleGuide extends CustomPainter {
  @override
  void paint(Canvas canvas, Size size) {
    final r = size.width / 2;
    final path = Path()
      ..addRect(Offset.zero & size)
      ..addOval(Rect.fromCircle(center: Offset(r, r), radius: r))
      ..fillType = PathFillType.evenOdd;
    canvas.drawPath(path, Paint()..color = Colors.black.withValues(alpha: 0.45));
    canvas.drawCircle(
      Offset(r, r),
      r - 1,
      Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = 2
        ..color = AppColors.brandBlueSoft,
    );
  }

  @override
  bool shouldRepaint(covariant CustomPainter oldDelegate) => false;
}

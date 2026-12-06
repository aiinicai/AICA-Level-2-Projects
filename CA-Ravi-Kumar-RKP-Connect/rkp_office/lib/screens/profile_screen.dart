import 'package:file_picker/file_picker.dart';
import 'package:material_ui/material_ui.dart';

import '../app/config.dart';
import '../app/theme.dart';
import '../data/models.dart';
import '../data/repo.dart';
import '../widgets/common.dart';
import 'photo_crop_screen.dart';
import 'shell.dart';
import '../widgets/toast.dart';

class ProfileScreen extends StatefulWidget {
  const ProfileScreen({super.key, required this.me});
  final OfficeUser me;
  @override
  State<ProfileScreen> createState() => _ProfileScreenState();
}

class _ProfileScreenState extends State<ProfileScreen> {
  bool _busy = false;
  static const _maxBytes = 25 * 1024 * 1024;

  Future<void> _pickPhoto() async {
    final messenger = Toaster.of(context);
    try {
      final files = await FilePicker.pickFiles(type: FileType.image);
      if (files.isEmpty) return;
      final raw = await files.first.xFile.readAsBytes();
      if (raw.length > _maxBytes) {
        messenger.show('Please choose a photo smaller than 25 MB.');
        return;
      }
      if (!mounted) return;
      // Same as the client app: square crop, then a small 512 x 512 JPEG.
      final jpeg = await PhotoCropScreen.open(context, raw);
      if (jpeg == null || !mounted) return;
      setState(() => _busy = true);
      await Repo.instance.uploadMyPhoto(jpeg);
      messenger.show('Photo updated');
    } catch (_) {
      messenger.show('Could not upload the photo. Please try again.');
    }
    if (mounted) setState(() => _busy = false);
  }

  Future<void> _editName() async {
    final c = TextEditingController(text: widget.me.displayName);
    final v = await showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Your name'),
        content: TextField(controller: c, autofocus: true),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
          TextButton(onPressed: () => Navigator.pop(ctx, c.text.trim()), child: const Text('Save')),
        ],
      ),
    );
    if (v != null && v.isNotEmpty) await Repo.instance.updateMyName(v);
  }

  @override
  Widget build(BuildContext context) {
    final me = widget.me;
    return ListView(
      padding: const EdgeInsets.only(bottom: 32),
      children: [
        const PageHeader(title: 'Profile'),
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: 16),
          child: Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 560),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  AppCard(
                    child: Column(
                      children: [
                        Stack(
                          children: [
                            CircleAvatar(
                              radius: 48,
                              backgroundColor: AppColors.brandBlueSoft,
                              foregroundImage: me.photoUrl != null ? NetworkImage(me.photoUrl!) : null,
                              child: Text(me.name[0].toUpperCase(), style: const TextStyle(fontSize: 34, color: AppColors.brandBlue)),
                            ),
                            Positioned(
                              right: 0,
                              bottom: 0,
                              child: Material(
                                color: AppColors.brandBlue,
                                shape: const CircleBorder(),
                                child: IconButton(
                                  tooltip: 'Change photo',
                                  onPressed: _busy ? null : _pickPhoto,
                                  icon: _busy
                                      ? const SizedBox(
                                          width: 18,
                                          height: 18,
                                          child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                                        )
                                      : const Icon(Icons.photo_camera_outlined, color: Colors.white, size: 20),
                                ),
                              ),
                            ),
                          ],
                        ),
                        const SizedBox(height: 12),
                        Text(me.name, style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700)),
                        const SizedBox(height: 2),
                        Text(me.email, style: const TextStyle(color: AppColors.textSecondary)),
                        const SizedBox(height: 8),
                        StatusBadge(label: me.isAdmin ? 'Admin' : 'Member', accent: me.isAdmin ? Accent.green : Accent.blue),
                      ],
                    ),
                  ),
                  const SizedBox(height: 12),
                  AppCard(
                    padding: EdgeInsets.zero,
                    child: Column(
                      children: [
                        ListTile(leading: const Icon(Icons.edit_outlined), title: const Text('Edit name'), onTap: _editName),
                        const Divider(),
                        ListTile(
                          leading: const Icon(Icons.photo_outlined),
                          title: const Text('Change photo'),
                          onTap: _busy ? null : _pickPhoto,
                        ),
                        const Divider(),
                        ListTile(leading: const Icon(Icons.logout), title: const Text('Sign out'), onTap: Repo.instance.signOut),
                      ],
                    ),
                  ),
                  const SizedBox(height: 16),
                  const Text(
                    '${AppConfig.appName} ${AppConfig.appVersion}',
                    textAlign: TextAlign.center,
                    style: TextStyle(fontSize: 12, color: AppColors.textCaption),
                  ),
                ],
              ),
            ),
          ),
        ),
      ],
    );
  }
}

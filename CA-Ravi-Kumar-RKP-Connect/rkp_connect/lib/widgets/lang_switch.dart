import 'package:material_ui/material_ui.dart';

import '../app/lang.dart';
import '../app/theme.dart';

/// Pill that switches between English and Hindi. Shows the language you
/// will switch to, written in that language.
class LanguageToggle extends StatelessWidget {
  const LanguageToggle({super.key});

  @override
  Widget build(BuildContext context) {
    return Semantics(
      button: true,
      label: Lang.isHi ? 'Switch to English' : 'हिंदी में बदलें',
      child: Material(
        color: AppColors.brandBlueSoft,
        shape: const StadiumBorder(),
        child: InkWell(
          customBorder: const StadiumBorder(),
          onTap: Lang.toggle,
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 7),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Icon(Icons.translate, size: 16, color: AppColors.brandBlue),
                const SizedBox(width: 6),
                Text(
                  Lang.isHi ? 'English' : 'हिंदी',
                  style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w700, color: AppColors.brandBlue),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

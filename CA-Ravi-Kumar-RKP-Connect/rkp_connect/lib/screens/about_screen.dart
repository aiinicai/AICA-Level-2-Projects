import 'package:material_ui/material_ui.dart';

import '../app/config.dart';
import '../app/lang.dart';
import '../app/links.dart';
import '../app/theme.dart';
import '../data/models.dart';
import '../data/repository.dart';
import '../widgets/common.dart';
import '../widgets/brand.dart';
import '../widgets/whatsapp_icon.dart';
import 'legal/legal_screen.dart';

/// About Us: firm, partners, office address and map. Content lives in
/// assets/data/about.json.
class AboutScreen extends StatelessWidget {
  const AboutScreen({super.key});

  static Future<void> open(BuildContext context) =>
      Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const AboutScreen()));

  @override
  Widget build(BuildContext context) {
    return InnerScaffold(
      title: 'About Us',
      body: FutureBuilder<AboutInfo>(
        future: Repo.instance.about(),
        builder: (context, snap) {
          final a = snap.data;
          if (a == null) return const Center(child: CircularProgressIndicator());
          return ListView(
            padding: const EdgeInsets.fromLTRB(16, 16, 16, 24),
            children: [
              _Header(photo: a.photo),
              const SizedBox(height: 12),
              _Card(
                title: 'Who we are',
                child: BrandText(a.intro, style: const TextStyle(fontSize: 14, height: 1.55, color: AppColors.textSecondary)),
              ),
              if (a.partners.isNotEmpty) ...[
                const SizedBox(height: 12),
                _Card(
                  title: a.teamTitle,
                  child: Column(
                    children: [
                      for (var i = 0; i < a.partners.length; i++) ...[if (i > 0) const Divider(height: 20), _PartnerRow(p: a.partners[i])],
                    ],
                  ),
                ),
              ],
              const SizedBox(height: 12),
              _Card(
                title: 'Visit our office',
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    _InfoLine(icon: Icons.location_on_outlined, text: a.address),
                    if (a.hours.isNotEmpty) ...[const SizedBox(height: 8), _InfoLine(icon: Icons.schedule, text: a.hours)],
                    const SizedBox(height: 8),
                    _InfoLine(icon: Icons.call_outlined, text: AppConfig.officePhoneLabel),
                    const SizedBox(height: 8),
                    _InfoLine(icon: Icons.mail_outline, text: AppConfig.officeEmail),
                    const SizedBox(height: 14),
                    FilledButton.icon(
                      onPressed: () =>
                          openExternal(context, 'https://www.google.com/maps/search/?api=1&query=${Uri.encodeComponent(a.mapQuery)}'),
                      icon: const Icon(Icons.map_outlined, size: 20),
                      label: Text(tr('Open in Google Maps')),
                    ),
                    const SizedBox(height: 10),
                    Row(
                      children: [
                        Expanded(
                          child: OutlinedButton.icon(
                            onPressed: () => openExternal(context, 'tel:${AppConfig.officePhone}'),
                            icon: const Icon(Icons.call_outlined, size: 18),
                            label: Text(tr('Call'), maxLines: 1, overflow: TextOverflow.ellipsis),
                          ),
                        ),
                        const SizedBox(width: 10),
                        Expanded(
                          child: OutlinedButton.icon(
                            onPressed: () => openWhatsApp(context),
                            icon: const WhatsAppIcon(size: 20),
                            label: const Text('WhatsApp', maxLines: 1, overflow: TextOverflow.ellipsis),
                          ),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 8),
              Center(
                child: TextButton.icon(
                  onPressed: () => openWebsite(context),
                  icon: const Icon(Icons.language, size: 18),
                  label: const Text(AppConfig.websiteLabel),
                ),
              ),
              const LegalLinks(),
            ],
          );
        },
      ),
    );
  }
}

class _Header extends StatelessWidget {
  const _Header({required this.photo});
  final String photo;

  @override
  Widget build(BuildContext context) {
    // Firm name on one line in the logo font and green, as on the splash screen.
    final brand = AppCard(
      padding: const EdgeInsets.fromLTRB(14, 14, 14, 14),
      child: Row(
        children: [
          const AppLogo(size: 64),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const FirmName(size: 18, align: Alignment.centerLeft),
                const SizedBox(height: 6),
                const FirmSubtitle(size: 15, align: Alignment.centerLeft),
              ],
            ),
          ),
        ],
      ),
    );
    if (photo.isEmpty) return brand;
    return Column(
      children: [
        ClipRRect(
          borderRadius: BorderRadius.circular(16),
          child: AspectRatio(
            aspectRatio: 16 / 9,
            child: Image.asset(photo, fit: BoxFit.cover),
          ),
        ),
        const SizedBox(height: 12),
        brand,
      ],
    );
  }
}

class _Card extends StatelessWidget {
  const _Card({required this.title, required this.child});
  final String title;
  final Widget child;

  @override
  Widget build(BuildContext context) => SizedBox(
    width: double.infinity,
    child: AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            tr(title),
            style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w700, color: AppColors.textPrimary),
          ),
          const SizedBox(height: 10),
          child,
        ],
      ),
    ),
  );
}

class _PartnerRow extends StatelessWidget {
  const _PartnerRow({required this.p});
  final Partner p;

  @override
  Widget build(BuildContext context) => Row(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      GestureDetector(
        onTap: p.photo.isEmpty
            ? null
            : () => showDialog<void>(
                context: context,
                builder: (_) => Dialog(
                  clipBehavior: Clip.antiAlias,
                  child: Image.asset(p.photoFull.isNotEmpty ? p.photoFull : p.photo, fit: BoxFit.contain),
                ),
              ),
        child: CircleAvatar(
          radius: 38,
          backgroundColor: AppColors.brandBlueSoft,
          backgroundImage: p.photo.isEmpty ? null : AssetImage(p.photo),
          child: p.photo.isEmpty ? const Icon(Icons.person, color: AppColors.brandBlue, size: 40) : null,
        ),
      ),
      const SizedBox(width: 12),
      Expanded(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              p.name,
              style: const TextStyle(fontSize: 14.5, fontWeight: FontWeight.w700, color: AppColors.textPrimary),
            ),
            if (p.role.isNotEmpty) ...[
              const SizedBox(height: 2),
              Text(p.role, style: const TextStyle(fontSize: 12.5, height: 1.3, color: AppColors.textSecondary)),
            ],
            for (final c in p.credentials) ...[
              const SizedBox(height: 4),
              Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Padding(
                    padding: EdgeInsets.only(top: 1),
                    child: Icon(Icons.verified_outlined, size: 15, color: AppColors.brandGreen),
                  ),
                  const SizedBox(width: 6),
                  Expanded(
                    child: Text(c, style: const TextStyle(fontSize: 12.5, height: 1.3, color: AppColors.textSecondary)),
                  ),
                ],
              ),
            ],
          ],
        ),
      ),
    ],
  );
}

class _InfoLine extends StatelessWidget {
  const _InfoLine({required this.icon, required this.text});
  final IconData icon;
  final String text;

  @override
  Widget build(BuildContext context) => Row(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      Icon(icon, size: 18, color: AppColors.brandBlue),
      const SizedBox(width: 10),
      Expanded(
        child: Text(text, style: const TextStyle(fontSize: 13.5, height: 1.4, color: AppColors.textPrimary)),
      ),
    ],
  );
}

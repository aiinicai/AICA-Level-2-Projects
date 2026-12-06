import 'package:material_ui/material_ui.dart';

import '../app/theme.dart';
import '../data/models.dart';
import '../widgets/common.dart';
import 'request_gate.dart';
import '../app/lang.dart';
import '../app/links.dart';
import '../widgets/whatsapp_icon.dart';

/// Spec 7 #8: overview, who it is for, documents, process, sticky CTA.
class ServiceDetailScreen extends StatelessWidget {
  const ServiceDetailScreen({super.key, required this.service});
  final ServiceItem service;

  @override
  Widget build(BuildContext context) {
    return InnerScaffold(
      title: service.title,
      bottom: Row(
        children: [
          Expanded(
            child: FilledButton.icon(
              onPressed: () => startRequestAssistance(context, service: service),
              icon: const Icon(Icons.edit_note),
              label: Text(tr('Request Assistance'), maxLines: 1, overflow: TextOverflow.ellipsis),
            ),
          ),
          const SizedBox(width: 10),
          SizedBox(
            width: 52,
            height: 52,
            child: OutlinedButton(
              onPressed: () => openWhatsApp(context, topic: service.title),
              style: OutlinedButton.styleFrom(
                padding: EdgeInsets.zero,
                minimumSize: const Size(52, 52),
                side: BorderSide(color: kWhatsAppGreen.withValues(alpha: 0.6)),
              ),
              child: Semantics(label: tr('Chat on WhatsApp'), child: const WhatsAppIcon(size: 30)),
            ),
          ),
        ],
      ),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(16, 16, 16, 24),
        children: [
          _Banner(service: service),
          const SizedBox(height: 12),
          _Section(
            title: 'Overview',
            child: Text(service.description, style: const TextStyle(fontSize: 14, height: 1.55, color: AppColors.textSecondary)),
          ),
          if (service.whoItsFor.isNotEmpty) ...[
            const SizedBox(height: 12),
            _Section(
              title: 'Who it is for',
              child: Wrap(
                spacing: 8,
                runSpacing: 8,
                children: [
                  for (final w in service.whoItsFor)
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                      decoration: BoxDecoration(
                        borderRadius: BorderRadius.circular(20),
                        border: Border.all(color: const Color(0xFFDDE3EC)),
                      ),
                      child: Text(w, style: const TextStyle(fontSize: 13, color: AppColors.textSecondary)),
                    ),
                ],
              ),
            ),
          ],
          if (service.documents.isNotEmpty) ...[
            const SizedBox(height: 12),
            _Section(
              title: 'Documents required',
              child: LayoutBuilder(
                builder: (context, c) {
                  final colW = (c.maxWidth - 12) / 2;
                  return Wrap(
                    spacing: 12,
                    runSpacing: 8,
                    children: [
                      for (final d in service.documents)
                        SizedBox(
                          width: colW,
                          child: Row(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              const Padding(
                                padding: EdgeInsets.only(top: 1),
                                child: Icon(Icons.check, size: 18, color: AppColors.brandGreen),
                              ),
                              const SizedBox(width: 6),
                              Expanded(
                                child: Text(d, style: const TextStyle(fontSize: 13, height: 1.35, color: AppColors.textPrimary)),
                              ),
                            ],
                          ),
                        ),
                    ],
                  );
                },
              ),
            ),
          ],
          if (service.steps.isNotEmpty) ...[
            const SizedBox(height: 12),
            _Section(
              title: 'How it works',
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  for (var i = 0; i < service.steps.length; i++)
                    Expanded(
                      child: Column(
                        children: [
                          Container(
                            width: 32,
                            height: 32,
                            alignment: Alignment.center,
                            decoration: BoxDecoration(
                              shape: BoxShape.circle,
                              color: i == service.steps.length - 1 ? AppColors.brandGreenSoft : AppColors.brandBlueSoft,
                            ),
                            child: Text(
                              '${i + 1}',
                              style: TextStyle(
                                fontWeight: FontWeight.w700,
                                color: i == service.steps.length - 1 ? AppColors.brandGreen : AppColors.brandBlue,
                              ),
                            ),
                          ),
                          const SizedBox(height: 6),
                          Text(
                            service.steps[i],
                            textAlign: TextAlign.center,
                            style: const TextStyle(fontSize: 12, height: 1.3, color: AppColors.textSecondary),
                          ),
                        ],
                      ),
                    ),
                ],
              ),
            ),
          ],
        ],
      ),
    );
  }
}

class _Banner extends StatelessWidget {
  const _Banner({required this.service});
  final ServiceItem service;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(gradient: AppColors.heroGradient, borderRadius: BorderRadius.circular(16)),
      child: Row(
        children: [
          Container(
            width: 46,
            height: 46,
            decoration: BoxDecoration(color: Colors.white.withValues(alpha: 0.15), borderRadius: BorderRadius.circular(12)),
            child: Icon(iconForKey(service.iconKey), color: Colors.white),
          ),
          const SizedBox(width: 14),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  service.headline,
                  style: const TextStyle(color: Colors.white, fontSize: 16, fontWeight: FontWeight.w700),
                ),
                if (service.timeline.isNotEmpty) ...[
                  const SizedBox(height: 3),
                  Text(service.timeline, style: TextStyle(color: Colors.white.withValues(alpha: 0.85), fontSize: 12.5)),
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _Section extends StatelessWidget {
  const _Section({required this.title, required this.child});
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

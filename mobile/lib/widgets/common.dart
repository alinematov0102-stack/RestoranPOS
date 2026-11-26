import 'package:material_ui/material_ui.dart';

import '../app_state.dart';

String money(num? value) {
  final rounded = (value ?? 0).round();
  final digits = rounded.abs().toString();
  final buffer = StringBuffer();
  for (var index = 0; index < digits.length; index++) {
    if (index > 0 && (digits.length - index) % 3 == 0) buffer.write(' ');
    buffer.write(digits[index]);
  }
  return '${rounded < 0 ? '-' : ''}$buffer UZS';
}

String clock(DateTime time) =>
    '${time.hour.toString().padLeft(2, '0')}:${time.minute.toString().padLeft(2, '0')}';

String statusText(AppState state, String status) {
  if (status.isEmpty) return '';
  return state.t('status${status[0].toUpperCase()}${status.substring(1)}');
}

Color statusColor(BuildContext context, String status) {
  final scheme = Theme.of(context).colorScheme;
  switch (status) {
    case 'new':
      return const Color(0xFF2563EB);
    case 'accepted':
      return const Color(0xFF7C3AED);
    case 'preparing':
      return const Color(0xFFD97706);
    case 'ready':
      return const Color(0xFF059669);
    case 'delivering':
      return const Color(0xFF0891B2);
    case 'completed':
      return scheme.outline;
    case 'cancelled':
      return scheme.error;
    default:
      return scheme.outline;
  }
}

class StatusBadge extends StatelessWidget {
  const StatusBadge({super.key, required this.status, this.paymentStatus});

  final String status;
  final String? paymentStatus;

  @override
  Widget build(BuildContext context) {
    final state = AppState.instance;
    final color = statusColor(context, status);
    return Wrap(
      spacing: 6,
      runSpacing: 4,
      children: [
        _pill(statusText(state, status), color),
        if (paymentStatus != null && paymentStatus != 'unpaid')
          _pill(state.t(paymentStatus!), statusColor(context, paymentStatus == 'paid' ? 'ready' : 'cancelled')),
      ],
    );
  }

  Widget _pill(String label, Color color) => Container(
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
        decoration: BoxDecoration(
          color: color.withValues(alpha: 0.14),
          borderRadius: BorderRadius.circular(20),
        ),
        child: Text(
          label,
          style: TextStyle(color: color, fontSize: 11, fontWeight: FontWeight.w600),
        ),
      );
}

class EmptyState extends StatelessWidget {
  const EmptyState({super.key, required this.icon, required this.title, this.hint});

  final IconData icon;
  final String title;
  final String? hint;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(32),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, size: 56, color: scheme.outlineVariant),
            const SizedBox(height: 12),
            Text(title, style: Theme.of(context).textTheme.titleMedium),
            if (hint != null) ...[
              const SizedBox(height: 4),
              Text(
                hint!,
                textAlign: TextAlign.center,
                style: TextStyle(color: scheme.onSurfaceVariant),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class ErrorRetry extends StatelessWidget {
  const ErrorRetry({super.key, required this.message, required this.onRetry});

  final String message;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(Icons.cloud_off, size: 48, color: Theme.of(context).colorScheme.error),
            const SizedBox(height: 12),
            Text(message, textAlign: TextAlign.center),
            const SizedBox(height: 16),
            OutlinedButton.icon(
              onPressed: onRetry,
              icon: const Icon(Icons.refresh),
              label: Text(AppState.instance.t('retry')),
            ),
          ],
        ),
      ),
    );
  }
}

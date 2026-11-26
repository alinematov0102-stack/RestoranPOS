import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../api.dart';
import '../app_state.dart';
import '../models.dart';
import '../widgets/common.dart';

class KitchenScreen extends StatefulWidget {
  const KitchenScreen({super.key});

  @override
  State<KitchenScreen> createState() => _KitchenScreenState();
}

class _KitchenScreenState extends State<KitchenScreen> {
  final _state = AppState.instance;
  List<Order> _queue = [];
  bool _loading = true;
  String? _error;
  int _tick = 0;
  Timer? _timer;
  Timer? _debounce;
  final Set<int> _busy = {};

  @override
  void initState() {
    super.initState();
    _tick = _state.eventTick;
    _state.addListener(_onStateChanged);
    _load();
    _timer = Timer.periodic(const Duration(seconds: 30), (_) => _load(silent: true));
  }

  @override
  void dispose() {
    _state.removeListener(_onStateChanged);
    _timer?.cancel();
    _debounce?.cancel();
    super.dispose();
  }

  void _onStateChanged() {
    if (_state.eventTick == _tick) return;
    _tick = _state.eventTick;
    _debounce?.cancel();
    _debounce = Timer(const Duration(milliseconds: 500), () => _load(silent: true));
  }

  Future<void> _load({bool silent = false}) async {
    if (!silent) setState(() => _loading = _queue.isEmpty);
    try {
      final data = await _state.api.get('/kitchen/queue/');
      final rows = (data['results'] as List?) ?? const [];
      if (!mounted) return;
      setState(() {
        _queue = rows
            .map((row) => Order.fromJson({
                  ...(row as Map<String, dynamic>),
                  'table_number': row['table'],
                }))
            .toList();
        _loading = false;
        _error = null;
      });
    } catch (error) {
      if (!mounted) return;
      setState(() {
        _loading = false;
        _error = error.toString();
      });
    }
  }

  Future<void> _advance(Order order) async {
    final next = switch (order.status) {
      'new' => 'accepted',
      'accepted' => 'preparing',
      'preparing' => 'ready',
      _ => null,
    };
    if (next == null) return;
    setState(() => _busy.add(order.id));
    try {
      await _state.api.post('/orders/${order.id}/status/', body: {'status': next});
      await _load(silent: true);
    } on ApiException catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(error.message)));
      }
    } finally {
      if (mounted) setState(() => _busy.remove(order.id));
    }
  }

  String _actionLabel(String status) => switch (status) {
        'new' => _state.t('accept'),
        'accepted' => _state.t('start'),
        'preparing' => _state.t('markReady'),
        _ => '',
      };

  @override
  Widget build(BuildContext context) {
    if (_loading) return const Center(child: CircularProgressIndicator());
    if (_error != null) return ErrorRetry(message: _error!, onRetry: () => _load());
    if (_queue.isEmpty) {
      return RefreshIndicator(
        onRefresh: () => _load(silent: true),
        child: ListView(
          children: [
            SizedBox(
              height: 420,
              child: EmptyState(icon: Icons.soup_kitchen_outlined, title: _state.t('noOrders')),
            ),
          ],
        ),
      );
    }
    return RefreshIndicator(
      onRefresh: () => _load(silent: true),
      child: ListView.separated(
        padding: const EdgeInsets.fromLTRB(12, 12, 12, 24),
        itemCount: _queue.length,
        separatorBuilder: (_, __) => const SizedBox(height: 10),
        itemBuilder: (context, index) {
          final order = _queue[index];
          final minutes = DateTime.now().difference(order.createdAt).inMinutes;
          final canAct = order.status != 'ready';
          return Card(
            margin: EdgeInsets.zero,
            elevation: 0,
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(14),
              side: BorderSide(color: statusColor(context, order.status).withValues(alpha: 0.4)),
            ),
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Expanded(
                        child: Text(
                          '${_state.t('order')} ${order.number}',
                          style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 16),
                        ),
                      ),
                      StatusBadge(status: order.status),
                    ],
                  ),
                  const SizedBox(height: 4),
                  Text(
                    [
                      if (order.tableNumber != null) '${_state.t('table')} №${order.tableNumber}',
                      '$minutes ${_state.t('minuteShort')} ${_state.t('waiting')}',
                    ].join(' · '),
                    style: TextStyle(fontSize: 12, color: Theme.of(context).colorScheme.onSurfaceVariant),
                  ),
                  const Divider(height: 18),
                  for (final item in order.items)
                    Padding(
                      padding: const EdgeInsets.symmetric(vertical: 3),
                      child: Row(
                        children: [
                          Container(
                            width: 26,
                            height: 26,
                            alignment: Alignment.center,
                            decoration: BoxDecoration(
                              color: Theme.of(context).colorScheme.surfaceContainerHighest,
                              borderRadius: BorderRadius.circular(7),
                            ),
                            child: Text('${item.quantity}', style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 12)),
                          ),
                          const SizedBox(width: 10),
                          Expanded(child: Text(item.name)),
                          if (item.note.isNotEmpty)
                            Text(item.note, style: TextStyle(fontSize: 11, color: Theme.of(context).colorScheme.error)),
                        ],
                      ),
                    ),
                  if (order.note != null && order.note!.isNotEmpty) ...[
                    const SizedBox(height: 8),
                    Text(
                      '${_state.t('note')}: ${order.note}',
                      style: TextStyle(fontSize: 12, color: Theme.of(context).colorScheme.error),
                    ),
                  ],
                  if (canAct) ...[
                    const SizedBox(height: 10),
                    Align(
                      alignment: Alignment.centerRight,
                      child: FilledButton.tonal(
                        onPressed: _busy.contains(order.id) ? null : () => _advance(order),
                        child: _busy.contains(order.id)
                            ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
                            : Text(_actionLabel(order.status)),
                      ),
                    ),
                  ],
                ],
              ),
            ),
          );
        },
      ),
    );
  }
}

import 'package:material_ui/material_ui.dart';

import '../api.dart';
import '../app_state.dart';
import '../models.dart';
import '../widgets/common.dart';

class OrderDetailScreen extends StatefulWidget {
  const OrderDetailScreen({super.key, required this.orderId, this.initial});

  final int orderId;
  final Order? initial;

  @override
  State<OrderDetailScreen> createState() => _OrderDetailScreenState();
}

class _OrderDetailScreenState extends State<OrderDetailScreen> {
  final _state = AppState.instance;
  Order? _order;
  bool _loading = true;
  bool _busy = false;
  String? _error;
  bool _changed = false;

  @override
  void initState() {
    super.initState();
    _order = widget.initial;
    _load();
  }

  Future<void> _load() async {
    try {
      final data = await _state.api.get('/orders/${widget.orderId}/');
      if (!mounted) return;
      setState(() {
        _order = Order.fromJson(data as Map<String, dynamic>);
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

  bool _canSet(String status) {
    final role = _state.user?.role ?? '';
    return switch (status) {
      'accepted' => true,
      'preparing' || 'ready' => const ['admin', 'manager', 'kitchen'].contains(role),
      'delivering' => const ['admin', 'manager', 'waiter', 'cashier'].contains(role),
      'completed' => const ['admin', 'manager', 'waiter', 'cashier'].contains(role),
      _ => false,
    };
  }

  Future<void> _run(Future<void> Function() action) async {
    setState(() => _busy = true);
    try {
      await action();
      _changed = true;
    } on ApiException catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(error.message)));
      }
    } catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(error.toString())));
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _setStatus(String status) => _run(() async {
        await _state.api.post('/orders/${widget.orderId}/status/', body: {'status': status});
        await _load();
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
            SnackBar(content: Text(statusText(_state, status))),
          );
        }
      });

  Future<void> _pay() async {
    final order = _order;
    if (order == null) return;
    final method = await showDialog<String>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(_state.t('paymentMethod')),
        content: Text('${_state.t('amountDue')}: ${money(order.total)}'),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, 'cash'),
            child: Text(_state.t('cash')),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, 'card'),
            child: Text(_state.t('card')),
          ),
        ],
      ),
    );
    if (method == null) return;
    await _run(() async {
      await _state.api.post('/orders/${order.id}/pay/', body: {
        'method': method,
        'received': order.total,
        'complete': true,
      });
      await _load();
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(_state.t('paymentDone'))),
        );
      }
    });
  }

  Future<void> _cancel() async {
    final controller = TextEditingController();
    final reason = await showDialog<String>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(_state.t('cancelOrder')),
        content: TextField(
          controller: controller,
          autofocus: true,
          decoration: InputDecoration(labelText: _state.t('cancelReason')),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context), child: Text(_state.t('close'))),
          FilledButton(
            onPressed: () => Navigator.pop(context, controller.text.trim()),
            child: Text(_state.t('confirm')),
          ),
        ],
      ),
    );
    controller.dispose();
    await _run(() async {
      await _state.api.post('/orders/${widget.orderId}/cancel/', body: {
        'reason': (reason == null || reason.isEmpty) ? 'Cancelled from mobile' : reason,
      });
      await _load();
    });
  }

  String? get _nextStatus {
    final order = _order;
    if (order == null) return null;
    return switch (order.status) {
      'new' => 'accepted',
      'accepted' => 'preparing',
      'preparing' => 'ready',
      _ => null,
    };
  }

  String _nextLabel(String status) => switch (status) {
        'accepted' => _state.t('accept'),
        'preparing' => _state.t('start'),
        'ready' => _state.t('markReady'),
        _ => status,
      };

  @override
  Widget build(BuildContext context) {
    final order = _order;
    return PopScope(
      canPop: false,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) Navigator.of(context).pop(_changed);
      },
      child: Scaffold(
        appBar: AppBar(title: Text(order == null ? _state.t('orderDetails') : '${_state.t('order')} ${order.number}')),
        body: _loading && order == null
            ? const Center(child: CircularProgressIndicator())
            : _error != null && order == null
                ? ErrorRetry(message: _error!, onRetry: _load)
                : order == null
                    ? const SizedBox.shrink()
                    : RefreshIndicator(
                        onRefresh: _load,
                        child: ListView(
                          padding: const EdgeInsets.fromLTRB(16, 12, 16, 120),
                          children: [
                            Row(
                              children: [
                                Expanded(
                                  child: Column(
                                    crossAxisAlignment: CrossAxisAlignment.start,
                                    children: [
                                      Text(
                                        order.tableNumber != null
                                            ? '${_state.t('table')} №${order.tableNumber}'
                                            : _state.t(order.type == 'delivery' ? 'delivery' : 'takeaway'),
                                        style: Theme.of(context).textTheme.titleMedium,
                                      ),
                                      const SizedBox(height: 2),
                                      Text(
                                        '${clock(order.createdAt)} · ${order.itemsCount} ${_state.t('items')}',
                                        style: TextStyle(color: Theme.of(context).colorScheme.onSurfaceVariant),
                                      ),
                                    ],
                                  ),
                                ),
                                StatusBadge(status: order.status, paymentStatus: order.paymentStatus),
                              ],
                            ),
                            if (order.note != null && order.note!.isNotEmpty) ...[
                              const SizedBox(height: 12),
                              Container(
                                padding: const EdgeInsets.all(12),
                                decoration: BoxDecoration(
                                  color: Theme.of(context).colorScheme.surfaceContainerHighest,
                                  borderRadius: BorderRadius.circular(10),
                                ),
                                child: Row(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    const Icon(Icons.sticky_note_2_outlined, size: 18),
                                    const SizedBox(width: 8),
                                    Expanded(child: Text(order.note!)),
                                  ],
                                ),
                              ),
                            ],
                            const SizedBox(height: 18),
                            Text(_state.t('cart'), style: Theme.of(context).textTheme.titleSmall),
                            const SizedBox(height: 6),
                            for (final item in order.items)
                              ListTile(
                                contentPadding: EdgeInsets.zero,
                                title: Text(item.name),
                                subtitle: item.note.isEmpty ? null : Text(item.note),
                                trailing: Column(
                                  mainAxisAlignment: MainAxisAlignment.center,
                                  crossAxisAlignment: CrossAxisAlignment.end,
                                  children: [
                                    Text(money(item.lineTotal), style: const TextStyle(fontWeight: FontWeight.w600)),
                                    Text('× ${item.quantity}', style: const TextStyle(fontSize: 12)),
                                  ],
                                ),
                              ),
                            const Divider(height: 24),
                            _TotalRow(label: _state.t('subtotal'), value: money(order.total)),
                            const SizedBox(height: 4),
                            _TotalRow(
                              label: _state.t('paymentMethod'),
                              value: _state.t(order.paymentStatus == 'paid' ? 'paid' : 'unpaid'),
                            ),
                            const SizedBox(height: 18),
                            Text(_state.t('payments'), style: Theme.of(context).textTheme.titleSmall),
                            const SizedBox(height: 4),
                            if (order.payments.isEmpty)
                              Padding(
                                padding: const EdgeInsets.symmetric(vertical: 8),
                                child: Text(
                                  _state.t('noPayments'),
                                  style: TextStyle(color: Theme.of(context).colorScheme.onSurfaceVariant),
                                ),
                              ),
                            for (final payment in order.payments)
                              ListTile(
                                contentPadding: EdgeInsets.zero,
                                leading: Icon(payment.method == 'cash' ? Icons.payments_outlined : Icons.credit_card),
                                title: Text('${_state.t(payment.method == 'cash' ? 'cash' : 'card')} · ${money(payment.amount)}'),
                                subtitle: Text(clock(payment.createdAt)),
                                trailing: payment.change > 0
                                    ? Text('${_state.t('change')} ${money(payment.change)}')
                                    : null,
                              ),
                          ],
                        ),
                      ),
        bottomSheet: order == null
            ? null
            : SafeArea(
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(16, 8, 16, 12),
                  child: Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: [
                      if (_nextStatus != null && _canSet(_nextStatus!))
                        FilledButton.icon(
                          onPressed: _busy ? null : () => _setStatus(_nextStatus!),
                          icon: const Icon(Icons.arrow_forward),
                          label: Text(_nextLabel(_nextStatus!)),
                        ),
                      if (order.paymentStatus != 'paid' &&
                          order.isOpen &&
                          _state.hasModule('finance') &&
                          _canSet('completed'))
                        OutlinedButton.icon(
                          onPressed: _busy ? null : _pay,
                          icon: const Icon(Icons.payments_outlined),
                          label: Text(_state.t('pay')),
                        ),
                      if (order.paymentStatus == 'paid' &&
                          order.status == 'ready' &&
                          _canSet('completed'))
                        OutlinedButton.icon(
                          onPressed: _busy ? null : () => _setStatus('completed'),
                          icon: const Icon(Icons.check),
                          label: Text(_state.t('complete')),
                        ),
                      if (order.isOpen && const ['admin', 'manager'].contains(_state.user?.role))
                        TextButton.icon(
                          onPressed: _busy ? null : _cancel,
                          icon: const Icon(Icons.close),
                          label: Text(_state.t('cancel')),
                        ),
                    ],
                  ),
                ),
              ),
      ),
    );
  }
}

class _TotalRow extends StatelessWidget {
  const _TotalRow({required this.label, required this.value});

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    return Row(
      mainAxisAlignment: MainAxisAlignment.spaceBetween,
      children: [
        Text(label, style: TextStyle(color: Theme.of(context).colorScheme.onSurfaceVariant)),
        Text(value, style: const TextStyle(fontWeight: FontWeight.w700)),
      ],
    );
  }
}

import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../app_state.dart';
import '../models.dart';
import '../widgets/common.dart';
import 'order_detail_screen.dart';

class OrdersScreen extends StatefulWidget {
  const OrdersScreen({super.key});

  @override
  State<OrdersScreen> createState() => _OrdersScreenState();
}

class _OrdersScreenState extends State<OrdersScreen> {
  final _state = AppState.instance;
  List<Order> _orders = [];
  bool _loading = true;
  String? _error;
  String _filter = 'active';
  int _tick = 0;
  Timer? _debounce;

  static const _filters = ['active', 'new', 'preparing', 'ready', 'completed'];

  String get _statusQuery => switch (_filter) {
        'active' => 'new,accepted,preparing,ready,delivering',
        _ => _filter,
      };

  @override
  void initState() {
    super.initState();
    _tick = _state.eventTick;
    _state.addListener(_onStateChanged);
    _load();
  }

  @override
  void dispose() {
    _state.removeListener(_onStateChanged);
    _debounce?.cancel();
    super.dispose();
  }

  void _onStateChanged() {
    if (_state.eventTick == _tick) return;
    _tick = _state.eventTick;
    _debounce?.cancel();
    _debounce = Timer(const Duration(milliseconds: 700), () => _load(silent: true));
  }

  Future<void> _load({bool silent = false}) async {
    if (!silent) {
      setState(() {
        _loading = _orders.isEmpty;
        _error = null;
      });
    }
    try {
      final data = await _state.api.get('/orders/', query: {
        'page_size': '60',
        'status': _statusQuery,
      });
      final rows = (data['results'] as List?) ?? const [];
      if (!mounted) return;
      setState(() {
        _orders = rows.map((row) => Order.fromJson(row as Map<String, dynamic>)).toList();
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

  Future<void> _openOrder(Order order) async {
    final changed = await Navigator.of(context).push<bool>(
      MaterialPageRoute(builder: (_) => OrderDetailScreen(orderId: order.id, initial: order)),
    );
    if (changed == true) _load(silent: true);
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        SizedBox(
          height: 54,
          child: ListView(
            scrollDirection: Axis.horizontal,
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
            children: [
              for (final filter in _filters)
                Padding(
                  padding: const EdgeInsets.only(right: 8),
                  child: ChoiceChip(
                    label: Text(filter == 'active'
                        ? _state.t('activeOrders')
                        : _state.t('status${filter[0].toUpperCase()}${filter.substring(1)}')),
                    selected: _filter == filter,
                    onSelected: (_) {
                      setState(() => _filter = filter);
                      _load();
                    },
                  ),
                ),
            ],
          ),
        ),
        Expanded(
          child: _loading
              ? const Center(child: CircularProgressIndicator())
              : _error != null
                  ? ErrorRetry(message: _error!, onRetry: () => _load())
                  : RefreshIndicator(
                      onRefresh: () => _load(silent: true),
                      child: _orders.isEmpty
                          ? ListView(
                              children: [
                                SizedBox(
                                  height: 400,
                                  child: EmptyState(
                                    icon: Icons.receipt_long_outlined,
                                    title: _state.t('noOrders'),
                                    hint: _state.t('emptyCartHint'),
                                  ),
                                ),
                              ],
                            )
                          : ListView.separated(
                              padding: const EdgeInsets.fromLTRB(12, 4, 12, 24),
                              itemCount: _orders.length,
                              separatorBuilder: (_, __) => const SizedBox(height: 8),
                              itemBuilder: (context, index) => _OrderCard(
                                order: _orders[index],
                                onTap: () => _openOrder(_orders[index]),
                              ),
                            ),
                    ),
        ),
      ],
    );
  }
}

class _OrderCard extends StatelessWidget {
  const _OrderCard({required this.order, required this.onTap});

  final Order order;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final state = AppState.instance;
    final scheme = Theme.of(context).colorScheme;
    final place = order.tableNumber != null
        ? '${state.t('table')} №${order.tableNumber}'
        : state.t(order.type == 'delivery' ? 'delivery' : 'takeaway');
    return Card(
      margin: EdgeInsets.zero,
      elevation: 0,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(14),
        side: BorderSide(color: scheme.outlineVariant.withValues(alpha: 0.6)),
      ),
      child: InkWell(
        borderRadius: BorderRadius.circular(14),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Container(
                    width: 42,
                    height: 42,
                    alignment: Alignment.center,
                    decoration: BoxDecoration(
                      color: statusColor(context, order.status).withValues(alpha: 0.12),
                      borderRadius: BorderRadius.circular(12),
                    ),
                    child: Icon(Icons.receipt_long, color: statusColor(context, order.status)),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          '${state.t('order')} ${order.number}',
                          style: const TextStyle(fontWeight: FontWeight.w700),
                        ),
                        const SizedBox(height: 2),
                        Text(
                          '$place · ${order.itemsCount} ${state.t('items')}',
                          style: TextStyle(fontSize: 12, color: scheme.onSurfaceVariant),
                        ),
                      ],
                    ),
                  ),
                  Column(
                    crossAxisAlignment: CrossAxisAlignment.end,
                    children: [
                      Text(money(order.total), style: const TextStyle(fontWeight: FontWeight.w700)),
                      const SizedBox(height: 4),
                      Text(clock(order.createdAt), style: TextStyle(fontSize: 12, color: scheme.onSurfaceVariant)),
                    ],
                  ),
                ],
              ),
              const SizedBox(height: 10),
              StatusBadge(status: order.status, paymentStatus: order.paymentStatus),
            ],
          ),
        ),
      ),
    );
  }
}

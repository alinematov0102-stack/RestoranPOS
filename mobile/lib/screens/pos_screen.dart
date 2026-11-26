import 'dart:math';

import 'package:material_ui/material_ui.dart';

import '../api.dart';
import '../app_state.dart';
import '../models.dart';
import '../widgets/common.dart';

class _CartLine {
  _CartLine(this.product);

  final Product product;
  int quantity = 1;
  String note = '';

  double get total => product.price * quantity;
}

String _newUuid() {
  final random = Random.secure();
  final bytes = List<int>.generate(16, (_) => random.nextInt(256));
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  final hex = bytes.map((byte) => byte.toRadixString(16).padLeft(2, '0')).join();
  return '${hex.substring(0, 8)}-${hex.substring(8, 12)}-${hex.substring(12, 16)}-'
      '${hex.substring(16, 20)}-${hex.substring(20)}';
}

class PosScreen extends StatefulWidget {
  const PosScreen({super.key});

  @override
  State<PosScreen> createState() => _PosScreenState();
}

class _PosScreenState extends State<PosScreen> {
  final _state = AppState.instance;
  final _searchController = TextEditingController();
  final _customerController = TextEditingController();
  final _phoneController = TextEditingController();
  final _addressController = TextEditingController();
  final _noteController = TextEditingController();

  final Map<int, _CartLine> _cart = {};
  List<Product> _products = [];
  List<Category> _categories = [];
  List<RestaurantTable> _tables = [];
  String _search = '';
  int? _category;
  bool _loading = true;
  bool _paying = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _searchController.dispose();
    _customerController.dispose();
    _phoneController.dispose();
    _addressController.dispose();
    _noteController.dispose();
    super.dispose();
  }

  List<Product> get _filtered {
    final query = _search.trim().toLowerCase();
    return _products.where((product) {
      final matchesCategory = _category == null || product.category == _category;
      final matchesQuery = query.isEmpty || product.nameFor(_state.lang).toLowerCase().contains(query);
      return matchesCategory && matchesQuery;
    }).toList();
  }

  int get _count => _cart.values.fold(0, (sum, line) => sum + line.quantity);
  double get _total => _cart.values.fold(0, (sum, line) => sum + line.total);

  Future<void> _load() async {
    if (!_loading) setState(() => _error = null);
    try {
      final results = await Future.wait([
        _state.api.get('/products/?compact=1'),
        _state.api.get('/categories/?active=1'),
        _state.api.get('/tables/'),
      ]);
      if (!mounted) return;
      setState(() {
        _products = ((results[0]['results'] as List?) ?? const [])
            .map((row) => Product.fromJson(row as Map<String, dynamic>))
            .toList();
        _categories = (results[1] as List)
            .map((row) => Category.fromJson(row as Map<String, dynamic>))
            .toList();
        _tables = (results[2] as List)
            .map((row) => RestaurantTable.fromJson(row as Map<String, dynamic>))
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

  void _add(Product product) {
    if (!product.available) return;
    setState(() {
      final line = _cart[product.id];
      if (line == null) {
        _cart[product.id] = _CartLine(product);
      } else {
        line.quantity += 1;
      }
    });
  }

  Future<void> _openCart() async {
    final created = await showModalBottomSheet<Order>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (_) => _CartSheet(
        cart: _cart,
        tables: _tables,
        customer: _customerController,
        phone: _phoneController,
        address: _addressController,
        note: _noteController,
        onChanged: () {
          if (mounted) setState(() {});
        },
      ),
    );
    if (created == null) return;
    _cart.clear();
    if (mounted) setState(() {});
    await _afterOrder(created);
    await _load();
  }

  Future<void> _afterOrder(Order order) async {
    var paid = false;
    double change = 0;
    if (_state.hasModule('finance')) {
      final method = await showDialog<String>(
        context: context,
        builder: (context) => AlertDialog(
          title: Text(_state.t('paymentMethod')),
          content: Text('${_state.t('amountDue')}: ${money(order.total)}'),
          actions: [
            TextButton(onPressed: () => Navigator.pop(context), child: Text(_state.t('close'))),
            TextButton(onPressed: () => Navigator.pop(context, 'cash'), child: Text(_state.t('cash'))),
            FilledButton(onPressed: () => Navigator.pop(context, 'card'), child: Text(_state.t('card'))),
          ],
        ),
      );
      if (method != null) {
        setState(() => _paying = true);
        try {
          final data = await _state.api.post('/orders/${order.id}/pay/', body: {
            'method': method,
            'received': order.total,
            'complete': true,
          });
          final payment = (data as Map<String, dynamic>)['last_payment'];
          if (payment is Map) {
            change = double.tryParse((payment['change'] ?? '0').toString()) ?? 0;
          }
          paid = true;
        } on ApiException catch (error) {
          if (mounted) {
            ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(error.message)));
          }
        } finally {
          if (mounted) setState(() => _paying = false);
        }
      }
    }
    if (!mounted) return;
    await showDialog<void>(
      context: context,
      builder: (context) => AlertDialog(
        icon: Icon(paid ? Icons.check_circle_outline : Icons.receipt_long, size: 38),
        title: Text(_state.t(paid ? 'paymentDone' : 'orderCreated')),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text('${_state.t('order')} ${order.number}', style: const TextStyle(fontWeight: FontWeight.w700)),
            const SizedBox(height: 4),
            Text(money(order.total)),
            if (change > 0) ...[
              const SizedBox(height: 4),
              Text('${_state.t('change')}: ${money(change)}'),
            ],
          ],
        ),
        actions: [
          FilledButton(onPressed: () => Navigator.pop(context), child: Text(_state.t('close'))),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(12, 10, 12, 4),
          child: TextField(
            controller: _searchController,
            onChanged: (value) => setState(() => _search = value),
            decoration: InputDecoration(
              hintText: _state.t('search'),
              prefixIcon: const Icon(Icons.search),
              suffixIcon: _search.isEmpty
                  ? null
                  : IconButton(
                      onPressed: () {
                        _searchController.clear();
                        setState(() => _search = '');
                      },
                      icon: const Icon(Icons.clear),
                    ),
              isDense: true,
            ),
          ),
        ),
        SizedBox(
          height: 48,
          child: ListView(
            scrollDirection: Axis.horizontal,
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
            children: [
              Padding(
                padding: const EdgeInsets.only(right: 8),
                child: ChoiceChip(
                  label: Text(_state.t('all')),
                  selected: _category == null,
                  onSelected: (_) => setState(() => _category = null),
                ),
              ),
              for (final category in _categories)
                Padding(
                  padding: const EdgeInsets.only(right: 8),
                  child: ChoiceChip(
                    label: Text(category.nameFor(_state.lang)),
                    selected: _category == category.id,
                    onSelected: (_) => setState(() => _category = category.id),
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
                  : _filtered.isEmpty
                      ? EmptyState(icon: Icons.search_off, title: _state.t('noProducts'))
                      : GridView.builder(
                          padding: const EdgeInsets.fromLTRB(12, 6, 12, 12),
                          gridDelegate: const SliverGridDelegateWithMaxCrossAxisExtent(
                            maxCrossAxisExtent: 180,
                            childAspectRatio: 1.18,
                            crossAxisSpacing: 8,
                            mainAxisSpacing: 8,
                          ),
                          itemCount: _filtered.length,
                          itemBuilder: (context, index) {
                            final product = _filtered[index];
                            final inCart = _cart[product.id]?.quantity ?? 0;
                            return Card(
                              margin: EdgeInsets.zero,
                              elevation: 0,
                              color: product.available ? scheme.surface : scheme.surfaceContainerHighest,
                              shape: RoundedRectangleBorder(
                                borderRadius: BorderRadius.circular(14),
                                side: BorderSide(color: scheme.outlineVariant.withValues(alpha: 0.6)),
                              ),
                              child: InkWell(
                                borderRadius: BorderRadius.circular(14),
                                onTap: product.available ? () => _add(product) : null,
                                child: Padding(
                                  padding: const EdgeInsets.all(12),
                                  child: Column(
                                    crossAxisAlignment: CrossAxisAlignment.start,
                                    children: [
                                      Row(
                                        crossAxisAlignment: CrossAxisAlignment.start,
                                        children: [
                                          Expanded(
                                            child: Text(
                                              product.nameFor(_state.lang),
                                              maxLines: 2,
                                              overflow: TextOverflow.ellipsis,
                                              style: const TextStyle(fontWeight: FontWeight.w600),
                                            ),
                                          ),
                                          if (inCart > 0)
                                            Container(
                                              padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                                              decoration: BoxDecoration(
                                                color: scheme.primary,
                                                borderRadius: BorderRadius.circular(8),
                                              ),
                                              child: Text(
                                                '$inCart',
                                                style: TextStyle(
                                                  color: scheme.onPrimary,
                                                  fontSize: 11,
                                                  fontWeight: FontWeight.w700,
                                                ),
                                              ),
                                            ),
                                        ],
                                      ),
                                      const Spacer(),
                                      Text(
                                        money(product.price),
                                        style: TextStyle(
                                          fontWeight: FontWeight.w700,
                                          color: product.available ? scheme.primary : scheme.outline,
                                        ),
                                      ),
                                    ],
                                  ),
                                ),
                              ),
                            );
                          },
                        ),
        ),
        Material(
          color: scheme.surface,
          elevation: 6,
          child: SafeArea(
            top: false,
            child: Padding(
              padding: const EdgeInsets.fromLTRB(14, 8, 14, 8),
              child: Row(
                children: [
                  Badge(
                    isLabelVisible: _count > 0,
                    label: Text('$_count'),
                    child: const Icon(Icons.shopping_cart_outlined),
                  ),
                  const SizedBox(width: 12),
                  Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(_state.t('cart'), style: const TextStyle(fontSize: 12)),
                      Text(money(_total), style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 16)),
                    ],
                  ),
                  const Spacer(),
                  FilledButton(
                    onPressed: _cart.isEmpty || _paying ? null : _openCart,
                    style: FilledButton.styleFrom(minimumSize: const Size(140, 44)),
                    child: Text(_state.t('cart')),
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

class _CartSheet extends StatefulWidget {
  const _CartSheet({
    required this.cart,
    required this.tables,
    required this.customer,
    required this.phone,
    required this.address,
    required this.note,
    required this.onChanged,
  });

  final Map<int, _CartLine> cart;
  final List<RestaurantTable> tables;
  final TextEditingController customer;
  final TextEditingController phone;
  final TextEditingController address;
  final TextEditingController note;
  final VoidCallback onChanged;

  @override
  State<_CartSheet> createState() => _CartSheetState();
}

class _CartSheetState extends State<_CartSheet> {
  final _state = AppState.instance;
  String _type = 'dine_in';
  int _tableId = 0;
  bool _submitting = false;
  String? _error;

  int get _count => widget.cart.values.fold(0, (sum, line) => sum + line.quantity);
  double get _total => widget.cart.values.fold(0, (sum, line) => sum + line.total);

  Future<void> _submit() async {
    if (widget.cart.isEmpty) return;
    setState(() {
      _submitting = true;
      _error = null;
    });
    try {
      final data = await _state.api.post('/orders/', body: {
        'client_uuid': _newUuid(),
        'type': _type,
        'table': _type == 'dine_in' && _tableId != 0 ? _tableId : null,
        'customer_name': widget.customer.text.trim(),
        'phone': widget.phone.text.trim(),
        'address': widget.address.text.trim(),
        'note': widget.note.text.trim(),
        'items': widget.cart.values
            .map((line) => {
                  'product': line.product.id,
                  'quantity': line.quantity,
                  'note': line.note,
                })
            .toList(),
      });
      final order = Order.fromJson(data as Map<String, dynamic>);
      if (mounted) Navigator.pop(context, order);
    } on ApiException catch (error) {
      if (!mounted) return;
      setState(() {
        _submitting = false;
        _error = error.message;
      });
    } catch (error) {
      if (!mounted) return;
      setState(() {
        _submitting = false;
        _error = error.toString();
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.of(context).viewInsets.bottom),
      child: SafeArea(
        child: SizedBox(
          height: MediaQuery.of(context).size.height * 0.86,
          child: Column(
            children: [
              Padding(
                padding: const EdgeInsets.symmetric(horizontal: 16),
                child: Row(
                  children: [
                    Text('${_state.t('cart')} ($_count)', style: Theme.of(context).textTheme.titleMedium),
                    const Spacer(),
                    Text(money(_total), style: const TextStyle(fontWeight: FontWeight.w700)),
                  ],
                ),
              ),
              const SizedBox(height: 8),
              Expanded(
                child: widget.cart.isEmpty
                    ? EmptyState(
                        icon: Icons.shopping_cart_outlined,
                        title: _state.t('emptyCart'),
                        hint: _state.t('emptyCartHint'),
                      )
                    : ListView(
                        padding: const EdgeInsets.symmetric(horizontal: 12),
                        children: [
                          for (final line in widget.cart.values.toList())
                            Card(
                              margin: const EdgeInsets.only(bottom: 6),
                              elevation: 0,
                              child: ListTile(
                                title: Text(line.product.nameFor(_state.lang)),
                                subtitle: Text(money(line.product.price)),
                                trailing: Row(
                                  mainAxisSize: MainAxisSize.min,
                                  children: [
                                    IconButton(
                                      onPressed: () {
                                        setState(() {
                                          if (line.quantity > 1) {
                                            line.quantity -= 1;
                                          } else {
                                            widget.cart.remove(line.product.id);
                                          }
                                        });
                                        widget.onChanged();
                                      },
                                      icon: const Icon(Icons.remove_circle_outline),
                                    ),
                                    Text('${line.quantity}', style: const TextStyle(fontWeight: FontWeight.w700)),
                                    IconButton(
                                      onPressed: () {
                                        setState(() => line.quantity += 1);
                                        widget.onChanged();
                                      },
                                      icon: const Icon(Icons.add_circle_outline),
                                    ),
                                  ],
                                ),
                              ),
                            ),
                        ],
                      ),
              ),
              const Divider(height: 1),
              Padding(
                padding: const EdgeInsets.fromLTRB(16, 10, 16, 8),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Wrap(
                      spacing: 8,
                      children: [
                        for (final type in const ['dine_in', 'takeaway', 'delivery'])
                          ChoiceChip(
                            label: Text(_state.t(type == 'dine_in'
                                ? 'dineIn'
                                : type == 'takeaway'
                                    ? 'takeaway'
                                    : 'delivery')),
                            selected: _type == type,
                            onSelected: (_) => setState(() => _type = type),
                          ),
                      ],
                    ),
                    if (_type == 'dine_in') ...[
                      const SizedBox(height: 8),
                      InputDecorator(
                        decoration: InputDecoration(labelText: _state.t('table')),
                        child: DropdownButtonHideUnderline(
                          child: DropdownButton<int>(
                            isExpanded: true,
                            value: _tableId,
                            items: [
                              DropdownMenuItem(value: 0, child: Text(_state.t('noTable'))),
                              for (final table in widget.tables)
                                DropdownMenuItem(
                                  value: table.id,
                                  child: Text(
                                    '№${table.number}${table.isFree ? '' : ' · ${table.activeOrderNumber ?? ''}'}',
                                  ),
                                ),
                            ],
                            onChanged: (value) => setState(() => _tableId = value ?? 0),
                          ),
                        ),
                      ),
                    ],
                    const SizedBox(height: 8),
                    TextField(
                      controller: widget.customer,
                      decoration: InputDecoration(labelText: _state.t('customerName')),
                    ),
                    const SizedBox(height: 8),
                    TextField(
                      controller: widget.phone,
                      keyboardType: TextInputType.phone,
                      decoration: InputDecoration(labelText: _state.t('phone')),
                    ),
                    if (_type == 'delivery') ...[
                      const SizedBox(height: 8),
                      TextField(
                        controller: widget.address,
                        decoration: InputDecoration(labelText: _state.t('address')),
                      ),
                    ],
                    const SizedBox(height: 8),
                    TextField(
                      controller: widget.note,
                      decoration: InputDecoration(
                        labelText: _state.t('note'),
                        hintText: _state.t('noteHint'),
                      ),
                    ),
                    if (_error != null) ...[
                      const SizedBox(height: 8),
                      Text(_error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
                    ],
                    const SizedBox(height: 10),
                    FilledButton(
                      onPressed: widget.cart.isEmpty || _submitting ? null : _submit,
                      child: _submitting
                          ? const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2))
                          : Text('${_state.t('submitOrder')} · ${money(_total)}'),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

double _num(dynamic value) {
  if (value == null) return 0;
  if (value is num) return value.toDouble();
  return double.tryParse(value.toString()) ?? 0;
}

class User {
  const User({
    required this.id,
    required this.username,
    required this.displayName,
    required this.role,
    required this.language,
    required this.modules,
  });

  final int id;
  final String username;
  final String displayName;
  final String role;
  final String language;
  final List<String> modules;

  factory User.fromJson(Map<String, dynamic> json) => User(
        id: json['id'] as int,
        username: json['username']?.toString() ?? '',
        displayName: (json['display_name'] ?? json['full_name'] ?? json['username'] ?? '').toString(),
        role: json['role']?.toString() ?? 'waiter',
        language: json['language']?.toString() ?? 'uz',
        modules: (json['modules'] as List?)?.map((e) => e.toString()).toList() ?? const [],
      );
}

class Product {
  const Product({
    required this.id,
    required this.name,
    required this.names,
    required this.price,
    required this.category,
    required this.available,
    this.imageUrl,
  });

  final int id;
  final String name;
  final Map<String, String> names;
  final double price;
  final int category;
  final bool available;
  final String? imageUrl;

  String nameFor(String lang) {
    final value = names[lang];
    return (value == null || value.isEmpty) ? name : value;
  }

  factory Product.fromJson(Map<String, dynamic> json) {
    final Map<String, String> names = {};
    if (json['names'] is Map) {
      (json['names'] as Map).forEach((key, value) {
        if (value != null) names[key.toString()] = value.toString();
      });
    }
    return Product(
      id: json['id'] as int,
      name: json['name']?.toString() ?? '',
      names: names,
      price: _num(json['price']),
      category: (json['category'] as num?)?.toInt() ?? 0,
      available: json['is_available'] != false,
      imageUrl: json['image_url']?.toString(),
    );
  }
}

class Category {
  const Category({required this.id, required this.name, required this.names});

  final int id;
  final String name;
  final Map<String, String> names;

  String nameFor(String lang) {
    final value = names[lang];
    return (value == null || value.isEmpty) ? name : value;
  }

  factory Category.fromJson(Map<String, dynamic> json) => Category(
        id: json['id'] as int,
        name: json['name']?.toString() ?? json['name_uz']?.toString() ?? '',
        names: {
          'uz': json['name_uz']?.toString() ?? '',
          'ru': json['name_ru']?.toString() ?? '',
          'en': json['name_en']?.toString() ?? '',
        },
      );
}

class RestaurantTable {
  const RestaurantTable({
    required this.id,
    required this.number,
    required this.status,
    this.activeOrderNumber,
  });

  final int id;
  final String number;
  final String status;
  final String? activeOrderNumber;

  bool get isFree => status == 'free';

  factory RestaurantTable.fromJson(Map<String, dynamic> json) {
    final active = json['active_order'];
    return RestaurantTable(
      id: json['id'] as int,
      number: json['number']?.toString() ?? '',
      status: json['status']?.toString() ?? 'free',
      activeOrderNumber: active is Map ? active['number']?.toString() : null,
    );
  }
}

class OrderItem {
  const OrderItem({
    required this.id,
    required this.name,
    required this.price,
    required this.quantity,
    required this.note,
  });

  final int id;
  final String name;
  final double price;
  final int quantity;
  final String note;

  double get lineTotal => price * quantity;

  factory OrderItem.fromJson(Map<String, dynamic> json) => OrderItem(
        id: (json['id'] as num?)?.toInt() ?? 0,
        name: json['name']?.toString() ?? '',
        price: _num(json['price']),
        quantity: (json['quantity'] as num?)?.toInt() ?? 1,
        note: json['note']?.toString() ?? '',
      );
}

class Payment {
  const Payment({required this.method, required this.amount, required this.change, required this.createdAt});

  final String method;
  final double amount;
  final double change;
  final DateTime createdAt;

  factory Payment.fromJson(Map<String, dynamic> json) => Payment(
        method: json['method']?.toString() ?? 'cash',
        amount: _num(json['amount']),
        change: _num(json['change']),
        createdAt: DateTime.tryParse(json['created_at']?.toString() ?? '') ?? DateTime.now(),
      );
}

class Order {
  const Order({
    required this.id,
    required this.number,
    required this.type,
    required this.status,
    required this.paymentStatus,
    required this.total,
    required this.itemsCount,
    required this.createdAt,
    this.tableNumber,
    this.customerName,
    this.note,
    this.items = const [],
    this.payments = const [],
  });

  final int id;
  final String number;
  final String type;
  final String status;
  final String paymentStatus;
  final double total;
  final int itemsCount;
  final DateTime createdAt;
  final String? tableNumber;
  final String? customerName;
  final String? note;
  final List<OrderItem> items;
  final List<Payment> payments;

  bool get isOpen => status != 'completed' && status != 'cancelled';

  factory Order.fromJson(Map<String, dynamic> json) => Order(
        id: json['id'] as int,
        number: json['number']?.toString() ?? '',
        type: json['type']?.toString() ?? 'dine_in',
        status: json['status']?.toString() ?? 'new',
        paymentStatus: json['payment_status']?.toString() ?? 'unpaid',
        total: _num(json['total']),
        itemsCount: (json['items_count'] as num?)?.toInt() ??
            ((json['items'] as List?)?.fold<int>(0, (sum, item) => sum + ((item['quantity'] as num?)?.toInt() ?? 0)) ?? 0),
        createdAt: DateTime.tryParse(json['created_at']?.toString() ?? '') ?? DateTime.now(),
        tableNumber: json['table_number']?.toString(),
        customerName: json['customer_name']?.toString(),
        note: json['note']?.toString(),
        items: (json['items'] as List?)?.map((item) => OrderItem.fromJson(item as Map<String, dynamic>)).toList() ?? const [],
        payments: (json['payments'] as List?)?.map((item) => Payment.fromJson(item as Map<String, dynamic>)).toList() ?? const [],
      );
}

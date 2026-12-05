import 'package:flutter_test/flutter_test.dart';
import 'package:restoran3d_mobile/config.dart';
import 'package:restoran3d_mobile/i18n.dart';
import 'package:restoran3d_mobile/models.dart';

void main() {
  group('Product.fromJson', () {
    test('parses price, availability and translated names', () {
      final product = Product.fromJson({
        'id': 7,
        'name': 'Osh',
        'names': {'uz': 'Osh', 'ru': 'Плов'},
        'price': '45000.50',
        'category': 2,
        'is_available': false,
        'image_url': 'https://cdn.example.com/osh.jpg',
      });

      expect(product.id, 7);
      expect(product.price, 45000.5);
      expect(product.category, 2);
      expect(product.available, isFalse);
      expect(product.imageUrl, 'https://cdn.example.com/osh.jpg');
      expect(product.nameFor('ru'), 'Плов');
    });

    test('falls back to the default name when a translation is missing', () {
      final product = Product.fromJson({
        'id': 1,
        'name': 'Choy',
        'names': {'uz': 'Choy', 'ru': ''},
        'price': 5000,
      });

      expect(product.nameFor('ru'), 'Choy');
      expect(product.nameFor('en'), 'Choy');
      // Missing fields must not crash the POS menu.
      expect(product.available, isTrue);
      expect(product.category, 0);
    });
  });

  group('User.fromJson', () {
    test('defaults role and language for a minimal payload', () {
      final user = User.fromJson({'id': 3, 'username': 'ali'});

      expect(user.id, 3);
      expect(user.displayName, 'ali');
      expect(user.role, 'waiter');
      expect(user.language, 'uz');
      expect(user.modules, isEmpty);
    });

    test('keeps display name and module list from the API', () {
      final user = User.fromJson({
        'id': 4,
        'username': 'dilnoza',
        'display_name': 'Dilnoza',
        'role': 'manager',
        'language': 'ru',
        'modules': ['orders', 'kitchen'],
      });

      expect(user.displayName, 'Dilnoza');
      expect(user.role, 'manager');
      expect(user.modules, ['orders', 'kitchen']);
    });
  });

  group('AppConfig', () {
    test('derives a ws origin from the default API base', () {
      expect(AppConfig.apiBase, 'http://10.0.2.2:8000/api');
      expect(AppConfig.wsBase, 'ws://10.0.2.2:8000/');
    });
  });

  group('L.t', () {
    test('resolves every language and falls back to English', () {
      expect(L.t('ru', 'login'), isNotEmpty);
      expect(L.t('ru', 'login'), isNot('login'));
      expect(L.t('uz', 'login'), isNotEmpty);
      expect(L.t('en', 'login'), isNotEmpty);
      // Unknown languages fall back to English, unknown keys to the key itself.
      expect(L.t('de', 'login'), L.t('en', 'login'));
      expect(L.t('uz', 'totally.unknown.key'), 'totally.unknown.key');
    });
  });
}

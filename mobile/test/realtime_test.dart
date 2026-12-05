import 'package:flutter_test/flutter_test.dart';
import 'package:restoran3d_mobile/realtime.dart';

void main() {
  group('RealtimeService tickets', () {
    test('encodes the ticket into the WebSocket URL', () {
      final service = RealtimeService(
        url: 'ws://host:8000',
        ticketProvider: () async => null,
        onEvent: (_) {},
        onConnection: (_) {},
        connector: (_) => throw StateError('unused'),
      );

      expect(
        service.wsUrl('a b/c+'),
        'ws://host:8000/ws/orders/?ticket=a+b%2Fc%2B',
      );
      service.close();
    });

    test('requests a fresh ticket for every connection attempt', () async {
      final issued = ['ticket-one', 'ticket-two'];
      final seen = <Uri>[];
      var calls = 0;

      final service = RealtimeService(
        url: 'ws://host:8000',
        ticketProvider: () async {
          calls += 1;
          return issued.removeAt(0);
        },
        onEvent: (_) {},
        onConnection: (_) {},
        // Offline connector: records the URL, fails like an unreachable host.
        connector: (uri) {
          seen.add(uri);
          throw StateError('offline');
        },
      );

      await service.connectOnce();
      await service.connectOnce();

      expect(calls, 2, reason: 'a single-use ticket cannot be replayed');
      expect(seen.map((uri) => uri.queryParameters['ticket']), [
        'ticket-one',
        'ticket-two',
      ]);
      service.close();
    });

    test('does not connect when no ticket can be issued', () async {
      final seen = <Uri>[];
      final service = RealtimeService(
        url: 'ws://host:8000',
        ticketProvider: () async => null,
        onEvent: (_) {},
        onConnection: (_) {},
        connector: (uri) {
          seen.add(uri);
          throw StateError('unused');
        },
      );

      await service.connectOnce();

      expect(seen, isEmpty);
      service.close();
    });
  });
}

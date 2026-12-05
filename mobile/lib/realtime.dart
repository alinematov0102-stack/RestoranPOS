import 'dart:async';
import 'dart:convert';

import 'package:web_socket_channel/web_socket_channel.dart';

class RealtimeService {
  RealtimeService({
    required this.url,
    required this.ticket,
    required this.onEvent,
    required this.onConnection,
  });

  final String url;
  final String ticket;
  final void Function(Map<String, dynamic> event) onEvent;
  final void Function(bool connected) onConnection;

  WebSocketChannel? _channel;
  StreamSubscription<dynamic>? _subscription;
  Timer? _retry;
  bool _closed = false;
  int _attempt = 0;

  bool get connected => _channel != null;

  void connect() {
    _closed = false;
    _open();
  }

  Future<void> _open() async {
    if (_closed) return;
    try {
      final channel = WebSocketChannel.connect(
        Uri.parse('$url/ws/orders/?ticket=${Uri.encodeQueryComponent(ticket)}'),
      );
      await channel.ready;
      _channel = channel;
      _attempt = 0;
      onConnection(true);
      _subscription = channel.stream.listen(
        (data) {
          if (data is! String) return;
          try {
            final decoded = jsonDecode(data);
            if (decoded is Map<String, dynamic>) onEvent(decoded);
          } catch (_) {
            // Ignore malformed frames.
          }
        },
        onDone: _scheduleReconnect,
        onError: (_) => _scheduleReconnect(),
        cancelOnError: true,
      );
    } catch (_) {
      onConnection(false);
      _scheduleReconnect();
    }
  }

  void _scheduleReconnect() {
    if (_closed) return;
    _channel = null;
    _subscription?.cancel();
    _subscription = null;
    onConnection(false);
    _attempt += 1;
    final seconds = _attempt > 5 ? 30 : (1 << _attempt);
    _retry?.cancel();
    _retry = Timer(Duration(seconds: seconds), _open);
  }

  void close() {
    _closed = true;
    _retry?.cancel();
    _subscription?.cancel();
    _channel?.sink.close();
    _channel = null;
  }
}

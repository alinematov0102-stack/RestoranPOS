import 'dart:async';
import 'dart:convert';

import 'package:web_socket_channel/web_socket_channel.dart';

/// Creates a channel for a URL. Injectable so tests never hit the network.
typedef WsConnector = WebSocketChannel Function(Uri uri);

class RealtimeService {
  RealtimeService({
    required this.url,
    required this.ticketProvider,
    required this.onEvent,
    required this.onConnection,
    WsConnector? connector,
  }) : _connector = connector ?? WebSocketChannel.connect;

  final String url;

  /// Tickets are single-use and short-lived, so every attempt — including each
  /// reconnect — must ask for a fresh one.
  final Future<String?> Function() ticketProvider;
  final void Function(Map<String, dynamic> event) onEvent;
  final void Function(bool connected) onConnection;
  final WsConnector _connector;

  WebSocketChannel? _channel;
  StreamSubscription<dynamic>? _subscription;
  Timer? _retry;
  bool _closed = false;
  int _attempt = 0;

  bool get connected => _channel != null;

  /// WebSocket URL carrying a one-time ticket; the JWT never reaches this URL.
  String wsUrl(String ticket) =>
      '$url/ws/orders/?ticket=${Uri.encodeQueryComponent(ticket)}';

  void connect() {
    _closed = false;
    connectOnce();
  }

  /// One connection attempt with a freshly issued ticket.
  Future<void> connectOnce() async {
    if (_closed) return;
    String? ticket;
    try {
      ticket = await ticketProvider();
    } catch (_) {
      ticket = null;
    }
    if (_closed) return;
    if (ticket == null || ticket.isEmpty) {
      onConnection(false);
      _scheduleReconnect();
      return;
    }
    try {
      final channel = _connector(Uri.parse(wsUrl(ticket)));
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
    _retry = Timer(Duration(seconds: seconds), connectOnce);
  }

  void close() {
    _closed = true;
    _retry?.cancel();
    _subscription?.cancel();
    _channel?.sink.close();
    _channel = null;
  }
}

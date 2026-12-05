import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'api.dart';
import 'config.dart';
import 'i18n.dart';
import 'models.dart';
import 'realtime.dart';

class AppNotification {
  AppNotification({
    required this.titleKey,
    required this.number,
    required this.createdAt,
  });

  final String titleKey;
  final String number;
  final DateTime createdAt;

  String title(String lang) => '${L.t(lang, titleKey)}${number.isEmpty ? '' : ' $number'}';
}

class AppState extends ChangeNotifier {
  AppState._();

  static final AppState instance = AppState._();

  late ApiClient api;
  late SharedPreferences _prefs;

  User? user;
  List<String> modules = [];
  Map<String, dynamic> settings = {};
  /// Brand palettes per brightness, loaded from `/system/theme/`.
  final Map<String, Map<String, String>> themePalettes = {'light': {}, 'dark': {}};
  String lang = 'uz';
  ThemeMode themeMode = ThemeMode.light;
  bool online = false;
  bool booted = false;
  int eventTick = 0;
  Map<String, dynamic>? lastEvent;

  final List<AppNotification> notifications = [];
  final List<Map<String, dynamic>> serverNotifications = [];

  RealtimeService? _realtime;

  bool get isLoggedIn => user != null;
  bool get isDark => themeMode == ThemeMode.dark;

  String t(String key) => L.t(lang, key);

  bool hasModule(String module) => modules.contains(module);

  String get roleLabel {
    final role = user?.role ?? '';
    return t('role${role.isEmpty ? '' : role[0].toUpperCase()}${role.isEmpty ? '' : role.substring(1)}');
  }

  Future<void> bootstrap() async {
    _prefs = await SharedPreferences.getInstance();
    lang = _prefs.getString('lang') ?? 'uz';
    themeMode = _prefs.getString('theme') == 'dark' ? ThemeMode.dark : ThemeMode.light;
    api = ApiClient(
      baseUrl: AppConfig.apiBase,
      onSessionExpired: _expireSession,
      onTokensChanged: _persistTokens,
    );
    api.access = _prefs.getString('access');
    api.refresh = _prefs.getString('refresh');

    if (api.access != null) {
      try {
        await loadMe();
        _connectRealtime();
      } catch (_) {
        await _clearSession();
      }
    }
    booted = true;
    notifyListeners();
  }

  Future<void> login(String username, String password) async {
    final data = await api.request('POST', '/auth/login/', body: {
      'username': username,
      'password': password,
    }, auth: false);
    final tokens = data['tokens'] as Map<String, dynamic>;
    api.access = tokens['access']?.toString();
    api.refresh = tokens['refresh']?.toString();
    if (api.access != null) {
      await _persistTokens(api.access!, api.refresh);
    }
    notifications.clear();
    await loadMe();
    _connectRealtime();
    notifyListeners();
  }

  Future<void> loadMe() async {
    final data = await api.get('/auth/me/') as Map<String, dynamic>;
    user = User.fromJson(data['user'] as Map<String, dynamic>);
    modules = (data['modules'] as List?)?.map((e) => e.toString()).toList() ?? [];
    settings = (data['settings'] as Map?)?.cast<String, dynamic>() ?? {};
    await loadTheme();
    notifyListeners();
  }

  /// Brand colours of this restaurant, shared with the Vue admin panel.
  /// Failure keeps the built-in palette, so the app always starts.
  Future<void> loadTheme() async {
    try {
      final data = await api.get('/system/theme/');
      if (data is! Map) return;
      for (final mode in const ['light', 'dark']) {
        final palette = data[mode];
        if (palette is Map) {
          themePalettes[mode] = palette.map((key, value) => MapEntry(key.toString(), value.toString()));
        }
      }
    } catch (_) {
      // Keep the default brand colours.
    }
  }

  Future<void> loadNotifications() async {
    try {
      final data = await api.get('/notifications/', query: {'page_size': '20'});
      final rows = (data['results'] as List?) ?? const [];
      serverNotifications
        ..clear()
        ..addAll(rows.map((row) => Map<String, dynamic>.from(row as Map)));
      notifyListeners();
    } catch (_) {
      // Notifications are non-critical; keep the cached list.
    }
  }

  Future<void> logout() async {
    try {
      await api.post('/auth/logout/');
    } catch (_) {
      // Token cleanup still has to happen offline.
    }
    await _clearSession();
  }

  Future<void> setLang(String value) async {
    if (!L.languages.contains(value)) return;
    lang = value;
    await _prefs.setString('lang', value);
    notifyListeners();
  }

  Future<void> setTheme(ThemeMode mode) async {
    themeMode = mode;
    await _prefs.setString('theme', mode == ThemeMode.dark ? 'dark' : 'light');
    notifyListeners();
  }

  void toggleTheme() {
    setTheme(isDark ? ThemeMode.light : ThemeMode.dark);
  }

  Future<void> _connectRealtime() async {
    if (api.access == null) return;
    _realtime?.close();
    _realtime = RealtimeService(
      url: AppConfig.wsBase.replaceAll(RegExp(r'/$'), ''),
      // Every attempt asks for a new ticket: they are single-use and expire.
      ticketProvider: _issueWsTicket,
      onEvent: _handleEvent,
      onConnection: (connected) {
        online = connected;
        notifyListeners();
      },
    );
    _realtime!.connect();
  }

  Future<String?> _issueWsTicket() async {
    if (api.access == null) return null;
    try {
      final data = await api.post('/auth/ws-ticket/');
      if (data is Map) return data['ticket']?.toString();
    } catch (_) {
      return null;
    }
    return null;
  }

  void _handleEvent(Map<String, dynamic> event) {
    lastEvent = event;
    eventTick += 1;
    final type = (event['event'] ?? '').toString();
    final payload = event['payload'] is Map
        ? Map<String, dynamic>.from(event['payload'] as Map)
        : <String, dynamic>{};
    if (type == 'order.created') {
      notifications.insert(
        0,
        AppNotification(
          titleKey: 'newOrder',
          number: (payload['number'] ?? '').toString(),
          createdAt: DateTime.now(),
        ),
      );
      if (notifications.length > 30) {
        notifications.removeRange(30, notifications.length);
      }
    }
    notifyListeners();
  }

  Future<void> _persistTokens(String access, String? refresh) async {
    await _prefs.setString('access', access);
    if (refresh != null) {
      await _prefs.setString('refresh', refresh);
    }
  }

  void _expireSession() {
    _clearSession();
  }

  Future<void> _clearSession() async {
    _realtime?.close();
    _realtime = null;
    api.access = null;
    api.refresh = null;
    user = null;
    modules = [];
    online = false;
    notifications.clear();
    serverNotifications.clear();
    await _prefs.remove('access');
    await _prefs.remove('refresh');
    notifyListeners();
  }
}

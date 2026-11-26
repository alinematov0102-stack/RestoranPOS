/// Endpoint configuration.
///
/// Android emulator reaches the host machine through 10.0.2.2, iOS simulator
/// through localhost. Override for a real device or production:
///
///   flutter run --dart-define=API_URL=https://restoran.example.com/api
class AppConfig {
  static const String apiBase = String.fromEnvironment(
    'API_URL',
    defaultValue: 'http://10.0.2.2:8000/api',
  );

  static String get wsBase {
    final uri = Uri.parse(apiBase);
    final segments = uri.pathSegments
        .where((segment) => segment.isNotEmpty && segment != 'api')
        .toList();
    return uri
        .replace(
          scheme: uri.scheme == 'https' ? 'wss' : 'ws',
          path: segments.isEmpty ? '/' : '/${segments.join('/')}',
        )
        .toString();
  }

  static const String appVersion = '1.0.0';
}

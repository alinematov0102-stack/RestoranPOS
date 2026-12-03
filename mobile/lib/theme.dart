import 'package:material_ui/material_ui.dart';

const Color brandSeed = Color(0xFFB4562A);

Color _hex(String? value, Color fallback) {
  if (value == null) return fallback;
  final cleaned = value.replaceAll('#', '').trim();
  if (cleaned.length != 6) return fallback;
  final parsed = int.tryParse(cleaned, radix: 16);
  return parsed == null ? fallback : Color(0xFF000000 | parsed);
}

/// Builds the app theme from a restaurant palette returned by
/// `GET /api/system/theme/` (keys: primary, secondary, accent, main_bg, ...).
ThemeData buildTheme(Brightness brightness, {Map<String, String>? palette}) {
  final dark = brightness == Brightness.dark;
  final colors = palette ?? const <String, String>{};

  final primary = _hex(colors['primary'], brandSeed);
  final scheme = ColorScheme.fromSeed(seedColor: primary, brightness: brightness).copyWith(
    primary: primary,
    secondary: _hex(colors['secondary'], dark ? const Color(0xFFE6B45A) : const Color(0xFFC9932F)),
    tertiary: _hex(colors['accent'], dark ? const Color(0xFFE6B45A) : const Color(0xFFE6B45A)),
    error: _hex(colors['danger'], dark ? const Color(0xFFF07A6A) : const Color(0xFFC0392B)),
  );

  final background = _hex(colors['main_bg'], dark ? const Color(0xFF080C17) : const Color(0xFFF3F1ED));
  final card = _hex(colors['card_bg'], dark ? const Color(0xFF0F1526) : Colors.white);
  final header = _hex(colors['header_bg'], dark ? const Color(0xFF0F1526) : Colors.white);
  final border = _hex(colors['border'], dark ? const Color(0xFF24382E) : const Color(0xFFE3D6C2));

  return ThemeData(
    useMaterial3: true,
    colorScheme: scheme,
    scaffoldBackgroundColor: background,
    appBarTheme: AppBarTheme(
      backgroundColor: header,
      foregroundColor: scheme.onSurface,
      elevation: 0,
      centerTitle: false,
    ),
    navigationBarTheme: NavigationBarThemeData(
      backgroundColor: header,
      indicatorColor: scheme.primaryContainer,
    ),
    cardTheme: CardThemeData(color: card),
    inputDecorationTheme: InputDecorationTheme(
      border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
      filled: true,
      fillColor: card,
    ),
    dividerTheme: DividerThemeData(color: border),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        backgroundColor: _hex(colors['button_bg'], primary),
        foregroundColor: _hex(colors['button_text'], scheme.onPrimary),
        minimumSize: const Size.fromHeight(48),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
      ),
    ),
    snackBarTheme: SnackBarThemeData(
      behavior: SnackBarBehavior.floating,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
    ),
  );
}

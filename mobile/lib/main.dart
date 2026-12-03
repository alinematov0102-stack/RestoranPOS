import 'package:cupertino_ui/cupertino_ui.dart';
import 'package:flutter_localizations/flutter_localizations.dart' show GlobalWidgetsLocalizations;
import 'package:material_ui/material_ui.dart';

import 'app_state.dart';
import 'screens/home_shell.dart';
import 'screens/login_screen.dart';
import 'theme.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await AppState.instance.bootstrap();
  runApp(const RestoranApp());
}

class RestoranApp extends StatelessWidget {
  const RestoranApp({super.key});

  @override
  Widget build(BuildContext context) {
    final state = AppState.instance;
    return AnimatedBuilder(
      animation: state,
      builder: (context, _) {
        return MaterialApp(
          title: 'Restoran3D',
          debugShowCheckedModeBanner: false,
          theme: buildTheme(Brightness.light, palette: state.themePalettes['light']),
          darkTheme: buildTheme(Brightness.dark, palette: state.themePalettes['dark']),
          themeMode: state.themeMode,
          locale: Locale(state.lang),
          supportedLocales: const [Locale('uz'), Locale('ru'), Locale('en')],
          localizationsDelegates: const [
            GlobalMaterialLocalizations.delegate,
            GlobalWidgetsLocalizations.delegate,
            GlobalCupertinoLocalizations.delegate,
          ],
          home: state.isLoggedIn ? const HomeShell() : const LoginScreen(),
        );
      },
    );
  }
}

import 'package:material_ui/material_ui.dart';

import '../app_state.dart';
import '../config.dart';
import '../i18n.dart';

class ProfileScreen extends StatefulWidget {
  const ProfileScreen({super.key});

  @override
  State<ProfileScreen> createState() => _ProfileScreenState();
}

class _ProfileScreenState extends State<ProfileScreen> {
  final _state = AppState.instance;

  @override
  void initState() {
    super.initState();
    _state.loadNotifications();
  }

  Future<void> _logout() async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(_state.t('logout')),
        content: Text(_state.t('logoutConfirm')),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: Text(_state.t('close'))),
          FilledButton(onPressed: () => Navigator.pop(context, true), child: Text(_state.t('logout'))),
        ],
      ),
    );
    if (confirmed == true) {
      await _state.logout();
    }
  }

  @override
  Widget build(BuildContext context) {
    // AppState is a ChangeNotifier: without this the screen keeps the snapshot
    // it had when it was first built and never shows new notifications.
    return ListenableBuilder(
      listenable: _state,
      builder: (context, _) => _buildBody(context),
    );
  }

  Widget _buildBody(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final user = _state.user;
    if (user == null) return const SizedBox.shrink();
    final notifications = [
      for (final item in _state.notifications) item.title(_state.lang),
      for (final item in _state.serverNotifications) (item['title'] ?? '').toString(),
    ];

    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 16, 16, 32),
      children: [
        Card(
          elevation: 0,
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Row(
              children: [
                CircleAvatar(
                  radius: 28,
                  backgroundColor: scheme.primaryContainer,
                  child: Text(
                    user.displayName.isEmpty ? '?' : user.displayName.substring(0, 1).toUpperCase(),
                    style: TextStyle(
                      color: scheme.onPrimaryContainer,
                      fontWeight: FontWeight.w700,
                      fontSize: 20,
                    ),
                  ),
                ),
                const SizedBox(width: 14),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(user.displayName, style: Theme.of(context).textTheme.titleMedium),
                      const SizedBox(height: 2),
                      Text('@${user.username}', style: TextStyle(color: scheme.onSurfaceVariant)),
                      const SizedBox(height: 6),
                      Chip(
                        label: Text(_state.roleLabel),
                        visualDensity: VisualDensity.compact,
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 16),
        Text(_state.t('language'), style: Theme.of(context).textTheme.titleSmall),
        const SizedBox(height: 8),
        SegmentedButton<String>(
          segments: [
            for (final code in L.languages)
              ButtonSegment(value: code, label: Text(code.toUpperCase())),
          ],
          selected: {_state.lang},
          onSelectionChanged: (values) => _state.setLang(values.first),
        ),
        const SizedBox(height: 8),
        Card(
          elevation: 0,
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
          child: Column(
            children: [
              SwitchListTile.adaptive(
                value: _state.isDark,
                onChanged: (value) => _state.setTheme(value ? ThemeMode.dark : ThemeMode.light),
                secondary: Icon(_state.isDark ? Icons.dark_mode : Icons.light_mode),
                title: Text(_state.t('darkMode')),
              ),
              const Divider(height: 1),
              ListTile(
                leading: const Icon(Icons.dns_outlined),
                title: Text(_state.t('server')),
                subtitle: const Text(AppConfig.apiBase),
              ),
              ListTile(
                leading: const Icon(Icons.info_outline),
                title: Text(_state.t('version')),
                subtitle: const Text(AppConfig.appVersion),
              ),
            ],
          ),
        ),
        const SizedBox(height: 16),
        Text(_state.t('notifications'), style: Theme.of(context).textTheme.titleSmall),
        const SizedBox(height: 6),
        if (notifications.isEmpty)
          Card(
            elevation: 0,
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
            child: ListTile(
              leading: const Icon(Icons.notifications_none),
              title: Text(_state.t('noNotifications')),
            ),
          ),
        if (notifications.isNotEmpty)
          ...[
            for (final title in notifications.take(8))
              Card(
                elevation: 0,
                shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
                child: ListTile(
                  leading: const Icon(Icons.notifications_active_outlined),
                  title: Text(title.isEmpty ? _state.t('notifications') : title),
                ),
              ),
          ],
        const SizedBox(height: 20),
        OutlinedButton.icon(
          onPressed: _logout,
          icon: const Icon(Icons.logout),
          label: Text(_state.t('logout')),
          style: OutlinedButton.styleFrom(
            foregroundColor: scheme.error,
            minimumSize: const Size.fromHeight(48),
          ),
        ),
      ],
    );
  }
}

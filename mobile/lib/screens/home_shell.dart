import 'package:material_ui/material_ui.dart';

import '../app_state.dart';
import '../widgets/common.dart';
import 'kitchen_screen.dart';
import 'orders_screen.dart';
import 'pos_screen.dart';
import 'profile_screen.dart';

class HomeShell extends StatefulWidget {
  const HomeShell({super.key});

  @override
  State<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends State<HomeShell> {
  final _state = AppState.instance;
  int _index = 0;
  int _seenTick = 0;
  bool _wasOnline = false;

  @override
  void initState() {
    super.initState();
    _seenTick = _state.eventTick;
    _wasOnline = _state.online;
    _state.addListener(_onStateChanged);
    _state.loadNotifications();
  }

  @override
  void dispose() {
    _state.removeListener(_onStateChanged);
    super.dispose();
  }

  void _onStateChanged() {
    if (!mounted) return;
    if (_state.eventTick != _seenTick) {
      _seenTick = _state.eventTick;
      final event = _state.lastEvent;
      if (event != null && event['event'] == 'order.created') {
        final payload = event['payload'];
        final number = payload is Map ? (payload['number'] ?? '').toString() : '';
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text('${_state.t('newOrder')} $number'),
            duration: const Duration(seconds: 4),
          ),
        );
      }
    }
    if (_state.online != _wasOnline) {
      _wasOnline = _state.online;
      if (!_state.online) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(_state.t('connectionLost')),
            duration: const Duration(seconds: 3),
          ),
        );
      }
    }
  }

  List<_HomeTab> _tabs() {
    return [
      _HomeTab('orders', Icons.receipt_long_outlined, Icons.receipt_long, const OrdersScreen()),
      if (_state.hasModule('pos'))
        _HomeTab('pos', Icons.point_of_sale_outlined, Icons.point_of_sale, const PosScreen()),
      if (_state.hasModule('kitchen'))
        _HomeTab('kitchen', Icons.soup_kitchen_outlined, Icons.soup_kitchen, const KitchenScreen()),
      _HomeTab('profile', Icons.person_outline, Icons.person, const ProfileScreen()),
    ];
  }

  void _showNotifications() {
    showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      builder: (context) {
        final local = _state.notifications;
        final server = _state.serverNotifications;
        if (local.isEmpty && server.isEmpty) {
          return SizedBox(height: 260, child: EmptyState(icon: Icons.notifications_none, title: _state.t('noNotifications')));
        }
        return SafeArea(
          child: ListView(
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 4, 20, 8),
                child: Text(_state.t('notifications'), style: Theme.of(context).textTheme.titleMedium),
              ),
              for (final item in local)
                ListTile(
                  leading: const Icon(Icons.receipt_long),
                  title: Text(item.title(_state.lang)),
                  subtitle: Text(clock(item.createdAt)),
                ),
              for (final item in server)
                ListTile(
                  leading: Icon(item['is_read'] == true ? Icons.notifications_none : Icons.notifications_active),
                  title: Text((item['title'] ?? '').toString()),
                  subtitle: Text((item['body'] ?? '').toString()),
                ),
            ],
          ),
        );
      },
    );
  }

  @override
  Widget build(BuildContext context) {
    final tabs = _tabs();
    final index = _index.clamp(0, tabs.length - 1);
    final scheme = Theme.of(context).colorScheme;
    final unread = _state.notifications.length;

    return Scaffold(
      appBar: AppBar(
        title: Text(tabs[index].titleKey == 'appName' ? _state.t('appName') : _state.t(tabs[index].titleKey)),
        actions: [
          Tooltip(
            message: _state.online ? _state.t('online') : _state.t('offline'),
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 6),
              child: Icon(
                _state.online ? Icons.wifi : Icons.wifi_off,
                size: 18,
                color: _state.online ? const Color(0xFF059669) : scheme.error,
              ),
            ),
          ),
          IconButton(
            onPressed: () => _state.toggleTheme(),
            tooltip: _state.t('theme'),
            icon: Icon(_state.isDark ? Icons.light_mode_outlined : Icons.dark_mode_outlined),
          ),
          Stack(
            alignment: Alignment.center,
            children: [
              IconButton(
                onPressed: _showNotifications,
                tooltip: _state.t('notifications'),
                icon: const Icon(Icons.notifications_outlined),
              ),
              if (unread > 0)
                Positioned(
                  right: 6,
                  top: 6,
                  child: Container(
                    padding: const EdgeInsets.symmetric(horizontal: 5, vertical: 1),
                    decoration: BoxDecoration(color: scheme.error, borderRadius: BorderRadius.circular(10)),
                    child: Text(
                      unread > 9 ? '9+' : '$unread',
                      style: TextStyle(color: scheme.onError, fontSize: 10, fontWeight: FontWeight.w700),
                    ),
                  ),
                ),
            ],
          ),
          const SizedBox(width: 6),
        ],
      ),
      body: IndexedStack(index: index, children: tabs.map((tab) => tab.screen).toList()),
      bottomNavigationBar: NavigationBar(
        selectedIndex: index,
        onDestinationSelected: (value) => setState(() => _index = value),
        destinations: [
          for (final tab in tabs)
            NavigationDestination(
              icon: Icon(tab.icon),
              selectedIcon: Icon(tab.selectedIcon),
              label: _state.t(tab.titleKey),
            ),
        ],
      ),
    );
  }
}

class _HomeTab {
  _HomeTab(this.titleKey, this.icon, this.selectedIcon, this.screen);

  final String titleKey;
  final IconData icon;
  final IconData selectedIcon;
  final Widget screen;
}

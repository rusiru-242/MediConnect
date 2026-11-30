// The welcome and login screens must fit in every supported language. The Tamil "Are you a doctor? / Register as a
// Doctor" line overflowed by 33 px on a phone, because two texts sat in a Row that could not wrap.
import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mediconnect/core/theme/app_theme.dart';
import 'package:mediconnect/l10n/app_localizations.dart';
import 'package:mediconnect/providers/auth_provider.dart';
import 'package:mediconnect/providers/locale_provider.dart';
import 'package:mediconnect/screens/auth/login_screen.dart';
import 'package:mediconnect/screens/welcome_screen.dart';
import 'package:provider/provider.dart';

import 'doctor_discovery_availability_test.dart' show MockAuthApiService;

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  setUp(() => FlutterSecureStorage.setMockInitialValues({}));

  final screens = <String, (Widget, Key)>{
    'welcome': (const WelcomeScreen(), const Key('welcome_doctor_register_link')),
    'login': (const LoginScreen(), const Key('login_doctor_register_link')),
  };

  for (final MapEntry(key: name, value: (screen, linkKey)) in screens.entries) {
    for (final language in ['en', 'si', 'ta']) {
      for (final width in [320.0, 360.0, 412.0]) {
        for (final scale in [1.0, 1.3]) {
          testWidgets('$name fits: $language, ${width.toInt()} dp, text $scale', (tester) async {
            tester.view.physicalSize = Size(width * 3, 800 * 3);
            tester.view.devicePixelRatio = 3;
            addTearDown(tester.view.reset);

            await tester.pumpWidget(MultiProvider(
              providers: [
                ChangeNotifierProvider(create: (_) => AuthProvider(authApiService: MockAuthApiService())),
                ChangeNotifierProvider(create: (_) => LocaleProvider()),
              ],
              child: MaterialApp(
                theme: AppTheme.lightTheme,
                locale: Locale(language),
                localizationsDelegates: AppLocalizations.localizationsDelegates,
                supportedLocales: AppLocalizations.supportedLocales,
                builder: (context, child) => MediaQuery(
                  data: MediaQuery.of(context).copyWith(textScaler: TextScaler.linear(scale)),
                  child: child!,
                ),
                home: screen,
              ),
            ));
            await tester.pump(const Duration(milliseconds: 300));

            expect(tester.takeException(), isNull); // a RenderFlex overflow is reported here
            final link = tester.getRect(find.byKey(linkKey));
            expect(link.left, greaterThanOrEqualTo(0));
            expect(link.right, lessThanOrEqualTo(width));
          });
        }
      }
    }
  }
}

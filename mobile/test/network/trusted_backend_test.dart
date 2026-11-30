// Release builds must talk only to the HTTPS address compiled in with API_BASE_URL, and must send nothing without one.
// Before this, a release build also probed an unregistered domain and used it when the real backend answered slowly.
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:mediconnect/core/constants/api_constants.dart';
import 'package:mediconnect/core/storage/secure_storage_service.dart';
import 'package:mediconnect/main.dart';
import 'package:mediconnect/providers/auth_provider.dart';
import 'package:mediconnect/screens/auth/login_screen.dart';
import 'package:mediconnect/screens/welcome_screen.dart';
import 'package:mediconnect/widgets/server_settings_sheet.dart';
import 'package:provider/provider.dart';

import '../screens/doctor_discovery_availability_test.dart' show MockAuthApiService;

class _SavedUrlStorage extends Fake implements SecureStorageService {
  int reads = 0;
  bool cleared = false;

  @override
  Future<String?> getServerUrl() async {
    reads++;
    return 'https://attacker.example.org';
  }

  @override
  Future<void> clearServerUrl() async => cleared = true;
}

void main() {
  const trusted = 'https://mediconnect-demo.onrender.com';

  setUp(ApiConstants.resetToDefault);
  tearDown(() {
    ApiConstants.debugLockServer = false;
    ApiConstants.debugConfiguredUrl = null;
    ApiConstants.resetToDefault();
  });

  void lock(String url) {
    ApiConstants.debugConfiguredUrl = url;
    ApiConstants.debugLockServer = true;
  }

  test('only HTTPS addresses with a public host name are trusted', () {
    for (final ok in [trusted, '$trusted/', '$trusted/api', '$trusted/api/', '$trusted:443']) {
      expect(ApiConstants.trustedHostFrom(ok), trusted, reason: ok);
    }
    for (final bad in [
      '', '   ', 'not a url', 'mediconnect-demo.onrender.com', 'http://mediconnect-demo.onrender.com',
      'ftp://mediconnect-demo.onrender.com', 'https://', 'https://localhost', 'https://127.0.0.1', 'https://10.0.2.2:8001',
      'https://192.168.1.5', 'https://[::1]', 'https://user:pass@mediconnect-demo.onrender.com',
      'https://mediconnect-demo.onrender.com:8443', 'https://mediconnect-demo.onrender.com/other',
      'https://mediconnect-demo.onrender.com?x=1', 'https://mediconnect-demo.onrender.com#x', 'https://server.local',
      'https://backend-not-configured.invalid',
    ]) {
      expect(ApiConstants.trustedHostFrom(bad), isNull, reason: bad);
    }
  });

  test('a locked build ignores saved, manual and detected addresses', () async {
    ApiConstants.setBaseUrl('https://attacker.example.org'); // set before the lock
    lock(trusted);
    final storage = _SavedUrlStorage();
    var requests = 0;
    final client = MockClient((_) async {
      requests++;
      return http.Response('{}', 200);
    });

    await ApiConstants.initialize(storageService: storage, client: client);
    ApiConstants.setBaseUrl('https://attacker.example.org');
    ApiConstants.baseUrl = 'https://attacker.example.org/api';
    final detected = await ApiConstants.autoDetectBaseUrl(storageService: storage, client: client, force: true);

    expect(detected, '$trusted/api');
    expect(ApiConstants.hostBaseUrl, trusted);
    expect(ApiConstants.candidateHostUrls, [trusted]);
    expect(requests, 0, reason: 'no host may be probed');
    expect(storage.reads, 0);
    expect(storage.cleared, isTrue);
    expect(ApiConstants.isBackendConfigured, isTrue);
  });

  test('a locked build without a trusted address fails closed', () async {
    for (final url in ['', 'http://10.0.2.2:8001']) {
      lock(url);
      final client = MockClient((_) async => fail('nothing may be requested'));
      await ApiConstants.initialize(storageService: _SavedUrlStorage(), client: client);
      expect(ApiConstants.isBackendConfigured, isFalse);
      expect(ApiConstants.candidateHostUrls, isEmpty);
      expect(await ApiConstants.autoDetectBaseUrl(client: client, force: true), isNull);
      expect(Uri.parse(ApiConstants.baseUrl).host, endsWith('.invalid'));
    }
  });

  test('debug builds keep their local development behaviour', () {
    expect(ApiConstants.isServerLocked, isFalse);
    ApiConstants.setBaseUrl('http://10.0.2.2:8001');
    expect(ApiConstants.hostBaseUrl, 'http://10.0.2.2:8001');
    expect(ApiConstants.isBackendConfigured, isTrue);
  });

  testWidgets('the not-configured screen explains the problem', (tester) async {
    await tester.pumpWidget(const BackendNotConfiguredApp());
    expect(find.byKey(const Key('backend_not_configured')), findsOneWidget);
  });

  for (final locked in [true, false]) {
    testWidgets('server settings are ${locked ? 'hidden and blocked' : 'available'} when locked is $locked', (tester) async {
      if (locked) lock(trusted);
      for (final screen in const <Widget>[WelcomeScreen(), LoginScreen()]) {
        await tester.pumpWidget(ChangeNotifierProvider(
          create: (_) => AuthProvider(authApiService: MockAuthApiService()),
          child: MaterialApp(key: UniqueKey(), home: screen),
        ));
        await tester.pump();
        expect(find.byIcon(Icons.dns_rounded), locked ? findsNothing : findsOneWidget);
      }
      if (locked) {
        ServerSettingsSheet.show(tester.element(find.byType(LoginScreen)));
        await tester.pumpAndSettle();
        expect(find.byType(ServerSettingsSheet), findsNothing);
      }
    });
  }

  test('every server settings button is guarded and no unregistered fallback remains', () {
    for (final file in Directory('lib').listSync(recursive: true).whereType<File>().where((f) => f.path.endsWith('.dart'))) {
      final lines = file.readAsLinesSync();
      expect(lines.any((l) => l.contains('api.mediconnect.lk')), isFalse, reason: file.path);
      for (var i = 0; i < lines.length; i++) {
        if (!lines[i].contains('Icons.dns_rounded') || file.path.contains('server_settings_sheet')) continue;
        final before = lines.sublist(i < 12 ? 0 : i - 12, i).join('\n');
        expect(before, contains('if (!ApiConstants.isServerLocked)'), reason: '${file.path}:${i + 1}');
      }
    }
  });

  test('cleartext HTTP is allowed only by the debug build', () {
    final release = File('android/app/src/main/res/xml/network_security_config.xml').readAsStringSync();
    final debug = File('android/app/src/debug/res/xml/network_security_config.xml').readAsStringSync();
    expect(release, isNot(contains('cleartextTrafficPermitted="true"')));
    expect(release, contains('cleartextTrafficPermitted="false"'));
    expect(debug, contains('10.0.2.2'));
  });
}

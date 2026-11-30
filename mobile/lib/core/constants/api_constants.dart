import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;

import '../storage/secure_storage_service.dart';

/// Centralized API configuration for MediConnect.
class ApiConstants {
  ApiConstants._();

  /// Optional compile-time environment override via --dart-define=API_BASE_URL=...
  ///
  /// Examples:
  /// - Physical Android device with ADB reverse:
  ///   --dart-define=API_BASE_URL=http://127.0.0.1:8000
  /// - Android Emulator:
  ///   --dart-define=API_BASE_URL=http://10.0.2.2:8000
  /// - Custom network IP:
  ///   --dart-define=API_BASE_URL=http://192.168.248.238:8000
  static const String _envBaseUrl = String.fromEnvironment('API_BASE_URL');

  static String? _activeHostBaseUrl;
  static Completer<String?>? _activeDetectCompleter;

  /// Cleans any trailing slash or '/api' suffix to get the raw host URL.
  static String cleanHostUrl(String url) {
    var cleaned = url.trim();
    if (cleaned.endsWith('/')) {
      cleaned = cleaned.substring(0, cleaned.length - 1);
    }
    if (cleaned.endsWith('/api')) {
      cleaned = cleaned.substring(0, cleaned.length - 4);
    }
    if (cleaned.endsWith('/')) {
      cleaned = cleaned.substring(0, cleaned.length - 1);
    }
    return cleaned;
  }

  /// Reserved name (RFC 2606) that can never resolve, so a locked build without a trusted address cannot send anything.
  static const String unconfiguredHostUrl = 'https://backend-not-configured.invalid';

  /// Test hooks. They are ignored outside debug builds and cannot unlock a release build.
  @visibleForTesting
  static bool debugLockServer = false;
  @visibleForTesting
  static String? debugConfiguredUrl;

  /// Release and profile builds use only the trusted address compiled in with API_BASE_URL. Saved addresses,
  /// auto-detection and the server settings sheet work only in debug builds.
  static bool get isServerLocked => !kDebugMode || debugLockServer;

  static String get _configuredUrl =>
      kDebugMode ? (debugConfiguredUrl ?? _envBaseUrl) : _envBaseUrl;

  /// Returns the origin when [raw] is an HTTPS address with a public host name, otherwise null.
  static String? trustedHostFrom(String raw) {
    final uri = Uri.tryParse(cleanHostUrl(raw));
    if (uri == null || uri.scheme != 'https' || uri.userInfo.isNotEmpty) return null;
    if (uri.hasQuery || uri.hasFragment || (uri.path.isNotEmpty && uri.path != '/')) return null;
    if (uri.hasPort && uri.port != 443) return null;
    final host = uri.host.toLowerCase();
    // At least two labels, and a last label with letters only: this refuses localhost and every IP address.
    final valid = RegExp(r'^([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}$').hasMatch(host);
    const unsafeEndings = ['.invalid', '.local', '.localhost', '.internal', '.test', '.example'];
    if (!valid || unsafeEndings.any(host.endsWith)) return null;
    return 'https://$host';
  }

  /// False when a locked build has no trusted address; the app then shows a message instead of starting.
  static bool get isBackendConfigured =>
      !isServerLocked || trustedHostFrom(_configuredUrl) != null;

  /// Centralized backend default host URL without trailing slash or '/api' prefix.
  static String get defaultHostBaseUrl {
    if (isServerLocked) {
      return trustedHostFrom(_configuredUrl) ?? unconfiguredHostUrl;
    }
    if (_configuredUrl.isNotEmpty) {
      return cleanHostUrl(_configuredUrl);
    }
    // 127.0.0.1 works on Android with `adb reverse tcp:8000 tcp:8000`
    return 'http://127.0.0.1:8000';
  }

  /// Active backend host URL. A locked build never uses a runtime override.
  static String get hostBaseUrl =>
      isServerLocked ? defaultHostBaseUrl : (_activeHostBaseUrl ?? defaultHostBaseUrl);

  /// Default API base URL ending with '/api'.
  static String get defaultBaseUrl => '$defaultHostBaseUrl/api';

  /// Active API base URL ending with '/api'.
  static String get baseUrl => '$hostBaseUrl/api';

  /// Setter allowing runtime override.
  static set baseUrl(String value) {
    setBaseUrl(value);
  }

  /// Explicitly updates active base URL.
  static void setBaseUrl(String value) {
    if (isServerLocked) return;
    _activeHostBaseUrl = cleanHostUrl(value);
  }

  /// Resets active base URL back to default.
  static void resetToDefault() {
    _activeHostBaseUrl = null;
  }

  /// Candidate host URLs to probe for connectivity.
  static List<String> get candidateHostUrls {
    if (isServerLocked) {
      final trusted = trustedHostFrom(_configuredUrl);
      return trusted == null ? <String>[] : <String>[trusted];
    }
    final list = <String>[];
    if (_configuredUrl.isNotEmpty) {
      list.add(cleanHostUrl(_configuredUrl));
    }
    if (kIsWeb) {
      list.add('http://127.0.0.1:8000');
    } else if (defaultTargetPlatform == TargetPlatform.android) {
      // 1. Physical phone over USB with ADB reverse
      list.add('http://127.0.0.1:8000');
      // 2. Android Emulator loopback
      list.add('http://10.0.2.2:8000');
      // 3. Local Wi-Fi / Hotspot LAN IP of host machine
      list.add('http://192.168.59.74:8000');
      list.add('http://192.168.248.238:8000');
    } else {
      list.add('http://127.0.0.1:8000');
    }
    return list;
  }

  /// Discovers and configures the active backend host on startup.
  static Future<void> initialize({
    SecureStorageService? storageService,
    http.Client? client,
  }) async {
    final storage = storageService ?? SecureStorageService();
    if (isServerLocked) {
      // Forget an address saved by an earlier debug build; it is never read here.
      try {
        await storage.clearServerUrl();
      } catch (_) {}
      return;
    }
    try {
      final savedUrl = await storage.getServerUrl();
      if (savedUrl != null && savedUrl.trim().isNotEmpty) {
        setBaseUrl(savedUrl.trim());
        if (kDebugMode) {
          debugPrint('[ApiConfig] Using saved server URL: $baseUrl');
        }
        return;
      }
    } catch (_) {}

    // Auto-probe candidate URLs concurrently
    await autoDetectBaseUrl(storageService: storage, client: client);
  }

  /// Concurrently probes candidate endpoints to auto-detect which host is reachable.
  /// - If [force] is false and a custom server URL is already saved, the saved URL is respected.
  /// - Deduplicates overlapping concurrent scans to prevent redundant network traffic.
  /// - Probes only the anonymous /health endpoint without transmitting any patient data or tokens.
  static Future<String?> autoDetectBaseUrl({
    SecureStorageService? storageService,
    http.Client? client,
    bool force = false,
  }) async {
    // A locked build never probes other hosts.
    if (isServerLocked) return isBackendConfigured ? baseUrl : null;

    // If an auto-detection is already in progress, await its result rather than launching a duplicate scan
    if (_activeDetectCompleter != null) {
      return _activeDetectCompleter!.future;
    }

    final completer = Completer<String?>();
    _activeDetectCompleter = completer;

    try {
      final storage = storageService ?? SecureStorageService();
      String? savedUrl;
      try {
        savedUrl = await storage.getServerUrl();
      } catch (_) {}

      // If user manually saved a server URL and not forced, respect it without overriding
      if (!force && savedUrl != null && savedUrl.trim().isNotEmpty) {
        setBaseUrl(savedUrl.trim());
        completer.complete(baseUrl);
        return baseUrl;
      }

      final httpClient = client ?? http.Client();
      final candidates = <String>[];
      if (savedUrl != null && savedUrl.trim().isNotEmpty) {
        candidates.add(cleanHostUrl(savedUrl));
      }
      for (final h in candidateHostUrls) {
        if (!candidates.contains(h)) {
          candidates.add(h);
        }
      }

      final futures = candidates.map((host) async {
        try {
          final uri = Uri.parse('$host/health');
          // Anonymous GET check only - no auth headers, cookies, or sensitive data
          final response = await httpClient
              .get(uri)
              .timeout(const Duration(milliseconds: 1500));
          if (response.statusCode == 200) {
            return host;
          }
        } catch (_) {}
        return null;
      });

      final results = await Future.wait(futures);
      final workingHost = results.firstWhere(
        (h) => h != null,
        orElse: () => null,
      );
      if (workingHost != null) {
        setBaseUrl(workingHost);
        if (kDebugMode) {
          debugPrint('[ApiConfig] Auto-detected reachable backend: $baseUrl');
        }
        completer.complete(baseUrl);
        return baseUrl;
      }
      completer.complete(null);
      return null;
    } catch (e) {
      if (kDebugMode) {
        debugPrint('[ApiConfig] Auto-detection completed without match: $e');
      }
      completer.complete(null);
      return null;
    } finally {
      _activeDetectCompleter = null;
    }
  }

  // Request timeout duration
  static const Duration timeoutDuration = Duration(seconds: 15);
  /// Image uploads include server-side Vision analysis, which can take longer than a JSON call.
  static const Duration uploadTimeoutDuration = Duration(seconds: 60);

  // Authentication endpoints
  static const String loginEndpoint = '/auth/login';
  static const String registerEndpoint = '/auth/register';
  static const String verifyEmailEndpoint = '/auth/verify-email';
  static const String resendVerificationEndpoint = '/auth/resend-verification';
  static const String forgotPasswordEndpoint = '/auth/forgot-password';
  static const String verifyResetOtpEndpoint = '/auth/verify-reset-otp';
  static const String resetPasswordEndpoint = '/auth/reset-password';
  static const String refreshEndpoint = '/auth/refresh';
  static const String logoutEndpoint = '/auth/logout';
  static const String meEndpoint = '/auth/me';
  static const String googleAuthEndpoint = '/auth/google';
  static const String registerDoctorEndpoint = '/auth/register-doctor';

  // Doctor endpoints
  static const String doctorApplicationStatusEndpoint =
      '/doctors/me/application-status';
  static const String doctorsEndpoint = '/doctors';
  static String doctorDetailEndpoint(String id) => '/doctors/$id';
  static String doctorSlotsEndpoint(String id) => '/doctors/$id/availability';
  static const String doctorMyAvailabilityEndpoint = '/doctors/me/availability';
  static String doctorAvailabilityDetailEndpoint(String id) =>
      '/doctors/me/availability/$id';
  static const String doctorWeeklyScheduleEndpoint = '/doctors/me/weekly-schedule';
  static const String doctorLeaveEndpoint = '/doctors/me/leave';
  static String doctorLeaveDetailEndpoint(String id) => '/doctors/me/leave/$id';
  static const String doctorBlockedTimeEndpoint = '/doctors/me/blocked-time';
  static String doctorBlockedTimeDetailEndpoint(String id) =>
      '/doctors/me/blocked-time/$id';
  static const String doctorCalendarOverviewEndpoint =
      '/doctors/me/calendar-overview';

  // AI Recommendation endpoints
  static const String aiDoctorRecommendationsEndpoint =
      '/ai/doctor-recommendations';

  // AI Booking Assistant endpoints (Phase 19)
  static const String aiBookingSessionsEndpoint = '/ai/booking/sessions';
  static String aiBookingSessionDetailEndpoint(String sessionId) =>
      '/ai/booking/sessions/$sessionId';
  static String aiBookingSessionMessagesEndpoint(String sessionId) =>
      '/ai/booking/sessions/$sessionId/messages';
  static String aiBookingSessionSelectDoctorEndpoint(String sessionId) =>
      '/ai/booking/sessions/$sessionId/select-doctor';
  static String aiBookingSessionSelectSlotEndpoint(String sessionId) =>
      '/ai/booking/sessions/$sessionId/select-slot';
  static String aiBookingSessionConfirmEndpoint(String sessionId) =>
      '/ai/booking/sessions/$sessionId/confirm';
  static String aiBookingSessionCancelEndpoint(String sessionId) =>
      '/ai/booking/sessions/$sessionId/cancel';
  static String aiBookingSessionPaymentStatusEndpoint(String sessionId) =>
      '/ai/booking/sessions/$sessionId/payment-status';
  static const String aiBookingUploadImageEndpoint = '/ai/booking/upload-image';
  static String aiBookingSessionImageEndpoint(String sessionId) =>
      '/ai/booking/sessions/$sessionId/image';

  // AI Health Chatbot endpoints (Phase 20)
  static const String aiHealthChatSessionsEndpoint = '/ai/health-chat/sessions';
  static String aiHealthChatSessionDetailEndpoint(String sessionId) =>
      '/ai/health-chat/sessions/$sessionId';
  static String aiHealthChatSessionMessagesEndpoint(String sessionId) =>
      '/ai/health-chat/sessions/$sessionId/messages';

  // Medical Records & Prescriptions endpoints (Phase 21)
  static const String medicalRecordsEndpoint = '/medical-records';
  static const String myMedicalRecordsEndpoint = '/medical-records/me';
  static String medicalRecordDetailEndpoint(String recordId) =>
      '/medical-records/$recordId';

  static const String prescriptionsEndpoint = '/prescriptions';
  static const String myPrescriptionsEndpoint = '/prescriptions/me';
  static String prescriptionDetailEndpoint(String prescriptionId) =>
      '/prescriptions/$prescriptionId';
  static String prescriptionPdfEndpoint(String prescriptionId) =>
      '/prescriptions/$prescriptionId/pdf';

  // Medication Reminder endpoints (Phase 22)
  static const String medicationRemindersEndpoint = '/medication-reminders';
  static const String todayMedicationScheduleEndpoint =
      '/medication-reminders/today';
  static const String medicationRemindersHistoryEndpoint =
      '/medication-reminders/history';
  static const String medicationRemindersAdherenceEndpoint =
      '/medication-reminders/adherence';
  static String medicationReminderDetailEndpoint(String id) =>
      '/medication-reminders/$id';
  static String medicationReminderEventsEndpoint(String id) =>
      '/medication-reminders/$id/events';

  // Doctor Reviews & Ratings endpoints (Phase 23)
  static const String reviewsEndpoint = '/reviews';
  static const String myReviewsEndpoint = '/reviews/me';
  static String doctorReviewsEndpoint(String doctorId) =>
      '/doctors/$doctorId/reviews';
  static String doctorRatingSummaryEndpoint(String doctorId) =>
      '/doctors/$doctorId/rating-summary';
  static String reviewDetailEndpoint(String reviewId) => '/reviews/$reviewId';
  static String reportReviewEndpoint(String reviewId) =>
      '/reviews/$reviewId/report';
  static const String adminReportedReviewsEndpoint = '/admin/reviews/reported';
  static String moderateReviewEndpoint(String reviewId) =>
      '/reviews/$reviewId/moderate';

  // Admin endpoints
  static const String adminDoctorApplicationsEndpoint =
      '/admin/doctors/applications';
  static String adminDoctorApplicationDetailEndpoint(String id) =>
      '/admin/doctors/applications/$id';
  static String adminDoctorDocumentEndpoint(String id, String docKey) =>
      '/admin/doctors/applications/$id/documents/$docKey';
  static String adminDoctorApproveEndpoint(String id) =>
      '/admin/doctors/$id/approve';
  static String adminDoctorRejectEndpoint(String id) =>
      '/admin/doctors/$id/reject';

  // Admin Health Content endpoints
  static const String adminHealthContentEndpoint = '/admin/content';
  static String adminHealthContentDetailEndpoint(String id) =>
      '/admin/content/$id';
  static String adminHealthContentPublishEndpoint(String id) =>
      '/admin/content/$id/publish';
  static String adminHealthContentArchiveEndpoint(String id) =>
      '/admin/content/$id/archive';

  // Admin Analytics endpoints
  static const String adminAnalyticsOverviewEndpoint =
      '/admin/analytics/overview';
  static const String adminAnalyticsAppointmentsEndpoint =
      '/admin/analytics/appointments';
  static const String adminAnalyticsPaymentsEndpoint =
      '/admin/analytics/payments';
  static const String adminAnalyticsDoctorsEndpoint =
      '/admin/analytics/doctors';
  static const String adminAnalyticsContentEndpoint =
      '/admin/analytics/content';

  // Public & Patient Health Content endpoints
  static const String healthContentEndpoint = '/content';
  static const String healthContentCategoriesEndpoint = '/content/categories';
  static const String healthContentBookmarksEndpoint = '/content/bookmarks';
  static String healthContentDetailEndpoint(String id) => '/content/$id';
  static String healthContentBookmarkToggleEndpoint(String id) =>
      '/content/bookmarks/$id';

  // Appointment endpoints
  static const String appointmentsEndpoint = '/appointments';
  static const String myAppointmentsEndpoint = '/appointments/me';
  static String appointmentDetailEndpoint(String id) => '/appointments/$id';
  static String cancelAppointmentEndpoint(String id) =>
      '/appointments/$id/cancel';
  static String releaseHoldEndpoint(String id) => '/appointments/$id/release-hold';
  static String cancellationPreviewEndpoint(String id) =>
      '/appointments/$id/cancellation-preview';

  // Doctor Appointment endpoints
  static const String doctorMyAppointmentsEndpoint = '/doctors/me/appointments';
  static String doctorConfirmAppointmentEndpoint(String id) =>
      '/doctors/me/appointments/$id/confirm';
  static String doctorCompleteAppointmentEndpoint(String id) =>
      '/doctors/me/appointments/$id/complete';
  static String doctorCancelAppointmentEndpoint(String id) =>
      '/doctors/me/appointments/$id/cancel';

  // Payment endpoints
  static const String createPaymentIntentEndpoint = '/payments/create-intent';
  static String paymentStatusEndpoint(String paymentId) =>
      '/payments/$paymentId/status';
  static const String paymentHistoryEndpoint = '/payments/me';

  // Notification endpoints
  static const String notificationsEndpoint = '/notifications';
  static const String unreadCountEndpoint = '/notifications/unread-count';
  static String readNotificationEndpoint(String id) =>
      '/notifications/$id/read';
  static const String readAllNotificationsEndpoint = '/notifications/read-all';
  static const String deviceTokensEndpoint = '/notifications/devices';

  // Care Plan endpoints (Phase 56)
  static const String carePlansEndpoint = '/care-plans';
  static const String carePlansDoctorEndpoint = '/care-plans/doctor';
  static const String carePlansPatientEndpoint = '/care-plans/patient';
  static String carePlanDetailEndpoint(String id) => '/care-plans/$id';
  static String carePlanCancelEndpoint(String id) => '/care-plans/$id/cancel';
  static String carePlanTaskStatusEndpoint(String planId, String taskId) =>
      '/care-plans/$planId/tasks/$taskId';
  static String carePlanLinkAppointmentEndpoint(String id) =>
      '/care-plans/$id/link-appointment';

  // Doctor Daily Schedule & Consultation endpoints (Phase 57)
  static const String doctorScheduleTodayEndpoint = '/doctor/schedule/today';
  static const String doctorScheduleEndpoint = '/doctor/schedule';
  static String doctorScheduleDateEndpoint(String date) =>
      '/doctor/schedule?date=$date';
  static String doctorScheduleSummaryEndpoint([String? date]) =>
      date != null ? '/doctor/schedule/summary?date=$date' : '/doctor/schedule/summary';
  static String doctorConsultationDetailEndpoint(String id) =>
      '/doctor/consultations/$id';
  static String doctorConsultationStartEndpoint(String id) =>
      '/doctor/consultations/$id/start';
  static String doctorConsultationCompleteEndpoint(String id) =>
      '/doctor/consultations/$id/complete';

  // Patient Healthcare Timeline & Visit History endpoints (Phase 58)
  static const String patientHealthcareTimelineEndpoint =
      '/patients/me/healthcare-timeline';
  static const String patientHealthcareTimelineSummaryEndpoint =
      '/patients/me/healthcare-timeline/summary';
  static String patientVisitDetailEndpoint(String appointmentId) =>
      '/patients/me/visits/$appointmentId';

  /// Stripe Publishable Key (safe for mobile client).
  /// Backend returns publishableKey in create-intent response, or can be passed via env.
  static const String defaultStripePublishableKey = String.fromEnvironment(
    'STRIPE_PUBLISHABLE_KEY',
    defaultValue: 'pk_test_51MockKeyForStripeInitializationMediConnect0001',
  );

  /// Google OAuth Web Client ID (audience for ID tokens verified by backend).
  static const String googleServerClientId =
      '80346479357-pe3nov35fcpamn13q49llh4hc4amc1lj.apps.googleusercontent.com';
}

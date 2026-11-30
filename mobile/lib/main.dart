import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_stripe/flutter_stripe.dart';
import 'package:provider/provider.dart';

import 'core/constants/api_constants.dart';
import 'core/theme/app_theme.dart';
import 'l10n/app_localizations.dart';
import 'providers/auth_provider.dart';
import 'providers/locale_provider.dart';
import 'providers/notification_provider.dart';
import 'providers/theme_provider.dart';
import 'screens/auth/admin_access_blocked_screen.dart';
import 'screens/auth/create_account_screen.dart';
import 'screens/auth/forgot_password_screen.dart';
import 'screens/auth/login_screen.dart';
import 'screens/doctor/add_availability_screen.dart';
import 'screens/doctor/consultation_details_screen.dart';
import 'screens/doctor/create_care_plan_screen.dart';
import 'screens/doctor/doctor_application_status_screen.dart';
import 'screens/doctor/doctor_appointment_detail_screen.dart';
import 'screens/doctor/doctor_appointments_screen.dart';
import 'screens/doctor/doctor_consultations_screen.dart';
import 'screens/doctor/doctor_home_screen.dart';
import 'screens/doctor/doctor_registration_screen.dart';
import 'screens/doctor/doctor_schedule_screen.dart';
import 'screens/doctor/doctor_workflow_screen.dart';
import 'screens/doctor/manage_availability_screen.dart';
import 'screens/notifications/notifications_screen.dart';
import 'screens/patient/care_agenda_screen.dart';
import 'screens/patient/ai_care_assistant_screen.dart';
import 'screens/patient/ai_doctor_recommendation_screen.dart';
import 'screens/patient/ai_health_assistant_screen.dart';
import 'screens/patient/appointment_detail_screen.dart';
import 'screens/patient/healthcare_timeline_screen.dart';
import 'screens/patient/medical_records_screen.dart';
import 'screens/patient/patient_medical_records_screen.dart';
import 'screens/patient/patient_health_tracking_screen.dart';
import 'screens/patient/prescription_renewals_screen.dart';
import 'screens/patient/support_screens.dart';
import 'screens/doctor/doctor_clinical_documentation_screen.dart';
import 'screens/doctor/doctor_prescription_renewal_queue_screen.dart';
import 'screens/patient/medication_reminders_screen.dart';
import 'screens/patient/patient_care_plans_screen.dart';
import 'screens/patient/patient_visit_detail_screen.dart';

import 'screens/patient/doctor_detail_screen.dart';
import 'screens/patient/find_doctor_screen.dart';
import 'screens/patient/health_wellness_screen.dart';
import 'screens/patient/my_appointments_screen.dart';
import 'screens/patient/my_reviews_screen.dart';
import 'screens/patient/patient_home_screen.dart';
import 'screens/patient/patient_profile_screen.dart';
import 'screens/patient/payment_history_screen.dart';
import 'screens/splash_screen.dart';
import 'screens/welcome_screen.dart';
import 'services/fcm_service.dart';
import 'services/local_notification_service.dart';
import 'utils/assistant_navigation.dart';

void main() async {
  WidgetsFlutterBinding.ensureInitialized();

  // Fail closed: without a trusted HTTPS address, start nothing that could send data.
  if (!ApiConstants.isBackendConfigured) {
    runApp(const BackendNotConfiguredApp());
    return;
  }

  // Initialize Stripe SDK on supported native mobile platforms only (Android / iOS).
  // MediConnect currently targets Android for Stripe testing.
  // Native flutter_stripe is skipped cleanly on web to prevent MissingPluginException.
  final isNativeStripeSupported =
      !kIsWeb &&
      (defaultTargetPlatform == TargetPlatform.android ||
          defaultTargetPlatform == TargetPlatform.iOS);

  if (isNativeStripeSupported) {
    Stripe.publishableKey = ApiConstants.defaultStripePublishableKey;
    try {
      await Stripe.instance.applySettings();
    } catch (e, stackTrace) {
      // Do not swallow genuine native Stripe initialization failures silently
      debugPrint(
        'CRITICAL: Failed to initialize Stripe on native platform: $e\n$stackTrace',
      );
      rethrow;
    }
  } else {
    debugPrint(
      'Stripe native initialization skipped cleanly on unsupported platform.',
    );
  }

  // Initialize Firebase Cloud Messaging safely (graceful fallback if unconfigured)
  await FcmService().initialize();

  // Initialize Local Notifications for Medication Reminders (Phase 22)
  await LocalNotificationService().initialize();

  // Set system UI overlay style for modern look
  SystemChrome.setSystemUIOverlayStyle(
    const SystemUiOverlayStyle(
      statusBarColor: Colors.transparent,
      statusBarIconBrightness: Brightness.dark,
    ),
  );

  // Initialize backend server URL (checks saved preferences or auto-detects reachable host)
  await ApiConstants.initialize();

  if (kDebugMode) {
    debugPrint(
      '[ApiConfig] Active API Base URL: ${ApiConstants.baseUrl} (Host: ${ApiConstants.hostBaseUrl})',
    );
  }

  runApp(const MediConnectApp());
}

/// Shown instead of the app when a release build has no trusted backend address.
class BackendNotConfiguredApp extends StatelessWidget {
  const BackendNotConfiguredApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      debugShowCheckedModeBanner: false,
      title: 'MediConnect',
      theme: AppTheme.lightTheme,
      home: const Scaffold(
        body: SafeArea(
          child: Center(
            child: Padding(
              padding: EdgeInsets.all(24),
              child: Text(
                'This version of MediConnect is not set up correctly, so it cannot connect. '
                'No information has been sent. Please install a correct version.',
                key: Key('backend_not_configured'),
                textAlign: TextAlign.center,
              ),
            ),
          ),
        ),
      ),
    );
  }
}

/// Root widget for the MediConnect application.
class MediConnectApp extends StatelessWidget {
  const MediConnectApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MultiProvider(
      providers: [
        ChangeNotifierProvider<ThemeProvider>(create: (_) => ThemeProvider()),
        ChangeNotifierProvider<LocaleProvider>(create: (_) => LocaleProvider()),
        ChangeNotifierProvider<AuthProvider>(create: (_) => AuthProvider()),
        ChangeNotifierProvider<NotificationProvider>(
          create: (_) => NotificationProvider(),
        ),
      ],
      child: Consumer2<ThemeProvider, LocaleProvider>(
        builder: (context, themeProvider, localeProvider, _) => MaterialApp(
          locale: localeProvider.locale,
          localizationsDelegates: AppLocalizations.localizationsDelegates,
          supportedLocales: AppLocalizations.supportedLocales,
          darkTheme: AppTheme.darkTheme,
          themeMode: themeProvider.themeMode,
          title: 'MediConnect',
        navigatorKey: FcmService().navigatorKey,
        debugShowCheckedModeBanner: false,
        theme: AppTheme.lightTheme,
        initialRoute: '/',
        onGenerateRoute: (settings) {
          // Route guard & deep-link interception (Phase 32)
          // Admin functions are solely accessible via the React Web Admin Portal.
          if (settings.name != null && settings.name!.startsWith('/admin')) {
            return MaterialPageRoute(
              builder: (context) => const AdminAccessBlockedScreen(),
              settings: settings,
            );
          }
          return null;
        },
        routes: {
          '/': (context) => const SplashScreen(),
          '/welcome': (context) => const WelcomeScreen(),
          '/register': (context) => const CreateAccountScreen(),
          '/forgot-password': (context) => const ForgotPasswordScreen(),
          '/login': (context) => const LoginScreen(),
          '/notifications': (context) => const NotificationsScreen(),
          '/patient/home': (context) => const PatientHomeScreen(),
          '/patient/profile': (context) => const PatientProfileScreen(),
          '/patient/ai-assistant': (context) =>
              AiCareAssistantScreen(initialQuery: AssistantNavigation.initialPromptFrom(context)),
          '/patient/ai-care-assistant': (context) =>
              const AiCareAssistantScreen(),
          '/patient/ai-companion': (context) => const AiCareAssistantScreen(),
          '/patient/ai-recommendations': (context) =>
              const AiDoctorRecommendationScreen(),
          '/patient/ai-booking': (context) => const AiCareAssistantScreen(),
          '/patient/ai-health-chat': (context) =>
              const AiHealthAssistantScreen(),
          '/patient/find-doctor': (context) => const FindDoctorScreen(),
          '/patient/medical-records': (context) => const MedicalRecordsScreen(),
          '/patient/medical-records-v2': (context) => const PatientMedicalRecordsScreen(),
          '/patient/health-tracking': (context) => const PatientHealthTrackingScreen(),
          '/patient/prescription-renewals': (context) => const PrescriptionRenewalsScreen(),
          // A05 (Agent 26): Help & Support; a notification opens the ticket it refers to.
          '/patient/support': (context) => const SupportTicketsScreen(),
          '/patient/support/ticket': (context) => SupportTicketDetailScreen(
                ticketId: (ModalRoute.of(context)?.settings.arguments as String?) ?? '',
              ),
          '/doctor/clinical-documentation': (context) => const DoctorClinicalDocumentationScreen(patientUserId: ''),
          '/doctor/prescription-renewals': (context) => const DoctorPrescriptionRenewalQueueScreen(),
          '/patient/medication-reminders': (context) =>
              const MedicationRemindersScreen(),
          '/medication-reminders': (context) =>
              const MedicationRemindersScreen(),
          '/patient/care-agenda': (context) => CareAgendaScreen(
            eventId: ModalRoute.of(context)?.settings.arguments as String?,
          ),
          '/patient/care-plans': (context) => const PatientCarePlansScreen(),
          '/patient/timeline': (context) => const HealthcareTimelineScreen(),
          '/patient/visit-detail': (context) => const PatientVisitDetailScreen(appointmentId: ''),

          '/patient/doctor-detail': (context) => const DoctorDetailScreen(),
          '/patient/health-wellness': (context) => const HealthWellnessScreen(),
          '/patient/my-appointments': (context) => const MyAppointmentsScreen(),
          '/patient/my-reviews': (context) => const MyReviewsScreen(),
          '/patient/appointment-detail': (context) =>
              const AppointmentDetailScreen(),
          '/patient/payments': (context) => const PaymentHistoryScreen(),
          '/doctor/register': (context) => const DoctorRegistrationScreen(),
          '/doctor/application-status': (context) =>
              const DoctorApplicationStatusScreen(),
          '/doctor/home': (context) => const DoctorHomeScreen(),
          '/doctor/appointments': (context) => const DoctorAppointmentsScreen(),
          '/doctor/appointment-detail': (context) =>
              const DoctorAppointmentDetailScreen(),
          '/doctor/workflow': (context) => const DoctorWorkflowScreen(),
          '/doctor/schedule': (context) => const DoctorScheduleScreen(),
          '/doctor/consultation-detail': (context) =>
              const ConsultationDetailsScreen(appointmentId: ''),
          '/doctor/create-care-plan': (context) =>
              const CreateCarePlanScreen(),
          '/doctor/consultations': (context) =>
              const DoctorConsultationsScreen(),
          '/doctor/manage-availability': (context) =>
              const ManageAvailabilityScreen(),
          '/doctor/add-availability': (context) =>
              const AddAvailabilityScreen(),
        },
      ),
    ));
  }
}

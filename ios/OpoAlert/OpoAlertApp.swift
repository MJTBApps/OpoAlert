import OpoAlertCore
import SwiftUI
import UserNotifications

#if DEBUG && OPOALERT_META_INSTALL_TEST
import FacebookCore
#endif

@main
struct OpoAlertApp: App {
    @UIApplicationDelegateAdaptor(AppDelegate.self) private var delegate
    @StateObject private var model = AppModel()
    @Environment(\.scenePhase) private var scenePhase

    var body: some Scene {
        WindowGroup {
            RootView()
                .environmentObject(model)
                .tint(Palette.blue)
                .preferredColorScheme(.light)
                .onAppear { delegate.attach(model) }
                .task {
                    PremiumStore.shared.start()
                    if !CaptureMode.isOn { Ads.shared.start(premium: PremiumStore.isActiveStored) }
                    await model.refresh()
                    await CaptureMode.apply(model)
                    await UpdateCheck.shared.check()
                }
        }
        .onChange(of: scenePhase) { phase in
            if phase == .background {
                model.endVisit()
                Ads.shared.didEnterBackground()
                BackgroundRefresh.schedule()
            }
            if phase == .active {
                model.startVisit()
                if !CaptureMode.isOn { Ads.shared.didBecomeActive(premium: PremiumStore.isActiveStored) }
                if !model.isRefreshing { Task { await model.refresh() } }
                Task { await UpdateCheck.shared.check() }
            }
        }
    }
}

final class AppDelegate: NSObject, UIApplicationDelegate, UNUserNotificationCenterDelegate {
    private weak var model: AppModel?
#if DEBUG && OPOALERT_META_INSTALL_TEST
    private var metaInstallTestStarted = false
#endif
    /// Aviso tocado con la app cerrada: llega antes que la pantalla y se aplica al aparecer.
    private var pending: (() -> Void)?

    @MainActor func attach(_ model: AppModel) {
        self.model = model
        pending?()
        pending = nil
#if DEBUG && OPOALERT_META_INSTALL_TEST
        startMetaInstallTest()
#endif
    }

    func application(_ application: UIApplication,
                     didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]? = nil) -> Bool {
        UNUserNotificationCenter.current().delegate = self
        BackgroundRefresh.register()
        Push.start(application)
        return true
    }

#if DEBUG && OPOALERT_META_INSTALL_TEST
    @MainActor private func startMetaInstallTest() {
        guard !metaInstallTestStarted,
              let token = Bundle.main.object(forInfoDictionaryKey: "FacebookClientToken") as? String,
              !token.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty,
              !token.hasPrefix("$(") else { return }

        metaInstallTestStarted = true
        _ = ApplicationDelegate.shared.application(UIApplication.shared, didFinishLaunchingWithOptions: nil)
        AppEvents.shared.activateApp()
        AppEvents.shared.flush()
    }
#endif

    func application(_ application: UIApplication, didRegisterForRemoteNotificationsWithDeviceToken deviceToken: Data) {
        Push.didRegister(deviceToken: deviceToken)
    }

    func application(_ application: UIApplication, didReceiveRemoteNotification userInfo: [AnyHashable: Any],
                     fetchCompletionHandler completionHandler: @escaping (UIBackgroundFetchResult) -> Void) {
        Task { completionHandler(await Push.handle(userInfo)) }
    }

    /// Con la app abierta, el aviso también se muestra.
    func userNotificationCenter(_ center: UNUserNotificationCenter, willPresent notification: UNNotification,
                                withCompletionHandler completionHandler: @escaping (UNNotificationPresentationOptions) -> Void) {
        completionHandler([.banner, .list, .sound])
    }

    /// Al tocar el aviso: la ficha si era una sola convocatoria; si no, la lista con el filtro «Avisos».
    func userNotificationCenter(_ center: UNUserNotificationCenter, didReceive response: UNNotificationResponse,
                                withCompletionHandler completionHandler: @escaping () -> Void) {
        let notice = AlertNotifications.notice(from: response)
        Task { @MainActor in
            let open = { [weak self] in
                guard let model = self?.model else { return }
                if let notice {
                    model.tab = .explore
                    model.openedNotice = notice
                } else {
                    model.tab = .explore
                    model.requestedFilter = .alerts
                }
            }
            if self.model == nil { self.pending = open } else { open() }
            completionHandler()
        }
    }
}

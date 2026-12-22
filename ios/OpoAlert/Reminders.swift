import Foundation
import OpoAlertCore
import UserNotifications

/// Recordatorio de fin de plazo de una favorita (Premium; `DeadlineReminder.kt`): a las 9:00
/// dos días antes de la fecha orientativa, o ese mismo día si ya queda menos. La fecha es
/// «como pronto»: el aviso nunca llega tarde.
enum Reminders {
    private static func identifier(_ id: String) -> String { "plazo-" + id }

    static func eligible(_ entry: AgendaEntry?) -> Bool {
        guard let entry, entry.until != nil, !entry.submitted else { return false }
        return PremiumStore.isActiveStored
    }

    /// Día y hora del aviso, o nil si no hay.
    static func planned(_ entry: AgendaEntry?, favorite: Bool) -> Date? {
        guard favorite, eligible(entry), let until = entry?.until, let day = AgendaDates.remindDay(until) else { return nil }
        let at = AgendaDates.calendar.date(bySettingHour: 9, minute: 0, second: 0, of: day)
        // Si hoy ya han pasado las 9, avisa en unos minutos.
        return at.map { max($0, Date().addingTimeInterval(60)) }
    }

    @MainActor private static let queue = ReminderQueue()

    @MainActor
    static func sync(_ notice: Notice, current: @escaping @MainActor () -> (AgendaEntry?, Bool)) {
        queue.replace(notice.id) { await apply(notice, current: current) }
    }

    @MainActor
    private static func apply(_ notice: Notice, current: @MainActor () -> (AgendaEntry?, Bool)) async {
        let center = UNUserNotificationCenter.current()
        center.removePendingNotificationRequests(withIdentifiers: [identifier(notice.id)])
        let (entry, favorite) = current()
        guard planned(entry, favorite: favorite) != nil else { return }
        await AlertNotifications.requestPermission()
        let (latest, stillFavorite) = current()
        guard let at = planned(latest, favorite: stillFavorite), let until = latest?.until else { return }
        let content = UNMutableNotificationContent()
        content.title = "⏱ Se acaba el plazo: " + String(notice.headline.prefix(60))
        content.body = "Según el anuncio, el plazo acaba como pronto el \(AgendaDates.long(until)). Compruébalo en el anuncio oficial."
        content.sound = .default
        if let data = try? JSONEncoder().encode(notice) {
            content.userInfo = [AlertNotifications.noticeKey: data]
        }
        let parts = AgendaDates.calendar.dateComponents([.year, .month, .day, .hour, .minute], from: at)
        let trigger = UNCalendarNotificationTrigger(dateMatching: parts, repeats: false)
        try? await center.add(UNNotificationRequest(identifier: identifier(notice.id), content: content, trigger: trigger))
    }

    @MainActor
    static func cancel(_ id: String) {
        let center = UNUserNotificationCenter.current()
        center.removePendingNotificationRequests(withIdentifiers: [identifier(id)])
        // Si un add() ya estaba en vuelo, vuelve a cancelar cuando termine.
        queue.replace(id) {
            center.removePendingNotificationRequests(withIdentifiers: [identifier(id)])
        }
    }
}

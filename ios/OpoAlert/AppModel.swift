import Foundation
import OpoAlertCore
import SwiftUI

enum NoticeFilter: String, CaseIterable, Identifiable {
    case all = "Todas", fresh = "Nuevas", alerts = "Avisos", pools = "Bolsas", positions = "Plazas"
    var id: String { rawValue }

    func accepts(_ notice: Notice) -> Bool {
        switch self {
        case .all, .fresh, .alerts: return true  // «Nuevas» y «Alertas» los filtra el modelo
        case .pools: return notice.isPool
        case .positions: return notice.isPosition
        }
    }
}

/// Estado de la app: lo que se ve en pantalla sale siempre del `Store` local.
@MainActor
final class AppModel: ObservableObject {
    static let pageSize = 40

    let store: Store
    @Published private(set) var notices: [Notice] = [] {
        didSet { rebuildSearchIndex() }
    }
    /// Texto de búsqueda ya normalizado de cada anuncio: se prepara una vez por descarga,
    /// no con cada letra que se escribe (con miles de anuncios el teclado iba lento).
    private var searchIndex: [String: String] = [:]
    /// Resultado de `NoticeDates.isRecent` por fecha (hay pocas fechas distintas).
    private var recentByDate: [String: Bool] = [:]
    private var recentDay = Calendar.current.startOfDay(for: Date())
    @Published private(set) var favorites: [Notice] = []
    /// Seguimiento de las favoritas: plazo orientativo, «presentada» y nota (1.57.0).
    @Published private(set) var agenda: [String: AgendaEntry] = [:]
    // Una respuesta vieja de la ficha no puede restaurar una fecha ya retirada.
    private var inactiveDeadlineURLs: Set<String> = []
    /// Seguimiento de cada favorita (1.59.0, Premium).
    @Published private(set) var followUps: [String: FollowUpState] = [:]
    @Published private(set) var rules: [AlertRule] = []
    @Published private(set) var selected: Set<String> = []
    @Published private(set) var available: [Source] = []
    @Published private(set) var lastSync = ""
    @Published private(set) var lastSource = ""
    @Published private(set) var lastHistory = ""
    @Published private(set) var isRefreshing = false
    @Published var message: String?
    @Published var showSourcePicker = false
    /// Pantalla de Premium abierta desde fuera de la lista (capturas del App Store).
    @Published var showPremium = false
    /// Aviso «¿Te avisamos cuando salga algo así?» tras guardar favoritas.
    @Published var showPremiumNudge = false
    /// Ficha abierta desde un aviso.
    @Published var openedNotice: Notice?
    @Published var tab: AppTab = .explore
    /// Convocatorias que no estaban en la última visita.
    @Published private(set) var freshIds: Set<String> = []
    /// Convocatorias que encuentran las alertas activas, con las frases de esas alertas.
    @Published private(set) var alertHits: [String: [String]] = [:]
    /// Filtro que pide un aviso con varias convocatorias («Alertas»).
    @Published var requestedFilter: NoticeFilter?
    private let visits = VisitTracker()

    init(store: Store = Store()) {
        self.store = store
        reload()
        showSourcePicker = !store.pickerShown
    }

    func reload() {
        notices = store.cached
        favorites = store.favorites
        agenda = store.agenda
        followUps = store.followUps.favorites
        rules = store.rules
        selected = store.selected
        available = store.availableSources
        lastSync = store.lastSync
        lastSource = store.lastSource
        lastHistory = store.lastHistory
        let labels = selectedLabels
        freshIds = visits.newIds(notices.filter { labels.contains($0.province) && NoticeDates.isRecent($0.date) })
        updateAlertHits()
    }

    private func updateAlertHits() {
        alertHits = SmartAlertMatcher.hits(notices.filter { NoticeDates.isRecent($0.date) }, rules: rules,
                                           followed: SmartAlertMatcher.watched(chosen: selected, rules: rules))
    }

    // MARK: Visitas

    /// Al volver a la app: si pasaron más de 15 minutos, empieza otra visita.
    func startVisit() {
        visits.startVisit()
        reload()
    }

    /// Al salir: lo cargado deja de ser nuevo en la próxima visita.
    func endVisit() { visits.remember(notices) }

    // MARK: Revisión

    func refresh() async {
        guard !isRefreshing else { return }
        isRefreshing = true
        defer { isRefreshing = false }
        do {
            let result = try await Synchronizer(store: store, followUps: PremiumStore.isActiveStored).sync()
            await AlertNotifications.show(result.alertMatches)
            await AlertNotifications.showFollowUps(result.followUps)
            message = nil
        } catch {
            message = "Sin conexión: se muestran los últimos datos guardados."
        }
        reload()
    }

    // MARK: Lista

    var selectedLabels: Set<String> {
        Set(available.filter { selected.contains($0.code) }.map(\.label))
    }

    /// Anuncios de los últimos 30 días de las fuentes seguidas (como el contador de Android).
    var recentCount: Int {
        let labels = selectedLabels
        return notices.filter { labels.contains($0.province) && NoticeDates.isRecent($0.date) }.count
    }

    func explore(query: String, filter: NoticeFilter) -> [Notice] {
        // Las alertas también vigilan fuentes que no están en «Elegir boletines».
        if filter == .alerts {
            return filtered(notices.filter { alertHits[$0.id] != nil }, query: query, filter: filter)
        }
        let labels = selectedLabels
        return filtered(notices.filter { labels.contains($0.province) && isRecent($0.date) },
                        query: query, filter: filter)
    }

    /// Las favoritas se ven aunque se deje de seguir su fuente, con la ficha más reciente si la hay.
    /// Primero las que acaban antes (`FavoriteAgenda.sort`).
    func favoriteList(query: String, filter: NoticeFilter) -> [Notice] {
        let latest = Dictionary(notices.map { ($0.id, $0) }, uniquingKeysWith: { first, _ in first })
        let list = FavoriteAgenda.sort(favorites.map { latest[$0.id] ?? $0 }, agenda: agenda)
        return filtered(list, query: query, filter: filter)
    }

    private func rebuildSearchIndex() {
        var index: [String: String] = [:]
        index.reserveCapacity(notices.count)
        for notice in notices where index[notice.id] == nil {
            index[notice.id] = Self.searchKey(notice)
        }
        searchIndex = index
        recentByDate = [:]
    }

    private static func searchKey(_ notice: Notice) -> String {
        [notice.title, notice.headline, notice.entity, notice.id].map(SearchText.normalize).joined(separator: "\n")
    }

    private func isRecent(_ date: String) -> Bool {
        let today = Calendar.current.startOfDay(for: Date())
        if today != recentDay { recentByDate = [:]; recentDay = today }
        if let known = recentByDate[date] { return known }
        let value = NoticeDates.isRecent(date)
        recentByDate[date] = value
        return value
    }

    private func filtered(_ list: [Notice], query: String, filter: NoticeFilter) -> [Notice] {
        let normalized = SearchText.normalize(query.trimmingCharacters(in: .whitespacesAndNewlines))
        return list.filter { notice in
            filter.accepts(notice) && (filter != .fresh || freshIds.contains(notice.id)) &&
                (filter != .alerts || alertHits[notice.id] != nil) &&
                (normalized.isEmpty || (searchIndex[notice.id] ?? Self.searchKey(notice)).contains(normalized))
        }
    }

    // MARK: Favoritas

    func isFavorite(_ notice: Notice) -> Bool { favorites.contains { $0.id == notice.id } }

    func toggleFavorite(_ notice: Notice) {
        store.toggleFavorite(notice)
        favorites = store.favorites
        if isFavorite(notice) {
            nudgePremiumIfNeeded()
            Task { await completeAgenda([notice]) }
            Task { await searchFollowUps() }
        } else {
            store.removeAgenda(notice.id)
            agenda = store.agenda
            Reminders.cancel(notice.id)
            store.removeFollowUps(notice.id)
            followUps = store.followUps.favorites
        }
    }

    // MARK: Seguimiento de la convocatoria (1.59.0, Premium)

    /// Al guardar una favorita, busca ya sus posibles pasos.
    func searchFollowUps() async {
        guard PremiumStore.isActiveStored else { return }
        _ = await Synchronizer(store: store, followUps: true).checkFollowUps()
        followUps = store.followUps.favorites
    }

    func followUpState(_ notice: Notice) -> FollowUpState { followUps[notice.id] ?? FollowUpState() }

    /// «¿Es de esta convocatoria?»: «No» la oculta para siempre.
    func answerFollowUp(_ item: FollowUpItem, of favorite: Notice, yes: Bool) {
        store.answerFollowUp(favorite.id, noticeId: item.notice.id, yes: yes)
        followUps = store.followUps.favorites
    }

    /// Al abrir la ficha de la favorita, las novedades dejan de serlo.
    func markFollowUpsRead(_ favorite: Notice) {
        guard followUpState(favorite).unreadCount > 0 else { return }
        store.markFollowUpsRead(favorite.id)
        followUps = store.followUps.favorites
    }

    // MARK: Seguimiento de favoritas

    /// Guarda el plazo orientativo leído en la ficha y programa el recordatorio.
    func remember(_ deadline: Deadline?, for notice: Notice) {
        guard isFavorite(notice), !inactiveDeadlineURLs.contains(notice.url) else { return }
        store.updateAgenda(notice.id) { entry in
            if let until = deadline?.until { entry.until = until }
            entry.checked = true
        }
        agenda = store.agenda
        resyncReminder(notice)
    }

    func setSubmitted(_ submitted: Bool, for notice: Notice) {
        store.updateAgenda(notice.id) { $0.submitted = submitted }
        agenda = store.agenda
        resyncReminder(notice)
    }

    func setNote(_ note: String, for notice: Notice) {
        store.updateAgenda(notice.id) { $0.note = note.trimmingCharacters(in: .whitespacesAndNewlines) }
        agenda = store.agenda
    }

    private func resyncReminder(_ notice: Notice) {
        Reminders.sync(notice) { [weak self] in
            (self?.agenda[notice.id], self?.isFavorite(notice) ?? false)
        }
    }

    func clearInactiveDeadline(for notice: Notice) {
        inactiveDeadlineURLs.insert(notice.url)
        Reminders.cancel(notice.id)
        guard isFavorite(notice), store.agenda[notice.id]?.until != nil else { return }
        store.updateAgenda(notice.id) { entry in
            entry.until = nil
            entry.checked = true
        }
        agenda = store.agenda
    }

    /// Solo un fichero por fuente y solo si hay una fecha que podría estar obsoleta.
    func clearInactiveFavoriteDeadlines(_ list: [Notice]? = nil) async {
        var statuses: [String: [String: InactiveDeadline]] = [:]
        for notice in list ?? favorites where agenda[notice.id]?.until != nil {
            let source = Source.of(notice)
            if statuses[source.feedURL] == nil {
                statuses[source.feedURL] = await Deadlines.inactive(for: source)
            }
            if statuses[source.feedURL]?[notice.url] != nil {
                clearInactiveDeadline(for: notice)
            }
        }
    }

    /// Busca la fecha orientativa de las favoritas que aún no la tienen (el plazo se lee horas
    /// después del anuncio) y vuelve a programar los recordatorios (por si se activó Premium).
    func completeAgenda(_ list: [Notice]? = nil) async {
        await clearInactiveFavoriteDeadlines(list)
        for notice in list ?? favorites where agenda[notice.id]?.until == nil {
            let deadline = await Deadlines.fetch(for: notice)
            if deadline?.until != nil || agenda[notice.id]?.checked != true {
                remember(deadline, for: notice)
            }
        }
        for notice in favorites where agenda[notice.id]?.until != nil { resyncReminder(notice) }
    }

    /// Recordatorio de Premium tras guardar favoritas (`PremiumNudge`).
    private func nudgePremiumIfNeeded() {
        let defaults = UserDefaults.standard
        let shown = defaults.integer(forKey: PremiumNudge.shownKey)
        let last = defaults.object(forKey: PremiumNudge.lastKey) as? Date
        guard !CaptureMode.isOn, PremiumNudge.shouldShow(favorites: favorites.count, shown: shown, lastShown: last,
                                                         now: Date(), locked: !PremiumStore.isActiveStored) else { return }
        defaults.set(shown + 1, forKey: PremiumNudge.shownKey)
        defaults.set(Date(), forKey: PremiumNudge.lastKey)
        showPremiumNudge = true
    }

    // MARK: Fuentes

    var followingText: String { SourceCatalog.display(selected, available: available) }

    func saveSources(_ chosen: Set<String>) -> Bool {
        guard store.saveSelected(chosen) else { return false }
        store.pickerShown = true
        reload()
        Task { await refresh() }
        return true
    }

    func closePicker() {
        store.pickerShown = true
        showSourcePicker = false
    }

    // MARK: Alertas

    func saveRule(id: String?, phrase: String, sources: Set<String>) throws {
        try store.upsertRule(id: id, input: phrase, sources: sources)
        rules = store.rules
        updateAlertHits()
        if !CaptureMode.isOn { Task { await AlertNotifications.requestPermission() } }
    }

    func enableRule(_ rule: AlertRule, _ enabled: Bool) {
        store.enableRule(rule.id, enabled)
        rules = store.rules
        updateAlertHits()
    }

    func removeRule(_ rule: AlertRule) {
        store.removeRule(rule.id)
        rules = store.rules
        updateAlertHits()
    }
}

enum AppTab: Hashable { case explore, favorites, alerts }

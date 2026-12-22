import Foundation
import OpoAlertCore

// Comprobaciones del núcleo iOS. Funcionan sin Xcode (no hay XCTest en las
// herramientas de línea de comandos):
//   swift run OpoAlertChecks [carpeta docs]
// Con la carpeta docs/ del repositorio, valida además todos los feeds publicados
// con las mismas reglas que la app.

var failures = 0
var checks = 0

func check(_ condition: @autoclosure () -> Bool, _ message: String, line: Int = #line) {
    checks += 1
    if !condition() {
        failures += 1
        print("FALLO (línea \(line)): \(message)")
    }
}

func equal<T: Equatable>(_ actual: T, _ expected: T, _ message: String, line: Int = #line) {
    check(actual == expected, "\(message): se esperaba \(expected), salió \(actual)", line: line)
}

// MARK: Búsqueda

for text in ["policia", "policía", "polícia", "POLICÍA"] {
    equal(SearchText.normalize(text), "policia", "sin tildes ni mayúsculas")
    check(SearchText.matchesNormalized(SearchText.normalize(text), "Policía Local"), "busca \(text)")
}
equal(SearchText.normalize("AÑO"), "año", "conserva la ñ")

// MARK: Plazas y grupo

equal(NoticeDetails.placesInTitle("Convocatoria de 5 plazas de Policía Local"), 5, "cifra")
equal(NoticeDetails.placesInTitle("Se convocan 4 places de administratiu"), 4, "catalán")
equal(NoticeDetails.placesInTitle("Bolsa de auxiliar administrativo plazas"), nil, "sin número")
equal(NoticeDetails.placesInTitle("Convocatoria de cinco plazas de bombero"), 5, "con letra")
equal(NoticeDetails.placesInTitle(
    "Cuatro plazas de profesorado de orquesta, instrumento viola, una reservada para el turno de discapacidad"), 4,
      "con letra y mayúscula")
equal(NoticeDetails.placesInTitle("Bases para proveer una plaza de auxiliar administrativo"), 1, "una plaza")
equal(NoticeDetails.placesInTitle("Convocatòria de tres places d'agent de la policia local"), 3, "tres places")
equal(NoticeDetails.placesInTitle("Procés selectiu de dues places de tècnic"), 2, "dues places")
equal(NoticeDetails.placesInTitle("Bases d'una plaça d'administratiu"), 1, "una plaça")
equal(NoticeDetails.placesInTitle("Convocatoria de las plazas vacantes de bombero"), nil, "«las» no es número")
equal(NoticeDetails.placesInTitle("Creación de bolsa para diversas plazas"), nil, "«diversas»")
equal(NoticeDetails.placesInTitle("Convocatoria de dos plazas y tres plazas de conserje"), nil, "dos cifras")
equal(NoticeDetails.placesInTitle("Convocatoria de 4 plazas y 2 plazas"), nil, "ambiguo")
equal(NoticeDetails.placesInTitle("Modificación de las bases de 5 plazas de Policía Local"), nil, "trámite")
equal(NoticeDetails.groupInTitle("Convocatoria de Grupo C1 de administrativos"), "C1", "grupo")
equal(NoticeDetails.groupInTitle("Subgrupo A2, turno libre"), "A2", "subgrupo")
equal(NoticeDetails.groupInTitle("Oferta de empleo 2026"), nil, "sin grupo")
equal(NoticeDetails.placesInTitle("Selección de dos (2) plazas de Técnico/a de Administración General"), 2, "paréntesis")
equal(NoticeDetails.placesInTitle("Provisión dunha (1) praza de axudante de obras e servizos"), 1, "gallego")
equal(NoticeDetails.placesInTitle("Bases para tres prazas de auxiliar administrativo"), 3, "prazas")
equal(NoticeDetails.placesInTitle("Convocatoria de dos (3) plazas de conserje"), nil, "paréntesis contradictorio")
equal(OfficialDocument.startPage("https://www.bopcadiz.es/x/BOP210_30-10-26.pdf#page=29"), 29, "página del anuncio")
equal(OfficialDocument.startPage("https://www.boe.es/boe/dias/2026/10/31/pdfs/BOE-A-2026-22836.pdf"), 1, "sin página")
equal(OfficialDocument.looksLikePdf(Data("%PDF-1.7".utf8)), true, "PDF")
equal(OfficialDocument.looksLikePdf(Data("<!DOCTYPE html>".utf8)), false, "HTML no es PDF")
// Nuevas desde la última visita.
do {
    let defaults = UserDefaults(suiteName: "opoalert-checks-visitas")!
    defaults.removePersistentDomain(forName: "opoalert-checks-visitas")
    let visits = VisitTracker(defaults: defaults)
    func aviso(_ id: String, _ province: String = "Valencia") -> Notice {
        Notice(id: id, title: "t", entity: "e", date: "31/10/2026", bulletin: "1", type: "Bolsa de trabajo", url: "https://x", province: province)
    }
    let t0 = Date(timeIntervalSince1970: 2_000_000_000)
    visits.startVisit(now: t0)
    equal(visits.newIds([aviso("a")]), [], "primera vez: nada es nuevo")
    visits.remember([aviso("a")], now: t0)
    visits.startVisit(now: t0.addingTimeInterval(60))           // abrir una ficha y volver
    equal(visits.newIds([aviso("a"), aviso("b")]), [], "misma visita: aún no hay visita anterior con datos")
    visits.remember([aviso("a")], now: t0.addingTimeInterval(120))
    visits.startVisit(now: t0.addingTimeInterval(3600))         // una hora después: otra visita
    equal(visits.newIds([aviso("a"), aviso("b"), aviso("c", "Alicante")]), ["b"], "nueva desde la última visita; Alicante recién añadida no")
    visits.remember([aviso("a"), aviso("b")], now: t0.addingTimeInterval(3700))
    visits.startVisit(now: t0.addingTimeInterval(3800))         // vuelve enseguida: sigue siendo nueva
    equal(visits.newIds([aviso("a"), aviso("b")]), ["b"], "las marcas duran toda la visita")
    defaults.removePersistentDomain(forName: "opoalert-checks-visitas")
}
let plazoURL = "https://www.boe.es/boe/dias/2026/10/31/pdfs/BOE-A-2026-22836.pdf"
func plazos(_ item: String) -> Data { Data(#"{"schemaVersion":1,"items":{"\#(plazoURL)":\#(item)},"none":[]}"#.utf8) }
equal(Deadlines.parse(plazos(#"{"days":20,"kind":"hábiles","page":1,"text":"El plazo de presentación será de veinte días hábiles."}"#), noticeURL: plazoURL)?.label,
      "20 días hábiles", "plazo del anuncio")
equal(Deadlines.parse(plazos(#"{"days":20,"kind":"lectivos","page":1,"text":"El plazo de presentación será de veinte días lectivos."}"#), noticeURL: plazoURL),
      nil, "tipo de días no válido")
equal(Deadlines.parse(plazos(#"{"days":20,"kind":"hábiles","page":1,"text":"corto"}"#), noticeURL: plazoURL), nil, "cita demasiado corta")
equal(Deadlines.parse(plazos(#"{"days":20,"kind":"hábiles","page":1,"text":"El plazo de presentación será de veinte días hábiles."}"#), noticeURL: plazoURL + "x"),
      nil, "otro anuncio")
func sedes(_ link: String) -> Data { Data(#"{"schemaVersion":1,"items":{},"sedes":{"\#(plazoURL)":"\#(link)"}}"#.utf8) }
equal(Deadlines.parseSede(sedes("https://lietor.sedipualba.es/"), noticeURL: plazoURL)?.absoluteString,
      "https://lietor.sedipualba.es/", "sede del anuncio")
equal(Deadlines.parseSede(sedes("https://www.seu-e.cat/ca/web/bascara"), noticeURL: plazoURL)?.absoluteString,
      "https://www.seu-e.cat/ca/web/bascara", "sede compartida con ruta")
equal(Deadlines.parseSede(sedes("http://lietor.sedipualba.es/"), noticeURL: plazoURL), nil, "sede sin HTTPS")
let changePDF = "https://www.boe.es/boe/dias/2026/12/22/pdfs/BOE-A-2026-26848.pdf"
let inactiveData = Data("""
    {"schemaVersion":1,"items":{"\(plazoURL)":{"days":20,"kind":"hábiles","page":1,
        "text":"El plazo de presentación de solicitudes será de veinte días hábiles."}},
        "sedes":{"\(plazoURL)":"https://organismo.es/"},
        "estados":{"\(plazoURL)":{"estado":"sin_efecto","anuncio":"\(changePDF)"}}}
    """.utf8)
equal(Deadlines.parseInactive(inactiveData)[plazoURL]?.label, "Anuncio sin efecto", "estado explícito de la ficha")
equal(Deadlines.parseInactive(inactiveData)[plazoURL]?.announcement?.absoluteString, changePDF, "aviso oficial")
equal(Deadlines.parseInactive(inactiveData)[plazoURL + "x"], nil, "no afecta a otros anuncios")
equal(Deadlines.parse(inactiveData, noticeURL: plazoURL), nil, "estado cancela fecha antigua")
equal(Deadlines.parseSede(inactiveData, noticeURL: plazoURL), nil, "estado cancela sede antigua")

equal(Deadlines.parseSede(sedes("https://lietor.sedi-/"), noticeURL: plazoURL), nil, "sede cortada")
equal(Deadlines.parseSede(sedes("https://lietor.sedipualba.es/"), noticeURL: plazoURL + "x"), nil, "sede de otro anuncio")
equal(Deadlines.url(for: Source.of(Notice(id: "BOE-A-2026-1", title: "t", entity: "e", date: "31/10/2026", bulletin: "1",
                                          type: "Plaza / oposición", url: plazoURL, province: "España (BOE)")))?.absoluteString,
      "https://mjtbapps.github.io/OpoAlert/plazos/boe.json", "un archivo por fuente")

// MARK: Títulos

equal(NoticeText.headline("Anuncio del Ayuntamiento de Gandia sobre bases de 2 plazas de agente de policía local."),
      "2 plazas de agente de policía local", "quita la fórmula y empieza en la plaza")
equal(NoticeText.headline("Anuncio sobre corrección de errores de las bases."), "Corrección de errores de las bases",
      "trámite sin recortar")
check(NoticeText.isProcedureUpdate("Modificación de las bases de la convocatoria"), "trámite")
check(!NoticeText.isProcedureUpdate("Bases de la convocatoria de 1 plaza de conserje"), "no es trámite")

// MARK: Resumen de la revisión

equal(SyncSummary.describe("VA: 61 · AL: 20"), "81 anuncios · 2 boletines", "resumen")
equal(SyncSummary.describe("VA: 1"), "1 anuncio · 1 boletín", "singular")
equal(SyncSummary.describe("VA: 61 · AL: 20 · Sin datos verificados: Cuenca"),
      "81 anuncios · 2 boletines · sin datos: Cuenca", "fuentes sin datos")
equal(SyncSummary.compactUpdated("31/10/2026 07:40"), "Act. 31/10 07:40", "hora de la revisión")
equal(SyncSummary.compactHistory("Histórico verificado: 2026-10-02 a 2026-10-31"),
      "Histórico verificado · 02/10 – 31/10", "periodo")

// MARK: Fuentes (las mismas reglas que Province.kt)

equal(Source.all.count, Set(Source.all.map(\.code)).count, "códigos únicos")
check(Source.valencia.matchesId("2026/12855"), "id de Valencia")
check(!Source.valencia.matchesId("AL-2026-8223"), "id de otra fuente")
check(!Source.valencia.matchesId("x2026/12855"), "coincidencia completa")
equal(Source.fromNoticeId("2026/12855").code, "VA", "Valencia por defecto")
equal(Source.fromNoticeId("AL-2026-8223").code, "AL", "Alicante")
equal(Source.fromNoticeId("BOE-A-2026-22556").code, "ES", "BOE")
equal(Source.fromNoticeId("CIDO5-12345").code, "CB", "CIDO Barcelona")
equal(Source.fromNoticeId("LE-202610290001").code, "LE", "BOP Lleida")
equal(Source.fromNoticeId("CN-2026-12345").code, "CN", "Cantabria")
check(Source.code("ES")!.matchesId("BOE-A-2026-22556"), "id del BOE")
check(Source.code("SA")!.allowsOfficialPath("/documentacion/bop/2026/20261028/BOP-SA-20261028-005.pdf"), "ruta Salamanca")
check(Source.code("AM")!.allowsOfficialPath("/pandora/high.raw"), "ruta especial de Almería")
check(Source.code("RI")!.allowsOfficialPath("/boletin/ExportarBoletinServlet"), "ruta especial de La Rioja")
check(Source.valencia.isOfficialLink("https://bop.dival.es/bop/downloads/x.pdf"), "enlace oficial")
check(!Source.valencia.isOfficialLink("http://bop.dival.es/bop/downloads/x.pdf"), "sin HTTPS")
check(!Source.valencia.isOfficialLink("https://evil.example/bop/downloads/x.pdf"), "otro dominio")
check(!Source.valencia.isOfficialLink("https://user@bop.dival.es/bop/downloads/x.pdf"), "con usuario")
check(Source.all.allSatisfy { $0.isBOE || $0.community != nil }, "todas tienen comunidad")

let groups = SourceCatalog.groups(SourceCatalog.available(active: nil))
equal(groups.first?.name, "Comunidad Valenciana", "primera comunidad")
equal(groups.first?.territories.map(\.name), ["Valencia", "Alicante", "Castellón", "Diario autonómico"],
      "orden de provincias")
let barcelona = groups.first { $0.name == "Cataluña" }?.territories.first { $0.name == "Barcelona" }
equal(barcelona?.sources.map(\.code), ["BB", "CB"], "el BOP antes que el CIDO")
check(!groups.flatMap(\.sources).contains(Source.boe), "el BOE va aparte")
equal(SourceCatalog.parseActive(Data(#"{"active":["VA","AL","CS","ES","CB","XX"]}"#.utf8)),
      Set(["VA", "AL", "CS", "ES", "CB"]), "solo códigos conocidos")
equal(SourceCatalog.parseActive(Data(#"{"active":["VA"]}"#.utf8)), nil, "lista casi vacía: dañada")
equal(SourceCatalog.display(["VA", "AL", "ES"], available: Source.all), "2 provincias + BOE", "resumen de fuentes")
equal(SourceCatalog.display(["VA"], available: Source.all), "Valencia", "una fuente")

// MARK: Alertas

let policeAL = Notice(id: "AL-2026-1234", title: "Convocatoria de agente de Policía Local",
                      entity: "Ayuntamiento de Alicante", date: "28/10/2026", bulletin: "205",
                      type: "Plaza / oposición", url: "https://example.com", province: "Alicante")
let adminVA = Notice(id: "2026/1234", title: "Bases de Auxiliar Administrativo", entity: "Ayuntamiento de Náquera",
                     date: "28/10/2026", bulletin: "207", type: "Plaza / oposición", url: "https://example.com",
                     province: "Valencia")
let both: Set<String> = ["VA", "AL"]
let role = AlertRule(id: "a", phrase: "policia local", sources: both)
func with(_ rule: AlertRule, phrase: String? = nil, sources: Set<String>? = nil, enabled: Bool? = nil) -> AlertRule {
    AlertRule(id: rule.id, phrase: phrase ?? rule.phrase, sources: sources ?? rule.sources, enabled: enabled ?? rule.enabled)
}
check(SmartAlertMatcher.matches(with(role, phrase: "polícia LOCAL"), policeAL, followed: both), "tildes y mayúsculas")
check(SmartAlertMatcher.matches(with(role, phrase: "local policía"), policeAL, followed: both), "orden de palabras")
check(SmartAlertMatcher.matches(with(role, phrase: "alicante policia"), policeAL, followed: both), "busca en el organismo")
check(SmartAlertMatcher.termMatches("administrativo", SearchText.normalize("Bolsa de Administrativa")), "masculino encuentra femenino")
check(SmartAlertMatcher.termMatches("administrativa", SearchText.normalize("Auxiliares administrativos/as")), "femenino encuentra plural")
check(!SmartAlertMatcher.termMatches("administrativo", SearchText.normalize("Administración local")), "no confunde administración")
check(!SmartAlertMatcher.matches(role, policeAL, followed: ["VA"]), "fuente no seguida")
check(!SmartAlertMatcher.matches(with(role, sources: ["VA"]), policeAL, followed: both), "fuente fuera de la alerta")
check(!SmartAlertMatcher.matches(with(role, enabled: false), policeAL, followed: both), "alerta en pausa")
check(!SmartAlertMatcher.matches(role, adminVA, followed: both), "otro puesto")
check(!SmartAlertMatcher.matches(with(role, phrase: "ano"), adminVA, followed: both), "ñ distinta de n")
let once = SmartAlertMatcher.matching([policeAL, policeAL, adminVA],
                                      rules: [role, AlertRule(id: "b", phrase: "policía", sources: both)], followed: both)
equal(once.map(\.id), [policeAL.id], "un aviso por convocatoria")
check(SmartAlertMatcher.matching([policeAL], rules: [], followed: both).isEmpty, "sin alertas no hay avisos")
check(SmartAlertMatcher.watched(chosen: ["VA"], rules: [role, with(role, sources: ["CS"], enabled: false)]) == Set(["VA"]).union(role.sources),
      "las alertas activas vigilan sus fuentes aunque no estén elegidas")
let hits = SmartAlertMatcher.hits([policeAL, adminVA, policeAL],
    rules: [role, AlertRule(id: "b", phrase: "agente", sources: both), with(role, phrase: "bases", enabled: false)], followed: both)
equal(hits[policeAL.id] ?? [], ["policia local", "agente"], "filtro Alertas: frases de las alertas que la encuentran")
check(hits[adminVA.id] == nil && hits.count == 1, "filtro Alertas: solo las que coinciden con alertas activas")
let day: TimeInterval = 24 * 60 * 60
let now = Date(timeIntervalSince1970: 100 * day)
check(!PremiumNudge.shouldShow(favorites: 2, shown: 0, lastShown: nil, now: now, locked: true), "Premium: no antes de 3 favoritas")
check(PremiumNudge.shouldShow(favorites: 3, shown: 0, lastShown: nil, now: now, locked: true), "Premium: a la tercera favorita")
check(!PremiumNudge.shouldShow(favorites: 3, shown: 0, lastShown: nil, now: now, locked: false), "Premium: nunca con Premium")
check(!PremiumNudge.shouldShow(favorites: 10, shown: 1, lastShown: now.addingTimeInterval(-13 * day), now: now, locked: true),
      "Premium: segunda vez tras dos semanas")
check(PremiumNudge.shouldShow(favorites: 10, shown: 1, lastShown: now.addingTimeInterval(-14 * day), now: now, locked: true),
      "Premium: segunda vez a la décima")
check(!PremiumNudge.shouldShow(favorites: 50, shown: 2, lastShown: nil, now: now, locked: true), "Premium: como mucho dos veces")
equal(SeenIds.merge(["c", "a"], ["a", "b"]), ["c", "a", "b"], "vistos: recientes primero y sin repetir")

// MARK: Feed de ejemplo

func feed(_ notices: [[String: Any]], complete: Bool = true, source: String = Source.valencia.expectedSource) -> Data {
    let root: [String: Any] = [
        "schemaVersion": 1, "province": "Valencia", "source": source, "lastCheckedUTC": "2026-10-31T06:40:09Z",
        "coverage": ["complete": complete, "bulletin": "209", "announcementsRead": 61] as [String: Any],
        "historyCoverage": ["complete": true, "rangeStart": "2026-10-02", "rangeEnd": "2026-10-31",
                            "bulletins": ["188", "209"]] as [String: Any],
        "notices": notices,
    ]
    return try! JSONSerialization.data(withJSONObject: root)
}
func valencia(_ id: String, date: String = "30/10/2026", title: String = "Bases de 1 plaza de conserje") -> [String: Any] {
    ["id": id, "title": title, "entity": "Ayuntamiento de Xàtiva", "date": date, "bulletin": "209",
     "type": "Plaza / oposición", "url": "https://bop.dival.es/bop/downloads/\(id.replacingOccurrences(of: "/", with: "-")).pdf",
     "province": "Valencia"]
}
do {
    let parsed = try FeedReader.parse(feed([valencia("2026/10001")]), source: Source.valencia)
    equal(parsed.notices.count, 1, "anuncio leído")
    equal(parsed.status, "Valencia: BOP 209 · 61 anuncios", "estado")
    equal(parsed.historyStatus, "Histórico verificado: 2026-10-02 a 2026-10-31", "histórico")
} catch {
    check(false, "feed válido rechazado: \(error)")
}
func rejected(_ data: Data, _ message: String, line: Int = #line) {
    check((try? FeedReader.parse(data, source: Source.valencia)) == nil, message, line: line)
}
rejected(feed([valencia("2026/10001")], complete: false), "lectura no confirmada")
rejected(feed([valencia("2026/10001")], source: "https://otra.fuente/"), "fuente inesperada")
rejected(feed([valencia("2026/10001"), valencia("2026/10001")]), "duplicados")
rejected(feed([valencia("AL-2026-1")]), "id de otra fuente")
var outside = valencia("2026/10002")
outside["url"] = "https://example.com/x.pdf"
rejected(feed([outside]), "enlace no oficial")
check((try? FeedReader.checkedURL("https://example.com/feed.json", for: Source.valencia)) == nil, "feed no autorizado")

// MARK: Revisión completa con datos simulados

let suite = "opoalert-checks-\(UUID().uuidString)"
let defaults = UserDefaults(suiteName: suite)!
let store = Store(defaults: defaults)
/// Lo que «publica» la web simulada en cada revisión.
final class FakeWeb: @unchecked Sendable { var notices: [[String: Any]] = [] }
let web = FakeWeb()
web.notices = [valencia("2026/10001")]
let synchronizer = Synchronizer(store: store,
                                fetchFeed: { [web] source in
                                    guard source.code == "VA" else { throw FeedError("sin datos") }
                                    return try FeedReader.parse(feed(web.notices), source: source)
                                },
                                fetchActive: { nil })

func runSync() async throws -> SyncResult { try await synchronizer.sync() }

do {
    try store.upsertRule(id: nil, input: "  policia   local ", sources: ["VA"])
    let first = try await runSync()
    equal(first.newOnes.count, 0, "la primera revisión solo rellena")
    web.notices.append(valencia("2026/10002", title: "Bases de 2 plazas de policía local"))
    web.notices.append(valencia("2026/10003", title: "Bases de 1 plaza de conserje"))
    let second = try await runSync()
    equal(second.newOnes.map(\.id), ["2026/10002", "2026/10003"], "anuncios nuevos")
    equal(second.alertMatches.map(\.id), ["2026/10002"], "aviso de la alerta")
    let third = try await runSync()
    equal(third.newOnes.count, 0, "no se repiten avisos")
    equal(store.cached.count, 3, "caché")
    equal(store.rules.first?.phrase, "policia local", "frase limpia")
    check((try? store.upsertRule(id: nil, input: "Policía Local", sources: ["VA"])) == nil, "alerta repetida")
    check((try? store.upsertRule(id: nil, input: "ab", sources: ["VA"])) == nil, "frase corta")
    // Dos revisiones a la vez (aviso silencioso y abrir la app): el anuncio nuevo solo avisa una vez.
    web.notices.append(valencia("2026/10004", title: "Bases de 3 plazas de policía local"))
    let slow = Synchronizer(store: store,
                            fetchFeed: { [web] source in
                                guard source.code == "VA" else { throw FeedError("sin datos") }
                                try await Task.sleep(nanoseconds: 200_000_000)
                                return try FeedReader.parse(feed(web.notices), source: source)
                            },
                            fetchActive: { nil })
    async let one = slow.sync()
    async let two = slow.sync()
    let pair = try await [one, two]
    equal(pair.flatMap(\.alertMatches).map(\.id), ["2026/10004"], "dos revisiones simultáneas no duplican el aviso")
    check(store.toggleFavorite(policeAL), "guarda favorita")
    check(store.isFavorite(policeAL.id), "favorita guardada")
    check(!store.toggleFavorite(policeAL), "quita favorita")
    check(store.saveSelected(["VA", "ES", "XX"]), "guarda fuentes")
    equal(store.selected, ["VA", "ES"], "solo fuentes conocidas")
} catch {
    check(false, "revisión simulada: \(error)")
}
defaults.removePersistentDomain(forName: suite)

// Se suspende un plazo mientras el sistema aún está añadiendo un aviso anterior.
@MainActor
func suspendedReminderCheck() async -> (Set<String>, AgendaEntry) {
    let queue = ReminderQueue()
    var scheduled: Set<String> = ["vigente"]
    var entry = AgendaEntry(until: "2027-01-04", note: "Conservar la nota")
    var resumeAdd: CheckedContinuation<Void, Never>?
    let old = queue.replace("suspendido") {
        await withCheckedContinuation { resumeAdd = $0 }
        scheduled.insert("suspendido")
    }
    while resumeAdd == nil { await Task.yield() }
    // Equivale a limpiar la fecha y pedir la retirada mientras add() está pendiente.
    entry.until = nil
    entry.checked = true
    let cancel = queue.replace("suspendido") { scheduled.remove("suspendido") }
    resumeAdd?.resume()
    await old.value
    await cancel.value
    return (scheduled, entry)
}

let (queuedReminders, correctedEntry) = await suspendedReminderCheck()
equal(queuedReminders, ["vigente"], "la cancelación se impone al alta en vuelo sin tocar otros avisos")
equal(correctedEntry.until, nil, "la convocatoria suspendida pierde el plazo")
equal(correctedEntry.note, "Conservar la nota", "se conserva la nota")

// MARK: Plazo orientativo, agenda de favoritas y compartir (1.57.0)

do {
    func plazo(_ extra: String) -> Data {
        Data(#"{"schemaVersion":1,"items":{"\#(plazoURL)":{"days":20,"kind":"hábiles","page":1,"text":"El plazo de presentación de solicitudes será de veinte días hábiles."\#(extra)}}}"#.utf8)
    }
    equal(Deadlines.parse(plazo(#","hasta":"2026-12-14""#), noticeURL: plazoURL)?.until, "2026-12-14", "fecha orientativa")
    equal(Deadlines.parse(plazo(#","hasta":"14/12/2026""#), noticeURL: plazoURL)?.until, nil, "fecha con otra forma")
    equal(Deadlines.parse(plazo(#","hasta":"2026-02-30""#), noticeURL: plazoURL)?.until, nil, "fecha que no existe")
    equal(Deadlines.parse(plazo(""), noticeURL: plazoURL)?.until, nil, "sin fecha orientativa")

    let now = AgendaDates.date("2026-11-24")!.addingTimeInterval(10 * 3600)
    func n(_ id: String) -> Notice {
        Notice(id: id, title: "Convocatoria \(id)", entity: "Ayuntamiento", date: "24/11/2026", bulletin: "1",
               type: "Plaza", url: plazoURL)
    }
    let agenda: [String: AgendaEntry] = [
        "A": AgendaEntry(until: "2026-12-20"), "B": AgendaEntry(),
        "C": AgendaEntry(until: "2026-11-27"), "D": AgendaEntry(until: "2026-11-01"),
        "E": AgendaEntry(until: "2026-11-26", submitted: true),
    ]
    equal(FavoriteAgenda.sort(["A", "B", "C", "D", "E"].map(n), agenda: agenda, now: now).map(\.id),
          ["C", "A", "B", "D", "E"], "orden de favoritas por plazo")
    equal(AgendaDates.remindDay("2026-12-14", now: now), AgendaDates.date("2026-12-12"), "aviso dos días antes")
    equal(AgendaDates.remindDay("2026-11-25", now: now), AgendaDates.date("2026-11-24"), "aviso hoy si queda poco")
    equal(AgendaDates.remindDay("2026-11-23", now: now), nil, "sin aviso si ya pasó")
    equal(AgendaDates.long("2026-11-26"), "jueves 26 de noviembre", "día en castellano")

    let defaults = UserDefaults(suiteName: "opoalert-checks-agenda")!
    defaults.removePersistentDomain(forName: "opoalert-checks-agenda")
    let store = Store(defaults: defaults)
    store.updateAgenda("A") { $0.until = "2026-12-20"; $0.note = "pagar la tasa" }
    // Mismo formato que Android (`FavoriteAgenda.kt`): un objeto JSON en texto.
    defaults.set(#"{"X":{"until":"2026-12-01","checked":true,"submitted":true}}"#, forKey: "favorite_agenda_v1")
    equal(store.agenda["X"], AgendaEntry(until: "2026-12-01", checked: true, submitted: true), "agenda guardada por Android")
    store.updateAgenda("Y") { $0.note = "" }
    equal(store.agenda["Y"]?.note, nil, "nota vacía no se guarda")
    store.removeAgenda("X")
    equal(store.agenda["X"], nil, "agenda borrada al quitar la favorita")

    let shared = n("BOE-A-2026-1").shareText(deadline: Deadline(days: 20, kind: "hábiles", text: "x", page: 1))
    check(shared.contains(plazoURL) && shared.contains("20 días hábiles (según el anuncio)") &&
          shared.hasSuffix(ShareText.appLink) && shared.contains("BOE "), "texto al compartir")
}

// MARK: Seguimiento de favoritas (1.59.0)

equal(FollowUpMatcher.jobKey("una plaza de trabajador/a social"), FollowUpMatcher.jobKey("una plaza de trabajadora social"),
      "puesto sin masculino ni femenino")
equal(FollowUpMatcher.jobKey("tres plazas de Auxiliares Administrativos"),
      FollowUpMatcher.jobKey("una plaza de auxiliar administrativo/a"), "puesto sin plural")
equal(FollowUpMatcher.plazasCount("de dues places de tècnic/a"), 2, "número de plazas en catalán")
equal(FollowUpMatcher.plazasCount("Una (1) plaza de Traductor/a"), 1, "número de plazas con cifra")
equal(FollowUpMatcher.plazasCount("bolsa de trabajo de conserje"), nil, "bolsa sin número")
equal(FollowUpMatcher.localOrg(entity: "Ayuntamiento de Colmenar Viejo (Madrid)", title: "")?.name, "colmenar viejo", "ayuntamiento")
equal(FollowUpMatcher.localOrg(entity: "AJUNTAMENT DE LA POBLA DE SEGUR (POBLA DE SEGUR, LA)", title: "")?.name, "pobla segur",
      "ajuntament")
check(FollowUpMatcher.localOrg(entity: "MINISTERIO DE HACIENDA", title: "") == nil, "ministerio: fuera")
check(FollowUpMatcher.localOrg(entity: "Universidad de Málaga", title: "") == nil, "universidad: fuera")

do {
    let palencia = Source.code("PL")!.label
    let bases = Notice(id: "PL-2026-1", title: "Bases y convocatoria del proceso selectivo de siete plazas de Oficial de la Policía " +
                       "Local, mediante concurso-oposición de promoción interna", entity: "Palencia", date: "20/11/2026",
                       bulletin: "210", type: "Plaza / oposición", url: "https://bop.dip-palencia.es/1.pdf", province: palencia)
    let correction = Notice(id: "PL-2026-2", title: "Corrección de error al anuncio publicado el día 20 de noviembre de 2026, por el " +
                            "que se aprueban las bases y convocatoria del proceso selectivo de siete plazas de Oficial de la Policía Local",
                            entity: "Palencia", date: "25/11/2026", bulletin: "213", type: "Plaza / oposición",
                            url: "https://bop.dip-palencia.es/2.pdf", province: palencia)
    let (first, fresh1) = FollowUps.update(favorites: [bases], candidates: [bases, correction], extracts: [:], previous: [:])
    check(fresh1.isEmpty, "la primera búsqueda no avisa")
    equal(first[bases.id]?.items.map(\.notice.id) ?? [], [correction.id], "encuentra la corrección")
    equal(first[bases.id]?.items.first?.step ?? "", "Corrección de errores", "tipo de trámite")
    let (second, fresh2) = FollowUps.update(favorites: [bases], candidates: [correction], extracts: [:],
                                            previous: [bases.id: FollowUpState(initialized: true)])
    equal(fresh2.map(\.1.notice.id), [correction.id], "después sí avisa")
    equal(second[bases.id]?.unreadCount ?? 0, 1, "una novedad")
    let hidden = FollowUpState(initialized: true, items: [FollowUpItem(notice: correction, step: "x", state: FollowUpItem.no)])
    let (third, fresh3) = FollowUps.update(favorites: [bases], candidates: [correction], extracts: [:], previous: [bases.id: hidden])
    check(fresh3.isEmpty && third[bases.id]!.visible.isEmpty, "«No» la oculta para siempre")
    let answered = [bases.id: FollowUpState(initialized: true, items: [FollowUpItem(notice: correction, step: "x", state: FollowUpItem.yes)])]
    equal(FollowUps.keepAnswers(second, answered)[bases.id]?.items.first?.state ?? "", FollowUpItem.yes, "conserva la respuesta")
    let stored = FollowUps.Stored(lastCheck: 123, favorites: second)
    equal(FollowUps.parse(FollowUps.encode(stored)), stored, "se guarda como JSON")
    let boe = Data(#"{"schemaVersion":1,"items":{},"proveer":{"https://www.boe.es/a.pdf":{"items":["Una plaza de Administrativo/a, en turno libre."],"bases":{"fecha":"15/10/2026"}},"https://otro.es/b.pdf":{"items":["Una plaza de Administrativo/a, en turno libre."]}}}"#.utf8)
    let extracts = FollowUps.parseBoeExtracts(boe)
    equal(Array(extracts.keys), ["https://www.boe.es/a.pdf"], "solo extractos del BOE")
    equal(extracts.values.first?.basesDate, "15/10/2026", "fecha de las bases")
    let sources = FollowUps.sources(for: Source.code("BB")!, available: Source.all).map(\.code)
    check(sources.contains("DC") && sources.contains("ES") && !sources.contains("CB") && !sources.contains("VA"),
          "boletines de la comunidad y BOE, sin CIDO: \(sources)")
}

// Parejas reales revisadas a mano (las mismas que Android y backend/tests/test_seguimiento.py).
if CommandLine.arguments.count > 1 {
    let casesURL = URL(fileURLWithPath: CommandLine.arguments[1])
        .deletingLastPathComponent().appendingPathComponent("backend/tests/seguimiento_casos.json")
    if let data = try? Data(contentsOf: casesURL),
       let root = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
       let cases = root["cases"] as? [[String: Any]] {
        func item(_ o: [String: Any]) -> FollowUpMatcher.Item {
            let url = o["url"] as! String
            let ex = (o["extract"] as? [String: Any]).map {
                BoeExtract(items: $0["items"] as! [String], basesDate: $0["basesDate"] as? String)
            }
            return FollowUpMatcher.Item(url: url, title: o["title"] as! String, entity: o["entity"] as! String,
                                        date: o["date"] as! String, source: o["source"] as! String,
                                        cido: o["cido"] as? Bool ?? false, isBoe: url.hasPrefix("https://www.boe.es/"), extract: ex)
        }
        check(cases.count >= 20, "casos compartidos del seguimiento")
        for c in cases {
            let name = c["name"] as! String
            let cand = item(c["candidate"] as! [String: Any])
            equal(FollowUpMatcher.isFollowUp(item(c["favorite"] as! [String: Any]), cand), c["followUp"] as! Bool, name)
            if let step = c["step"] as? String { equal(cand.step, step, "trámite: \(name)") }
        }
    } else {
        check(false, "no se encuentra \(casesURL.path)")
    }
}

// MARK: Feeds publicados (docs/)

if CommandLine.arguments.count > 1 {
    let docs = URL(fileURLWithPath: CommandLine.arguments[1])
    var read = 0, total = 0, skipped: [String] = []
    for source in Source.all {
        let file = docs.appendingPathComponent(URL(string: source.feedURL)!.lastPathComponent)
        guard let data = try? Data(contentsOf: file) else { skipped.append(source.code); continue }
        do {
            total += try FeedReader.parse(data, source: source).notices.count
            read += 1
        } catch {
            check(false, "feed publicado de \(source.label) rechazado: \(error.localizedDescription)")
        }
    }
    print("Feeds publicados: \(read) válidos con \(total) anuncios" +
          (skipped.isEmpty ? "" : "; sin archivo: \(skipped.joined(separator: ", "))"))
}

if failures > 0 {
    print("\(failures) de \(checks) comprobaciones fallidas")
    exit(1)
}
print("OK: \(checks) comprobaciones del núcleo iOS")

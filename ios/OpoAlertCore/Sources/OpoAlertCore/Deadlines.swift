import Foundation

/// Plazo de presentación tal como lo escribe el anuncio (`DeadlineStore.kt`). `until` es la
/// fecha orientativa del último día, «como pronto» («AAAA-MM-DD»), que `backend/plazo_fin.py`
/// solo calcula cuando el plazo cuenta desde este mismo boletín.
public struct Deadline: Equatable, Sendable {
    public let days: Int
    public let kind: String
    public let text: String
    public let page: Int
    public var until: String? = nil
    public var label: String { "\(days) días \(kind)" }

    public init(days: Int, kind: String, text: String, page: Int, until: String? = nil) {
        self.days = days
        self.kind = kind
        self.text = text
        self.page = page
        self.until = until
    }
}

public struct InactiveDeadline: Equatable, Sendable {
    public let label: String
    public let announcement: URL?
}

/// `docs/plazos/<feed>.json`, un archivo por fuente (lo genera `backend/plazos.py`).
public enum Deadlines {
    private static let kinds: Set<String> = ["hábiles", "naturales"]

    public static func url(for source: Source) -> URL? {
        guard let slash = source.feedURL.lastIndex(of: "/") else { return nil }
        let base = source.feedURL[..<slash]
        let file = source.feedURL[source.feedURL.index(after: slash)...]
        return URL(string: "\(base)/plazos/\(file)")
    }

    private static func inactiveEntry(_ root: [String: Any], noticeURL: String) -> InactiveDeadline? {
        guard let entries = root["estados"] as? [String: Any],
              let item = entries[noticeURL] as? [String: Any] else { return nil }
        let label: String
        switch item["estado"] as? String {
        case "suspendido": label = "Plazo suspendido"
        case "sin_efecto": label = "Anuncio sin efecto"
        default: return nil
        }
        let announcement = (item["anuncio"] as? String).flatMap { link -> URL? in
            guard link.hasPrefix("https://www.boe.es/boe/dias/"), link.hasSuffix(".pdf") else { return nil }
            return URL(string: link)
        }
        return InactiveDeadline(label: label, announcement: announcement)
    }

    public static func parseInactive(_ data: Data) -> [String: InactiveDeadline] {
        guard let root = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              root["schemaVersion"] as? Int == 1,
              let entries = root["estados"] as? [String: Any] else { return [:] }
        return entries.reduce(into: [:]) { result, entry in
            result[entry.key] = inactiveEntry(root, noticeURL: entry.key)
        }
    }

    public static func inactive(for source: Source, session: URLSession = .shared) async -> [String: InactiveDeadline] {
        guard let data = await file(for: source, session: session) else { return [:] }
        return parseInactive(data)
    }

    /// Las mismas comprobaciones que el servidor: si algo no encaja, no se muestra.
    public static func parse(_ data: Data, noticeURL: String) -> Deadline? {
        guard let root = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              root["schemaVersion"] as? Int == 1,
              inactiveEntry(root, noticeURL: noticeURL) == nil,
              let items = root["items"] as? [String: Any],
              let item = items[noticeURL] as? [String: Any],
              let days = item["days"] as? Int, (1...90).contains(days),
              let kind = item["kind"] as? String, kinds.contains(kind),
              let page = item["page"] as? Int, page >= 1,
              let text = (item["text"] as? String)?.trimmingCharacters(in: .whitespacesAndNewlines),
              (20...400).contains(text.count) else { return nil }
        return Deadline(days: days, kind: kind, text: text, page: page,
                        until: AgendaDates.valid(item["hasta"] as? String))
    }

    /// Sede electrónica de quien convoca, copiada del anuncio (campo `sedes`;
    /// `DeadlineStore.parseSede` en Android). Solo HTTPS y un dominio con forma normal.
    public static func parseSede(_ data: Data, noticeURL: String) -> URL? {
        guard let root = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              root["schemaVersion"] as? Int == 1,
              inactiveEntry(root, noticeURL: noticeURL) == nil,
              let sedes = root["sedes"] as? [String: Any],
              let link = sedes[noticeURL] as? String,
              link.hasPrefix("https://"), link.count <= 120 else { return nil }
        var host = String(link.dropFirst("https://".count).prefix { $0 != "/" })
        if host.hasPrefix("www.") { host.removeFirst(4) }
        guard host.range(of: #"^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+(es|cat|gal|eus|org|com|net|eu|online|info)$"#,
                         options: .regularExpression) != nil else { return nil }
        return URL(string: link)
    }

    public static func fetch(for notice: Notice, session: URLSession = .shared) async -> Deadline? {
        guard !notice.isProcedureUpdate, let data = await file(for: notice, session: session) else { return nil }
        return parse(data, noticeURL: notice.url)
    }

    /// Plazo, sede y estado con una sola descarga.
    public static func fetchDetails(for notice: Notice, session: URLSession = .shared) async -> (Deadline?, URL?, InactiveDeadline?) {
        guard let data = await file(for: notice, session: session) else { return (nil, nil, nil) }
        return (notice.isProcedureUpdate ? nil : parse(data, noticeURL: notice.url),
                parseSede(data, noticeURL: notice.url), parseInactive(data)[notice.url])
    }

    public static func fetchBoth(for notice: Notice, session: URLSession = .shared) async -> (Deadline?, URL?) {
        let (deadline, sede, _) = await fetchDetails(for: notice, session: session)
        return (deadline, sede)
    }

    /// Plazas de los extractos del BOE (seguimiento de favoritas).
    public static func boeExtracts(session: URLSession = .shared) async -> [String: BoeExtract] {
        guard let url = url(for: Source.boe), url.scheme == "https", url.host == "mjtbapps.github.io" else { return [:] }
        var request = URLRequest(url: url, cachePolicy: .useProtocolCachePolicy, timeoutInterval: 15)
        request.setValue("OpoAlert-iOS/1.0", forHTTPHeaderField: "User-Agent")
        guard let (data, response) = try? await session.data(for: request),
              (response as? HTTPURLResponse)?.statusCode == 200, data.count < 3_000_000 else { return [:] }
        return FollowUps.parseBoeExtracts(data)
    }

    private static func file(for notice: Notice, session: URLSession) async -> Data? {
        guard OfficialDocument.isPdf(notice) else { return nil }
        return await file(for: Source.of(notice), session: session)
    }

    private static func file(for source: Source, session: URLSession) async -> Data? {
        guard let url = url(for: source), url.scheme == "https", url.host == "mjtbapps.github.io" else { return nil }
        // Caché normal de HTTP (GitHub Pages: 10 min). Con `.returnCacheDataElseLoad` el iPhone se
        // quedaba para siempre con el primer archivo y no veía los plazos ni las sedes nuevas.
        var request = URLRequest(url: url, cachePolicy: .useProtocolCachePolicy, timeoutInterval: 15)
        request.setValue("OpoAlert-iOS/1.0", forHTTPHeaderField: "User-Agent")
        guard let (data, response) = try? await session.data(for: request),
              (response as? HTTPURLResponse)?.statusCode == 200, data.count < 3_000_000 else { return nil }
        return data
    }
}

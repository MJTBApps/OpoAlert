import Foundation

/// Serializa cambios del mismo aviso, incluso si el sistema tarda en añadirlo.
@MainActor
public final class ReminderQueue {
    private var pending: [String: (id: UUID, task: Task<Void, Never>)] = [:]

    public init() {}

    @discardableResult
    public func replace(_ key: String, with action: @escaping @MainActor () async -> Void) -> Task<Void, Never> {
        let previous = pending[key]?.task
        let id = UUID()
        let task = Task<Void, Never> {
            if let previous { await previous.value }
            guard pending[key]?.id == id else { return }
            await action()
            if pending[key]?.id == id { pending[key] = nil }
        }
        pending[key] = (id, task)
        return task
    }
}

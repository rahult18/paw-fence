// Menu bar corgi. Reads what hook.py writes in ~/.corgi; the hook does all the enforcing.
import AppKit
import WebKit

let home = ProcessInfo.processInfo.environment["CORGI_HOME"].map { URL(fileURLWithPath: $0) }
    ?? FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent(".corgi")
let assets = Bundle.main.bundleURL  // the folder holding the binary, ui.html and icons/
let fencesFile = home.appendingPathComponent("fences.json")

func readJSON(_ url: URL) -> [String: Any]? {
    guard let data = try? Data(contentsOf: url) else { return nil }
    return try? JSONSerialization.jsonObject(with: data) as? [String: Any]
}

// nil means the file is there but unreadable. Never write over it: that would drop every fence.
func readFences() -> [String: Any]? {
    FileManager.default.fileExists(atPath: fencesFile.path) ? readJSON(fencesFile) : [:]
}

func writeJSON(_ object: [String: Any], _ url: URL) {
    try? JSONSerialization.data(withJSONObject: object).write(to: url, options: .atomic)
}

// shortcut: polls a few small files, switch to a file watcher if this ever shows up in Activity Monitor.
// shortcut: a session killed without SessionEnd lingers 12 hours.
func sessions() -> [[String: Any]] {
    let folder = home.appendingPathComponent("sessions")
    let names = (try? FileManager.default.contentsOfDirectory(atPath: folder.path)) ?? []
    let fences = readFences()
    return names.sorted().filter { $0.hasSuffix(".json") }.compactMap { name in
        var s = readJSON(folder.appendingPathComponent(name)) ?? [:]
        guard let id = s["id"] as? String, let project = s["project"] as? String,
              let t = s["t"] as? Double, Date().timeIntervalSince1970 - t < 43_200 else { return nil }
        let fence = fences?[project] as? [String] ?? []
        s["fence"] = fence.map { $0.replacingOccurrences(of: project + "/", with: "") }
        if fences == nil { s["broken"] = true }
        if let blocked = readJSON(home.appendingPathComponent("blocked/\(id)")) {
            s["blocked"] = blocked["path"]
            s["expandable"] = blocked["guard"] as? Bool == false && !fence.isEmpty
        }
        s["stopping"] = FileManager.default.fileExists(atPath: home.appendingPathComponent("stop/\(id)").path)
        s["t"] = nil  // changes on every event and would redraw the popover for nothing
        return s
    }
}

final class Corgi: NSObject, NSApplicationDelegate, NSPopoverDelegate, WKScriptMessageHandler {
    let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
    let popover = NSPopover()
    let dot = NSView(frame: NSRect(x: 22, y: 3, width: 6, height: 6))  // template icons cannot hold colour
    var web: WKWebView?
    var pose = "", hops = 0

    func applicationDidFinishLaunching(_ notification: Notification) {
        item.button?.target = self
        item.button?.action = #selector(toggle)
        dot.wantsLayer = true
        dot.layer?.cornerRadius = 3
        item.button?.addSubview(dot)
        popover.behavior = .transient
        popover.delegate = self
        Timer.scheduledTimer(withTimeInterval: 0.25, repeats: true) { [weak self] _ in self?.tick() }
        tick()
    }

    func tick() {
        let all = sessions()
        let next = all.contains { $0["blocked"] != nil } ? "bark"
            : all.contains { $0["state"] as? String == "needs" || $0["broken"] != nil } ? "alert"
            : all.isEmpty ? "sleepy" : "relaxed"
        if next != pose {
            pose = next
            hops = NSWorkspace.shared.accessibilityDisplayShouldReduceMotion ? 1 : 12  // move briefly, then rest
            item.button?.setAccessibilityLabel("Corgi: " + ["bark": "blocked an edit outside the fence",
                "alert": "needs your attention", "sleepy": "no sessions", "relaxed": "all quiet"][next]!)
            dot.isHidden = next != "bark" && next != "alert"
            dot.layer?.backgroundColor = (next == "bark" ? NSColor.systemRed : NSColor.systemYellow).cgColor
        }
        if hops > 0 {
            hops -= 1
            draw(lift: hops % 2 == 1 ? 2 : 0)
        }
        if let web, let data = try? JSONSerialization.data(withJSONObject: all) {
            web.evaluateJavaScript("render(\(String(decoding: data, as: UTF8.self)))")
        }
    }

    func draw(lift: CGFloat) {
        guard let art = NSImage(contentsOf: assets.appendingPathComponent("icons/\(pose).svg")) else {
            item.button?.title = "corgi"
            return
        }
        let image = NSImage(size: NSSize(width: 24, height: 20), flipped: false) { _ in
            art.draw(in: NSRect(x: 0, y: lift, width: 24, height: 18))
            return true
        }
        image.isTemplate = true
        item.button?.image = image
    }

    @objc func toggle() {
        if popover.isShown { return popover.performClose(nil) }
        guard let button = item.button else { return }
        let config = WKWebViewConfiguration()
        config.userContentController.add(self, name: "corgi")
        let view = WKWebView(frame: NSRect(x: 0, y: 0, width: 340, height: 320), configuration: config)
        let page = assets.appendingPathComponent("ui.html")
        view.loadFileURL(page, allowingReadAccessTo: page)
        web = view
        let controller = NSViewController()
        controller.view = view
        popover.contentViewController = controller
        popover.contentSize = view.frame.size
        popover.show(relativeTo: button.bounds, of: button, preferredEdge: .minY)
    }

    func popoverDidClose(_ notification: Notification) {  // free the web view's memory while closed
        popover.contentViewController = nil
        web = nil
    }

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        guard let body = message.body as? [String: Any], let action = body["do"] as? String else { return }
        if action == "quit" { NSApp.terminate(nil) }
        if action == "size", let height = body["h"] as? Double {
            popover.contentSize = NSSize(width: 340, height: min(height, 600))
        }
        // Take project and path from the session file, never from the page.
        guard let id = body["id"] as? String, let session = sessions().first(where: { $0["id"] as? String == id }),
              let project = session["project"] as? String else { return }
        switch action {
        case "stop":
            FileManager.default.createFile(atPath: home.appendingPathComponent("stop/\(id)").path, contents: nil)
        case "expand", "ack":
            // act only on the block the user actually saw
            guard let path = session["blocked"] as? String, path == body["path"] as? String else { return }
            if action == "expand", session["expandable"] as? Bool == true, var fences = readFences() {
                fences[project] = (fences[project] as? [String] ?? []) + [path]
                writeJSON(fences, fencesFile)
            }
            try? FileManager.default.removeItem(at: home.appendingPathComponent("blocked/\(id)"))
        case "unfence":
            guard var fences = readFences() else { return }
            fences[project] = nil
            writeJSON(fences, fencesFile)
        case "fence":
            popover.performClose(nil)
            DispatchQueue.main.async { self.drawFence(project) }
        default: break
        }
    }

    func drawFence(_ project: String) {
        let panel = NSOpenPanel()
        panel.directoryURL = URL(fileURLWithPath: project)
        panel.canChooseDirectories = true
        panel.allowsMultipleSelection = true
        panel.message = "Pick the folders and files the agent may change."
        panel.prompt = "Draw fence"
        NSApp.activate(ignoringOtherApps: true)
        if panel.runModal() == .OK, var fences = readFences() {
            fences[project] = panel.urls.map { $0.path }
            writeJSON(fences, fencesFile)
        }
    }
}

let app = NSApplication.shared
app.setActivationPolicy(.accessory)  // menu bar only, no Dock icon
let corgi = Corgi()
app.delegate = corgi
app.run()

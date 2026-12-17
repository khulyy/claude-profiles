// SPDX-License-Identifier: MIT
// Profile Link Router
//
// Claude Desktop hands sign-in back to the app through claude:// links, and macOS
// delivers them to ONE app. With several profiles installed that app is often the
// wrong one. This tiny background app owns the claude:// scheme and forwards every
// link to the profile you were last using.
//
//   --print-handler   print which app currently owns claude:// and exit
//   CLAUDE_PROFILES_ROUTER_DRY=1   log what would happen, change nothing (for tests)

import AppKit
import CoreServices

let ownID = "dev.claude-profiles.router"
let baseID = "com.anthropic.claudefordesktop"

let env = ProcessInfo.processInfo.environment
let home = env["CLAUDE_PROFILES_HOME"] ?? (NSHomeDirectory() + "/.claude-profiles")
let dry = env["CLAUDE_PROFILES_ROUTER_DRY"] == "1"
let logPath = home + "/router.log"
let statePath = home + "/router.state"

func log(_ message: String) {
    let line = "\(Date()) \(message)\n"
    try? FileManager.default.createDirectory(atPath: home, withIntermediateDirectories: true)
    if let handle = FileHandle(forWritingAtPath: logPath) {
        handle.seekToEndOfFile()
        handle.write(Data(line.utf8))
        handle.closeFile()
    } else {
        try? line.write(toFile: logPath, atomically: true, encoding: .utf8)
    }
}

func isProfile(_ id: String?) -> Bool {
    guard let id = id else { return false }
    return id == baseID || id.hasPrefix(baseID + ".")
}

func currentHandler() -> String? {
    LSCopyDefaultHandlerForURLScheme("claude" as CFString)?.takeRetainedValue() as String?
}

if CommandLine.arguments.contains("--print-handler") {
    print(currentHandler() ?? "none")
    exit(0)
}

final class Router: NSObject, NSApplicationDelegate {
    var last: String?

    func applicationDidFinishLaunching(_ notification: Notification) {
        last = (try? String(contentsOfFile: statePath, encoding: .utf8))?
            .trimmingCharacters(in: .whitespacesAndNewlines)
        log("router started; last=\(last ?? "")\(dry ? " (dry run)" : "")")

        NSWorkspace.shared.notificationCenter.addObserver(
            self, selector: #selector(appActivated(_:)),
            name: NSWorkspace.didActivateApplicationNotification, object: nil)
        if let front = NSWorkspace.shared.frontmostApplication?.bundleIdentifier, isProfile(front) {
            remember(front)
        }

        guard !dry else { return }
        claim()
        // Claude apps re-register themselves when they start; take the scheme back.
        Timer.scheduledTimer(withTimeInterval: 3, repeats: true) { _ in self.claim() }
    }

    @objc func appActivated(_ note: Notification) {
        let app = note.userInfo?[NSWorkspace.applicationUserInfoKey] as? NSRunningApplication
        if let id = app?.bundleIdentifier, isProfile(id) { remember(id) }
    }

    func remember(_ id: String) {
        guard id != last else { return }
        last = id
        try? id.write(toFile: statePath, atomically: true, encoding: .utf8)
    }

    func claim() {
        let current = currentHandler()
        if current != ownID {
            LSSetDefaultHandlerForURLScheme("claude" as CFString, ownID as CFString)
            log("reclaimed claude:// from \(current ?? "none")")
        }
    }

    func application(_ application: NSApplication, open urls: [URL]) {
        let id = last ?? baseID
        let appURL = NSWorkspace.shared.urlForApplication(withBundleIdentifier: id)
            ?? NSWorkspace.shared.urlForApplication(withBundleIdentifier: baseID)
        for url in urls {
            // Never log the URL itself: sign-in links carry one-time codes.
            if dry {
                log("would forward a claude:// link to \(id)")
                continue
            }
            guard let appURL = appURL else {
                log("no app found for \(id); dropped a claude:// link")
                continue
            }
            NSWorkspace.shared.open([url], withApplicationAt: appURL,
                                    configuration: NSWorkspace.OpenConfiguration()) { _, error in
                if let error = error { log("forward to \(id) failed: \(error.localizedDescription)") }
                else { log("forwarded a claude:// link to \(id)") }
            }
        }
    }
}

let app = NSApplication.shared
let delegate = Router()
app.delegate = delegate
app.setActivationPolicy(.accessory)
app.run()

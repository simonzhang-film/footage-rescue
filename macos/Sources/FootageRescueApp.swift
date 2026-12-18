import AppKit
import SwiftUI

final class AppDelegate: NSObject, NSApplicationDelegate {
    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.setActivationPolicy(.regular)
        NSApp.activate(ignoringOtherApps: true)
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        true
    }
}

@main
struct FootageRescueApp: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) var appDelegate
    @AppStorage("footageRescue.language") private var langRaw: String = AppLanguage.zh.rawValue

    private var lang: AppLanguage {
        AppLanguage(rawValue: langRaw) ?? .zh
    }

    var body: some Scene {
        WindowGroup(L10n(lang: lang).windowTitle) {
            ContentView()
                .preferredColorScheme(.dark)
        }
        .windowResizability(.contentMinSize)
        .defaultSize(width: 1060, height: 680)
        .commands {
            CommandMenu(L10n(lang: lang).menuLanguageSection) {
                Button(L10n(lang: lang).menuToggleLanguage) {
                    langRaw = lang.toggled.rawValue
                }
                .keyboardShortcut("l", modifiers: [.command])

                Divider()

                ForEach(AppLanguage.allCases) { item in
                    Button(item.displayName) {
                        langRaw = item.rawValue
                    }
                    .disabled(item == lang)
                }
            }
        }
    }
}

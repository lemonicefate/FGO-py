# Web console MVP: baseline and GUI inventory

Parent: #1. First vertical slice: #2.

Baseline: existing FGO-py v21.1.1 plus local OCR reliability and authenticated Qt bridge changes. Start the new console with `python fgoHeadless.py` from the source directory. It is a distinct entrypoint, not the upstream legacy web server. No Qt or Android connection is needed at startup. Select only an ADB-authorized device enumerated by the existing adapter. The access key is created in the user's local state directory; do not commit it. The listener binds only to 127.0.0.1. Updated entrypoints share a per-user controller lease; older installations do not participate, so close the old application before selecting its device. Do not expose ADB or the upstream web server.

## Feature inventory and disposition

| Existing GUI behavior | Web disposition |
|---|---|
| Select or enter device; status; reconnect | Home (#2); select authorized serial only. Device aliases and dual input/output devices are not part of the single-device MVP. |
| Screenshot window/save; key mapping | Home screenshot/tap/swipe (#3, #4); optional screenshot download and allowlisted key mapping in advanced controls (#8). |
| Main / operation, single Battle, Classic with Teamup | Home manual-position battle and repeat (#5); Classic and team editor/presets in advanced (#8). |
| Team index, auto-formation, AP refill type/count | Team/AP on home (#5); auto-formation in advanced (#8); same core semantics. |
| Pause, stop, stop after N battles | Home (#5); checkpoint acknowledgement and safe manual control (#6). |
| Chapter/quest selection, counts, queue add/remove/clear/reorder, weekly mission load | Existing catalog/queue (#7), weekly mission via advanced worker (#8); no new maps. Queue is in-memory, like the GUI. |
| Stop on defeat, bond CE, special drop count | Advanced (#8), preserve schedule semantics. |
| FP summon, lottery, mail, synthesis, summon history | Advanced (#8), allowlisted actions sharing worker lifecycle. |
| Aspect ratio override/reset, device benchmark | Advanced (#8), deliberate actions, idle-only. |
| Battle/Main statistics, material results, completion/error notifications | Existing result dictionaries and bounded logs (#5/#6); display in browser. No desktop notification, external webhook or background browser notification; summon-history image stays on host, result reports its location. |
| Open folder, always-on-top, close to tray, tray quit, system notifications, About/license | Host file access and desktop window/tray features are not exposed. Project/license link in advanced; stop server using Ctrl+C after stopping task. |
| Clipboard arbitrary Python execution | Intentionally not exposed via Web. Keep legacy local desktop behavior unchanged. |
| ExpBall link | Informational link only; separate project. |

## Control and error seams

The existing Device wraps Android plus detection setup; screenshot coordinates normalize to 1280x720. Core Operation extends Main with an optional supported quest queue; empty queue runs Main. Battle runs one battle. Schedule stop/pause is cooperative; pause flag alone does not prove worker quiescence. Fuse records recent detection frames and raises ScriptStop after repeated failures. Legacy kernel starts Guardian and Farming background threads on import: the headless runtime must explicitly gate them before importing the kernel for real tasks (#5/#6), so they cannot act during idle/manual control. Headless disables independent Guardian/Farming threads; auxiliary scripts run as explicit tasks through the shared worker. Headless startup does not import the battle kernel. Test the Flask public API with fake adapter and real worker transitions when added. Do not connect to a live device during offline regression.

Classic uses the original Teamup INI presets; the advanced JSON editor validates the original field dimensions and ranges, reads with literal_eval (never arbitrary eval), and writes explicit named presets atomically. DEFAULT is read-only. External edits are not coordinated with older desktop instances. Device geometry changes invalidate screenshots. Resetting the Android aspect ratio may require a fresh connection if the game is still adapting. Advanced scripts and AP refills can consume resources; verify the game screen and confirm before starting.

Existing Qt bridge remains a fallback, not the target controller. Upstream legacy web mode has no equivalent authentication and includes unsafe operations; do not deploy it for remote access. Windows integration, Android physical compatibility, and Linux deployment remain separate acceptance gates.

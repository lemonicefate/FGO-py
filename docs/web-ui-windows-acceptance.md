# Windows acceptance gate (#9)

Status: offline preflight and approved one-battle live acceptance passed; browser controls and desktop fallback subsequently verified. Remaining live navigation/interruption and failure gates are pending; do not close this issue on fixture evidence.

## Evidence, 2026-11-28

| Gate | Evidence | Result |
|---|---|---|
| Headless launch | Real Windows Python process, isolated temporary state directory, unused loopback port, no Android connection | PASS |
| Authentication and routes | Actual HTTP index 200, authenticated disconnected status, unauthenticated API 401, authenticated arbitrary-exec URL 404 | PASS |
| Single owner | Second updated entrypoint rejected with controller lease held; original installation left untouched | PASS (updated entrypoints only) |
| Regression | Python unittest discovery: 42 passed; Node browser-script tests: 5 passed | PASS |
| Catalog and queue | Existing metadata: 290 entries, original Operation constructed with selected IDs and AP wait setting without executing it | PASS (offline) |
| Advanced functions | 9 original operation/function mappings constructed; all 14 original Classic presets parsed, validated and INI round-trip tested in a temporary copy | PASS (offline) |
| Desktop fallback | Original MainWindow module imported under offscreen Qt with independent background workers disabled for the preflight | PASS (import only) |
| Real emulator | Device connection, current image, actual input, real battle/navigation, takeover during execution and full GUI fallback | PENDING |
| Linux / physical Android | Separate follow-up, not implied by Windows results | NOT TESTED |

## Local-only keyless console and Hallmark redesign (follow-up)

The headless console now loads its status and device list automatically; no manually entered credential is required. It still binds only to IPv4 loopback, rejects non-loopback peers and non-local Host headers, rejects cross-origin requests, and requires a fixed (non-secret) X-FGO-Console request header for API calls. This header prevents ordinary cross-site form submissions; it is not authentication. All local programs can call the API, so do not expose it through a LAN bind, a public tunnel, or a reverse proxy. Remote operation requires a separately reviewed authenticated access boundary (e.g. Tailscale with restricted identity and appropriate host/origin handling). The legacy Qt remote API is unchanged.

The single-page dashboard uses Hallmark's Rim material, with existing task and device controls retained, a manual-by-default game image, and a responsive split layout. The key input was intentionally removed. Visual comparison files are local-only, not tracked. Prior acceptance results above refer to the previous token-based revision.

### Keyless revision acceptance (#10)

- Local implementation revision `fc7ec80`; the keyless candidate was restarted on IPv4 loopback after the prior worker was confirmed idle and disconnected.
- Actual HTTP index 200; no key field or Bearer header in the page; local status and device-list requests succeed without a user credential. Missing request marker, mismatched Origin and non-local Host each returned 403.
- Hallmark static and served-URL render/kept sweep: 0 FAIL, 0 REFLEX, 0 WARN; desktop and 375px viewport checked. The intentionally removed key field is recorded. Python regression 43 passed, browser-script regression 5 passed.
- Operator subsequently connected the emulator and started a manual-position repeat task with AP refills disabled. Read-only polling confirmed the worker running, device available, and battle progression from Stage 1 into Stage 2 with turn/card-selection logs. No automated gesture, stop, restart, or new battle was requested by the reviewing agent. This verifies live startup and running status, not a completed battle or the remaining navigation/interruption gates.
- The live browser screenshot/gesture behavior after this revision was not re-exercised by the agent while the operator's task was active. Remote access, Linux and physical-device deployment remain separate work.

### Repeat battle and performance follow-up (#9, #11)

- Operator-started repeat task completed normally: 2 battles, 0 defeats, mean 11 turns, 432.504 s per battle, 911.708 s total. Logs showed two battle completions and `No Storm Pot`, with no AP refill or agent-driven game action. This does not cover the pending supported navigation or interrupted-task restart gates.
- Live keyless baseline, idle connected device: home 2–3 ms (3 curl samples), status 1543.7–1827.6 ms (5 samples), device enumeration 1546.5–1574.8 ms (3 curl samples), live PNG screenshot 2904.0–3178.4 ms (5 samples; 1280×720, approximately 1.35 MB). No screenshots were retained.
- Read-only profiling isolated ADB client construction (1373–1539 ms) from enumeration (35–39 ms); reusing the client returned fresh lists in 37–92 ms. Optimize the headless adapter by retaining the client, never its results, and discard it on error. Existing availability checks remain live and fail closed.
- After warming the enumerator, isolated Flask test client with real ADB enumeration and a stand-in selected device returned status in 35.6–39.6 ms and device lists in 36.2–39.9 ms (5 each, all HTTP 200). No device connection or game action was performed in this isolated test. This is not a deployed HTTP measurement or a screenshot benchmark.
- Full Python regression: 44 passed, including fresh list, disconnect and client recreation on failure.
- Deployment: after the operator disconnected the idle device, stopped only the previous managed Web process and fast-forwarded the candidate worktree to `c74539d`. New service verified on IPv4 loopback. Warm live HTTP measurements (five samples each): home 2.15–2.81 ms (mean 2.44 ms), device enumeration 37.62–48.60 ms (mean 41.94 ms), disconnected status 1.98–2.52 ms (mean 2.17 ms). One device enumerated; invalid marker, Origin and Host requests returned 403. The prior device-list baseline averaged 1559.05 ms, approximately 37 times slower.
- After operator reconnection, deployed `c74539d` reported idle, device available and manual ready. Five live connected HTTP status calls: 39.81–45.52 ms (mean 42.90 ms). Five live PNG captures: first 1671.54 ms, subsequent four 106.36–133.05 ms (mean 119.03 ms); all HTTP 200, approximately 1.36 MB. Prior baseline mean 3015.84 ms; compare warm captures separately from the first capture. No game actions or AP refills sent. Active battle CPU/GPU peaks remain unmeasured.

### Browser preview bandwidth (#12)

- Actual idle screenshot sampled in memory only, 1280×720: default PNG 1,356,498 bytes; JPEG quality 90 207,613 bytes (PSNR 42.49 dB); quality 95 267,596 bytes; WebP quality 90 163,326 bytes but slower encoding in this sample. Use JPEG quality 90 for normal browser preview via an explicit Accept header. Keep original PNG in controller, default PNG API and lossless error screenshot; frame identity, dimensions, timestamps and gesture guards unchanged. Downloads use the actual displayed format extension.
- Isolated Flask client with another real screenshot held in memory and a stand-in adapter (five samples per format): PNG 1,353,967 bytes, JPEG 207,703 bytes (84.66% smaller); JPEG conversion/response 31.90–39.47 ms, mean 35.93 ms, excluding capture and network. Both decode at 1280×720. No screenshot retained. This is not a live deployed JPEG endpoint measurement.
- Full regression: 46 Python and 5 browser-script tests passed. Tests verify original PNG bytes, JPEG geometry and frame identity, synthetic gesture compatibility, cached metadata and PNG error response.
- Deployed `1c04043` on loopback after safe idle disconnection. Actual ego lite browser acceptance: connected the emulator through the UI, default manual refresh (zero requests before click), decoded 1280×720 live JPEG, enabled auto refresh (three additional captures), then disabled (no additional captures after three seconds). First browser capture 2499 ms, three subsequent auto captures 190–249 ms. Alternating live browser fetches, three per format: PNG 1,598,381–1,632,287 bytes, 125–155 ms; JPEG 255,253–257,589 bytes, 157–180 ms; all HTTP 200 and both formats decoded 1280×720. Mean payload reduction approximately 84.2%. Actual browser download succeeded with filename `fgo-screenshot.jpg`; temporary artifact deleted. Auto refresh disabled at end, emulator connected and idle, no game gestures or resource consumption. Remaining Windows live navigation/interruption/failure gates and remote access are separate.

### Background polling and task controls (#16)

- Fixed periodic disabling of task controls: background status and preview reads no longer acquire the explicit-action busy lock. Action/frame epochs discard stale responses; mapped-key and pointer input still guard pending frame capture. No backend task safety changes.
- 57 Python tests and 7 browser-script tests passed. Delayed fixture status and screenshot tests verify takeover can be submitted before the background request returns, and stale responses cannot restore an obsolete state or frame.
- Frontend-only deployed via commit `140fb86` from source `6d4030a`, with unchanged headless PID and running operator-started battle. Real HTTPS ego lite browser observed 3 status polls over 6.5 seconds with zero disabled-state transitions for pause/stop/takeover/release. With automatic preview enabled, 3 status and 2 screenshot requests over another 6.5 seconds yielded zero disabled-state transitions for pause/stop/takeover. Test preview polling disabled and test browser space closed. No game gestures, task changes, extra battles, or resource use by the agent. Real iPhone interaction during a battle awaits operator confirmation.

Reproduce offline from source directory:
- `python -m unittest discover -s ../tests -q`
- From repository root: `node --test tests/test_headless_browser.cjs`
- `python fgoHeadless.py --port <unused-port>` in an isolated state directory; do not select a real device when another controller is active. For the keyless revision, send the fixed X-FGO-Console: 1 request header only to the loopback API; never forward this service to other hosts. Stop only the isolated test process after testing.

## Live sequence requiring operator approval

1. Confirm the existing GUI has no active task and exit it normally (including the tray). Do not force-terminate, stop the emulator, or change the installed version.
2. Start the candidate headless console on loopback with an authorized emulator, authenticate and capture the current frame. Check resolution and deliberately choose a benign screen before tap/swipe and optional two-second polling checks.
3. With operator approval for resource use, start a single manual-position battle with AP refills disabled. Check progress and safe pause acknowledgement, clean release, and explicit stop/restart; if manual input changes gameplay state, require restart.
4. Verify a supported quest selection/navigation against the existing list, and representative advanced settings/actions only with separate confirmation for resource-consuming operations. Record logs and any available error frame locally; no private screenshots or device information in public issue comments.
5. Stop the candidate, disconnect, and verify the existing GUI fallback. Leave the emulator unchanged except for expressly approved game actions.
6. Update #9 and #1 only after recording actual live acceptance, outstanding constraints, and regression evidence. Review unpublished baseline and private data before pushing code.

No live device connection, touch, battle, or installation change was performed during the offline preflight. Headless defaults to localhost; remote Tailscale deployment is not enabled by this gate.

## Live Windows acceptance, 2026-11-28

Operator explicitly approved normal desktop GUI exit, candidate Web UI startup and exactly one real battle with no apple or Saint Quartz AP refills.

| Live gate | Evidence | Result |
|---|---|---|
| Normal desktop handoff | Existing GUI idle; normal exit confirmed; emulator remained running; original installation not replaced | PASS |
| Connected candidate | Loopback Web UI, authenticated API, connected real Android emulator, supported game region detected | PASS |
| Current frame | Actual idle screenshot 1280x720; running cached screenshots available | PASS |
| Manual-position battle | repeat=1, appleTotal=0, teamIndex=0; one victory, zero defeats, ten turns, battle duration 423.057 s, total task duration 463.990 s | PASS |
| Safe takeover | During worker execution: acknowledged manual_takeover, manualReady=true, current screenshot available; clean release returned to running without game-changing manual input | PASS |
| End-of-task | outcome=completed, reason=Script Stopped: Stop Appointment Effected; state=idle, running=false, restartRequired=false; battle count=1; no Eat Apple log entries | PASS |
| Device remains available | Post-completion status: deviceAvailable=true, manualReady=true; emulator remains running | PASS |
| Further live interaction | Benign tap/drag, browser polling/rendering, supported navigation/queue execution, advanced actions, explicit interrupted stop/restart, live error case and full desktop relaunch | PENDING |

Candidate remains running on localhost, connected and idle for the operator. No second battle was started. The actual HTTP API was exercised; this does not constitute a full browser-interaction E2E pass. An initial JAVACAP socket attempt failed, but capture fallback succeeded. Normal quest entry cost is distinct from AP refill use. No private screenshots, tokens, device serials, or private configuration are included here. #9 remains open for remaining live gates; no Linux or physical Android claim.

## Follow-up browser and desktop acceptance, 2026-11-28

| Gate | Evidence | Result |
|---|---|---|
| Browser login and image rendering | Actual Chromium-based browser authenticated locally; game image decoded at 1280x720; manual refresh default | PASS |
| Opt-in screenshot polling | Browser resource entries: 1 before enabling, 3 after enabling, unchanged at 3 after disabling and waiting three seconds | PASS |
| Actual tap | Browser pointer clicked Close on repeat-battle confirmation; accepted gesture, screenshot refresh, game returned to map; no additional battle | PASS |
| Actual drag | Browser pointer down/move/up over blank map; gesture accepted and post-action screenshot returned; no obvious persistent map displacement | PARTIAL (delivery verified, visible movement unconfirmed) |
| Queue controls | Actual browser loaded 290 quest entries, added two items, reordered, removed and cleared; restored original empty queue and manual selection | PASS (configuration only) |
| Advanced settings | Browser loaded 14 original presets, read the existing Classic preset fields, saved unchanged advanced settings | PASS (configuration only) |
| Responsive layout | Actual browser emulated 390px viewport: scroll width 390px, single-column layout, image 324x182.25px; desktop two-column layout | PASS (emulated viewport, not a physical phone) |
| Desktop fallback | Disconnected and stopped idle candidate, launched updated GUI entrypoint read-only, selected real emulator, idle main window verified, normal exit, restarted candidate and reconnected | PASS |
| Live negative API checks | Unauthorized 401; unknown route 404; stale frame and stale task stop 409; invalid settings and unknown quest 400; runtime state unchanged | PASS |
| Regression rerun | 42 Python and 5 browser-script tests passed | PASS |

The browser's full-page capture command timed out; actual DOM, resource entries, rendered game image extracted from its canvas and observed game state were used instead. Browser QA session was closed. Candidate is again connected and idle; repeat=1, appleTotal=0, original empty queue. No additional battle or resource-consuming action occurred.

Remaining: visible map movement on a known draggable surface; actual supported navigation/battle, active stop/restart, live failure case, and advanced action execution. The last three have offline coverage but are not asserted as real-game passes. Do not deliberately break a live device or start another resource-consuming action without operator authorization. The advanced benchmark also sends touches by default, so it is not assumed to be read-only.

Initial public-source screening of added lines in unpublished history found no matches for common secret formats, private IPv4 addresses, known local hostnames, or Windows user/tool absolute paths. No tracked token/config or gameplay log was found other than the existing log directory placeholder. This is a limited pattern scan, not comprehensive secret detection; source remains local pending publication approval.

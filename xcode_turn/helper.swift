// The only program Apple's Xcode service gets an approval for (D-081).
//
// It does four things and nothing else:
//   1. It takes the seat, the one lock for Xcode on this Mac. If somebody has it, this ends with 75.
//   2. It starts Apple's connection, `mcpbridge`, and no other program.
//   3. It passes on only the tools listed below, only for the crew's own fixed copy of the app, and only
//      while that copy's settings file is exactly the one it was built with.
//   4. It ends the connection when it ends itself, or when whoever started it goes away.
//
// Everything that may change is outside: the line, cleaning up, the pictures. An approval belongs to this
// file's exact compiled content, so any change here needs a new one from the owner.
//
// Its fixed values (`Fixed.seat` and so on) are compiled in by build_helper.py from a file on this Mac, so
// no argument, variable or file can point it somewhere else later.
//
// It reads one JSON request a line and writes one JSON answer a line:
//   {"id": 1, "do": "connect"}                                      starts Apple's connection
//   {"id": 2, "do": "open"}                                         opens the fixed copy's project
//   {"id": 3, "do": "call", "tool": "...", "arguments": {...}}      uses one of the listed tools
//   {"id": 4, "do": "disconnect"}                                   ends the connection, keeps the seat
// Answers: {"id": 1, "ok": true, "result": {...}} or {"id": 1, "ok": false, "error": "..."}.
// The first line it writes, without being asked, is {"ready": true, "pid": ...}: it has the seat.

import Darwin
import Foundation

typealias Object = [String: Any]

struct Refused: Error {
  let why: String
  init(_ why: String) { self.why = why }
}

// The tools, and for each one the arguments that may be passed on. `workspaceIdentifier` is in none of
// them: the helper adds it itself, so nobody can name another project.
let tools: [String: Set<String>] = [
  "BuildProject": ["buildForTesting"],
  "DeviceInteractionEndSession": ["interactionSessionKey"],
  "DeviceInteractionInstallAndRun": ["interactionSessionKey", "commandLineArguments"],
  "DeviceInteractionStartWorkspaceSession": ["sessionIdentifier", "deviceIdentifier"],
  "DeviceInteractionSynthesize": ["interactSessionKey", "interactionCommand", "activationBundleId"],
  "GetBuildLog": ["severity", "pattern", "glob"],
  "GetConsoleOutput": [
    "contextLines", "includeMetadata", "launchSessionReference", "oslogSeverity", "outputType", "pattern", "tailLimit",
  ],
  "GetTargetBuildSettings": ["targetName", "buildSettingNames"],
  "RenderPreview": [
    "sourceFilePath", "previewDefinitionIndexInFile", "previewCanvasControlOverrides", "previewLocalizationOverride",
    "preferredRenderDestination", "previewVariantOverrides", "displayMode", "snapshotDelay", "timeout",
  ],
  "RunProject": [],
  "StopProject": [],
  "XcodeCloseWorkspace": [],
  "XcodeListRunDestinations": ["includeIncompatible"],
  "XcodeListSchemes": [],
  "XcodeSwitchRunDestination": ["displayTitle"],
  "XcodeSwitchScheme": ["schemeName"],
]
// These two work on a device session and don't know the project.
let withoutWorkspace: Set<String> = ["DeviceInteractionEndSession", "DeviceInteractionSynthesize"]

// MARK: Reading and writing lines

func write(_ object: Object, to descriptor: Int32) -> Bool {
  guard var data = try? JSONSerialization.data(withJSONObject: object, options: [.sortedKeys, .withoutEscapingSlashes])
  else { return false }
  data.append(10)
  return data.withUnsafeBytes { bytes in
    var sent = 0
    while sent < bytes.count {
      let count = Darwin.write(descriptor, bytes.baseAddress! + sent, bytes.count - sent)
      if count < 0 && errno == EINTR { continue }
      if count <= 0 { return false }
      sent += count
    }
    return true
  }
}

func complain(_ why: String) {
  FileHandle.standardError.write(Data("xcode helper: \(why)\n".utf8))
}

/// Collects what arrives on a pipe and gives it back line by line.
struct Lines {
  private var rest = Data()

  /// The whole lines that are there now, or nil when the other side is gone.
  mutating func read(from descriptor: Int32) -> [Data]? {
    var buffer = [UInt8](repeating: 0, count: 65536)
    let count = Darwin.read(descriptor, &buffer, buffer.count)
    if count < 0 && errno == EINTR { return [] }
    if count <= 0 { return nil }
    rest.append(contentsOf: buffer[0..<count])
    var lines: [Data] = []
    while let end = rest.firstIndex(of: 10) {
      lines.append(rest.subdata(in: rest.startIndex..<end))
      rest = rest.subdata(in: rest.index(after: end)..<rest.endIndex)
    }
    return lines
  }
}

// MARK: The seat

/// Takes the seat, or says why not. The lock is macOS's own, so it's free again the moment this process ends,
/// however it ends. Apple's connection doesn't inherit it.
func takeSeat() -> Int32 {
  let seat = open(Fixed.seat, O_RDWR | O_CREAT | O_CLOEXEC | O_NOFOLLOW, 0o600)
  guard seat >= 0 else {
    complain("can't open the seat's file (\(String(cString: strerror(errno))))")
    exit(2)
  }
  guard flock(seat, LOCK_EX | LOCK_NB) == 0, isTheSeat(seat) else {
    complain("somebody else has the seat")
    exit(75)
  }
  let holder = Data("{\"pid\": \(getpid()), \"what\": \"a turn in Xcode\"}\n".utf8)
  ftruncate(seat, 0)
  _ = holder.withUnsafeBytes { pwrite(seat, $0.baseAddress!, $0.count, 0) }
  return seat
}

/// A file that was deleted and made again would be a second seat. So the locked file has to be the one at the path.
func isTheSeat(_ seat: Int32) -> Bool {
  var held = stat()
  var there = stat()
  return fstat(seat, &held) == 0 && lstat(Fixed.seat, &there) == 0 && held.st_ino == there.st_ino
    && held.st_dev == there.st_dev
}

// MARK: The fixed copy

/// The copy is where it should be, and its settings file is exactly the one compiled in.
func checkCopy() throws {
  for path in [Fixed.project, Fixed.settingsFile] {
    guard let real = realpath(path, nil) else { throw Refused("the fixed copy has no \(path)") }
    defer { free(real) }
    guard String(cString: real) == path else { throw Refused("\(path) leads somewhere else") }
  }
  guard let settings = FileManager.default.contents(atPath: Fixed.settingsFile),
    settings == Data(Fixed.settings.utf8)
  else { throw Refused("the fixed copy's settings file isn't the one this was built with") }
}

/// What is passed on to a tool, or a refusal.
func checked(_ tool: String, _ arguments: Object) throws -> Object {
  guard let allowed = tools[tool] else { throw Refused("the tool \(tool) isn't allowed") }
  if let extra = arguments.keys.sorted().first(where: { !allowed.contains($0) }) {
    throw Refused("\(tool) may not be given \(extra)")
  }
  if tool == "RenderPreview" {
    guard let file = arguments["sourceFilePath"] as? String, file.hasSuffix(".swift"), !file.hasPrefix("/"),
      !file.hasPrefix("~"), !file.split(separator: "/").contains("..")
    else { throw Refused("a preview needs a .swift file inside the project") }
  }
  if let bundle = arguments["activationBundleId"] {
    guard let bundle = bundle as? String, Fixed.bundleIDs.contains(bundle) else {
      throw Refused("only the fixed copy's own app may be opened")
    }
  }
  if let given = arguments["commandLineArguments"] {
    guard let given = given as? [String], given.allSatisfy({ Fixed.launchArguments.contains($0) }) else {
      throw Refused("only the launch arguments this was built with are allowed")
    }
  }
  return arguments
}

// MARK: Apple's connection

// Read by the signal handler, so it's a plain number outside everything else.
nonisolated(unsafe) var bridgeProcess: pid_t = 0

final class Bridge {
  let input: Int32
  let output: Int32
  var lines = Lines()

  init() throws {
    var toBridge: [Int32] = [0, 0]
    var fromBridge: [Int32] = [0, 0]
    guard pipe(&toBridge) == 0, pipe(&fromBridge) == 0 else { throw Refused("no pipe for Apple's connection") }
    var actions: posix_spawn_file_actions_t?
    var attributes: posix_spawnattr_t?
    posix_spawn_file_actions_init(&actions)
    posix_spawnattr_init(&attributes)
    defer {
      posix_spawn_file_actions_destroy(&actions)
      posix_spawnattr_destroy(&attributes)
    }
    posix_spawn_file_actions_adddup2(&actions, toBridge[0], 0)
    posix_spawn_file_actions_adddup2(&actions, fromBridge[1], 1)
    posix_spawn_file_actions_adddup2(&actions, 2, 2)
    // Nothing else is inherited: not the seat, and not the pipe to whoever started this.
    posix_spawnattr_setflags(&attributes, Int16(POSIX_SPAWN_CLOEXEC_DEFAULT))

    // A short, fixed environment, so that no variable can send it to another Xcode.
    let now = ProcessInfo.processInfo.environment
    let passed = ["HOME", "USER", "LOGNAME", "TMPDIR"].compactMap { name in now[name].map { "\(name)=\($0)" } }
    var environment = (passed + ["PATH=/usr/bin:/bin", "LANG=en_US.UTF-8"]).map { strdup($0) } + [nil]
    var words = [strdup(Fixed.bridge), nil]
    defer { (environment + words).forEach { free($0) } }
    var process: pid_t = 0
    let failed = posix_spawn(&process, Fixed.bridge, &actions, &attributes, &words, &environment)
    close(toBridge[0])
    close(fromBridge[1])
    guard failed == 0 else {
      close(toBridge[1])
      close(fromBridge[0])
      throw Refused("Apple's connection didn't start (\(String(cString: strerror(failed))))")
    }
    bridgeProcess = process
    input = toBridge[1]
    output = fromBridge[0]
  }

  /// Ends it: first by closing its input, then with a signal, then for certain.
  func end() {
    close(input)
    close(output)
    let process = bridgeProcess
    for (signal, tries) in [(Int32(0), 20), (SIGTERM, 20), (SIGKILL, 50)] {
      if signal != 0 { kill(process, signal) }
      for _ in 0..<tries {
        if waitpid(process, nil, WNOHANG) != 0 {
          bridgeProcess = 0
          return
        }
        usleep(100_000)
      }
    }
    bridgeProcess = 0
  }
}

// MARK: Passing requests on

final class Helper {
  /// What a request that is still open was for.
  enum Purpose { case connect, open, call(String) }

  let seat: Int32
  var bridge: Bridge?
  var connected = false
  var workspace: String?
  var number = 0
  var waiting: [Int: (id: Any, purpose: Purpose)] = [:]

  init(seat: Int32) { self.seat = seat }

  func answer(_ id: Any, _ result: Any) { reply(["id": id, "ok": true, "result": result]) }
  func refuse(_ id: Any, _ why: String) { reply(["id": id, "ok": false, "error": why]) }
  func reply(_ object: Object) { if !write(object, to: 1) { end(0) } }

  func end(_ code: Int32) -> Never {
    bridge?.end()
    exit(code)
  }

  func send(_ method: String, _ parameters: Object, for id: Any, _ purpose: Purpose) throws {
    guard let bridge else { throw Refused("not connected yet") }
    number += 1
    waiting[number] = (id, purpose)
    let request: Object = ["jsonrpc": "2.0", "id": number, "method": method, "params": parameters]
    if !write(request, to: bridge.input) { lostBridge() }
  }

  /// One request from whoever started this.
  func handle(_ line: Data) {
    guard let request = (try? JSONSerialization.jsonObject(with: line)) as? Object else {
      return refuse(NSNull(), "that isn't a JSON request")
    }
    let id = request["id"] ?? NSNull()
    do {
      guard isTheSeat(seat) else {
        refuse(id, "the seat's file was replaced, so this can't be sure to be alone")
        end(75)
      }
      switch request["do"] as? String {
      case "connect":
        guard bridge == nil else { throw Refused("already connected") }
        try checkCopy()
        bridge = try Bridge()
        try send(
          "initialize",
          [
            "protocolVersion": "2025-06-18", "capabilities": Object(),
            "clientInfo": ["name": "crewcontrol-xcode-helper", "version": "1"],
          ], for: id, .connect)
      case "open":
        guard connected else { throw Refused("not connected yet") }
        try checkCopy()
        try use("XcodeOpenWorkspace", ["path": Fixed.project], for: id, .open)
      case "call":
        guard connected else { throw Refused("not connected yet") }
        guard let tool = request["tool"] as? String else { throw Refused("no tool was named") }
        var arguments = try checked(tool, request["arguments"] as? Object ?? [:])
        try checkCopy()
        if !withoutWorkspace.contains(tool) {
          guard let workspace else { throw Refused("the project isn't open yet") }
          arguments["workspaceIdentifier"] = workspace
        }
        try use(tool, arguments, for: id, .call(tool))
      case "disconnect":
        lostBridge()
        answer(id, Object())
      default:
        throw Refused("it can only connect, open, call and disconnect")
      }
    } catch let refusal as Refused {
      refuse(id, refusal.why)
    } catch {
      refuse(id, "\(error)")
    }
  }

  func use(_ tool: String, _ arguments: Object, for id: Any, _ purpose: Purpose) throws {
    try send("tools/call", ["name": tool, "arguments": arguments], for: id, purpose)
  }

  /// One message from Apple's connection.
  func receive(_ line: Data) {
    guard let message = (try? JSONSerialization.jsonObject(with: line)) as? Object, let bridge else { return }
    if let method = message["method"] as? String {
      // A question from Apple's side. It gets a polite no, or it might wait for ever. A notice has no id.
      guard let id = message["id"] else { return }
      let said: Object =
        method == "ping" ? ["result": Object()] : ["error": ["code": -32601, "message": "not supported"]]
      _ = write(said.merging(["jsonrpc": "2.0", "id": id]) { first, _ in first }, to: bridge.input)
      return
    }
    guard let number = message["id"] as? Int, let (id, purpose) = waiting.removeValue(forKey: number) else { return }
    if let error = message["error"] {
      let why = (error as? Object)?["message"] as? String ?? "\(error)"
      return refuse(id, "Apple's service: \(why)")
    }
    let result = message["result"] as? Object ?? [:]
    switch purpose {
    case .connect:
      connected = write(["jsonrpc": "2.0", "method": "notifications/initialized"], to: bridge.input)
    case .open:
      if result["isError"] as? Bool != true { workspace = identifier(in: result) }
      if workspace == nil {
        return refuse(id, "the project didn't open. Apple's service: \(text(of: result))")
      }
    case .call(let tool):
      if tool == "XcodeCloseWorkspace" && result["isError"] as? Bool != true { workspace = nil }
    }
    answer(id, result)
  }

  func text(of result: Object) -> String {
    (result["content"] as? [Object] ?? []).compactMap { $0["text"] as? String }.joined(separator: "\n")
  }

  /// The opened project's identifier: from the structured answer, or from the same JSON sent as text.
  func identifier(in result: Object) -> String? {
    let asText = (try? JSONSerialization.jsonObject(with: Data(text(of: result).utf8))) as? Object
    return [result["structuredContent"] as? Object, asText].compactMap { $0?["workspaceIdentifier"] as? String }.first
  }

  /// The connection is over. Whoever still waits for an answer is told.
  func lostBridge() {
    bridge?.end()
    bridge = nil
    connected = false
    workspace = nil
    let left = waiting
    waiting = [:]
    for (_, request) in left.sorted(by: { $0.key < $1.key }) { refuse(request.id, "Apple's connection ended") }
  }

  func run() -> Never {
    var requests = Lines()
    while true {
      var watched = [pollfd(fd: 0, events: Int16(POLLIN), revents: 0)]
      if let bridge { watched.append(pollfd(fd: bridge.output, events: Int16(POLLIN), revents: 0)) }
      if poll(&watched, nfds_t(watched.count), -1) < 0 { continue }
      if watched.count > 1, watched[1].revents != 0 {
        if let lines = bridge?.lines.read(from: watched[1].fd) {
          lines.forEach(receive)
        } else {
          lostBridge()
        }
      }
      if watched[0].revents != 0 {
        // Whoever started this is gone, so the turn is over.
        guard let lines = requests.read(from: 0) else { end(0) }
        lines.forEach(handle)
      }
    }
  }
}

// MARK: Start

signal(SIGPIPE, SIG_IGN)
for number in [SIGTERM, SIGHUP, SIGINT] {
  signal(number) { number in
    if bridgeProcess > 0 { kill(bridgeProcess, SIGTERM) }
    _exit(128 + number)
  }
}
let helper = Helper(seat: takeSeat())
helper.reply(["ready": true, "pid": Int(getpid())])
helper.run()

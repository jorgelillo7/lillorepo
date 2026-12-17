// One WKWebView driven by JSON lines on stdin; replies and console errors as JSON lines on stdout.
import AppKit
import WebKit
setvbuf(stdout, nil, _IOLBF, 0)
func say(_ o: [String: Any]) {
  if let d = try? JSONSerialization.data(withJSONObject: o, options: [.fragmentsAllowed]) { print(String(data: d, encoding: .utf8)!) }
}
final class Page: NSObject, WKNavigationDelegate, WKScriptMessageHandler {
  let web: WKWebView
  let window: NSWindow
  var onLoad: (() -> Void)?
  override init() {
    let conf = WKWebViewConfiguration()
    conf.websiteDataStore = .nonPersistent()
    conf.mediaTypesRequiringUserActionForPlayback = []
    let hook = """
    (() => { const tell = (m) => window.webkit.messageHandlers.err.postMessage(String(m));
      const was = console.error; console.error = (...a) => { tell(a.map((x) => x?.stack ?? String(x)).join(' ')); was(...a); };
      addEventListener('error', (e) => tell(e.message || ('failed to load ' + (e.target?.src || e.target?.href))), true);
      addEventListener('securitypolicyviolation', (e) => tell('CSP ' + e.violatedDirective + ' ' + e.blockedURI));
      addEventListener('unhandledrejection', (e) => tell(e.reason?.stack ?? e.reason)); })();
    """
    conf.userContentController.addUserScript(WKUserScript(source: hook, injectionTime: .atDocumentStart, forMainFrameOnly: true))
    web = WKWebView(frame: NSRect(x: 0, y: 0, width: 1400, height: 900), configuration: conf)
    window = NSWindow(contentRect: NSRect(x: -6000, y: 0, width: 1400, height: 900), styleMask: [.borderless], backing: .buffered, defer: false)
    super.init()
    conf.userContentController.add(self, name: "err")
    let occlusion = NSSelectorFromString("_setWindowOcclusionDetectionEnabled:")
    if web.responds(to: occlusion) {
      typealias F = @convention(c) (AnyObject, Selector, Bool) -> Void
      unsafeBitCast(web.method(for: occlusion), to: F.self)(web, occlusion, false)
    }
    web.navigationDelegate = self
    window.contentView = web
    window.orderBack(nil)
  }
  func userContentController(_ c: WKUserContentController, didReceive m: WKScriptMessage) { say(["error": "\(m.body)"]) }
  func webView(_ w: WKWebView, didFinish n: WKNavigation!) { onLoad?(); onLoad = nil }
  func webView(_ w: WKWebView, didFail n: WKNavigation!, withError e: Error) { say(["error": "navigation: \(e)"]); onLoad?(); onLoad = nil }
  func webView(_ w: WKWebView, didFailProvisionalNavigation n: WKNavigation!, withError e: Error) { say(["error": "navigation: \(e)"]); onLoad?(); onLoad = nil }
  func webViewWebContentProcessDidTerminate(_ w: WKWebView) { say(["error": "the page's process died"]) }
  func run(_ q: [String: Any]) {
    let id = q["id"] as! Int
    switch q["do"] as! String {
    case "go":
      onLoad = { say(["id": id]) }
      web.load(URLRequest(url: URL(string: q["url"] as! String)!))
    case "size":
      let s = NSSize(width: q["w"] as! Double, height: q["h"] as! Double)
      window.setContentSize(s); web.setFrameSize(s); say(["id": id])
    case "shot":
      let c = WKSnapshotConfiguration(); c.afterScreenUpdates = true
      web.takeSnapshot(with: c) { image, e in
        guard let t = image?.tiffRepresentation, let png = NSBitmapImageRep(data: t)?.representation(using: .png, properties: [:]) else { say(["id": id, "fault": "\(String(describing: e))"]); return }
        say(["id": id, "data": png.base64EncodedString()])
      }
    default:
      web.evaluateJavaScript(q["js"] as! String) { v, e in
        if let e = e as NSError? { say(["id": id, "fault": "\(e.userInfo["WKJavaScriptExceptionMessage"] ?? e.localizedDescription)"]) }
        else { say(["id": id, "value": v ?? NSNull()]) }
      }
    }
  }
}
let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let page = Page()
Thread.detachNewThread {
  while let line = readLine() {
    if let q = try? JSONSerialization.jsonObject(with: Data(line.utf8)) as? [String: Any] { DispatchQueue.main.async { page.run(q) } }
  }
  exit(0)
}
app.run()

(() => {
  "use strict";

  const PYODIDE_VERSION = "0.27.7";
  const MAX_SOURCE_CHARS = 20000;
  const RUN_TIMEOUT_MS = 90000;
  let activeFrame = null;
  let runTimer = null;
  let busy = false;

  const starterCode = `def calculate_average(numbers):
    if not numbers:
        return 0
    return sum(numbers) / len(numbers)

marks = [80, 90, 70, 100]
print("Average marks:", calculate_average(marks))
`;

  const starterTests = `import unittest

class TestCalculateAverage(unittest.TestCase):
    def test_normal_numbers(self):
        self.assertEqual(calculate_average([80, 90, 70, 100]), 85)

    def test_empty_list(self):
        self.assertEqual(calculate_average([]), 0)

    def test_negative_numbers(self):
        self.assertEqual(calculate_average([-2, -4]), -3)

    def test_decimal_numbers(self):
        self.assertAlmostEqual(calculate_average([1.5, 2.5]), 2.0)

result = unittest.TextTestRunner(verbosity=2).run(
    unittest.defaultTestLoader.loadTestsFromTestCase(TestCalculateAverage)
)
print("RG_TESTS_OK=" + str(result.wasSuccessful()))
if not result.wasSuccessful():
    raise AssertionError("One or more tests failed")
`;

  function el(tag, attrs = {}, text = "") {
    const node = document.createElement(tag);
    Object.entries(attrs).forEach(([key, value]) => {
      if (key === "className") node.className = value;
      else if (key === "hidden") node.hidden = value;
      else node.setAttribute(key, value);
    });
    if (text) node.textContent = text;
    return node;
  }

  function buildLab() {
    if (document.getElementById("rg-python-lab")) return;
    const modal = el("section", { id: "rg-python-lab", className: "rg-python-lab", hidden: true, role: "dialog", "aria-modal": "true", "aria-labelledby": "rg-python-title" });
    const panel = el("div", { className: "rg-python-panel" });
    const head = el("div", { className: "rg-python-head" });
    const titleWrap = el("div");
    titleWrap.append(el("strong", { id: "rg-python-title" }, "RG Python Lab"));
    titleWrap.append(el("p", {}, "Python कोड को सुरक्षित browser sandbox में चलाएँ और टेस्ट करें।"));
    const close = el("button", { type: "button", className: "rg-python-close", "aria-label": "Close Python Lab" }, "×");
    close.addEventListener("click", closeLab);
    head.append(titleWrap, close);

    const note = el("div", { className: "rg-python-note" }, "सुरक्षा: कोड अलग sandbox में चलता है; इसे आपके फोन, RG सर्वर या निजी फाइलों तक पहुँच नहीं मिलती। Python runtime पहली बार CDN से डाउनलोड होगा।");
    const codeLabel = el("label", { for: "rg-python-code" }, "Python Code");
    const code = el("textarea", { id: "rg-python-code", spellcheck: "false", autocapitalize: "off", autocomplete: "off" });
    code.value = starterCode;
    const testLabel = el("label", { for: "rg-python-tests" }, "Test Cases (unittest)");
    const tests = el("textarea", { id: "rg-python-tests", className: "rg-python-tests", spellcheck: "false", autocapitalize: "off", autocomplete: "off" });
    tests.value = starterTests;

    const actions = el("div", { className: "rg-python-actions" });
    const runCode = el("button", { type: "button", className: "rg-python-run", "data-rg-action": "run" }, "▶ कोड चलाएँ");
    const runTests = el("button", { type: "button", className: "rg-python-test", "data-rg-action": "test" }, "✓ टेस्ट चलाएँ");
    const askRg = el("button", { type: "button", className: "rg-python-ask", "data-rg-action": "debug" }, "RG से Debug कराएँ");
    actions.append(runCode, runTests, askRg);

    const outputHead = el("div", { className: "rg-python-output-head" });
    outputHead.append(el("strong", {}, "Execution Output"));
    const status = el("span", { id: "rg-python-status", className: "rg-python-status" }, "Ready");
    outputHead.append(status);
    const output = el("pre", { id: "rg-python-output", className: "rg-python-output", "aria-live": "polite" }, "यहाँ वास्तविक Python output दिखाई देगा।");
    const foot = el("p", { className: "rg-python-foot" }, "सीमाएँ: अभी standard-library Python; package install, network access और local file access बंद हैं। हर run के बाद sandbox बंद हो जाता है।");
    panel.append(head, note, codeLabel, code, testLabel, tests, actions, outputHead, output, foot);
    modal.append(panel);
    modal.addEventListener("click", event => { if (event.target === modal) closeLab(); });
    document.body.append(modal);

    modal.addEventListener("click", event => {
      const action = event.target.closest("[data-rg-action]")?.dataset.rgAction;
      if (!action) return;
      event.preventDefault();
      event.stopPropagation();
      if (action === "run") { execute(false); return; }
      if (action === "test") { execute(true); return; }
      if (action !== "debug") return;
      const status = document.getElementById("rg-python-status")?.textContent || "UNKNOWN";
      const report = output.textContent.trim();
      if (!["COMPLETE", "EXECUTED", "ERROR", "TIMEOUT"].includes(status) || !report || report === "यहाँ वास्तविक Python output दिखाई देगा।") {
        setStatus("पहले Code या Tests चलाएँ", "error");
        return;
      }
      const prompt = "RG_PYTHON_LAB_EXECUTION_REPORT\nExecution status: " + status + "\nThe following output was captured from the RG browser Python Lab sandbox. You did not run it independently in chat. Distinguish code execution from unit-test execution and do not claim tests passed unless their unittest results are visible.\n\nCODE:\n" + code.value + "\n\nTEST CASES:\n" + tests.value + "\n\nCAPTURED EXECUTION OUTPUT:\n" + report + "\n\nइस वास्तविक execution report का विश्लेषण करो। अगर report केवल RUN CODE का है तो उसे unit tests का PASS मत बताना। अगर output अधूरा है तो साफ बताना। कारण, न्यूनतम सुधार और आवश्यक अगला test बताओ।";
      if (typeof window.rgSendToChat === "function") {
        closeLab();
        window.rgSendToChat(prompt);
      } else {
        setStatus("RG chat connection unavailable", "error");
      }
    });
  }

  function setStatus(message, kind = "") {
    const status = document.getElementById("rg-python-status");
    if (!status) return;
    status.textContent = message;
    status.dataset.state = kind;
  }

  function closeLab() {
    const modal = document.getElementById("rg-python-lab");
    if (modal) modal.hidden = true;
    stopSandbox();
  }

  function openLab() {
    buildLab();
    const modal = document.getElementById("rg-python-lab");
    modal.hidden = false;
    document.getElementById("rg-python-code").focus();
  }

  function stopSandbox() {
    if (runTimer) clearTimeout(runTimer);
    runTimer = null;
    if (activeFrame) {
      activeFrame.remove();
      activeFrame = null;
    }
    busy = false;
  }

  function makeSandbox(source, testSource, withTests) {
    return new Promise((resolve, reject) => {
      const frame = document.createElement("iframe");
      frame.setAttribute("sandbox", "allow-scripts");
      frame.setAttribute("title", "Isolated Python execution sandbox");
      frame.style.cssText = "position:absolute;width:1px;height:1px;left:-10000px;border:0;visibility:hidden";
      const escapedVersion = PYODIDE_VERSION;
      frame.srcdoc = `<!doctype html><html><head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline' https://cdn.jsdelivr.net 'wasm-unsafe-eval'; connect-src https://cdn.jsdelivr.net; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'">
</head><body><script>
(async function () {
  const send = (type, value) => parent.postMessage({ channel: "rg-python-lab", type, value: String(value || "") }, "*");
  try {
    send("status", "Python runtime लोड हो रहा है…");
    const script = document.createElement("script");
    script.src = "https://cdn.jsdelivr.net/pyodide/v${escapedVersion}/full/pyodide.js";
    script.onload = async () => {
      try {
        const pyodide = await loadPyodide({ stdout: text => send("stdout", text), stderr: text => send("stderr", text) });
        pyodide.setStdin({ stdin: () => { throw new Error("input() is disabled in RG sandbox"); } });
        send("status", "Python तैयार है; कोड चल रहा है…");
        pyodide.globals.set("__rg_source", ${JSON.stringify(source)});
        await pyodide.runPythonAsync("exec(compile(__rg_source, '<rg-code>', 'exec'), globals())");
        if (${withTests ? "true" : "false"}) {
          pyodide.globals.set("__rg_tests", ${JSON.stringify(testSource)});
          await pyodide.runPythonAsync("exec(compile(__rg_tests, '<rg-tests>', 'exec'), globals())");
        }
        send("done", "Execution complete");
      } catch (error) { send("error", error && (error.stack || error.message) || error); }
    };
    script.onerror = () => send("error", "Pyodide CDN load failed. Internet connection or CDN availability जाँचें।");
    document.head.appendChild(script);
  } catch (error) { send("error", error && error.message || error); }
})();
<\/script></body></html>`;
      activeFrame = frame;
      const onMessage = event => {
        if (event.source !== frame.contentWindow || event.data?.channel !== "rg-python-lab") return;
        const { type, value } = event.data;
        if (type === "stdout" || type === "stderr") {
          const out = document.getElementById("rg-python-output");
          if (out) out.textContent += String(value) + (String(value).endsWith("\n") ? "" : "\n");
        } else if (type === "status") {
          setStatus(value, "running");
        } else if (type === "done") {
          window.removeEventListener("message", onMessage);
          stopSandbox();
          setStatus("COMPLETE", "success");
          resolve();
        } else if (type === "error") {
          window.removeEventListener("message", onMessage);
          stopSandbox();
          const out = document.getElementById("rg-python-output");
          if (out) out.textContent += "\nERROR:\n" + value;
          setStatus("ERROR", "error");
          reject(new Error("Python execution failed"));
        }
      };
      window.addEventListener("message", onMessage);
      document.body.append(frame);
      runTimer = setTimeout(() => {
        window.removeEventListener("message", onMessage);
        stopSandbox();
        const out = document.getElementById("rg-python-output");
        if (out) out.textContent += "\nTIMEOUT: 90 सेकंड की सीमा पार हुई; sandbox बंद कर दिया गया।";
        setStatus("TIMEOUT", "error");
        reject(new Error("Execution timed out"));
      }, RUN_TIMEOUT_MS);
    });
  }

  async function execute(withTests) {
    if (busy) return;
    const code = document.getElementById("rg-python-code").value;
    const tests = document.getElementById("rg-python-tests").value;
    const output = document.getElementById("rg-python-output");
    if (!code.trim()) { output.textContent = "पहले Python code लिखें।"; return; }
    if (code.length > MAX_SOURCE_CHARS || (withTests && tests.length > MAX_SOURCE_CHARS)) {
      output.textContent = "Code या tests 20,000 characters की सीमा से बड़े हैं।";
      setStatus("INPUT TOO LARGE", "error");
      return;
    }
    busy = true;
    output.textContent = "";
    setStatus(withTests ? "TESTING…" : "RUNNING…", "running");
    try {
      await makeSandbox(code, tests, withTests);
      if (!withTests) setStatus("EXECUTED", "success");
    } catch (error) {
      if (error.message !== "Python execution failed" && error.message !== "Execution timed out") {
        output.textContent += "\n" + error.message;
      }
    } finally {
      busy = false;
    }
  }

  document.addEventListener("DOMContentLoaded", buildLab);
  window.RGPythonLab = { open: openLab, close: closeLab };
})();

from app.comparison_ui import COMPARISON_CSS, COMPARISON_JS


BENCHMARK_HTML = """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Prompt Compression Benchmark</title>
  <style>
    :root {
      color-scheme: light;
      --bg: #f5f7fb;
      --panel: #ffffff;
      --text: #17202a;
      --muted: #617083;
      --border: #d7dee8;
      --accent: #1769aa;
      --accent-dark: #0e4e84;
      --bad: #a62b2b;
      --good: #236c43;
      --warn: #866118;
      --soft-bad: #ffe7e4;
      --soft-good: #e8f3ec;
      --shadow: 0 10px 30px rgba(24, 39, 75, 0.08);
    }

    * {
      box-sizing: border-box;
    }

    body {
      margin: 0;
      background: var(--bg);
      color: var(--text);
      font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    }

    main {
      width: min(1380px, calc(100vw - 32px));
      margin: 0 auto;
      padding: 28px 0;
    }

    header {
      display: flex;
      align-items: end;
      justify-content: space-between;
      gap: 16px;
      margin-bottom: 18px;
    }

    h1 {
      margin: 0;
      font-size: 28px;
      line-height: 1.15;
      font-weight: 720;
    }

    h2 {
      margin: 0;
      font-size: 15px;
      line-height: 1.2;
      font-weight: 720;
    }

    .subhead {
      margin: 7px 0 0;
      color: var(--muted);
      font-size: 14px;
    }

    .nav-links {
      display: flex;
      gap: 14px;
      flex-wrap: wrap;
      margin-top: 8px;
    }

    .nav-link {
      color: var(--accent);
      font-size: 13px;
      font-weight: 680;
      text-decoration: none;
    }

    .stats {
      display: flex;
      gap: 10px;
      flex-wrap: wrap;
      justify-content: flex-end;
    }

    .stat {
      min-width: 120px;
      padding: 10px 12px;
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 8px;
      box-shadow: var(--shadow);
    }

    .stat strong {
      display: block;
      font-size: 18px;
    }

    .stat span {
      color: var(--muted);
      font-size: 12px;
    }

    .stat small {
      display: block;
      margin-top: 2px;
      color: var(--muted);
      font-size: 11px;
    }

    .toolbar,
    .panel {
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 8px;
      box-shadow: var(--shadow);
    }

    .toolbar {
      display: grid;
      grid-template-columns: repeat(6, minmax(120px, 1fr));
      gap: 12px;
      padding: 14px 16px;
      margin-bottom: 16px;
    }

    .field {
      display: grid;
      gap: 5px;
      min-width: 0;
      color: var(--muted);
      font-size: 12px;
      font-weight: 620;
    }

    .field.wide {
      grid-column: span 2;
    }

    .field.full {
      grid-column: 1 / -1;
    }

    .field input[type="text"],
    .field input[type="password"],
    .field select,
    .field input[type="number"] {
      width: 100%;
      min-height: 34px;
      border: 1px solid var(--border);
      border-radius: 6px;
      outline: 0;
      padding: 7px 9px;
      background: #ffffff;
      color: var(--text);
      font: 13px/1.4 ui-monospace, SFMono-Regular, Consolas, "Liberation Mono", monospace;
    }

    .field input[type="range"] {
      width: 100%;
      accent-color: var(--accent);
    }

    .field-help {
      color: var(--muted);
      font-size: 11px;
      font-weight: 500;
    }

    .auth-row {
      display: flex;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
    }

    .auth-row input {
      flex: 1 1 280px;
    }

    .inline {
      display: flex;
      align-items: center;
      gap: 8px;
      min-height: 34px;
      color: var(--muted);
      font-size: 13px;
      font-weight: 620;
    }

    .actions {
      grid-column: 1 / -1;
      display: flex;
      align-items: center;
      gap: 10px;
      flex-wrap: wrap;
      padding-top: 2px;
    }

    button {
      min-height: 38px;
      padding: 0 15px;
      border: 0;
      border-radius: 7px;
      background: var(--accent);
      color: white;
      font-weight: 680;
      cursor: pointer;
    }

    button:hover {
      background: var(--accent-dark);
    }

    button:disabled {
      cursor: wait;
      opacity: 0.65;
    }

    .secondary-button {
      border: 1px solid var(--border);
      background: #f8fafc;
      color: var(--text);
    }

    .secondary-button:hover {
      background: #eef3f8;
    }

    .danger-button {
      background: var(--bad);
    }

    .danger-button:hover {
      background: #7f2020;
    }

    .status {
      color: var(--muted);
      font-size: 13px;
    }

    .status.error {
      color: var(--bad);
    }

    .status.ok {
      color: var(--good);
    }

    .grid {
      display: grid;
      grid-template-columns: minmax(0, 1fr);
      gap: 16px;
    }

    .panel-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      padding: 14px 16px;
      border-bottom: 1px solid var(--border);
    }

""" + COMPARISON_CSS + """
    #comparison .panel-head { flex-wrap: wrap; }
    #comparison select {
      max-width: 100%;
      padding: 7px 10px;
      border: 1px solid var(--border);
      border-radius: 6px;
      color: var(--text);
      background: white;
    }
    .comparison-panes {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 1px;
      background: var(--border);
    }
    .comparison-panes > div { min-width: 0; background: var(--panel); }
    .comparison-panes h3 {
      margin: 0;
      padding: 10px 16px;
      font-size: 13px;
      background: #f6f9fc;
    }
    .comparison-panes pre {
      position: relative;
      margin: 0;
      padding: 12px 16px;
      height: clamp(240px, 42vh, 480px);
      overflow: auto;
    }
    .comparison-panes > div:last-child h3 { color: var(--good); background: var(--soft-good); }
    .comparison-footer { border-top: 1px solid var(--border); border-bottom: none; }
    .case-link {
      min-height: 0;
      padding: 0;
      color: var(--accent);
      text-decoration: underline;
      text-underline-offset: 3px;
      font: inherit;
    }
    .case-link, .case-link:hover { background: transparent; }

    .table-wrap {
      overflow: auto;
    }

    table {
      width: 100%;
      border-collapse: collapse;
      font-size: 12px;
    }

    th,
    td {
      padding: 9px 10px;
      border-bottom: 1px solid var(--border);
      text-align: right;
      white-space: nowrap;
    }

    th:first-child,
    td:first-child {
      text-align: left;
    }

    th {
      color: var(--muted);
      font-weight: 760;
      background: #fbfcfe;
    }

    tr.error-row td {
      background: var(--soft-bad);
      color: var(--bad);
    }

    tr.ok-row td:first-child::before {
      content: "";
      display: inline-block;
      width: 7px;
      height: 7px;
      margin-right: 7px;
      border-radius: 50%;
      background: var(--good);
    }

    .log {
      min-height: 180px;
      max-height: 280px;
      overflow: auto;
      margin: 0;
      padding: 12px 16px;
      color: var(--muted);
      background: #fbfcfe;
      font: 12px/1.5 ui-monospace, SFMono-Regular, Consolas, "Liberation Mono", monospace;
      white-space: pre-wrap;
    }

    @media (max-width: 1100px) {
      header {
        align-items: stretch;
        flex-direction: column;
      }

      .stats {
        justify-content: stretch;
      }

      .stat {
        flex: 1 1 130px;
      }

      .toolbar {
        grid-template-columns: repeat(2, minmax(0, 1fr));
      }

      .field.wide {
        grid-column: span 2;
      }
    }

    @media (max-width: 680px) {
      .comparison-panes { grid-template-columns: minmax(0, 1fr); }
      .toolbar {
        grid-template-columns: 1fr;
      }

      .field.wide {
        grid-column: auto;
      }
    }
  </style>
</head>
<body>
  <main>
    <header>
      <div>
        <h1>Performance Benchmark</h1>
        <p class="subhead">
          Measure the prompt-compressor <code>/compress</code> endpoint directly.
          Edge routing is not included.
        </p>
        <nav class="nav-links" aria-label="Primary navigation">
          <a class="nav-link" href="/">Compression UI</a>
          <a class="nav-link" href="/eval">Eval Suite</a>
          <a class="nav-link" href="/experiments">Experiments</a>
          <a class="nav-link" href="/research">Research</a>
          <a class="nav-link" href="/docs">API Docs</a>
        </nav>
      </div>
      <div class="stats" aria-live="polite">
        <div class="stat"><strong id="progressStat">-</strong><span>Progress</span></div>
        <div class="stat"><strong id="clientP50Stat">-</strong><span>Browser p50</span></div>
        <div class="stat"><strong id="llmlinguaP50Stat">-</strong><span>LLMLingua p50</span></div>
        <div class="stat">
          <strong id="modelRequestStat">-</strong>
          <span>Model requests</span>
          <small id="modelChunkStat">- LLMLingua chunks</small>
        </div>
        <div class="stat"><strong id="errorStat">-</strong><span>Errors</span></div>
      </div>
    </header>

    <section class="toolbar" aria-label="Benchmark controls">
      <div class="field full">
        <label for="compressionApiKey">Compression API Key</label>
        <div class="auth-row">
          <input
            id="compressionApiKey"
            type="password"
            autocomplete="new-password"
            autocapitalize="none"
            spellcheck="false"
            data-1p-ignore="true"
            data-lpignore="true"
            placeholder="utk-... or cmp-..."
          >
          <button class="secondary-button" id="startDemoButton" type="button">Start 10-minute demo</button>
        </div>
        <span class="field-help" id="demoAccessStatus">Enter an API key with Use Compression permission or start a bounded demo session. Credentials stay in page memory and out of downloads.</span>
      </div>
      <label class="field wide">
        Target tokens
        <input id="sizesInput" type="text" spellcheck="false" value="256,512,1000,1500,2000,2500,3000,6000,12000,24000,50000,100000,200000">
      </label>
      <label class="field wide">
        JSON ratios
        <input id="jsonRatiosInput" type="text" spellcheck="false" value="0,0.1,0.25,0.5,0.75">
      </label>
      <label class="field wide">
        HTML ratios
        <input id="htmlRatiosInput" type="text" spellcheck="false" value="0,0.25">
      </label>
      <label class="field">
        Repeats
        <input id="repeatsInput" type="number" min="1" max="20" step="1" value="3">
      </label>
      <label class="field">
        Warmup
        <input id="warmupInput" type="number" min="0" max="20" step="1" value="1">
      </label>
      <label class="field">
        Concurrency
        <input id="concurrencyInput" type="number" min="1" max="8" step="1" value="1">
      </label>
      <label class="field">
        Mode
        <select id="compressionModeInput">
          <option value="model_force">Model force</option>
          <option value="model_auto" selected>Model auto</option>
          <option value="deterministic">Deterministic</option>
        </select>
      </label>
      <label class="field">
        Experiment profile
        <select id="experimentProfileInput">
          <option value="baseline" selected>baseline</option>
          <option value="strict_whitespace_token_positive">strict_whitespace_token_positive</option>
          <option value="json_minify_safe">json_minify_safe</option>
          <option value="literal_aliases_safe">literal_aliases_safe</option>
          <option value="toon_expanded_safe">toon_expanded_safe</option>
          <option value="html_markdown_expanded_safe">html_markdown_expanded_safe</option>
          <option value="tenant_boilerplate_exact">tenant_boilerplate_exact</option>
          <option value="duplicate_wrapper_aliases">duplicate_wrapper_aliases</option>
          <option value="record_templates_numeric_v1" data-records="numeric">Repeated numeric records</option>
          <option value="record_templates_fields_v1" data-records="fields">Repeated labeled sections</option>
          <option value="safe_stack_v1">safe_stack_v1</option>
        </select>
      </label>
      <label class="field">
        Measurement
        <select id="diagnosticsModeInput">
          <option value="off" selected>Production latency</option>
          <option value="basic">Phase profile</option>
          <option value="detailed">Deep analytics</option>
        </select>
      </label>
      <label class="inline">
        <input id="applyDeterministicInput" type="checkbox" checked>
        Apply deterministic transforms
      </label>
      <label class="field">
        Latency budget ms (optional)
        <input id="latencyBudgetInput" type="number" min="0" step="25" placeholder="blank = service max">
      </label>
      <label class="inline">
        <input id="allowCpuModelAutoInput" type="checkbox" checked>
        Allow CPU model auto
      </label>
      <label class="field wide">
        Auto candidate floor <strong id="minModelCandidateTokensValue">2,000 tokens</strong>
        <input id="minModelCandidateTokensInput" type="range" min="0" max="12" step="1" value="4">
      </label>
      <label class="field wide">
        Model chunk cap <strong id="modelChunkCharsValue">24,000 chars</strong>
        <input id="modelChunkCharsInput" type="range" min="0" max="4" step="1" value="1">
      </label>
      <label class="field">
        Protected prose <strong id="protectedProseRatioValue">0%</strong>
        <input id="protectedProseRatioInput" type="range" min="0" max="1" step="0.05" value="0">
      </label>
      <label class="field">
        Aggressiveness <strong id="aggressivenessValue">0.25</strong>
        <input id="aggressivenessInput" type="range" min="0" max="1" step="0.05" value="0.25">
      </label>
      <label class="inline">
        <input id="includeSectionsInput" type="checkbox">
        Include sections
      </label>
      <p id="recordHelp" class="field-help" style="grid-column: 1 / -1" hidden>
        Synthetic records with a rare failure. The preset measures template savings beyond the
        deterministic baseline, including any JSON or HTML processing. Adjust sizes and ratios
        before running. This measures compression only. See the
        <a href="/experiments#record-quality" target="_blank" rel="noopener">answer accuracy pilot</a>
        for the separate model test.
      </p>
      <div class="actions">
        <button id="runButton" type="button">Run</button>
        <button class="danger-button" id="stopButton" type="button" disabled>Stop</button>
        <button class="secondary-button" id="downloadRawButton" type="button" disabled>Download Raw JSONL</button>
        <button class="secondary-button" id="downloadSummaryButton" type="button" disabled>Download Summary CSV</button>
        <span class="status" id="statusNode">Ready</span>
      </div>
    </section>

    <div class="grid">
      <section class="panel" id="comparison" hidden>
        <div class="panel-head">
          <h2>Before and after</h2>
          <select id="comparisonRun" aria-label="Compare a measured run"></select>
        </div>
        <div class="comparison-panes">
          <div>
            <h3 id="beforeHeading">Before</h3>
            <pre class="comparison-text" id="beforeText" tabindex="0" aria-labelledby="beforeHeading"></pre>
          </div>
          <div>
            <h3 id="afterHeading">After</h3>
            <pre class="comparison-text" id="afterText" tabindex="0" aria-labelledby="afterHeading"></pre>
          </div>
        </div>
        <div class="panel-head comparison-footer">
          <span id="comparisonStats" class="status" aria-live="polite"></span>
          <button type="button" class="secondary-button" id="findException" hidden>Show exception</button>
        </div>
      </section>

      <section class="panel">
        <div class="panel-head">
          <h2>Summary</h2>
          <span class="status" id="summaryStatus">No results</span>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Case</th>
                <th>Runs</th>
                <th>Browser p50</th>
                <th>Server p50</th>
                <th>Preprocess p50</th>
                <th>Selection p50</th>
                <th>Model requests</th>
                <th>Chunks</th>
                <th>Gate skips</th>
                <th>Top gate</th>
                <th>LLMLingua p50</th>
                <th>Token est. p50</th>
                <th>Diagnostics p50</th>
                <th>Reduction avg</th>
                <th>Template wins</th>
                <th>Extra tokens saved avg</th>
              </tr>
            </thead>
            <tbody id="summaryBody"></tbody>
          </table>
        </div>
      </section>

      <section class="panel">
        <div class="panel-head">
          <h2>Runs</h2>
          <span class="status" id="runStatus">0 rows</span>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Case</th>
                <th>Repeat</th>
                <th>Status</th>
                <th>Browser</th>
                <th>Server</th>
                <th>Preprocess</th>
                <th>LLMLingua</th>
                <th>In tokens</th>
                <th>Out tokens</th>
                <th>Mode</th>
                <th>Path</th>
                <th>Gate</th>
                <th>Template decision</th>
                <th>Sections</th>
                <th>Extra tokens saved</th>
                <th>Template ms</th>
                <th>Error</th>
              </tr>
            </thead>
            <tbody id="rawBody"></tbody>
          </table>
        </div>
      </section>

      <section class="panel">
        <div class="panel-head">
          <h2>Log</h2>
          <span class="status" id="logStatus">Idle</span>
        </div>
        <pre class="log" id="logNode"></pre>
      </section>
    </div>
  </main>

  <script>
""" + COMPARISON_JS + """
    const comparison = document.getElementById("comparison");
    const comparisonRun = document.getElementById("comparisonRun");
    const findException = document.getElementById("findException");
    const TIMING_KEYS = [
      "total_ms",
      "target_rate_ms",
      "preprocessing_ms",
      "force_drop_ms",
      "segment_selection_ms",
      "model_load_ms",
      "model_input_ms",
      "force_tokens_ms",
      "llmlingua_ms",
      "placeholder_validation_ms",
      "model_expand_ms",
      "uncompressed_expand_ms",
      "token_estimate_ms",
      "model_gate_ms",
      "diagnostics_ms",
      "other_ms",
    ];
    const letterOrNumberPattern = /[\\p{L}\\p{N}]/u;
    const rows = [];
    const activeControllers = new Set();
    const MODEL_CANDIDATE_FLOORS = [
      0, 256, 512, 1000, 2000, 3000, 6000, 12000, 20000, 24000, 50000, 100000, 200000
    ];
    const MODEL_CHUNK_CHAR_CAPS = [12000, 24000, 48000, 72000, 96000];
    let cancelled = false;
    let plannedRuns = 0;
    let completedRuns = 0;
    let currentCohortId = "";

    const compressionApiKeyInput = document.getElementById("compressionApiKey");
    const startDemoButton = document.getElementById("startDemoButton");
    const demoAccessStatus = document.getElementById("demoAccessStatus");
    const sizesInput = document.getElementById("sizesInput");
    const jsonRatiosInput = document.getElementById("jsonRatiosInput");
    const htmlRatiosInput = document.getElementById("htmlRatiosInput");
    const repeatsInput = document.getElementById("repeatsInput");
    const warmupInput = document.getElementById("warmupInput");
    const concurrencyInput = document.getElementById("concurrencyInput");
    const compressionModeInput = document.getElementById("compressionModeInput");
    const experimentProfileInput = document.getElementById("experimentProfileInput");
    const diagnosticsModeInput = document.getElementById("diagnosticsModeInput");
    const applyDeterministicInput = document.getElementById("applyDeterministicInput");
    const latencyBudgetInput = document.getElementById("latencyBudgetInput");
    const allowCpuModelAutoInput = document.getElementById("allowCpuModelAutoInput");
    const minModelCandidateTokensInput = document.getElementById("minModelCandidateTokensInput");
    const minModelCandidateTokensValue = document.getElementById("minModelCandidateTokensValue");
    const modelChunkCharsInput = document.getElementById("modelChunkCharsInput");
    const modelChunkCharsValue = document.getElementById("modelChunkCharsValue");
    const protectedProseRatioInput = document.getElementById("protectedProseRatioInput");
    const protectedProseRatioValue = document.getElementById("protectedProseRatioValue");
    const aggressivenessInput = document.getElementById("aggressivenessInput");
    const aggressivenessValue = document.getElementById("aggressivenessValue");
    const includeSectionsInput = document.getElementById("includeSectionsInput");
    const runButton = document.getElementById("runButton");
    const stopButton = document.getElementById("stopButton");
    const downloadRawButton = document.getElementById("downloadRawButton");
    const downloadSummaryButton = document.getElementById("downloadSummaryButton");
    const statusNode = document.getElementById("statusNode");
    const progressStat = document.getElementById("progressStat");
    const clientP50Stat = document.getElementById("clientP50Stat");
    const llmlinguaP50Stat = document.getElementById("llmlinguaP50Stat");
    const modelRequestStat = document.getElementById("modelRequestStat");
    const modelChunkStat = document.getElementById("modelChunkStat");
    const errorStat = document.getElementById("errorStat");
    const summaryStatus = document.getElementById("summaryStatus");
    const runStatus = document.getElementById("runStatus");
    const logStatus = document.getElementById("logStatus");
    const summaryBody = document.getElementById("summaryBody");
    const rawBody = document.getElementById("rawBody");
    const logNode = document.getElementById("logNode");
    const COMPRESSION_CREDENTIAL_PATTERN = /^(?:cmp-[A-Za-z0-9_-]{43}|utk-[A-Za-z0-9_-]{43}|demo-v1\\.[A-Za-z0-9_-]+\\.[A-Za-z0-9_-]+)$/;

    function setStatus(message, state = "") {
      statusNode.textContent = message;
      statusNode.className = state ? `status ${state}` : "status";
    }

    function log(message) {
      const stamp = new Date().toISOString().slice(11, 19);
      logNode.textContent += `[${stamp}] ${message}\\n`;
      logNode.scrollTop = logNode.scrollHeight;
    }

    function compactNumber(value) {
      if (value === null || value === undefined || value === "") {
        return "-";
      }
      if (typeof value === "number") {
        return Number.isInteger(value) ? String(value) : value.toFixed(3).replace(/0+$/, "").replace(/\\.$/, "");
      }
      return String(value);
    }

    function compactPercent(value) {
      return value === null || value === undefined || !Number.isFinite(Number(value))
        ? "-"
        : `${Math.round(Number(value) * 100)}%`;
    }

    function diagnosticLogFromResponse(data, diagnostics) {
      if (!diagnostics || Object.keys(diagnostics).length === 0) {
        return "diagnostics=unavailable";
      }
      const timings = diagnostics.timings || {};
      const warnings = Array.isArray(data.warnings) && data.warnings.length
        ? ` warnings=${data.warnings.join("|")}`
        : "";
      return [
        (
          `mode=${diagnostics.compression_mode || data.compression_mode || "-"} ` +
          `path=${diagnostics.compression_path || data.compression_path || "-"} ` +
          `gate=${diagnostics.model_gate_decision || "-"} ` +
          `reason=${diagnostics.model_gate_reason || "-"}${warnings}`
        ),
        (
          `tokens deterministic_saved=${compactNumber(diagnostics.deterministic_tokens_saved)} ` +
          `deterministic_reduction=${compactPercent(diagnostics.deterministic_reduction)} ` +
          `model_incremental_saved=${compactNumber(diagnostics.model_incremental_tokens_saved)} ` +
          `model_incremental_reduction=${compactPercent(diagnostics.model_incremental_reduction)}`
        ),
        (
          `components whitespace=${compactNumber(diagnostics.whitespace_tokens_saved)} ` +
          `force_drop=${compactNumber(diagnostics.force_drop_tokens_saved)} ` +
          `toon=${compactNumber(diagnostics.toon_tokens_saved)} ` +
          `html_markdown=${compactNumber(diagnostics.html_markdown_tokens_saved)} ` +
          `json_minify=${compactNumber(diagnostics.json_minify_tokens_saved)} ` +
          `literal=${compactNumber(diagnostics.literal_placeholder_tokens_saved)}`
        ),
        (
          `shape segments=${compactNumber(diagnostics.segment_count)} ` +
          `model_segments=${compactNumber(diagnostics.model_segment_count)} ` +
          `protected_density=${compactPercent(diagnostics.protected_density)} ` +
          `structured_density=${compactPercent(diagnostics.structured_density)} ` +
          `identifier_density=${compactPercent(diagnostics.identifier_density)}`
        ),
        (
          `timing total=${compactNumber(timings.total_ms)}ms ` +
          `preprocess=${compactNumber(timings.preprocessing_ms)}ms ` +
          `selection=${compactNumber(timings.segment_selection_ms)}ms ` +
          `gate=${compactNumber(timings.model_gate_ms)}ms ` +
          `diagnostics=${compactNumber(timings.diagnostics_ms)}ms ` +
          `llmlingua=${compactNumber(timings.llmlingua_ms)}ms ` +
          `token_estimate=${compactNumber(timings.token_estimate_ms)}ms`
        ),
      ].join("\\n");
    }

    function parseNumberList(value, parser) {
      return value
        .split(",")
        .map((part) => parser(part.trim().replaceAll("_", "")))
        .filter((item) => Number.isFinite(item));
    }

    function estimateTokenCount(text) {
      let count = 0;
      let inWord = false;
      for (const char of text) {
        if (/\\s/u.test(char)) {
          inWord = false;
          continue;
        }
        if (letterOrNumberPattern.test(char)) {
          if (!inWord) {
            count += 1;
            inWord = true;
          }
          continue;
        }
        count += 1;
        inWord = false;
      }
      return count;
    }

    function pad(value, width) {
      return String(value).padStart(width, "0");
    }

    function recordKind() {
      return experimentProfileInput.selectedOptions[0]?.dataset.records;
    }

    function buildRecords(kind, budget, protectedRatio) {
      const separator = kind === "numeric" ? "\\n" : "\\n\\n";
      function record(i) {
        const key = pad(30000 + i, 6);
        const duration = 40 + (i * 13) % 997;
        if (kind === "numeric") {
          return `Invoice run for account ${key} returned status ${i === 23 ? 503 : 200} after ${duration}.50 ms`;
        }
        return `Ticket reference: T-${key}\\nAssigned service zone: ${i % 2 ? "West" : "North East"}` +
          `\\nAccess decision: ${i === 23 ? "denied" : "approved"}\\nElapsed minutes: ${duration}`;
      }
      const count = Math.max(1, Math.ceil(budget / estimateTokenCount(record(0))));
      const records = Array.from({length: count}, (_, i) => record(i));
      const protectedCount = Math.round(count * protectedRatio);
      if (protectedCount) {
        const start = Math.floor((count - protectedCount) / 2);
        const block = records.splice(start, protectedCount).join(separator);
        records.splice(start, 0, "<nocompress>" + block + "</nocompress>");
      }
      return records.join(separator);
    }

    function buildProse(tokenBudget, protectedRatio) {
      const boundedRatio = Math.max(0, Math.min(1, protectedRatio));
      const plainTokens = estimateTokenCount(plainProseUnit());
      const protectedTokens = estimateTokenCount(protectedProseUnit(1));
      const unitTokens = Math.max(
        1,
        plainTokens * (1 - boundedRatio) + protectedTokens * boundedRatio,
      );
      const count = Math.max(1, Math.ceil(tokenBudget / unitTokens));
      const parts = [];
      for (let index = 1; index <= count; index += 1) {
        const protectedUnitsThroughHere = Math.floor(index * boundedRatio);
        const protectedUnitsBeforeHere = Math.floor((index - 1) * boundedRatio);
        parts.push(
          protectedUnitsThroughHere > protectedUnitsBeforeHere
            ? protectedProseUnit(index)
            : plainProseUnit(),
        );
      }
      return parts.join("");
    }

    function plainProseUnit() {
      return (
        "The support team reviewed queue latency, retry pressure, payment " +
        "authorization drift, account ownership, contract timing, and follow-up " +
        "notes before preparing a concise executive summary for operations. "
      );
    }

    function protectedProseUnit(index) {
      const key = pad(index, 6);
      return (
        `Incident INC-${key} shows queue latency, retry pressure, ` +
        "payment authorization drift, account owner follow-up, contract deadline " +
        `2026-07-15, dashboard https://example.com/run/${key}, and support ` +
        "notes requiring concise executive summary with exact identifiers. "
      );
    }

    function jsonPayload(recordCount) {
      const records = [];
      const regions = ["us-central1", "us-east1", "us-west1"];
      const severities = ["low", "medium", "high", "critical"];
      const statuses = ["open", "monitoring", "resolved"];
      for (let index = 0; index < recordCount; index += 1) {
        records.push({
          account_id: `acct_${pad(index, 8)}`,
          incident_id: `INC-${pad(index, 6)}`,
          region: regions[index % regions.length],
          severity: severities[index % severities.length],
          status: statuses[index % statuses.length],
          retry_limit: 3 + (index % 2),
          p95_latency_ms: 250 + (index % 700),
          dashboard_url: `https://example.com/dashboards/${pad(index, 6)}`,
          note: (
            "Synthetic benchmark record used to stress JSON preprocessing " +
            "and TOON conversion paths."
          ),
        });
      }
      return JSON.stringify({
        generated_for: "prompt-compression-performance",
        records,
        schema_version: "benchmark.v1",
      }, null, 2);
    }

    function buildJsonBlock(tokenBudget) {
      if (tokenBudget <= 0) {
        return "";
      }
      const baseTokens = estimateTokenCount(jsonPayload(0));
      const sampleCount = 10;
      const sampleTokens = estimateTokenCount(jsonPayload(sampleCount));
      const recordTokens = Math.max(1, (sampleTokens - baseTokens) / sampleCount);
      const recordCount = Math.max(1, Math.ceil(Math.max(1, tokenBudget - baseTokens) / recordTokens));
      return "Customer telemetry JSON:\\n" + jsonPayload(recordCount);
    }

    function htmlRecord(index) {
      const key = pad(index, 6);
      return (
        `<section class="incident-card" data-incident="INC-${key}">\\n` +
        `  <h2>Incident INC-${key}</h2>\\n` +
        `  <p>Account acct_${pad(index, 8)} has checkout latency, retry pressure, ` +
        `deadline 2026-08-15, and dashboard https://example.com/html/${key}.</p>\\n` +
        "  <ul>\\n" +
        "    <li>Hard constraint: never raise retry_count above 3.</li>\\n" +
        "    <li>Owner: support operations.</li>\\n" +
        "  </ul>\\n" +
        "</section>\\n"
      );
    }

    function htmlPage(recordCount) {
      const sections = [];
      for (let index = 0; index < recordCount; index += 1) {
        sections.push(htmlRecord(index));
      }
      return (
        "<!doctype html>\\n" +
        "<html lang=\\"en\\">\\n" +
        "<head>\\n" +
        "  <meta charset=\\"utf-8\\">\\n" +
        "  <title>Benchmark HTML Incident Page</title>\\n" +
        "  <style>body{font-family:system-ui}.ad{display:block}</style>\\n" +
        "</head>\\n" +
        "<body>\\n" +
        "  <header><nav><a href=\\"/\\">Home</a><a href=\\"/docs\\">Docs</a></nav></header>\\n" +
        "  <aside class=\\"ad\\">Synthetic benchmark advertisement.</aside>\\n" +
        "  <main>\\n" +
        "    <h1>Benchmark HTML Incident Page</h1>\\n" +
        "    <p>Downloaded web page content for HTML-to-Markdown preprocessing.</p>\\n" +
        sections.join("") +
        "  </main>\\n" +
        "  <footer>Generated for prompt compression benchmark.</footer>\\n" +
        "</body>\\n" +
        "</html>"
      );
    }

    function buildHtmlBlock(tokenBudget) {
      if (tokenBudget <= 0) {
        return "";
      }
      const baseTokens = estimateTokenCount(htmlPage(0));
      const sampleCount = 10;
      const sampleTokens = estimateTokenCount(htmlPage(sampleCount));
      const recordTokens = Math.max(1, (sampleTokens - baseTokens) / sampleCount);
      const recordCount = Math.max(1, Math.ceil(Math.max(1, tokenBudget - baseTokens) / recordTokens));
      return "Downloaded incident HTML page:\\n" + htmlPage(recordCount);
    }

    function formatRatio(value) {
      return String(value).replace(".", "p");
    }

    function buildCase(targetTokens, jsonRatio, htmlRatio, protectedProseRatio) {
      const jsonTokenBudget = Math.floor(targetTokens * jsonRatio);
      const htmlTokenBudget = Math.floor(targetTokens * htmlRatio);
      const proseTokenBudget = Math.max(1, targetTokens - jsonTokenBudget - htmlTokenBudget);
      const kind = recordKind();
      const prose = kind
        ? buildRecords(kind, proseTokenBudget, protectedProseRatio)
        : buildProse(proseTokenBudget, protectedProseRatio);
      const jsonBlock = buildJsonBlock(jsonTokenBudget);
      const htmlBlock = buildHtmlBlock(htmlTokenBudget);
      const parts = (kind ? [prose, jsonBlock, htmlBlock] : [
        "You are a support operations analyst preparing an escalation brief.",
        "Preserve customer IDs, URLs, dates, retry limits, and hard constraints.",
        "Summarize risk, identify likely blockers, and propose next actions.",
        prose,
        jsonBlock,
        htmlBlock,
        "Output: executive summary, blockers and owner, next three actions.",
      ]).filter((part) => part);
      const text = parts.join("\\n\\n");
      const syntheticInputTokens = estimateTokenCount(text);
      const syntheticJsonTokens = jsonBlock ? estimateTokenCount(jsonBlock) : 0;
      const syntheticHtmlTokens = htmlBlock ? estimateTokenCount(htmlBlock) : 0;
      return {
        case_id: (
          (kind ? kind + "_" : "") +
          `tok${targetTokens}_json${formatRatio(jsonRatio)}_html${formatRatio(htmlRatio)}` +
          `_protected${formatRatio(protectedProseRatio)}`
        ),
        target_tokens: targetTokens,
        json_ratio_target: jsonRatio,
        html_ratio_target: htmlRatio,
        protected_prose_ratio_target: protectedProseRatio,
        synthetic_input_tokens: syntheticInputTokens,
        synthetic_json_tokens: syntheticJsonTokens,
        synthetic_html_tokens: syntheticHtmlTokens,
        synthetic_json_ratio: syntheticInputTokens ? syntheticJsonTokens / syntheticInputTokens : 0,
        synthetic_html_ratio: syntheticInputTokens ? syntheticHtmlTokens / syntheticInputTokens : 0,
        input_chars: text.length,
        json_chars: jsonBlock.length,
        html_chars: htmlBlock.length,
        text,
      };
    }

    function buildTasks(sizes, jsonRatios, htmlRatios, protectedProseRatio, repeats) {
      const tasks = [];
      for (const targetTokens of sizes) {
        for (const jsonRatio of jsonRatios) {
          for (const htmlRatio of htmlRatios) {
            if (jsonRatio + htmlRatio > 1) {
              continue;
            }
            for (let repeat = 1; repeat <= repeats; repeat += 1) {
              tasks.push({
                targetTokens,
                jsonRatio,
                htmlRatio,
                protectedProseRatio,
                repeat,
                measured: true,
              });
            }
          }
        }
      }
      return tasks;
    }

    function baseRow(testCase, repeat, measured) {
      return {
        schema_version: "benchmark.v3",
        status: "started",
        error: "",
        measured,
        case_id: testCase.case_id,
        prompt_id: testCase.case_id,
        cohort_id: currentCohortId,
        condition_id: (
          `${experimentProfileInput.value}__${compressionModeInput.value}` +
          `__${applyDeterministicInput.checked ? "det_on" : "det_off"}` +
          `__protected_${formatRatio(testCase.protected_prose_ratio_target)}`
        ),
        repeat,
        target_tokens: testCase.target_tokens,
        json_ratio_target: testCase.json_ratio_target,
        html_ratio_target: testCase.html_ratio_target,
        protected_prose_ratio_target: testCase.protected_prose_ratio_target,
        synthetic_input_tokens: testCase.synthetic_input_tokens,
        synthetic_json_tokens: testCase.synthetic_json_tokens,
        synthetic_html_tokens: testCase.synthetic_html_tokens,
        synthetic_json_ratio: testCase.synthetic_json_ratio,
        synthetic_html_ratio: testCase.synthetic_html_ratio,
        input_chars: testCase.input_chars,
        json_chars: testCase.json_chars,
        html_chars: testCase.html_chars,
        original_text: testCase.text,
      };
    }

    function errorReason(value, fallback) {
      if (typeof value === "string" && value.trim()) {
        return value;
      }
      if (value && typeof value === "object") {
        try {
          return JSON.stringify(value);
        } catch (error) {
          return fallback;
        }
      }
      return fallback;
    }

    function classifyError(reason, fallbackClass) {
      const normalized = String(reason || "").toLowerCase();
      if (normalized.includes("timeout") || normalized.includes("timed out")) {
        return "timeout";
      }
      if (normalized === "cancelled") {
        return "cancelled";
      }
      return fallbackClass;
    }

    async function runOne(task, compressionApiKey) {
      const testCase = buildCase(
        task.targetTokens,
        task.jsonRatio,
        task.htmlRatio,
        task.protectedProseRatio,
      );
      const row = baseRow(testCase, task.repeat, task.measured);
      row.requested_compression_mode = compressionModeInput.value;
      row.requested_experiment_profile = experimentProfileInput.value;
      row.apply_deterministic_transforms = applyDeterministicInput.checked;
      row.allow_cpu_model_auto_override = allowCpuModelAutoInput.checked;
      row.min_model_candidate_tokens_override = selectedModelCandidateFloor();
      row.model_chunk_chars_override = selectedModelChunkChars();
      row.diagnostics_mode = diagnosticsModeInput.value;
      row.evaluate_disabled_transforms = diagnosticsModeInput.value === "detailed";
      row.include_detailed_analytics = diagnosticsModeInput.value === "detailed";
      row.latency_budget_ms = latencyBudgetInput.value.trim() || "";
      const controller = new AbortController();
      activeControllers.add(controller);
      const started = performance.now();
      try {
        const payload = {
          text: testCase.text,
          aggressiveness: Number(aggressivenessInput.value),
          mode: compressionModeInput.value,
          experiment_profile: experimentProfileInput.value,
          apply_deterministic_transforms: applyDeterministicInput.checked,
          include_sections: includeSectionsInput.checked,
          include_diagnostics: diagnosticsModeInput.value !== "off",
          include_detailed_analytics: diagnosticsModeInput.value === "detailed",
          evaluate_disabled_transforms: diagnosticsModeInput.value === "detailed",
          min_model_candidate_tokens: selectedModelCandidateFloor(),
          model_chunk_chars: selectedModelChunkChars(),
        };
        const latencyBudget = Number(latencyBudgetInput.value);
        if (latencyBudgetInput.value.trim() && Number.isFinite(latencyBudget)) {
          payload.latency_budget_ms = Math.max(0, latencyBudget);
        }
        if (allowCpuModelAutoInput.checked) {
          payload.allow_cpu_model_auto = true;
        }

        const response = await fetch("/compress", {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "Authorization": `Bearer ${compressionApiKey}`,
          },
          signal: controller.signal,
          body: JSON.stringify(payload),
        });
        row.http_status = response.status;
        row.client_wall_ms = performance.now() - started;
        let data = {};
        try {
          data = await response.json();
        } catch (error) {
          data = { detail: "Response was not JSON" };
        }
        if (!response.ok) {
          row.status = "error";
          row.error_reason = errorReason(data.detail, response.statusText || "HTTP error");
          row.error_class = classifyError(row.error_reason, `http_${response.status}`);
          row.timed_out = row.error_class === "timeout";
          row.error = row.error_reason;
          return row;
        }
        return addResponseFields(row, data);
      } catch (error) {
        row.status = "error";
        row.error_reason = error.name === "AbortError" ? "cancelled" : errorReason(error.message, "request failed");
        row.error_class = classifyError(row.error_reason, error.name || "client_error");
        row.timed_out = row.error_class === "timeout";
        row.error = row.error_reason;
        row.client_wall_ms = performance.now() - started;
        return row;
      } finally {
        activeControllers.delete(controller);
      }
    }

    function addResponseFields(row, data) {
      const diagnostics = data.diagnostics || {};
      const analytics = diagnostics.analytics || {};
      const timings = diagnostics.timings || {};
      row.status = "ok";
      row.error = "";
      row.error_class = "";
      row.error_reason = "";
      row.timed_out = false;
      row.server_elapsed_ms = data.elapsed_ms;
      row.response_original_tokens = data.original_tokens;
      row.response_compressed_tokens = data.compressed_tokens;
      row.response_tokens_saved = Math.max(0, Number(data.original_tokens || 0) - Number(data.compressed_tokens || 0));
      row.original_sha256 = analytics.original_sha256 || "";
      row.final_text = data.compressed_text || "";
      row.analytics = analytics;
      row.stages = analytics.stages || {
        deterministicText: analytics.deterministic_text,
        deterministicSha256: analytics.deterministic_sha256,
        deterministicCharacters: analytics.deterministic_characters,
        deterministicTokens: analytics.deterministic_tokens,
        deterministicTokensSaved: analytics.deterministic_tokens_saved,
        deterministicTransforms: analytics.deterministic_transforms || [],
        modelInputSha256: analytics.model_input_sha256,
        finalSha256: analytics.final_sha256,
        modelIncrementalTokensSaved: analytics.model_incremental_tokens_saved,
        modelCalled: analytics.model_called,
      };
      row.deterministicGateReasons = analytics.deterministic_gate_reasons || {};
      row.candidateOpportunities = analytics.candidate_opportunities || {};
      row.integrity = analytics.integrity || {};
      row.provenance = analytics.provenance || {};
      row.reduction = data.reduction;
      row.target_rate = data.target_rate;
      row.model = data.model || "";
      row.token_estimator = data.token_estimator || "";
      row.output_chars = String(data.compressed_text || "").length;
      row.diagnostics_present = Boolean(data.diagnostics);
      row.diagnostics = diagnostics;
      row.warnings = data.warnings || [];
      row.diagnostic_log = diagnosticLogFromResponse(data, diagnostics);
      row.segment_count = diagnostics.segment_count;
      row.compressible_segment_count = diagnostics.compressible_segment_count;
      row.model_segment_count = diagnostics.model_segment_count;
      row.skipped_segment_count = diagnostics.skipped_segment_count;
      row.placeholder_count = diagnostics.placeholder_count;
      row.model_input_chars = diagnostics.model_input_chars;
      row.llmlingua_called = diagnostics.llmlingua_called;
      row.model_chunk_count = diagnostics.model_chunk_count ?? (diagnostics.llmlingua_called ? 1 : 0);
      row.llmlingua_call_count = diagnostics.llmlingua_call_count ?? (diagnostics.llmlingua_called ? 1 : 0);
      row.skipped_model_chunk_count = diagnostics.skipped_model_chunk_count ?? 0;
      row.chunk_placeholder_max = diagnostics.chunk_placeholder_max;
      row.chunk_placeholder_avg = diagnostics.chunk_placeholder_avg;
      row.chunk_chars_max = diagnostics.chunk_chars_max;
      row.fallback_used = diagnostics.fallback_used;
      row.fallback_reason = diagnostics.fallback_reason || "";
      row.compression_mode = diagnostics.compression_mode || data.compression_mode || "";
      row.experiment_profile = diagnostics.experiment_profile || data.experiment_profile || "baseline";
      if (recordKind()) {
        const transform = analytics.deterministic_transforms?.find(t => t.transform === "record_templates");
        if (!transform || row.experiment_profile !== row.requested_experiment_profile ||
            row.compression_mode !== "deterministic") {
          throw new Error("Missing or mismatched template diagnostics. Check the service version.");
        }
        row.template_reason = transform.reason;
        row.template_applied = transform.status === "applied";
        row.template_sections = transform.record_counts?.sections ?? 0;
        row.template_saved = transform.tokens_saved;
        row.template_ms = transform.elapsed_ms;
      }
      row.compression_path = diagnostics.compression_path || data.compression_path || "";
      row.deterministic_tokens_saved = diagnostics.deterministic_tokens_saved;
      row.deterministic_reduction = diagnostics.deterministic_reduction;
      row.whitespace_tokens_saved = diagnostics.whitespace_tokens_saved;
      row.force_drop_tokens_saved = diagnostics.force_drop_tokens_saved;
      row.toon_tokens_saved = diagnostics.toon_tokens_saved;
      row.html_markdown_tokens_saved = diagnostics.html_markdown_tokens_saved;
      row.json_minify_tokens_saved = diagnostics.json_minify_tokens_saved;
      row.literal_placeholder_count = diagnostics.literal_placeholder_count;
      row.literal_placeholder_tokens_saved = diagnostics.literal_placeholder_tokens_saved;
      row.duplicate_block_candidate_count = diagnostics.duplicate_block_candidate_count;
      row.duplicate_block_candidate_tokens = diagnostics.duplicate_block_candidate_tokens;
      row.model_gate_decision = diagnostics.model_gate_decision || "";
      row.model_gate_reason = diagnostics.model_gate_reason || "";
      row.model_candidate_tokens = diagnostics.model_candidate_tokens;
      row.model_expected_incremental_savings_tokens = diagnostics.model_expected_incremental_savings_tokens;
      row.model_expected_incremental_reduction = diagnostics.model_expected_incremental_reduction;
      row.model_projected_latency_ms = diagnostics.model_projected_latency_ms;
      row.protected_density = diagnostics.protected_density;
      row.structured_density = diagnostics.structured_density;
      row.identifier_density = diagnostics.identifier_density;
      row.segment_kinds_json = JSON.stringify(diagnostics.segment_kinds || {});
      for (const key of TIMING_KEYS) {
        row[`timing_${key}`] = timings[key];
      }
      return row;
    }

    async function runTasks(tasks, concurrency, compressionApiKey) {
      let nextIndex = 0;
      async function worker() {
        while (!cancelled && nextIndex < tasks.length) {
          const task = tasks[nextIndex];
          nextIndex += 1;
          const row = await runOne(task, compressionApiKey);
          rows.push(row);
          if (task.measured) {
            completedRuns += 1;
          }
          appendRawRow(row);
          renderSummary();
          updateTopStats();
          log(`${row.status.toUpperCase()} ${row.case_id} repeat=${row.repeat}`);
          if (row.status === "ok" && row.diagnostics_present === true) {
            log(`DIAGNOSTICS ${row.case_id} repeat=${row.repeat}\\n${row.diagnostic_log}`);
          }
        }
      }
      await Promise.all(Array.from({ length: concurrency }, () => worker()));
    }

    function numericValues(sourceRows, key) {
      return sourceRows
        .map((row) => Number(row[key]))
        .filter((value) => Number.isFinite(value));
    }

    function percentile(values, quantile) {
      if (!values.length) {
        return null;
      }
      const sorted = [...values].sort((a, b) => a - b);
      if (sorted.length === 1) {
        return sorted[0];
      }
      const position = (sorted.length - 1) * quantile;
      const lower = Math.floor(position);
      const upper = Math.ceil(position);
      if (lower === upper) {
        return sorted[lower];
      }
      const weight = position - lower;
      return sorted[lower] * (1 - weight) + sorted[upper] * weight;
    }

    function mean(values) {
      if (!values.length) {
        return null;
      }
      return values.reduce((total, value) => total + value, 0) / values.length;
    }

    function sum(values) {
      return values.reduce((total, value) => total + value, 0);
    }

    function formatMs(value) {
      return value === null || value === undefined || !Number.isFinite(Number(value))
        ? "-"
        : `${Math.round(Number(value))} ms`;
    }

    function formatPercent(value) {
      return value === null || value === undefined || !Number.isFinite(Number(value))
        ? "-"
        : `${Math.round(Number(value) * 100)}%`;
    }

    function summaryRows() {
      const measuredRows = rows.filter((row) => row.measured);
      const groups = new Map();
      for (const row of measuredRows) {
        const key = (
          `${row.target_tokens}|${row.json_ratio_target}|${row.html_ratio_target}` +
          `|${row.protected_prose_ratio_target}`
        );
        if (!groups.has(key)) {
          groups.set(key, []);
        }
        groups.get(key).push(row);
      }
      return [...groups.entries()]
        .sort((left, right) => {
          const [leftTokens, leftJsonRatio, leftHtmlRatio, leftProtectedRatio] =
            left[0].split("|").map(Number);
          const [rightTokens, rightJsonRatio, rightHtmlRatio, rightProtectedRatio] =
            right[0].split("|").map(Number);
          return (
            leftTokens - rightTokens ||
            leftJsonRatio - rightJsonRatio ||
            leftHtmlRatio - rightHtmlRatio ||
            leftProtectedRatio - rightProtectedRatio
          );
        })
        .map(([key, groupRows]) => {
          const [targetTokens, jsonRatio, htmlRatio, protectedRatio] = key.split("|");
          const okRows = groupRows.filter((row) => row.status === "ok");
          const telemetryRows = okRows.filter((row) => row.diagnostics_present === true);
          const modelRows = okRows.filter((row) => row.llmlingua_called === true);
          const modelRequestCount = modelRows.length;
          const modelCallCount = sum(numericValues(okRows, "llmlingua_call_count"));
          const modelGateSkipCount = okRows.filter((row) => row.model_gate_decision === "skip").length;
          const gateReasonCounts = new Map();
          for (const row of okRows) {
            if (row.model_gate_decision !== "skip") {
              continue;
            }
            const reason = row.model_gate_reason || "unspecified";
            gateReasonCounts.set(reason, (gateReasonCounts.get(reason) || 0) + 1);
          }
          const topGateReason = [...gateReasonCounts.entries()].sort(
            (left, right) => right[1] - left[1] || left[0].localeCompare(right[0]),
          )[0] || ["-", 0];
          return {
            case_id: groupRows[0].case_id,
            experiment_profile: groupRows[0].requested_experiment_profile,
            template_wins: okRows.filter(row => row.template_applied).length,
            template_runs: okRows.filter(row => row.template_reason).length,
            template_saved_mean: mean(numericValues(okRows, "template_saved")),
            target_tokens: Number(targetTokens),
            json_ratio_target: Number(jsonRatio),
            html_ratio_target: Number(htmlRatio),
            protected_prose_ratio_target: Number(protectedRatio),
            model_chunk_chars_override: (
              groupRows[0]?.model_chunk_chars_override ?? selectedModelChunkChars()
            ),
            count: groupRows.length,
            success_count: okRows.length,
            error_count: groupRows.length - okRows.length,
            telemetry_count: telemetryRows.length,
            model_request_count: modelRequestCount,
            model_call_count: modelCallCount,
            model_gate_skip_count: modelGateSkipCount,
            model_gate_reason_top: topGateReason[0],
            model_gate_reason_top_count: topGateReason[1],
            client_wall_ms_p50: percentile(numericValues(okRows, "client_wall_ms"), 0.5),
            server_elapsed_ms_p50: percentile(numericValues(okRows, "server_elapsed_ms"), 0.5),
            timing_preprocessing_ms_p50: percentile(numericValues(okRows, "timing_preprocessing_ms"), 0.5),
            timing_segment_selection_ms_p50: percentile(numericValues(okRows, "timing_segment_selection_ms"), 0.5),
            timing_llmlingua_ms_p50: percentile(numericValues(modelRows, "timing_llmlingua_ms"), 0.5),
            timing_token_estimate_ms_p50: percentile(numericValues(okRows, "timing_token_estimate_ms"), 0.5),
            timing_diagnostics_ms_p50: percentile(numericValues(okRows, "timing_diagnostics_ms"), 0.5),
            reduction_mean: mean(numericValues(okRows, "reduction")),
          };
        });
    }

    function renderSummary() {
      const summaries = summaryRows();
      summaryBody.textContent = "";
      for (const item of summaries) {
        const row = document.createElement("tr");
        row.className = item.error_count ? "error-row" : "ok-row";
        appendCell(row, item.case_id);
        appendCell(row, `${item.success_count}/${item.count}`);
        appendCell(row, formatMs(item.client_wall_ms_p50));
        appendCell(row, formatMs(item.server_elapsed_ms_p50));
        appendCell(row, formatMs(item.timing_preprocessing_ms_p50));
        appendCell(row, formatMs(item.timing_segment_selection_ms_p50));
        appendCell(
          row,
          item.telemetry_count ? `${item.model_request_count}/${item.telemetry_count}` : "-",
        );
        appendCell(row, item.telemetry_count ? item.model_call_count : "-");
        appendCell(
          row,
          item.telemetry_count ? `${item.model_gate_skip_count}/${item.telemetry_count}` : "-",
        );
        appendCell(
          row,
          item.model_gate_reason_top === "-"
            ? "-"
            : `${item.model_gate_reason_top.replace("llmlingua_skipped_", "")} (${item.model_gate_reason_top_count})`,
        );
        appendCell(row, formatMs(item.timing_llmlingua_ms_p50));
        appendCell(row, formatMs(item.timing_token_estimate_ms_p50));
        appendCell(row, formatMs(item.timing_diagnostics_ms_p50));
        appendCell(row, formatPercent(item.reduction_mean));
        appendCell(row, item.template_runs ? `${item.template_wins}/${item.template_runs}` : "-");
        appendCell(row, item.template_runs ? item.template_saved_mean.toFixed(1) : "-");
        summaryBody.appendChild(row);
      }
      summaryStatus.textContent = summaries.length ? `${summaries.length} cases` : "No results";
      downloadSummaryButton.disabled = summaries.length === 0;
    }

    function showRun(index) {
      const item = rows[index];
      const before = document.getElementById("beforeText");
      const after = document.getElementById("afterText");
      comparisonRun.value = String(index);
      document.getElementById("beforeHeading").textContent = `Before · ${item.response_original_tokens} tokens`;
      document.getElementById("afterHeading").textContent = `After · ${item.response_compressed_tokens} tokens`;
      showComparisonText(before, item.original_text, item.template_reason);
      showComparisonText(after, item.final_text, item.template_applied);
      findException.hidden = !item.template_applied || !before.querySelector(".record-exception") ||
        !after.querySelector(".record-exception");
      const details = [`${item.response_tokens_saved} tokens saved overall`];
      if (item.template_applied) {
        details.push(`${item.template_saved} extra from templates`);
        const transform = item.analytics.deterministic_transforms.find(t => t.transform === "record_templates");
        const counts = transform.record_counts;
        if (counts) details.push(`${counts.matched} matched, ${counts.literal} kept in full`);
      } else if (item.template_reason) {
        details.push(`Templates skipped (${item.template_reason})`);
      }
      document.getElementById("comparisonStats").textContent = details.join(" · ");
      comparison.hidden = false;
    }

    comparisonRun.addEventListener("change", () => showRun(comparisonRun.value));
    findException.addEventListener("click", () => {
      for (const pane of comparison.querySelectorAll("pre")) {
        const mark = pane.querySelector(".record-exception");
        if (mark) pane.scrollTop = mark.offsetTop - pane.clientHeight / 2;
      }
    });

    function appendRawRow(item) {
      const row = document.createElement("tr");
      row.className = item.status === "ok" ? "ok-row" : "error-row";
      if (item.measured && item.status === "ok") {
        const index = rows.length - 1;
        const option = document.createElement("option");
        option.value = String(index);
        option.textContent = `${item.case_id} · Repeat ${item.repeat}`;
        comparisonRun.appendChild(option);
        const button = document.createElement("button");
        button.className = "case-link";
        button.textContent = item.case_id;
        button.setAttribute("aria-label", "Compare " + option.textContent);
        button.addEventListener("click", () => {
          showRun(index);
          comparisonRun.focus({preventScroll: true});
          comparison.scrollIntoView({block: "start"});
        });
        row.insertCell().appendChild(button);
        if (comparison.hidden) showRun(index);
      } else {
        appendCell(row, item.case_id);
      }
      appendCell(row, item.repeat);
      appendCell(row, item.status);
      appendCell(row, formatMs(item.client_wall_ms));
      appendCell(row, formatMs(item.server_elapsed_ms));
      appendCell(row, formatMs(item.timing_preprocessing_ms));
      appendCell(row, item.llmlingua_called === true ? formatMs(item.timing_llmlingua_ms) : "-");
      appendCell(row, item.response_original_tokens ?? "-");
      appendCell(row, item.response_compressed_tokens ?? "-");
      appendCell(row, item.compression_mode || "-");
      appendCell(row, item.compression_path || "-");
      appendCell(row, item.model_gate_reason || item.model_gate_decision || "-");
      appendCell(row, item.template_reason || "-");
      appendCell(row, item.template_sections ?? "-");
      appendCell(row, item.template_saved ?? "-");
      appendCell(row, formatMs(item.template_ms));
      appendCell(row, item.error || "");
      rawBody.appendChild(row);
      runStatus.textContent = `${rows.length} rows`;
      downloadRawButton.disabled = rows.length === 0;
    }

    function appendCell(row, text) {
      const cell = document.createElement("td");
      cell.textContent = String(text);
      row.appendChild(cell);
    }

    function updateTopStats() {
      const measuredRows = rows.filter((row) => row.measured);
      const okRows = measuredRows.filter((row) => row.status === "ok");
      const telemetryRows = okRows.filter((row) => row.diagnostics_present === true);
      const modelRows = okRows.filter((row) => row.llmlingua_called === true);
      const modelCallCount = sum(numericValues(okRows, "llmlingua_call_count"));
      const errorRows = measuredRows.filter((row) => row.status !== "ok");
      progressStat.textContent = plannedRuns ? `${completedRuns}/${plannedRuns}` : "-";
      clientP50Stat.textContent = formatMs(percentile(numericValues(okRows, "client_wall_ms"), 0.5));
      llmlinguaP50Stat.textContent = formatMs(percentile(numericValues(modelRows, "timing_llmlingua_ms"), 0.5));
      modelRequestStat.textContent = telemetryRows.length
        ? `${modelRows.length}/${telemetryRows.length}`
        : "-";
      modelChunkStat.textContent = telemetryRows.length
        ? `${modelCallCount} LLMLingua chunks`
        : "telemetry off";
      errorStat.textContent = String(errorRows.length);
    }

    function toJsonl(sourceRows) {
      return sourceRows.map((row) => JSON.stringify(row)).join("\\n") + "\\n";
    }

    function toCsv(sourceRows) {
      if (!sourceRows.length) {
        return "";
      }
      const fieldNames = [...new Set(sourceRows.flatMap((row) => Object.keys(row)))].sort();
      const lines = [fieldNames.join(",")];
      for (const row of sourceRows) {
        lines.push(fieldNames.map((field) => csvValue(row[field])).join(","));
      }
      return lines.join("\\n") + "\\n";
    }

    function csvValue(value) {
      if (value === null || value === undefined) {
        return "";
      }
      const text = String(value);
      if (/[",\\n\\r]/.test(text)) {
        return `"${text.replaceAll('"', '""')}"`;
      }
      return text;
    }

    function download(filename, content, type) {
      const blob = new Blob([content], { type });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = filename;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(url);
    }

    function setRunning(running) {
      runButton.disabled = running;
      stopButton.disabled = !running;
      compressionApiKeyInput.disabled = running;
      startDemoButton.disabled = running;
      sizesInput.disabled = running;
      jsonRatiosInput.disabled = running;
      htmlRatiosInput.disabled = running;
      repeatsInput.disabled = running;
      warmupInput.disabled = running;
      concurrencyInput.disabled = running;
      compressionModeInput.disabled = running || Boolean(recordKind());
      experimentProfileInput.disabled = running;
      diagnosticsModeInput.disabled = running || Boolean(recordKind());
      applyDeterministicInput.disabled = running || Boolean(recordKind());
      latencyBudgetInput.disabled = running;
      allowCpuModelAutoInput.disabled = running;
      minModelCandidateTokensInput.disabled = running;
      modelChunkCharsInput.disabled = running;
      protectedProseRatioInput.disabled = running;
      includeSectionsInput.disabled = running;
    }

    function selectedModelCandidateFloor() {
      const index = Math.max(
        0,
        Math.min(
          MODEL_CANDIDATE_FLOORS.length - 1,
          Number.parseInt(minModelCandidateTokensInput.value, 10) || 0,
        ),
      );
      return MODEL_CANDIDATE_FLOORS[index];
    }

    function renderModelCandidateFloor() {
      minModelCandidateTokensValue.textContent =
        `${selectedModelCandidateFloor().toLocaleString()} tokens`;
    }

    function selectedModelChunkChars() {
      const index = Math.max(
        0,
        Math.min(
          MODEL_CHUNK_CHAR_CAPS.length - 1,
          Number.parseInt(modelChunkCharsInput.value, 10) || 0,
        ),
      );
      return MODEL_CHUNK_CHAR_CAPS[index];
    }

    function renderModelChunkChars() {
      modelChunkCharsValue.textContent =
        `${selectedModelChunkChars().toLocaleString()} chars`;
    }

    function renderProtectedProseRatio() {
      protectedProseRatioValue.textContent =
        `${Math.round(Number(protectedProseRatioInput.value) * 100)}%`;
    }

    const presetFields = [compressionModeInput, diagnosticsModeInput, sizesInput, jsonRatiosInput,
      htmlRatiosInput, repeatsInput, warmupInput, protectedProseRatioInput];
    let previousSettings;
    function selectProfile() {
      const records = Boolean(recordKind());
      if (records && !previousSettings) {
        previousSettings = {values: presetFields.map(field => field.value), apply: applyDeterministicInput.checked};
        const demo = compressionApiKeyInput.value.trim().startsWith("demo-v1.");
        const preset = ["deterministic", "detailed", demo ? "1500" : "1500,4000",
          demo ? "0" : "0,0.25", "0", "1", "0", "0"];
        presetFields.forEach((field, i) => { field.value = preset[i]; });
        applyDeterministicInput.checked = true;
      } else if (!records && previousSettings) {
        presetFields.forEach((field, i) => { field.value = previousSettings.values[i]; });
        applyDeterministicInput.checked = previousSettings.apply;
        previousSettings = undefined;
      }
      document.getElementById("recordHelp").hidden = !records;
      renderProtectedProseRatio();
      setRunning(false);
    }
    experimentProfileInput.addEventListener("change", selectProfile);
    selectProfile();
    aggressivenessInput.addEventListener("input", () => {
      aggressivenessValue.textContent = Number(aggressivenessInput.value).toFixed(2);
    });
    minModelCandidateTokensInput.addEventListener("input", renderModelCandidateFloor);
    modelChunkCharsInput.addEventListener("input", renderModelChunkChars);
    protectedProseRatioInput.addEventListener("input", renderProtectedProseRatio);
    renderModelCandidateFloor();
    renderModelChunkChars();
    renderProtectedProseRatio();

    stopButton.addEventListener("click", () => {
      cancelled = true;
      for (const controller of activeControllers) {
        controller.abort();
      }
      setStatus("Stopping...", "error");
    });

    downloadRawButton.addEventListener("click", () => {
      download("prompt-compression-benchmark-raw.jsonl", toJsonl(rows), "application/x-ndjson");
    });

    downloadSummaryButton.addEventListener("click", () => {
      download("prompt-compression-benchmark-summary.csv", toCsv(summaryRows()), "text/csv");
    });

    startDemoButton.addEventListener("click", async () => {
      startDemoButton.disabled = true;
      demoAccessStatus.textContent = "Starting a bounded demo session...";
      try {
        const response = await fetch("/demo/session", {
          method: "POST",
          headers: { "Accept": "application/json" },
          cache: "no-store",
        });
        const data = await response.json();
        if (!response.ok || typeof data.token !== "string") {
          throw new Error(data.detail || "Demo access is unavailable");
        }
        compressionApiKeyInput.value = data.token;
        sizesInput.value = recordKind() ? "1500" : "256";
        jsonRatiosInput.value = "0";
        htmlRatiosInput.value = "0";
        repeatsInput.value = "1";
        warmupInput.value = "0";
        concurrencyInput.value = "1";
        if (recordKind()) {
          // Leaving the preset must restore the bounded demo, even when it started mid-preset.
          previousSettings.values = ["model_auto", "off", "256", "0", "0", "1", "0", "0"];
        } else {
          compressionModeInput.value = "model_auto";
        }
        const expiresAt = new Date(Number(data.expiresAt) * 1000);
        demoAccessStatus.textContent =
          `Demo active until ${expiresAt.toLocaleTimeString()} - controls set to one safe run; ` +
          `${data.dailyOperationsRemaining} operations remain today for this network.`;
        setStatus("Demo session ready", "ok");
      } catch (error) {
        demoAccessStatus.textContent = error.message;
        setStatus(error.message, "error");
      } finally {
        startDemoButton.disabled = false;
      }
    });

    runButton.addEventListener("click", async () => {
      const compressionApiKey = compressionApiKeyInput.value.trim();
      if (!COMPRESSION_CREDENTIAL_PATTERN.test(compressionApiKey)) {
        setStatus("Enter a key with Use Compression permission or start a demo session", "error");
        return;
      }
      currentCohortId = `cohort-${Date.now().toString(36)}`;
      const sizes = parseNumberList(sizesInput.value, Number.parseInt);
      const jsonRatios = parseNumberList(jsonRatiosInput.value, Number.parseFloat);
      const htmlRatios = parseNumberList(htmlRatiosInput.value, Number.parseFloat);
      const protectedProseRatio = Number(protectedProseRatioInput.value);
      const repeats = Math.max(1, Number.parseInt(repeatsInput.value, 10) || 1);
      const warmup = Math.max(0, Number.parseInt(warmupInput.value, 10) || 0);
      const concurrency = Math.max(1, Math.min(8, Number.parseInt(concurrencyInput.value, 10) || 1));
      if (!sizes.length || !jsonRatios.length || !htmlRatios.length) {
        setStatus("Enter at least one size, JSON ratio, and HTML ratio", "error");
        return;
      }
      if (jsonRatios.some((value) => value < 0 || value > 1)) {
        setStatus("JSON ratios must be between 0 and 1", "error");
        return;
      }
      if (htmlRatios.some((value) => value < 0 || value > 1)) {
        setStatus("HTML ratios must be between 0 and 1", "error");
        return;
      }
      if (!jsonRatios.some((jsonRatio) => htmlRatios.some((htmlRatio) => jsonRatio + htmlRatio <= 1))) {
        setStatus("At least one JSON + HTML ratio pair must be <= 1", "error");
        return;
      }

      rows.length = 0;
      comparison.hidden = true;
      comparisonRun.replaceChildren();
      document.getElementById("beforeText").replaceChildren();
      document.getElementById("afterText").replaceChildren();
      rawBody.textContent = "";
      summaryBody.textContent = "";
      logNode.textContent = "";
      cancelled = false;
      completedRuns = 0;
      const measuredTasks = buildTasks(
        sizes,
        jsonRatios,
        htmlRatios,
        protectedProseRatio,
        repeats,
      );
      plannedRuns = measuredTasks.length;
      setRunning(true);
      setStatus("Running");
      logStatus.textContent = "Running";
      updateTopStats();

      try {
        const smallestSize = Math.min(...sizes);
        const smallestRatio = Math.min(...jsonRatios);
        const smallestHtmlRatio = Math.min(...htmlRatios);
        const warmupTasks = Array.from({ length: warmup }, (_item, index) => ({
          targetTokens: smallestSize,
          jsonRatio: smallestRatio,
          htmlRatio: smallestHtmlRatio,
          protectedProseRatio,
          repeat: -(index + 1),
          measured: false,
        }));
        if (warmupTasks.length) {
          log(`Warmup requests: ${warmupTasks.length}`);
          await runTasks(warmupTasks, 1, compressionApiKey);
        }

        log(`Measured requests: ${measuredTasks.length}`);
        await runTasks(measuredTasks, concurrency, compressionApiKey);
        setStatus(cancelled ? "Cancelled" : "Complete", cancelled ? "error" : "ok");
      } catch (error) {
        setStatus(error.message, "error");
        log(error.stack || error.message);
      } finally {
        setRunning(false);
        logStatus.textContent = cancelled ? "Cancelled" : "Idle";
        updateTopStats();
      }
    });
  </script>
</body>
</html>
"""

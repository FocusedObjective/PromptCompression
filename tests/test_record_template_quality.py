import json
import shutil
import subprocess

import pytest

from app import main
from app.benchmark_ui import BENCHMARK_HTML
from app.compressor import PromptCompressionService
from app.schemas import CompressRequest
from app.token_estimator import TokenEstimate
from scripts import record_template_quality as qa


def test_exact_matched_scoring_and_invalid_responses():
    expected = {"id": "007", "order": "A,B", "absent": "MISSING", "duration": "11.50"}
    reference = dict(expected, absent="EMPTY", duration="11.5")
    compact = dict(expected, order="B,A", duration="11.5")
    assert qa.compare(expected, reference, compact) == {
        "id": "retained", "order": "regression", "absent": "gain", "duration": "both_wrong",
    }
    for bad in ({}, dict(compact, id=7), dict(compact, extra="x")):
        with pytest.raises(ValueError):
            qa.compare(expected, reference, bad)


def test_frozen_pilot_cases_and_controls():
    assert 'href="/experiments#record-quality"' in BENCHMARK_HTML
    assert 'id="record-quality"' in main.experiments_index().body.decode()
    cases = list(qa.fixtures())
    assert cases == list(qa.fixtures())
    assert len(cases) == 8 and sum(len(f[-1]) for f in cases) == 62
    for name, detector, size, mixed, source, questions in cases:
        assert ("cross_section" in questions) == mixed
        if detector == "numeric":
            ids = [line.split()[4] for line in source.splitlines() if "returned status 202" in line]
            assert ",".join(ids) == questions["ordered"][1]
            assert str(len(ids)) == questions["count"][1]
        else:
            assert source.count("Access decision: pending review") == int(questions["count"][1])
            assert source.count("Responsible team: \n") == 1


def ui(script, data=None, *, html=BENCHMARK_HTML):
    if not shutil.which("node"):
        pytest.skip("Node is required to execute the benchmark page script")
    page = html.split("<script>")[1].split("</script>")[0]
    harness = """
    const assert = require("node:assert/strict");
    const inputs = {};
    function element() {
      return {
        value: "0", selectedOptions: [{dataset: {}}], textContent: "", children: [],
        addEventListener(name, fn) { this[name] = fn; },
        setAttribute(name, value) { this[name] = value; },
        appendChild(node) { this.children.push(node); this.textContent += node.textContent; },
        querySelector(selector) { return this.children.find(child => "." + child.className === selector); },
        insertCell: element, classList: {remove() {}, toggle() {}},
      };
    }
    const buttons = ["numeric", "fields"].map(kind => ({
      ...element(), dataset: {profile: "record_templates_" + kind + "_v1"},
    }));
    const document = {
      getElementById(id) { return inputs[id] ??= element(); },
      createElement: element, createTextNode: textContent => ({textContent}),
      querySelectorAll: () => buttons,
    };
    const window = {clearTimeout() {}, setTimeout() {}};
    global.fetch = async url => {
      assert.equal(url, "/tokens/estimate");
      return {ok: true, json: async () => ({tokens: 1})};
    };
    function select(kind) {
      experimentProfileInput.value = kind ? "record_templates_" + kind + "_v1" : "baseline";
      experimentProfileInput.selectedOptions = [{dataset:{records:kind}}];
      selectProfile();
    }
    """
    result = subprocess.run(
        ["node", "-"], input=harness + page + "\nconst data = " + json.dumps(data) + ";\n" + script,
        capture_output=True, text=True, encoding="utf-8", timeout=15,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


@pytest.mark.parametrize("kind", ["numeric", "fields"])
def test_python_benchmark_page_template_transport_and_metrics(kind, monkeypatch):
    payload = ui("""
        compressionModeInput.value = "model_auto";
        latencyBudgetInput.value = "";
        aggressivenessInput.value = "0.25";
        diagnosticsModeInput.value = "off";
        sizesInput.value = "1200";
        select(data);
        setRunning(true);
        setRunning(false);
        assert(compressionModeInput.disabled && diagnosticsModeInput.disabled);
        global.fetch = async (_, request) => {
          console.log(request.body);
          return {ok:false, json:async () => ({detail:"mock"})};
        };
        runOne(buildTasks([4000], [0.25], [0], 0, 1)[0], "").then(() => {
          select(undefined);
          assert.equal(compressionModeInput.value, "model_auto");
          assert.equal(sizesInput.value, "1200");
          assert.equal(diagnosticsModeInput.value, "off");
          assert(!compressionModeInput.disabled);
        });
    """, kind)
    assert payload["mode"] == "deterministic"
    assert payload["include_diagnostics"] and payload["include_detailed_analytics"]
    assert payload["apply_deterministic_transforms"]
    assert payload["experiment_profile"] == f"record_templates_{kind}_v1"
    service = PromptCompressionService()
    monkeypatch.setattr(service, "estimate_compression_tokens",
                        lambda text, *args: TokenEstimate(len(text), "test", tokenizer_backed=True))
    monkeypatch.setattr(main, "compression_service", service)
    response = main.compress(CompressRequest(**payload)).model_dump(mode="json")
    summary = ui("""
        select(data.kind);
        const row = baseRow(buildCase(4000, 0.25, 0, 0), 1, true);
        row.requested_experiment_profile = experimentProfileInput.value;
        assert.throws(() => addResponseFields({...row}, {}), /template diagnostics/);
        rows.push(addResponseFields(row, data.response));
        assert.equal(row.template_reason, "applied");
        assert(row.template_sections > 0);
        comparison.hidden = true;
        appendRawRow(row);
        assert.equal(comparison.hidden, false);
        assert.equal(inputs.beforeText.textContent, row.original_text);
        assert.equal(inputs.afterText.textContent, data.response.compressed_text);
        assert.match(inputs.comparisonStats.textContent, /extra from templates/);
        assert.equal(findException.hidden, false);
        assert(inputs.afterText.children.some(child => child.className === "template-definition"));
        console.log(JSON.stringify(summaryRows()[0]));
    """, {"kind": kind, "response": response})
    assert summary["template_wins"] == summary["template_runs"] == 1
    assert summary["template_saved_mean"] > 0
    assert summary["case_id"].startswith(kind + "_")


def test_comparison_uses_selected_run_without_warmups_or_errors():
    assert ui(r"""
        comparison.hidden = true;
        for (const item of [
          {status: "ok", measured: false},
          {status: "error", measured: true},
          {status: "ok", measured: true, original_text: "first", final_text: "one"},
          {status: "ok", measured: true, original_text: "second", final_text: "<b>two</b>\t\n",
           template_reason: "below_threshold"},
        ]) {
          rows.push(item);
          appendRawRow(item);
        }
        assert.equal(comparisonRun.children.length, 2);
        assert.equal(inputs.afterText.textContent, "one");
        comparisonRun.value = "3";
        comparisonRun.change();
        assert.equal(inputs.beforeText.textContent, "second");
        assert.equal(inputs.afterText.textContent, "<b>two</b>\t\n");
        assert.match(inputs.comparisonStats.textContent, /below_threshold/);
        console.log(true);
    """)


@pytest.mark.parametrize("demo_first", [True, False])
def test_record_template_demo_is_bounded_in_either_order(demo_first):
    assert ui("""
        global.fetch = async () => ({ok:true, json: async () => ({
          token: "demo-v1.test.fixture", expiresAt: 1000, dailyOperationsRemaining: 2,
        })});
        if (!data) select("fields");
        startDemoButton.click().then(() => {
          if (data) select("fields");
          assert.equal(compressionModeInput.value, "deterministic");
          assert.equal(sizesInput.value, "1500");
          assert.equal(jsonRatiosInput.value, "0");
          select(undefined);
          assert.equal(sizesInput.value, "256");
          assert.equal(compressionModeInput.value, "model_auto");
          console.log(true);
        });
    """, demo_first)


def test_home_examples_show_real_templates_and_allow_a_live_rerun(monkeypatch):
    examples = ui("""
        for (const button of buttons) {
          button.click();
          const sample = recordExamples[button.dataset.profile];
          assert.equal(promptInput.value, sample.text);
          assert.equal(diff.textContent, sample.compressed_text);
          assert.equal(latestCompressedText, sample.compressed_text);
          assert(diff.children.some(child => child.className === "record-exception"));
          assert.equal(copyButton.disabled, false);
        }
        compressionApiKeyInput.value = "demo-v1.test.fixture";
        let payload;
        global.fetch = async (_, request) => {
          payload = JSON.parse(request.body);
          return {ok:true, json: async () => ({compressed_text: "late response", reduction: 0})};
        };
        const run = compressButton.click();
        buttons[0].click();
        run.then(() => {
          assert.equal(payload.mode, "deterministic");
          assert.equal(payload.experiment_profile, buttons[1].dataset.profile);
          assert.equal(diff.textContent, recordExamples[buttons[0].dataset.profile].compressed_text);
          promptInput.input();
          assert.equal(diff.textContent, "");
          assert(copyButton.disabled);
          console.log(JSON.stringify(recordExamples));
        });
    """, html=main.APP_HTML)
    service = PromptCompressionService()
    monkeypatch.setattr(service, "estimate_compression_tokens",
                        lambda text, *args: TokenEstimate(len(text), "test", tokenizer_backed=True))
    monkeypatch.setattr(main, "compression_service", service)
    assert examples.keys() == main.RECORD_TEMPLATE_PROFILES.keys()
    for profile, sample in examples.items():
        response = main.compress(CompressRequest(
            text=sample["text"], mode="deterministic", experiment_profile=profile,
        ))
        assert response.compressed_text == sample["compressed_text"]

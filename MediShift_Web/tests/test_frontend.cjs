/* Test pure browser helpers without booting a DOM or making network requests. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const source = fs.readFileSync("static/app.js", "utf8");
assert.match(source, /\nstart\(\);\s*$/);
const sandbox = vm.createContext({});
vm.runInContext(source.replace(/\nstart\(\);\s*$/, "\n"), sandbox);
function parse(csv) {
    return JSON.parse(JSON.stringify(sandbox.parseHistoryCSV(csv)));
}
const expected = [{ day: "2026-01-01", patient_count: 42 }];
assert.deepEqual(parse("day,patient_count\n2026-01-01,42"), expected);
assert.deepEqual(parse('"day","patient_count"\r\n"2026-01-01","42"'), expected);
assert.deepEqual(parse("\ufeffday,patient_count\n2026-01-01,42\n"), expected);
assert.throws(() => parse("day,patients\n2026-01-01,42"), /header/);
assert.throws(() => parse("day,patient_count"), /no observations/);
assert.throws(() => parse("day,patient_count\nnot-a-date,42"), /Invalid CSV/);
assert.throws(() => parse("day,patient_count\n2026-01-01,4.2"), /Invalid CSV/);
assert.throws(() => parse("day,patient_count\n2026-01-01,42,extra"), /Invalid CSV/);
assert.equal(vm.runInContext("esc", sandbox)('<script>"&'), '&lt;script&gt;&quot;&amp;');
console.log("Frontend helper tests: 9 assertions passed.");

// Render the forecast view with a synthetic API payload (no browser required).
(async () => {
    const newForecast = {
        forecast_version: "2", selected_model: "XGBoost", weekly_total: 140, daily_average: 20,
        history_count: 140, history_end: "2026-01-01", source: "Synthetic demo", stale: false,
        band_note: "Example band", method: "Example validation", points: [],
        metrics: [
            { model: "XGBoost", rank: 1, selected: true, mae: 1.2, rmse: 1.5 },
            { model: "SARIMA", rank: null, mae: null, rmse: null, failure: "Not converged" },
        ],
        holdout: { model: "XGBoost", start_day: "2025-12-26", end_day: "2026-01-01",
                   mae: 2.2, rmse: 2.5, points: [] },
    };
    let result = newForecast;
    sandbox.fetch = async (url) => ({ ok: true, json: async () => url.endsWith("/history") ? [] : result });
    const render = await vm.runInContext("forecastView()", sandbox);
    assert.match(render.html, /Model leaderboard/);
    assert.match(render.html, /Independent holdout evaluation/);
    assert.match(render.html, /XGBoost.*Selected/);
    assert.match(render.html, /Not converged/);
    result = { ...newForecast, forecast_version: undefined, selected_model: undefined, holdout: undefined,
               stale: true, metrics: [{model: "Equal-weight ensemble", mae: 7.01, rmse: 9.17}] };
    const legacy = await vm.runInContext("forecastView()", sandbox);
    assert.match(legacy.html, /Legacy forecast: retrain/);
    assert.match(legacy.html, /history or the forecasting version changed/);
    console.log("Forecast-view rendering: 6 assertions passed.");
})().catch(err => { console.error(err); process.exitCode = 1; });

// Benchmark cards use actual comparison fields, preserve failed-candidate state.
const benchmark = {comparison: {recommended_solver:"cp_sat",time_limit_seconds:8,
    draft_ids:{cp_sat:"draft-cp"}, selection_rule:"Review before publication",runtime_note:"Single trial",
    metrics:[
        {solver:"cp_sat",solver_name:"OR-Tools CP-SAT",available:true,runtime_seconds:0.15,
         coverage_pct:100,unfilled:0,senior_shortfall:0,day_off_violations:0,
         shift_preference_violations:2,fairness_mean_absolute_deviation:0.25,
         objective_value:10,optimality_gap:0,solver_status:"Proven optimum"},
        {solver:"milp",solver_name:"SciPy MILP",available:false,runtime_seconds:8,
         solver_status:"No incumbent"}
    ]}};
sandbox.benchmarkFixture=benchmark;
const benchmarkHtml=vm.runInContext("rosterBenchmark(benchmarkFixture)",sandbox);
assert.match(benchmarkHtml,/Solver benchmark/);
assert.match(benchmarkHtml,/Recommended/);
assert.match(benchmarkHtml,/data-roster-draft="draft-cp"/);
assert.match(benchmarkHtml,/Fairness MAD/);
assert.match(benchmarkHtml,/No incumbent/);
assert.match(benchmarkHtml,/0\.000%/);
console.log("Roster benchmark rendering: 6 assertions passed.");

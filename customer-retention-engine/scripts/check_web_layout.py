"""Optional real-browser regression test for the hosted dashboard.

Start the FastAPI server, then install Playwright with
`python -m pip install playwright` and `python -m playwright install chromium`.
Run `python scripts/check_web_layout.py --url http://127.0.0.1:8000`.
Pass --chromium /path/to/chromium to use an existing local Chromium install.
"""
import argparse
from pathlib import Path
from playwright.sync_api import sync_playwright

WIDTHS = (320, 390, 768, 1024, 1280, 1440)
MODELS = ("full_tabular", "full_tfidf", "full_bert", "pilot_tabular",
          "pilot_tfidf", "pilot_bert", "pilot_llm")


def check_boxes(page, with_plan):
    # Use actual CSS geometry, rather than merely checking for text in the DOM.
    # This catches the original fixed-height skeleton/stacking regression.
    sizes = page.evaluate("""() => {
        const b = s => {
            const e = document.querySelector(s);
            const r = e.getBoundingClientRect();
            return {top:r.top,bottom:r.bottom,left:r.left,right:r.right,
                    scroll:e.scrollWidth,client:e.clientWidth};
        };
        return {risk:b('#riskresult'),button:b('#planBtn'),card:b('.risk-panel'),
            cases:b('#case'),review:b('#reviewSection'),reviewCard:b('.review-card'),
            methodology:b('#methodology'),separate:!document.querySelector('#case').contains(document.querySelector('#plan')),
            plan:document.querySelector('#plan .plan') ? b('#plan .plan') : null,
            rows:[...document.querySelectorAll('.shap-row')].map(e => {
                const r = e.getBoundingClientRect();
                return {top:r.top,bottom:r.bottom,left:r.left,right:r.right,
                        scroll:e.scrollWidth,client:e.clientWidth};
            }), viewport:document.documentElement.clientWidth,
                pageWidth:document.documentElement.scrollWidth};
    }""")
    risk, button, card = sizes["risk"], sizes["button"], sizes["card"]
    assert sizes['separate'], sizes
    assert risk['bottom'] <= card['bottom'] + 1 <= sizes['cases']['bottom'] + 2, sizes
    assert sizes['cases']['bottom'] <= sizes['review']['top'] + 1, sizes
    assert sizes['review']['bottom'] <= sizes['methodology']['top'] + 1, sizes
    assert len(sizes["rows"]) == 8, sizes
    assert risk["bottom"] <= button["top"] + 1, sizes
    assert risk["scroll"] <= risk["client"] + 1, sizes
    assert sizes["pageWidth"] <= sizes["viewport"] + 1, sizes
    previous_bottom = risk["top"]
    for row in sizes["rows"]:
        assert previous_bottom <= row["top"] + 1, sizes
        assert risk["left"] <= row["left"] + 1 and row["right"] <= risk["right"] + 1, sizes
        assert row["bottom"] <= risk["bottom"] + 1, sizes
        assert row["scroll"] <= row["client"] + 1, sizes
        previous_bottom = row["bottom"]
    if with_plan:
        plan = sizes["plan"]
        assert plan and button["bottom"] <= plan["top"] + 1, sizes
        assert sizes['cases']['bottom'] <= plan['top'] + 1, sizes
        assert plan["bottom"] <= sizes['reviewCard']["bottom"] + 1, sizes
        assert plan["right"] <= sizes['reviewCard']["right"] + 1, sizes
        assert plan["scroll"] <= plan["client"] + 1, sizes


def check_automatic(page, url):
    """Exercise auto analysis, real request identity and force-refresh using stubs."""
    from urllib.parse import urlparse
    assert urlparse(url).hostname in ("127.0.0.1", "localhost", "::1")
    base=url.split("/dashboard")[0].rstrip("/")
    requested=[]
    def mock_analysis(route):
        req=route.request
        assert "x-operator-token" not in req.headers
        body=req.post_data_json
        requested.append(body)
        canonical=page.request.post(base+"/retention-plan",data=body).json()
        score=page.request.post(base+"/score",data=body).json()
        route.fulfill(status=200,json={"score":score,"plan":canonical|{"llm_status":"generated",
            "unverified_llm_draft":"AI draft for "+body["customer_id"],"openai_explanation":"Model-specific test output.","draft_mode":"OpenAI test stub"}})
    refreshes=[]
    def mock_refresh(route):
        body=route.request.post_data_json
        refreshes.append(body)
        canonical=page.request.post(base+"/retention-plan",data={"customer_id":body["customer_id"],"model":body["model"]}).json()
        route.fulfill(status=200,json=canonical|{"llm_status":"generated","unverified_llm_draft":"Fresh AI draft "+str(len(refreshes)),"openai_explanation":"Regenerated for this exact case.","draft_mode":"OpenAI test stub"})
    page.route("**/analyze",mock_analysis)
    page.route("**/retention-plan",mock_refresh)
    page.select_option("#caseSelect","OL-005")
    page.get_by_text("AI draft for OL-005",exact=True).wait_for()
    assert "OL-005" in page.locator("#planIdentity").inner_text()
    page.select_option("#caseSelect","OL-001")
    assert not page.get_by_text("AI draft for OL-005",exact=True).count()
    page.get_by_text("AI draft for OL-001",exact=True).wait_for()
    assert "OL-001" in page.locator("#planIdentity").inner_text()
    assert [x["customer_id"] for x in requested]==["OL-005","OL-001"]
    for i in (1,2):
        page.click("#planBtn")
        page.get_by_text("Fresh AI draft "+str(i),exact=True).wait_for()
    assert len(refreshes)==2 and all(r=={"customer_id":"OL-001","model":"full_tabular","use_openai":True,"force_refresh":True} for r in refreshes)
    assert page.locator("#operatorToken,#savedDraftPanel,#exampleBtn").count()==0
    check_boxes(page,True)
    assert page.evaluate("Object.keys(localStorage).length === 0 && Object.keys(sessionStorage).length === 0")
    page.unroute("**/analyze",mock_analysis);page.unroute("**/retention-plan",mock_refresh)
    print("PASS: automatic customer switching, case-scoped output, multiple forced generation requests, no secrets or static example",flush=True)


def run(url, chromium=None, screenshots=None, automatic_test=False):
    with sync_playwright() as playwright:
        kwargs = {"headless": True}
        if chromium:
            kwargs["executable_path"] = chromium
        browser = playwright.chromium.launch(**kwargs)
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        response=page.goto(url, wait_until="domcontentloaded", timeout=90000)
        assert response and response.ok and response.headers.get('x-olist-ui-revision')=='retention-v9'
        assert 'no-store' in response.headers.get('cache-control','')
        assert page.locator('meta[name="olist-ui-revision"]').get_attribute('content')=='retention-v9'
        page.locator("#caseSelect option").filter(has_text="OL-005").wait_for(state="attached")
        page.select_option("#caseSelect", "OL-005")  # Support/refund case in the reported screenshot.
        verified = 0
        for width in WIDTHS:
            page.set_viewport_size({"width": width, "height": 900})
            # Recalculate first to test loading, score-only and score-plus-plan states.
            variants = MODELS if width in (390, 1280) else ("full_bert",)
            for model in variants:
                page.select_option("#modelSelect", model)
                page.click("#scoreBtn")
                page.locator(".shap-row").first.wait_for()
                check_boxes(page, with_plan=False)
                page.click("#planBtn")
                page.locator("#plan .plan").wait_for()
                assert "P04" in page.locator("#plan h3").inner_text()
                check_boxes(page, with_plan=True)
                verified += 1
            if screenshots and width in (390,1440):
                screenshots.mkdir(parents=True,exist_ok=True)
                page.locator(".risk-panel").screenshot(path=str(screenshots/f"risk-{width}.png"))
                page.locator("#reviewSection").screenshot(path=str(screenshots/f"review-{width}.png"))
                page.screenshot(path=str(screenshots/f"dashboard-{width}.png"),full_page=True)
            print(f"{width}px: {len(variants)} model(s) — chart and plan non-overlapping",flush=True)
        # Switching a model clears the stale score and plan; it may not offer a
        # retention plan until that newly selected model has actually scored.
        page.select_option("#modelSelect", "pilot_llm")
        assert page.locator("#planIdentity").count() == 0
        assert page.locator("#planBtn").is_disabled()
        assert page.locator(".shap-row").count() == 0
        page.locator("#planIdentity").wait_for()
        assert "Pilot · LLM + XGB" in page.locator("#planIdentity").inner_text()
        # Exercise every customer; long policy text must grow independently of
        # the selected model, and repeating a plan must not accumulate content.
        for case_id in page.locator('#caseSelect option').all_text_contents():
            page.select_option('#caseSelect',case_id)
            page.click('#scoreBtn');page.locator('.shap-row').first.wait_for()
            page.click('#planBtn');page.locator('#plan .plan').wait_for()
            check_boxes(page,with_plan=True)
            verified+=1
        page.click('#planBtn');page.locator('#plan .plan').wait_for()
        check_boxes(page,with_plan=True)
        assert page.locator('#plan .plan').count()==1
        verified+=1
        # Verify an expanded customer, full-horizon benchmark and optimizer.
        page.set_viewport_size({"width":390,"height":900})
        health=page.request.get(url.split("/dashboard")[0].rstrip("/")+"/health").json()
        scope=health["cohort_scope"]
        customer="OL-6756" if scope=="full_historical" else "OL-012"
        page.fill("#cohortSearch",customer);page.click("#cohortApply")
        page.locator(f'#cohortRows button[data-id="{customer}"]').wait_for()
        with page.expect_response(lambda r:r.url.endswith("/analyze") and r.ok):
            page.locator(f'#cohortRows button[data-id="{customer}"]').click()
        page.wait_for_function("(id)=>document.querySelector('#caseSelect').value===id",arg=customer)
        page.locator(".shap-row").first.wait_for()
        assert page.locator("#caseSelect").input_value()==customer
        page.click("#planBtn");page.locator("#plan .plan").wait_for();check_boxes(page,True)
        page.wait_for_function("document.querySelectorAll('#horizonResults tr').length===12")
        page.click("#optimizeBtn");page.locator("#campaignResult table").wait_for(timeout=30000)
        assert "MILP allocation" in page.locator("#campaignResult").inner_text()
        page.wait_for_function("document.querySelectorAll('#campaignBenchmark tr').length===9")
        page.wait_for_function("document.querySelectorAll('#rfmRows tr').length===4")
        page.select_option('#rfmBudget','1000')
        assert 'Recent and frequent MILP' in page.locator('#rfmRows').inner_text()
        assert "No offers, outreach" in page.locator("#campaignResult").inner_text()
        assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth+1")
        if health["persistent"]:
            page.wait_for_function("document.querySelector('#storageBadge').textContent.includes('PostgreSQL')")
            page.wait_for_function("!document.querySelector('#historyRows').textContent.includes('No saved simulations') && document.querySelector('#historyRows tr') !== null")
        else:page.wait_for_function("document.querySelector('#storageBadge').textContent.includes('In-memory')")
        assert page.locator("#operatorToken").count()==0
        assert page.locator("#savedDraftPanel,#exampleBtn").count()==0
        if automatic_test:check_automatic(page,url)
        assert not errors, errors
        browser.close()
        print(f"PASS: {verified} responsive score/plan combinations; no JavaScript errors.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--chromium")
    parser.add_argument("--screenshots",type=Path)
    parser.add_argument("--automatic-test",action="store_true",help="Local-only browser mock test")
    args = parser.parse_args()
    run(args.url,args.chromium,args.screenshots,args.automatic_test)

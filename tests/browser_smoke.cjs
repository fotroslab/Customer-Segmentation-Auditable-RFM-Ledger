const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const { chromium } = require("playwright");

async function main() {
  const root = path.resolve(__dirname, "..");
  const previewPath = process.env.RFM_PREVIEW_PATH ? path.resolve(process.env.RFM_PREVIEW_PATH) : path.join(root, "docs/browser_preview.html");
  const url = pathToFileURL(previewPath).href;
  const capture = process.env.RFM_SCREENSHOT_PATH;
  const screenshot = capture ? path.resolve(capture) : path.join(os.tmpdir(), `rfm-preview-${process.pid}.png`);
  if (capture && fs.existsSync(screenshot)) throw new Error("Screenshot destination already exists; choose a new path.");
  const browser = await chromium.launch({ headless: true });
  const errors = [];
  try {
    const desktop = await browser.newContext({ viewport: { width: 1440, height: 950 }, offline: true });
    const page = await desktop.newPage();
    page.on("pageerror", (err) => errors.push(String(err)));
    await page.goto(url, { waitUntil: "load" });
    assert.equal(await page.locator("#customers").textContent(), "4,331");
    assert.equal(await page.locator("#net").textContent(), "7,927,324.91");
    assert.equal(await page.locator("#segmentRows tr").count(), 8);
    assert.equal(await page.locator("#customersChart .chart-row").count(), 8);
    assert.equal(await page.locator("#netChart .chart-row").count(), 8);
    assert.equal(await page.locator("#customersChart .chart-row").first().locator(".chart-value").textContent(), "1,178");
    assert.equal(await page.locator("#netChart .chart-row").first().locator(".chart-value").textContent(), "5,160,399.06");
    const desktopTabs = await page.locator(".switch button").evaluateAll((items) => items.map((el) => ({width: el.getBoundingClientRect().width, height: el.getBoundingClientRect().height})));
    assert.equal(desktopTabs.length, 2);
    assert.ok(Math.abs(desktopTabs[0].width - desktopTabs[1].width) < 1 && desktopTabs[0].height === desktopTabs[1].height, "Desktop controls must be equally sized.");
    await page.screenshot({ path: screenshot, fullPage: true });
    await page.locator("#fullBtn").focus();
    await page.keyboard.press("Enter");
    assert.equal(await page.locator("#fullBtn").getAttribute("aria-pressed"), "true");
    assert.equal(await page.locator("#customers").textContent(), "4,372");
    assert.equal(await page.locator("#rows").textContent(), "25,900");
    assert.equal(await page.locator("#net").textContent(), "8,265,476.93");
    assert.equal(await page.locator("#segmentRows tr").count(), 8);
    assert.equal(await page.locator("#netChart .chart-row").first().locator(".chart-value").textContent(), "5,344,943.62");
    await page.locator("#baseBtn").click();
    assert.equal(await page.locator("#customers").textContent(), "4,331");
    const desktopFits = await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);
    assert.equal(desktopFits, true, "Desktop page must not overflow horizontally.");
    await desktop.close();

    const mobile = await browser.newContext({ viewport: { width: 390, height: 844 }, offline: true });
    const small = await mobile.newPage();
    small.on("pageerror", (err) => errors.push(String(err)));
    await small.goto(url, { waitUntil: "load" });
    assert.equal(await small.locator("#customers").textContent(), "4,331");
    assert.equal(await small.getByText("Self-initiated portfolio concept / planned demo; not a client engagement.").isVisible(), true);
    const mobileTabs = await small.locator(".switch button").evaluateAll((items) => items.map((el) => ({width: el.getBoundingClientRect().width, height: el.getBoundingClientRect().height})));
    assert.equal(mobileTabs.length, 2);
    assert.ok(Math.abs(mobileTabs[0].width - mobileTabs[1].width) < 1 && mobileTabs[0].height === mobileTabs[1].height, "Mobile controls must be equally sized.");
    assert.equal(await small.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), true, "Mobile page must not overflow horizontally.");
    await small.locator("#fullBtn").click();
    assert.equal(await small.locator("#customers").textContent(), "4,372");
    for (const width of [390, 320]) {
      await small.setViewportSize({ width, height: 844 });
      for (const selector of ["#baseBtn", "#fullBtn"]) {
        await small.locator(selector).click();
        assert.equal(await small.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true, `Page must fit at ${width}px.`);
        const clipped = await small.locator(".metric .number").evaluateAll((items) => items.filter((item) => item.scrollWidth > item.clientWidth + 1).map((item) => item.id));
        assert.deepEqual(clipped, [], `Metrics must fit their cards at ${width}px.`);
        const clippedCharts = await small.locator(".chart-row").evaluateAll((items) => items.filter((item) => item.scrollWidth > item.clientWidth + 1).length);
        assert.equal(clippedCharts, 0, `Chart rows must fit at ${width}px.`);
      }
    }
    await mobile.close();
    assert.deepEqual(errors, []);
    assert.ok(fs.statSync(screenshot).size > 10000);
    console.log("PASS offline Chromium: equal controls, desktop/mobile bounds and metric fit, charts, clicks, and keyboard snapshot switches.");
    console.log(capture ? `Screenshot saved to ${screenshot}` : "Temporary screenshot checked; no existing file overwritten.");
    console.log("Not a full accessibility audit or a test of Excel / Power Query.");
  } finally {
    await browser.close();
    if (!capture && fs.existsSync(screenshot)) fs.unlinkSync(screenshot);
  }
}
main().catch((error) => { console.error(error); process.exitCode = 1; });

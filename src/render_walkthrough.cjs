const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const { chromium } = require("playwright");

async function main() {
  const root = path.resolve(__dirname, "..");
  const source = path.join(root, "docs/RFM_Project_Walkthrough_Print.html");
  const pdf = path.join(root, "docs/RFM_Project_Walkthrough.pdf");
  const cover = path.join(root, "assets/project_walkthrough_cover.png");
  if (!process.argv.includes("--force") && (fs.existsSync(pdf) || fs.existsSync(cover))) {
    throw new Error("Guide output exists. Back up existing files and use --force to replace them.");
  }
  const browser = await chromium.launch({ headless: true });
  try {
    const context = await browser.newContext({ viewport: { width: 794, height: 1123 }, deviceScaleFactor: 2, offline: true });
    const page = await context.newPage();
    await page.emulateMedia({ media: "print" });
    await page.goto(pathToFileURL(source).href, { waitUntil: "load" });
    assert.equal(await page.locator(".page").count(), 8);
    const issues = await page.locator(".page").evaluateAll((pages) => pages.flatMap((section, index) => {
      const footer = section.querySelector(".footer").getBoundingClientRect();
      const bounds = section.getBoundingClientRect();
      const collisions = [...section.children].filter((element) => !element.classList.contains("footer") && element.getBoundingClientRect().bottom > footer.top - 3);
      const overflows = [...section.querySelectorAll(".metric-value, .delta-card b, .w-big, .w-table td")].filter((element) => element.scrollWidth > element.clientWidth + 1);
      const results = [];
      if (collisions.length) results.push(`Page ${index + 1}: content intersects the footer.`);
      if (overflows.length) results.push(`Page ${index + 1}: content exceeds a card or table cell.`);
      if (footer.bottom > bounds.bottom + 1) results.push(`Page ${index + 1}: footer exceeds page bounds.`);
      return results;
    }));
    assert.deepEqual(issues, [], issues.join(" "));
    await page.pdf({ path: pdf, format: "A4", printBackground: true, preferCSSPageSize: true });
    await page.locator(".page").first().screenshot({ path: cover });
    await context.close();
    console.log(`PDF: ${pdf}`);
    console.log(`Cover: ${cover}`);
    console.log("The cover is a browser rendering of the guide, not an Excel screenshot.");
  } finally {
    await browser.close();
  }
}
main().catch((error) => { console.error(error); process.exitCode = 1; });

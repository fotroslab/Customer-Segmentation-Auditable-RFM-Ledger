# Viewing, sharing and optional site publication

## What to open

Paths below are relative to the extracted archive root. The presentation handoff and full technical project use different locations for the three presentation files.

1. **PDF:** open `RFM_Project_Walkthrough.pdf` in the client handoff, or `docs/RFM_Project_Walkthrough.pdf` in the full project, for the complete eight-page explanation. For a concise three-page results summary, open `RFM_Portfolio_Report.pdf` in the handoff or `docs/RFM_Portfolio_Report.pdf` in the full project.
2. **PNG:** open `RFM_Project_Walkthrough_Cover.png` or `RFM_Portfolio_Preview.png` in the client handoff. In the full project, the corresponding images are `assets/project_walkthrough_cover.png` and `assets/portfolio_report_page1.png`. They are browser renderings of report pages, not Microsoft Excel screenshots.
3. **Website:** open `Website/index.html` in the client handoff, or `docs/index.html` in the full project, using a desktop or mobile browser. The full project also includes an identical `docs/browser_preview.html`. Select **Baseline** or **After December batch** to change the snapshot. The embedded data and self-contained charts work offline; this is not live analytics.
4. **Excel:** open `workbook/excel_rfm.xlsx` in Microsoft Excel for the saved baseline. The separately built `excel_rfm_refreshed_snapshot.xlsx` shows the later Python-generated snapshot. Both are macro-free and contain no preinstalled Power Query connections. See `docs/POWER_QUERY_AND_REFRESH_GUIDE.md` for the one-time setup and target-machine checks.

The website, PDF, and PNG present historical aggregate results, not a live connection or an Excel screenshot. Native Excel refresh and rendering remain unverified.

## Sharing with an employer

Share the separately prepared `R01_client_handoff.zip` after reviewing its contents. It contains the PDF, PNG, website, both workbooks, processed public-data CSVs, query scripts, definitions, provenance, and a refresh guide. It excludes private planning prompts and development tests. Keep the folder structure intact when extracting so referenced data and documentation remain together.

For a complete narrative, send `RFM_Project_Walkthrough.pdf`. For a quick first impression, send the shorter PDF or PNG. For an interactive presentation, send `Website/index.html` from the handoff archive; the recipient saves it and opens it in a browser. Some email services block HTML attachments; in that case share the ZIP through an approved file-sharing service. The separate full project archive contains code, tests, and additional audit outputs for a technical review. Do not assume that sharing a file creates a public website.

## Publish the website with GitHub Pages

To upload the full technical repository and publish its existing `docs/index.html`, follow `GITHUB_UPLOAD_GUIDE.md` and choose the **/docs** publishing folder. The steps below instead describe a separate website-only repository with `index.html` at its root.

Publishing is optional and is not included in the delivered work. It makes the selected files public. Review all content, data rights, the source credit, and repository visibility before proceeding. GitHub Pages availability depends on the account plan and repository permissions.

1. Extract `R01_client_handoff.zip`. Open `Website/index.html` locally and check both snapshot buttons.
2. Sign in to GitHub and create a new repository under your own account, or choose an existing repository you have permission to configure.
3. Upload **only** the file `Website/index.html` to the root of the chosen publishing branch using **Add file > Upload files**. Keep the filename `index.html`; commit the upload to the branch. Do not upload the entire client archive if you only intend to publish the website.
4. In the repository, open **Settings > Pages**. Under **Build and deployment**, select **Deploy from a branch**, choose the branch containing `index.html` and `/(root)`, then save. If publishing from `/docs` instead, the entry file must be `docs/index.html` on that branch.
5. Wait for deployment, then use **Settings > Pages > Visit site** to obtain the actual address. Open it in desktop and mobile browsers, switch both snapshots, verify the charts and source/license links, and check for a 404. If needed, inspect the Pages deployment in GitHub Actions.
6. To update the site, replace `index.html` on the same publishing branch and wait for the new deployment. Keep a backup and repeat the checks.

Official guidance: https://docs.github.com/en/pages/getting-started-with-github-pages/creating-a-github-pages-site and https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site.

## Alternative: Netlify Drop

1. Extract the client archive and check that the `Website` folder directly contains `index.html`.
2. Sign in to your Netlify account and open https://app.netlify.com/drop. Drag the **Website folder**, not the client archive or its parent folder, into the deploy area.
3. Wait for Netlify to provide the deployment address. Open that address and test both snapshots and links. The uploaded site is public; retain the attribution.
4. For a later update, review the revised `index.html` and upload the updated website folder again using Netlify's deployment interface.

Official guidance: https://docs.netlify.com/start/quickstarts/netlify-drop-quickstart/. Service terms, account requirements, and interface labels can change.

No repository, public deployment, URL, or account change was created or verified as part of this delivery. A local browser check does not establish hosted-site behavior. Do not claim the site is live or that Excel refresh was validated until those steps are actually completed.

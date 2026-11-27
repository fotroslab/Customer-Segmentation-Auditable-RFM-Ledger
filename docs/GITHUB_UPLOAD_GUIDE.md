# Upload the complete project to GitHub

This guide describes a manual upload by the repository owner. No repository or public website has been created as part of the project delivery. Review every file, the public-data attribution and your privacy requirements before publishing.

## 1. Select the right package

Use `R01_portfolio_delivery.zip`, the complete technical project archive, not `R01_client_handoff.zip`. Extract it on your computer. You will see a folder named `R01`.

Open that `R01` folder. Upload its **contents**, not the outer `R01` folder and not the ZIP file itself. At the root of the repository, GitHub should show these files and folders:

```text
README.md
.gitignore
assets/
config/
data/
docs/
power_query/
reports/
src/
tests/
workbook/
requirements.txt
package.json
package-lock.json
```

The project guide is `docs/RFM_Project_Walkthrough.pdf`, the shorter case study is `docs/RFM_Portfolio_Report.pdf`, and the website entry point is `docs/index.html`. Keep the entire directory structure intact. The hidden `.gitignore` file may require showing hidden files in your file manager.

Do not upload the owner-only prompt files or assessment, the client ZIP, passwords, tokens, private information, `.git`, `.venv`, `node_modules`, cache directories, or unrelated files. The full archive already excludes raw download caches and dependency directories. The processed historical source data and pseudonymous identifiers are included; inspect them and the data license before making the repository public. The source dataset is CC BY 4.0; no separate project-code license is selected in this package.

## 2. Create the repository and upload through the browser

1. Sign in to your GitHub account. Select **New repository**.
2. Choose a repository name, for example `rfm-customer-segmentation-excel`. Select the intended visibility. For a new empty repository, do not add a starter README, `.gitignore`, or license; the package already has the first two.
3. Create the repository. On the empty-repository screen, choose **uploading an existing file**. In an existing repository, use **Add file > Upload files** instead.
4. Open the extracted `R01` folder on your computer. Drag its contents into the upload area, retaining their folder structure. Include `README.md`, the other root files and all listed folders. Upload `.gitignore` separately if your file manager hid it. Do not drag the outer `R01` folder.
5. Review the upload list and enter a commit message such as `Add RFM customer segmentation portfolio`. Commit to the default branch, normally `main`. If the interface requires a new branch or a pull request, follow its prompts and merge only after review.
6. At the repository root, confirm `README.md`, `docs`, `workbook`, `src`, and the other folders are visible directly, not nested under another `R01` directory. Open the README, the eight-page PDF and a workbook link to confirm the files were uploaded.

GitHub's browser upload supports folders and multiple files, with documented per-file and per-upload limits. If browser upload fails, use GitHub Desktop or Git from a computer after reviewing the files. Never share credentials or access tokens in the repository.

## 3. Publish the website from the full repository

This step is optional. GitHub Pages sites are public. An account with the necessary repository permissions and an eligible plan is required.

1. Confirm `docs/index.html` exists on the branch you intend to publish.
2. In the repository, choose **Settings > Pages**.
3. Under **Build and deployment**, select **Deploy from a branch**.
4. Select the branch containing the files, usually `main`, and the folder **/docs**. Select **Save**.
5. Wait for deployment. On **Settings > Pages**, use **Visit site** for the actual URL; inspect the deployment workflow if the site does not appear.
6. Open the published page on desktop and mobile. Test both snapshot buttons and the source/license links. The page shows historical saved results; it is not a live Excel connection.

When publishing a separate website-only repository instead, put the handoff's `Website/index.html` at that repository's root and select `/(root)`. Do not use this website-only layout when the intention is to publish the full project from `/docs`.

## 4. What to show an employer

- Send `RFM_Project_Walkthrough.pdf` from the client handoff for the complete explanation.
- Share the repository link for `README.md`, source code, processed data, test evidence and the workbooks.
- If Pages has actually been enabled and checked, share the real website URL for an interactive visual overview.
- For desktop review, the employer can download `workbook/excel_rfm.xlsx` and inspect `Guide`, `segment_summary`, `customer_features`, `exceptions` and `reconciliation`. The saved workbooks are not pre-connected; native Power Query refresh remains unverified.
- Share the client handoff ZIP through an appropriate private channel if the employer needs the website, workbooks, queries and data together.

The results are an independent portfolio demonstration, not a client engagement or proof of business uplift. Keep source attribution and uncertainty visible. Before allowing broad reuse of the project code, choose an appropriate code license separately; the dataset's CC BY 4.0 license does not automatically license the code.

Official references:

- https://docs.github.com/en/repositories/working-with-files/managing-files/adding-a-file-to-a-repository
- https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site

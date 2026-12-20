# Maintaining 书单工坊

## Resume from a release

The encrypted maintenance release lives in `index.html` on `main`. Keep its long maintenance code separate from the family PIN. The GitHub checkout is public. No family secret, user export or unlocked workbook belongs in this checkout. The maintained application, catalog, provenance, lookup evidence, title rules and CSV source fingerprints are inside the AES-GCM package. The GitHub Pages build includes the authenticated shared batches at build time. IndexedDB holds subsequent edits on the device.

1. Read [the latest checkpoint](CHANGELOG.md) and inspect `git status -sb`, `git log -5 --oneline` and the remote revision. Keep other contributors' changes.
2. Use Node.js 20+ for tests, Python 3.10+ with `cryptography` for packaging, and a private directory outside the checkout. Workbench prompts for the existing access code and accepts a single line on protected stdin. Keep the code out of command arguments, logs, Git, and the public page.
3. Run the following from the checkout. Use a new private directory each time.

```sh
node --test tests/*.test.cjs
python tools/workbench.py verify
python tools/workbench.py compare --revision efd4f37
python tools/workbench.py unpack ../private-current
node tests/catalog.cjs ../private-current
node tests/planner.cjs ../private-current
```

`compare` lists the private modules that changed without displaying the data. To review code locally, unpack a second folder with `python tools/workbench.py unpack ../private-before --revision efd4f37` and run, for example, `git diff --no-index ../private-before/app.js ../private-current/app.js`. A difference gives exit status 1. These files are confidential. The current encrypted package is sufficient for code changes.

## Code and data

| Component | Where to work |
| --- | --- |
| Maintenance unlock screen, gzip fallback and routes | Outer HTML in `index.html` |
| Private page, UI and stored preferences | Unpacked `template.html`, `app.js` |
| Sources, provenance and local classification | Unpacked `sources.js`, `tags.js`, `trace.js` and rules in `catalog.json` |
| Filtering, ranking, budget and copy limits | Unpacked `engine.js` |
| CSV / XLSX, encrypted batches and exports | Unpacked `import.js`, `database.js`, `excel.js` |
| No-ISBN series importer and candidate matching | Tracked `src/series.js` is authoritative and replaces the unpacked copy on build |
| Publisher comparison, picture grouping, class filters and holds | `tools/recommendations.py` and `src/recommendations.js`. The tracked JavaScript replaces its extracted copy on build. |
| Package and module fingerprints | Generated `release.json` |

The grouped inventory keeps its source rows in `items[][9]`. Normalized ISBN is the join key for valid editions. Stock and price stay with the original inventory. The supplemental tables live in `companySheets`. A series row has no verified ISBN, and its requested quantity is never used as stock. The bundled Sheet1 is a preschool list. A later series upload uses its own fields. Candidate matches use a unique unflagged normalized title, publisher (including recognized aliases) and price. They carry no automatic entitlement to that ISBN.

For routine additions, use the in-app preview and append workflow. To reproduce this particular six-file reconciliation, use `python tools/reconcile.py ../private-current /private/input/*.csv` with the original filenames. It validates all five fields of the original inventory and checks existing supplements before writing the unlocked JSON. It stops on a different baseline, reordered source history or newly populated blank sheets. A new stock snapshot needs separate price, stock and provenance reconciliation. Avoid overwriting the historical inventory. The six CSVs are optional for a code-only rebuild.

## Resume the publisher workbook update

The current release includes a private `catalog.json` → `recommendations` section. Its SHA-256 identifies the workbook. It stores the additional market rows, picture rows, merged cell bounds, corrected column positions and revised descriptions. The matching market prefix and self-published rows reuse their previous provenance. The original inventory controls stock. A missing quantity stays unknown.

The workbook is unnecessary for normal maintenance. To reproduce the comparison on the previous data, use `python tools/recommendations.py ../private-current /private/input/workbook.xlsx` with openpyxl. The same input is a no-op on this release. For a changed layout or a replacement file, compare it to both the original sources and the current supplement before replacing anything. The tool stops on a changed workbook to prevent silently dropping old additions. Keep the encrypted input, shared batches and local review keys intact.

- Use normalized, checksum-valid ISBNs as edition keys. Multiple volumes may share one code. Preserve individual rows, original codes and set-price ranges even when there is a single catalog entry. A blank code in a merged cell belongs to its header. Never copy the total price to individual volumes.
- A missing or invalid picture code can link by a unique title, publisher and price. Keep that inference visible. A held entry needs edition and price evidence before it can participate in picture generation. Review questionable groups via 「幼儿园绘本 → 待核对」. The older no-code series sheet stays reference-only.
- The two routes use independent saved plans. All candidate selection, manual additions and restoration share the same collection filter. A matched inventory record belongs only to the picture generator when the picture sheet includes it. This does not change its inventory quantity or price.
- To test a repeated upload, pass `--recommendations /private/input/workbook.xlsx` to the browser test. The private report includes a row-by-row comparison for the publisher workbook, a picture catalog and a review queue. Check the entire unfiltered export, including every original row number.

## Continue a picture book review

In the private unpack, use `catalog.json` → `pictureAudit.records`. The keys identify the held groups before applying this review. Each record contains the original title, price, imprint, binding, code, hold reason and exact source row numbers, alongside the chosen evidence. Keep the full review history on the next update. Only the remaining `price`, `edition`, `candidate` and `missing` records need more work. The application checks group membership and refuses a release with stale links. If a different workbook supersedes the original, reconcile by source and ISBN before transferring evidence.

1. Search the public ISBN or book title. The initial review used 新华书店, Google Books, Open Library, 香港大书城 and a limited Douban comparison. Respect rate limits. Send no inventory, supplier prices, private sources or workbook files. Use the recorded BGE Chinese model to shortlist spelling and series variants. A semantic match cannot verify an edition or establish its price.
2. For 新华书店, compare the product code and ISBN detail with the title, publisher and available binding, volume, author, printing or publication information. Use the SKU's original price in integer fen. Exclude sale prices, foreign currency and records with unresolved edition or price differences. Retain alternative references. Verify that a full set matches the number of volumes and the listed set price or the exact volume price total. Never convert one set to multiple billable copies.
3. An accepted record needs status `single` or `set`, valid `isbn`, numeric product ID in `ref`, `site`, `title`, `publisher`, `price`, `volumes`, and `note`. Use `merge` only for a verified identical edition already in the picture collection. Original rows, stock and inventory prices remain immutable. Run catalog and browser checks after changing decisions.
4. Export the confidential review using `python tools/picture_report.py ../private-current ../picture-review.xlsx`. This is reproducible without network access. Edition and printing fields describe the linked listing. A particular physical printing requires the copyright or price page.

## Build and verify

```sh
node tests/catalog.cjs ../private-current
python tools/workbench.py build ../private-current
python tools/workbench.py verify
node --test tests/*.test.cjs
python tests/browser.py --exports ../private-exports
python tools/report.py ../private-exports ../private-review.xlsx
```

The browser test needs Python Playwright, Chromium and openpyxl. It intercepts requests locally, simulates the Jekyll listing from the real encrypted batches, and exercises unlock, filters, source tracing, exports, local import and persistence. It never publishes a batch. Omit `--exports` for an ephemeral test. The optional report uses XlsxWriter. Treat exports as confidential.

The builder checks the starting page hash, round-trips the encrypted result and avoids re-encrypting an unchanged release. Edit the public shell before unpacking if both layers need changes. A changed package uses a fresh random IV and the same access code. Review the manifest and staged files, update the checkpoint, and check the remote for concurrent edits. After an authorized release, verify the Git copy against `release.json`, rebuild the family bundle, verify deployment and test that incorrect access cannot download the catalog. Keep the existing batches when rolling back an application change.

## Resume an ISBN topic review

The encrypted catalog contains the working decisions. Unpack the release and read `catalog.json` → `topicAudit`. The version, starting revision, model and records are there. Each entry is keyed by the original `BookSources.recordKey` and stores the exact inventory title, prior topics, suggestion (if any), evidence level, reason, lookup status, and matched online title and URL where available. The same fields are available from a full catalog CSV export. Keep that export private.

For a follow-up, start with the current 「主题待细分」 filter or the workbook's 「仍待细分」 sheet. Prioritize eligible books. Review local inferences separately if better evidence becomes available. Preserve each existing entry and its source unless the new evidence supersedes it. A manual topic choice in local storage takes precedence. When reconciling changes, compare the stable record key and database title. CSV exports escape cells beginning with formula characters.

The first pass used these steps.

1. Use only checksum-valid ISBNs for lookup. Search Open Library by ISBN and compare the ISBN lists in the returned works. Look up Google Books by ISBN and check the edition's ISBN metadata. Use Douban as a limited fallback. Respect service limits. Keep vendor stock, prices and customer data out of online requests.
2. Match the normalized inventory title against the title or transliteration. Look for mismatches between volumes, publishers or editions. A shared or placeholder number, a title conflict or an unrelated result cannot substantiate the subject. The Open Library link may point to a work spanning multiple editions.
3. Compare title, series, available descriptions and library subjects locally. The first review used BGE-small-zh-v1.5 embeddings, topic cues, nearest titles, a linear classifier using prior and reviewed labels, and individual AI decisions. The model and lookups run during maintenance. No AI service is called by the live app. The encrypted decisions and evidence suffice for a rebuild. The release does not contain the downloaded model or full third-party summaries.
4. Use `content` when the linked source supplies a supporting subject or description, `title` when relying on an ISBN/title match and inference, `local` for an inference without a reliable online match and `pending` when evidence is insufficient. Store a short rationale and a verified link only. The application allows only the expected book-site URL patterns. Keep procurement topics separate from age, grade, year, author and purchase eligibility.
5. Run the catalog, browser and packaging checks above. The catalog test also constructs a version without this supplement and checks each record against it. Check manual edits, source links and unfiltered totals before publishing.

Generate a private, filterable review workbook from the **unfiltered** export produced by the browser test.

```sh
python tools/topic_report.py ../private-exports/catalog.csv ../private-topics.xlsx
```


## Planner and local AI

The private engine contains the book filters, the request parser and a small, pre-trained topic classifier. In the private app, `requestDialog` previews changes without mutating the active plan. `interpretRequest` checks the installed browser LanguageModel API for Chinese support, validates suggested keys and supporting phrases, and falls back to `suggestTopics`. No inference endpoint or service key is required. Suggestions are optional. Do not include customer requests in training or browser logs.

Start with `conditions` and `inspect` for eligibility, overlap and individual affordability. `order` and `make` handle rank, round-robin selection and the budget. Keep `showSteps`, `whyBook` and spreadsheet totals consistent with the same engine. Run `tests/planner.cjs` against an unpack. The offline browser suite covers a real local suggestion and a simulated native API, previews, a rejected exclusion, the manual equivalent of a pasted request, exports and separate picture drafts.

Ordinary updates preserve the embedded model. For an intentional refresh, use Python with NumPy and scikit-learn in a private environment. From the checkout, run the following against a trusted unpack.

```sh
node tools/training_data.cjs ../private-current
python tools/train_topics.py ../private-current
node tests/planner.cjs ../private-current
```

The first command writes confidential training examples to the private folder. The second fits one linear classifier per broad topic using character pairs and triples from eligible labeled titles and example requests. Only compressed term weights are embedded in the private engine. The fixture tests catch regressions. They do not measure overall accuracy. Check novel, ambiguous and multi-intent wording before rebuilding. Keep the data and the resulting module outside Git.

## Publish the GitHub Pages site

GitHub Pages builds from the root of `main`. The permalink in `docs/workshop.html` serves the standalone app at the original address. The exclusions in `_config.yml` keep the maintenance shell, raw import paths and tools out of the Pages build. The public release uses a separate salt and key, with the same encrypted backup format as the offline edition. A four-digit PIN offers limited privacy because visitors can download the encrypted bundle. Keep the maintenance key separate.

After every catalog, import or interface change, run the following from the checkout. Supply the maintenance code on the first line and the current four-digit PIN on the second to each Pages command through protected stdin. The browser test takes only the PIN. Avoid putting either value in shell arguments, URLs, logs or Git.

```sh
python tools/workbench.py verify
python tools/pages.py build
python tools/pages.py verify
node --test tests/*.test.cjs
python tests/browser.py --pages
```

Commit the generated `docs/workshop.html` with the relevant source changes. After publishing, compare the served HTML with the contents of the Liquid raw block. Verify the plain URL, rejection of wrong codes, planner routes and exports. The online snapshot includes the shared batches at the time it was built. New browser imports are local until the next release. Changes saved on another domain stay in that browser's storage.

## Previous independent host

The previous host is separate from the active GitHub Pages release. The following steps are only for maintaining that earlier distribution.

Use a separate managed Site checkout and a separate private output directory. The Worker and PIN screen templates are in `src/family-worker.js` and `src/family.html`. The independent site serves the gate and releases encrypted bytes only to a valid request. The family fragment is random and remains in the browser. The offline file is protected only by the PIN and must be treated as confidential. Neither family build receives the maintenance key. Local imports and corrections are browser-specific. Use the in-app backup for continuity.

Run `tools/family.py` after verifying the release. The positional arguments are the Site checkout, private delivery directory, and HTTPS origin. It reads the maintenance key, family PIN and existing family fragment token through protected stdin. Reuse the token for existing bookmarks. Leaving it blank creates a new one. Route the single stdout verifier directly to the host's secret manager as `FAMILY_PROOF`. Never display or log it. Each new bundle uses fresh encryption randomness and requires its own verifier.

In the Site checkout run `bash scripts/build.sh` and `node scripts/validate-artifact.mjs`. Publish the matching commit and archive with the managed Sites workflow. Archive paths are relative to the checkout and include `.openai/hosting.json` and `dist/server/index.js`. Run `python tests/family.py SITE_CHECKOUT PRIVATE_OUTPUT` with the PIN, family fragment token and verifier supplied in that order on protected stdin. The test uses local routes, exercises the packaging and does not contact the live host. Keep the configured audience unless the owner authorizes a change. Verify the PIN gate, denied requests, authenticated retrieval, saved-link routes and encrypted offline backups. Preserve the previous version together with its matching secret for rollback. Do not redirect old fragments or send them to a host.

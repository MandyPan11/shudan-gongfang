# Maintaining 书单工坊

## Resume from a release

GitHub Pages serves the root of `main`. The public shell in `index.html` decrypts the AES-GCM package and inflates its gzip payload in the browser. The package holds the application modules, catalog, provenance, lookup evidence, title rules and CSV source fingerprints. No separate running database is needed. IndexedDB holds local batches. Jekyll builds `shared-index.json` from encrypted `imports/*.sdb`. A static HTTP file server alone will not render the Jekyll index.

1. Read [the latest checkpoint](CHANGELOG.md) and inspect `git status -sb`, `git log -5 --oneline` and the remote revision. Keep other contributors' changes.
2. Use Node.js 20+ for tests, Python 3.10+ with `cryptography` for packaging, and a private directory outside the checkout. Workbench prompts for the existing access code and accepts a single line on protected stdin. Keep the code out of command arguments, logs, Git, and the public page.
3. Run the following from the checkout. Use a new private directory each time.

```sh
node --test tests/*.test.cjs
python tools/workbench.py verify
python tools/workbench.py compare --revision efd4f37
python tools/workbench.py unpack ../private-current
node tests/catalog.cjs ../private-current
```

`compare` lists the private modules that changed without displaying the data. To review code locally, unpack a second folder with `python tools/workbench.py unpack ../private-before --revision efd4f37` and run, for example, `git diff --no-index ../private-before/app.js ../private-current/app.js`. A difference gives exit status 1. These files are confidential. The current encrypted package is sufficient for code changes.

## Code and data

| Component | Where to work |
| --- | --- |
| Public unlock screen, gzip fallback and routes | Outer HTML in `index.html` |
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
- A missing or invalid picture code can link by a unique title, publisher and price. Keep that inference visible. Only a confirmed code from the picture sheet qualifies a record for picture generation. Review questionable groups via 「幼儿园绘本 → 待核对」. The older no-code series sheet stays reference-only.
- The two routes use independent saved plans. All candidate selection, manual additions and restoration share the same collection filter. A matched inventory record belongs only to the picture generator when the picture sheet includes it. This does not change its inventory quantity or price.
- To test a repeated upload, pass `--recommendations /private/input/workbook.xlsx` to the browser test. The private report includes a row-by-row comparison for the publisher workbook, a picture catalog and a review queue. Check the entire unfiltered export, including every original row number.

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

The builder checks the starting page hash, round-trips the encrypted result and avoids re-encrypting an unchanged release. Edit the public shell before unpacking if both layers need changes. A changed package uses a fresh random IV and the same access code. Review the manifest and staged files, update the checkpoint, and check the remote for concurrent edits. After an authorized release, compare the served HTML hash with `release.json` and check that the shared index returns JSON. Keep the existing batches when rolling back an application change.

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

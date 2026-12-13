# ITG Datasheet Catalog Converter — Web Edition

Browser-based implementation of the V2.0 converter, retaining the supplied 91-column, two-header CSV template. This package is not a hosted website; use the local test server or deploy to an approved internal server.

## Windows local test / Windows 本機測試
1. Extract the entire ZIP. Install Python 3.10+ if necessary (select Add Python to PATH).
2. Run `Install_Windows.bat` once (internet needed for Python dependencies).
3. Run `Start_Windows.bat`. Browser opens at http://127.0.0.1:8765. Keep the terminal open; Ctrl+C stops the server.
4. Load demo, Review, Add reviewed series, Download CSV. Demo filenames are fictional: never import demo data to production.

## Workflow / 操作流程
- Select multiple PDFs then click Next PDF for each. Select product image folder (Chrome/Edge recommended); only relative filenames are sent, not image bytes.
- Verify series, language, category, construction, dimensions, tolerance, original PDF filename and source rows. Map source columns using dropdowns; AFA41405B known layout has a default mapping. Other layouts need manual mapping. Re-extraction replaces settings and rows; review again.
- Review generated output and warnings. Add each reviewed series to batch, then download the CSV. The batch is browser memory only; refresh/close clears it. Duplicate language+URL combinations are rejected.
- Parent description and third-level category blank, series slug lowercase, English descriptions for all six languages, asymmetric tolerance blank with warning, exact part-name then series-name image lookup, ambiguous filenames blank. Source PDF stored only in request memory by this implementation; no application database or external API. The server receives PDF bytes and image path strings. Infrastructure may separately log or buffer requests; confirm with IT.
- PDF limit 25 MB / 100 pages; text PDFs only (no OCR); unusual table layouts may require manual paste and mapping. Review all values before production import.

## IT deployment / IT 部署
- Install dependencies: `python -m pip install -r requirements.txt`.
- WSGI server: `waitress-serve --listen=127.0.0.1:8765 app:application` from this folder. Configure an approved HTTPS reverse proxy to the loopback port, with corporate authentication (SSO or equivalent), access controls, appropriate request size/time limits, and restricted logging. The application itself has no login or authorization layer; never expose it directly to the public internet. Keep PyMuPDF and dependencies patched, isolate PDF processing and enforce resource/concurrency limits. If using a path prefix, adjust front-end API routes or deploy on a dedicated hostname. Corporate firewall/VPN as appropriate. The built-in wsgiref server is for local testing only.
- No database or permanent file storage is implemented. The app is stateless; no shared batch or history. Browser users need no Python installation when hosted.

## Validation / 驗證
Five original core regression tests passed (`python -m unittest -v test_converter.py`), plus synthetic PDF byte extraction, browser API conversion with image filenames, local HTTP route tests and JavaScript syntax check. Full browser end-to-end behavior, real production PDF layouts, Windows setup, authentication/hosting and CMS import remain unverified.

### Replay a pinned catalog sample locally

Install the existing catalog diagnostic dependencies in a local Python environment and run the offline check with a dedicated output directory.

```sh
python -m pip install -r requirements.txt requests beautifulsoup4
python qa_pinned.py manifest.csv --category power-module --originals ./originals --output ./local-report
```

The manifest supplies category, series, revision, source URL and SHA-256. Each category accepts 1–15 selected rows. Use the CSV column names shown by `python qa_pinned.py --help`. Keep private originals and their resulting reports local.

In `pinned.json`, `pinned_file_replay_complete` means every selected row supplied readable PDF bytes matching its digest. `replay_count_requirement_met` also requires 10–15 replayed rows or an exact match to the caller's declared count of 1–9 under `--entire-small-category`. The exit code uses this second field. Consumers of the earlier candidate's `sample_complete` should use the count field for the same exit semantics.

Series and revision labels come from the manifest. The runner records their verification status and the source of the census separately. Even a successful replay of every supplied file leaves catalog coverage unassessed and independent numeric acceptance pending.

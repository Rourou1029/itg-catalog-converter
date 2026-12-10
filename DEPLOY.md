# Public web hosting / 公開網站部署

This version preserves the existing V2.0 converter and browser UI. It adds a container entry point, environment-controlled HTTP port, bounded request bodies, limited server threads, a health endpoint, and a non-root container user.

- Build: `pip install -r requirements.txt`
- Start: `python serve.py` (binds 0.0.0.0 and reads PORT)
- Health check: `/healthz`
- Docker alternative: `docker build -t itg-catalog .` then `docker run --rm -p 8080:8080 itg-catalog`
- Host must provide HTTPS, adequate memory, CPU and request timeout, and preferably rate limits / abuse protection for PDF parsing. The app has no login or database, and does not intentionally persist uploaded documents. Infrastructure may log or buffer requests. Do not enable unneeded request-body logging.
- Deployment requires an authorized hosting account. No hosting service or public URL is created by this package.
- Existing recognition limitations remain: text PDFs only; unknown layouts need mapping and manual review. The 91-column CSV template is unchanged.

The original README describes the previous local/internal deployment model. For public hosting use the start command in this file instead.

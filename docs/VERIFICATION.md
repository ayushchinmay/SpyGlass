# Release verification

The SG-2.1 site runs at [ayushchinmay.github.io/SpyGlass](https://ayushchinmay.github.io/SpyGlass/). The deployed [website commit](https://github.com/ayushchinmay/SpyGlass/commit/ebd2ef65caa853d1bd5ffafbcd9d3ea47edd2d24) was built from [this source](https://github.com/ayushchinmay/SpyGlass/commit/c78979350d35e3b4a31ae6d944d12340ca8965ec). Its service worker identifies build `18dc5e709319f601`.

## Browser checks

Build the website from the root as described in the [README](../README.md). In a Python environment with Playwright, run the following commands. The test uses a fresh browser context and synthetic documents. All browser tests require a local production build for comparison.

~~~shell
python -m pip install playwright
python -m playwright install chromium --only-shell
python frontend/qa_pages.py --chromium
python frontend/qa_pages.py --production --chromium
~~~

Omit `--chromium` to run the local system Edge browser when available. The production check expects the same version as the local build. It compares the entry page and the SHA-256 of every cached asset, monitors HTTP methods, paths, origins, queries and request bodies, then disconnects the browser context and reloads. It exercises analysis, sentence inspection, mobile layouts, themes, thesaurus, advice, five styles, revisions, profiles, rollback, feedback, file import and clearing saved history.

**Published build.** Direct HTTPS downloads of the home page and the 27 public files matched the tested artifacts byte for byte. In Playwright Chromium, 26 precached files matched their local hashes. All 60 observed requests including cache reads were same-site static GETs. The tests observed no offsite requests, queries, document uploads or page errors. Analysis and editing worked after the offline reload. On localhost, the same workflows passed with Edge.

**Browser environment matters.** A separate live Edge run saw an extra script in the initial HTML on a connection inspected by a local web protection product. The strict request check failed in that environment. Direct retrieval with the same user agent and a separate Chromium session returned the expected HTML. Browser extensions, web filters and other software on a computer can modify pages independently of the site. Do not assume a test on one machine guarantees privacy on another. For sensitive drafts, consider running a reviewed copy on its own local origin in a dedicated browser profile.

These checks observe the page and its service worker. They cannot inspect all browser services, OS processes, optional model downloads or other software. Storage eviction can remove the cached site. Revisit online to restore it.

## Statistical and optional research checks

From the root, install the research edition with `python scripts/setup_offline.py --eval` and activate the environment. Use Playwright as above for the UI test.

~~~shell
python -m pytest -q
python scripts/export_web_model.py --check --verify
python frontend/qa.py
~~~

* **39 tests passed.** The research dashboard passed UI regression checks with an isolated local database and no external page requests. Tests cover score invariants, API behavior, profile isolation, rejection, undo, reset, editing and local providers.
* **Scorer parity.** With the evaluation rows available, 111 documents and 1,444 spans were compared. The largest observed differences were 3.33 × 10⁻¹⁶ on documents and 1.67 × 10⁻¹⁵ on spans. Without those rows the checker runs a smaller synthetic suite.
* **Personalization.** A trial with 500 distinct development examples reserved 100 for profile checks and evaluated 1,157 locked external controls. Calibration got worse. The adapter was rejected. This tests the safeguard, without establishing that training improves accuracy. In the [separate profile simulation](../eval/results/longitudinal-v2.1.json), one of 100 book excerpts triggered a false alert with zero, five or ten reference passages. With twenty references it fell to zero. One changed prediction cannot establish a general benefit for any population.
* **Neural models.** The five optional [CPU diagnostics](../eval/results/latency-neural-v2.1.json) completed together in 25.8 seconds on one 108-word cold run. The process peaked around 2,228 MiB. Diagnostics left the primary score unchanged. CUDA, Apple MPS, gated EditLens and real browser-native generation remain unverified. See [model setup](MODELS.md) and [editing notes](EDITING.md).

Functional checks are distinct from detection quality. Read the [calibration, domain and subgroup results](../eval/README.md) before interpreting a score.

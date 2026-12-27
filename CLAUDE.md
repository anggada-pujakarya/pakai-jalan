# Pakai Jalan: rules for anyone (or any AI) changing this repo

- **Purpose.** A watcher for footwear releases, rumors, promos and events from Indonesian-owned brands. The Python crawler
  (`crawler/`) runs on GitHub Actions every 2 hours, at most 12 crawls a day, and publishes `data/*.json`. The Android app
  (`android/`, Kotlin + Compose) and the web app (`web/`, plain HTML/JS, read-only) both read that data.
- **$0 to run.** Use GitHub Actions on this public repo, Google News RSS, brands' own stores (Shopify / WooCommerce / sitemaps),
  Google Drive for logos, Releases and Pages. Don't add Gemini or any other paid AI, a server, or a service that needs a card or a
  new account. The photo check uses CLIP on CPU.
- **Footwear only.** A card must name a real shoe from an Indonesian brand. Sports, person, ambassador and unrelated event
  stories never become cards. Brand news goes to Events. New brands (discovered or suggested) use strict matching.
  Top 100 spots are earned only at the re-rank on the 24th.
- **ID/EN.** App and web copy is short English. Headlines and summaries stay in the article's language. Every text rule in
  the crawler must match both Indonesian and English (sepatu/shoes, rilis/release). Times are WIB (Asia/Jakarta). Prices
  are written like `Rp 1.234.567`.
- **Fold8.** Cover screen: bottom bar and one column. Inner screen: rail and grid, with the list/detail split at the hinge. Book and
  tabletop postures are supported. Folding, unfolding and rotating never restart the activity.
- **Checks.** `python -m pytest crawler/tests -q` and `python crawler/validate.py`, plus
  `cd android && ./gradlew :app:testDebugUnitTest :app:assembleDebug :app:lintDebug`. To debug a few brands:
  `python crawler/main.py --brands brodo --no-write -v`. Tests never read the real clock. Pass fixed dates
  (`today=`), because two outages came from tests that did.
- **Releases.** A push to `main` that touches `android/**` builds `build-<run>` ("Pakai Jalan 1.1.<run>"). The in-app
  "Check new version" installs it. A push to `web/**` deploys Pages: bump `?v=` and the `sw.js` cache name. Data needs no
  release, because the apps fetch it at 07:00 and 19:00 WIB, plus 3 manual updates a day that reset at 09:00.
- **Never change:**
  - the package `net.pujakarya.pakaijalan` or `android/app/debug-shared.keystore`: updates would stop installing;
  - versionCode, which is the CI run number;
  - JSON field names, `schema_version` or the old fields that older apps still read;
  - the public repo;
  - the rule that only the owner's `suggest:` and `photo-fix:` issues are applied;
  - the circular sonar icon in 3 colours: #0B0B0C, #D7FF1F and #F7F5EE;
  - the crawl, update and quota schedule.

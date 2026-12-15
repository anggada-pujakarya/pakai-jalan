# Pakai Jalan

**Indonesian footwear release & rumor watcher**: a $0/month serverless crawler on GitHub Actions plus a Kotlin/Jetpack Compose Android app (`net.pujakarya.pakaijalan`).

The crawler tracks new releases, hot products and rumors from **verified Indonesian-owned footwear brands only** (Top 100 seed list + a verified watchlist). Every 2 hours (at most 12 automatic crawls a day) it publishes static JSON feeds, and the app reads them, works offline-first, and adapts to the Galaxy Z Fold8's 10:16 cover screen and 4:3 inner screen.

```
.github/workflows/
  crawl-footwear.yml   cron every 2h, max 12/day (Jakarta date) + manual: crawl → validate → commit data/*.json
  import-assets.yml    Drive logos (folder scanned every 3h), photo-fix issues, overrides → data/logos, data/images
  build-apk.yml        on android/** changes, tags v*, manual: tests → APK artifact → Release
crawler/               Python 3.12 crawler (Google News RSS, brand sites, Google Suggest)
  config/              brands_top100.json · brands_verified_extra.json · blocklist.json · keywords.json
  sources/             google_news_rss.py · brand_crawler.py · searchability.py · article_extractor.py
  pipeline/            verifier.py · deduplicator.py · scorer.py · builder.py
  main.py · validate.py · tests/
data/                  feed.json · other_local.json · brands_index.json · pending_review.json · meta.json
android/               Kotlin + Compose + Material 3 app (min SDK 26, target SDK 35)
```

## The app at a glance

- **Radar has three sections:** **Releases** (new shoes and rumors), **Promo** (price drops and changes, discounts, cashback, bundles, plus brand-wide deals grouped into one card) and **Events** (launch events, pop-ups, exhibitions, store openings, ambassadors, community runs), each event with bullet points: what, when, where, featured products, partner, deal terms and coverage.
- **How a "new release" is decided:** the crawler remembers every brand store's products (`data/state/catalog.json`). A shoe is new the first time it appears in the store (or when the store reports a trustworthy creation date), never because its page was edited. The same memory spots price changes and newly started sales (→ Promo).
- **Shoe-only:** a card must name a real shoe model (cities, verbs, numbers and promo words are rejected) and, for news cards, show a verified shoe photo. Photos are checked by an open-source image model (CLIP) running free on the crawler; results are cached in `data/state/image_checks.json`.
- **Confidence on every card:** *Confirmed* (brand store), *Reported* (2+ independent good sources), *Spotted by you*, *Single source*.
- **Source quality** (`crawler/config/sources.json`): trusted media, normal, *low* (content farms such as the Disway network: they can't make a card on their own) and blocked. Watch sites (Hypebeast, Kompas, Popbela, GNFI, Bandwagon, MerahPutih, Whiteboard Journal, IDN Times) are searched directly every crawl.
- **Share to Pakai Jalan:** share an Instagram / TikTok / Shopee / web post to the app → pick brand, type (release / rumor / promo / event) and model → it goes into the Suggestions batch and becomes a *Spotted* card on the next crawl; the crawler then looks for store/news confirmation.

- **Headlines** show only brand + shoe model, with one tag: **[RELEASED]**, **[RUMOR]** or **[PROMO]** (a discount or sale seen on the store or in news within 14 days). The tags are also permanent filter chips in Search and the Radar's filter row.
- **Sort:** *Hot Stuff* (most talked about + searched: articles, publishers, Google searches, recency) or *Newest* (release date, newest first). Release date = first publication on the brand's official store; otherwise a date stated in an article; otherwise the first article that covered it.
- **10 cards per page** with page buttons at the bottom; changing page jumps to the top, and a ↑ button returns to the top any time.
- **Other Local:** up to 100 cards (10 pages) from verified Indonesian-owned brands outside the Top 100, ranked by searches + newest (switch to *Newest* with the sort chip). Trending brands added: Andre Anthony, Jovem, Parabellum, Mandy's Shoes, Suedehead, Seba, Chiel, Sage Footwear, Thunderbear, Bavito, FIN'S, Footstep.
- **Sizes:** store size options → the brand's official size guide page → the [size sheet](https://docs.google.com/spreadsheets/d/18VwMefztb-ivmOWuZuhRwqembI1Qkf1GwLluy23LA3g/edit) → sizes suggested in the app. The card says where a fallback size came from.
- **No AI services:** the crawler uses no Gemini or other paid API. Everything runs on free GitHub Actions.

## Suggestions (price, links, sizes, photos, references, sources, logos, spotted posts)

Everything you add goes into one outbox and one GitHub issue per batch. Lines the import workflow understands:

```
card: <card id> | price: Rp 499.000            card: <card id> | link: https://…
card: <card id> | sizes: 39-44                  card: <card id> | photos: https://…, drive:<id>
card: <card id> | hide photos                   card: <card id> | block: https://… (wrong photo)
card: <card id> | reference: https://…          (another article/post about this shoe)
brand: <brand id> | website: https://…          brand: <brand id> | sizes: 38-45
brand: <brand id> | source: https://…           (store collection / feed / sitemap → crawled; Instagram/TikTok/Shopee → profile link)
brand: <brand id> | logo: https://… or Drive link
source: <domain> | trusted | normal | low | blocked
site: <domain> | watch                          (search this site every crawl)
spot: <brand id> | release|rumor|promo|event | <model or event> | <post link> | photo: <link> | note: <text>
```

Open a card → **Suggest info** (price, official product link, sizes, the brand's website or size range) or **Fix photos**. Each change shows on your phone right away and goes into **Radar → ⋮ → Suggestions**. Collect as many as you like, then tap **Send all**: one prefilled GitHub issue (`suggest: N updates`) opens, you tap **Submit**, and the import workflow writes everything into `crawler/config/manual_overrides.json` in **one commit**, updates the feed and closes the issue quietly (no bot comment). Only issues opened by the repo owner are applied. A very long outbox is split into parts.

## In-app updates

**Radar → ⋮ → Check new version.** Every app build on `main` is published as the latest GitHub Release (`build-<number>`). The app downloads that APK and opens Android's installer. The first time, Android asks you to allow *Install unknown apps* for Pakai Jalan. A dot on the ⋮ menu means a newer version exists. Your watchlist and suggestions stay.

## Download the APK

Easiest: on the phone open **https://github.com/anggada-pujakarya/pakai-jalan/releases/latest**, tap `pakai-jalan-debug.apk`, then open it (allow *Install unknown apps* for your browser once). After that, use **Check new version** inside the app.

Or: **Actions → Build APK** → latest green run → **Artifacts** → **pakai-jalan-debug-apk** (a zip containing the APK).

Every CI debug build is signed with the same committed debug key (`android/app/debug-shared.keystore`), so each new APK installs over the old one and your watchlist survives.

**Release builds:** push a tag such as `git tag v1.0.0 && git push origin v1.0.0`. The workflow attaches the APK to a GitHub Release. To also get a signed `assembleRelease`, add these repository secrets: `SIGNING_KEYSTORE_BASE64` (output of `base64 -w0 release.jks`), `SIGNING_STORE_PASSWORD`, `SIGNING_KEY_ALIAS` and `SIGNING_KEY_PASSWORD`.

## Trigger a crawl manually

**Actions → Crawl footwear feeds → Run workflow** (optionally set the time budget in minutes). The job:

1. runs the unit tests,
2. crawls brand sites in parallel (Shopify `products.json`, WooCommerce Store API, WordPress posts, Atom/RSS, sitemaps + JSON-LD/OpenGraph), using a 6-worker cap, a 1–2 s delay per domain and robots.txt,
3. queries Google News RSS in OR-batched brand queries, plus discovery queries for brands outside the Top 100,
4. resolves Google News links with `googlenewsdecoder`, with a built-in batched fallback, caching every decoded URL between runs,
5. extracts 2–3 shoe images, dates, materials, sizes and price from each article (nothing is invented: unknown means `[]` / `null`),
6. verifies ownership, clusters articles about the same model, scores each cluster and writes `data/*.json`,
7. runs `crawler/validate.py`, which checks the schema, the **max 3 most-recent / max 5 most-anticipated** caps and that **no blocklisted brand** appears, then commits the data.

A crawl also runs automatically when you push changes under `crawler/`, such as a new brand.

**Daily limit:** scheduled crawls stop after 12 per day (counted per Jakarta calendar day in `data/meta.json` → `crawl_count_today`). Manual runs from the Actions tab always go through. Change `DAILY_CRAWL_LIMIT` in `crawler/main.py` and the limiter step in the workflow to adjust it.

### Scoring (0–100)

| Component | Weight | How |
|---|---|---|
| Article count | 35 | `min(unique publishers / 8, 1) × 35` |
| Share of voice | 30 | distinct outlets, plus brand-site confirmation, plus 7-day vs 30-day mention velocity |
| Searchability | 20 | Google Suggest autocomplete match (60%) + exact-model headline density (40%) |
| Recency | 15 | 0–14 days → 1.0, 15–30 → 0.7, 31–60 → 0.4, 61+ → 0.15 (upcoming drops → 1.0) |

## Review `pending_review.json` and add brands

The verifier has three stages: (1) hard blocklist reject, (2) Top 100 or verified-watchlist match, (3) an unknown brand is auto-admitted only when the article itself states Indonesian founding/ownership (e.g. *"brand lokal asal Bandung"*) and gives no foreign-origin signal. Everything else goes to **`data/pending_review.json`** and is never shown in the app.

To approve a quarantined brand after checking that it really is Indonesian-owned, add it to `crawler/config/brands_verified_extra.json`:

```json
{
  "id": "new-brand",
  "name": "New Brand",
  "category": "Sneakers & Running",
  "city": "Bandung",
  "status": "active",
  "platform_hint": "news_only",
  "official_url": null,
  "crawl_endpoints": [],
  "social_handles": ["@newbrand"],
  "alias_keywords": ["New Brand", "Sepatu New Brand"],
  "rss_locale": "id"
}
```

Use `platform_hint: "shopify"` with `"crawl_endpoints": ["https://shop.example/products.json?limit=15"]` when the brand has a store. Foreign, foreign-owned, bankrupt or unverified brands go in `crawler/config/blocklist.json`. Commit the change and a crawl starts automatically.

## Manual logos and photo fixes

- **Logos:** drop a square image named after the brand into the shared Drive folder. Every 3 hours the import workflow scans the folder, matches file names to Top 100 brands and replaces the logo when a new file appears (a newer file for the same brand wins). `crawler/config/brand_logos.json` maps brand ids to Google Drive files (shared *Anyone with the link*). The **Import manual assets** workflow downloads them, flattens them onto white, makes them square (512 px) and stores them in `data/logos/`. Manual logos always win over crawled ones. Crawled logos are also copied there as square white PNGs, so every logo looks consistent.
- **Wrong photos, from the app:** open the card → **Fix photos**. Remove wrong photos and paste the right image link (in Chrome: long-press the photo → *Copy image address*) or a Google Drive share link. **Save on this phone only** applies instantly on your phone; **Save & add to Suggestions** also queues it for the next batch (see *Suggestions*).
- **Wrong photos or names, by hand:** add the card's ID (shown at the bottom of its detail screen, tap to copy) to `crawler/config/manual_overrides.json`:

```json
"items": {
  "ardiles-x-2timestoo-2026": { "images": ["https://example.com/right-photo.jpg", "drive:<file id>"] },
  "some-card-id": { "hide_images": true },
  "another-card-id": { "hidden": true, "model_name": "Correct Name" }
},
"blocked_images": ["https://exact/url/of/a/wrong/photo.jpg"]
```

Committing that file runs the import workflow, which patches the live feed within a couple of minutes. Overrides are re-applied on every crawl.

## Galaxy Z Fold8 layout

| Screen / posture | Layout |
|---|---|
| Cover screen, 5.5" 10:16 (compact width) | bottom navigation, one card column, full-screen detail |
| Inner screen, 7.6" 4:3, rotated to portrait (medium) | navigation rail, 2-column grid, detail with gallery beside specs |
| Inner screen, natural landscape (expanded) | rail + **list / detail split exactly at the hinge** (Jetpack WindowManager) |
| Book posture (half-opened, vertical hinge) | list / detail split at the hinge |
| Tabletop posture (half-opened, horizontal hinge) | detail gallery above the fold, specs below |

The activity handles fold/unfold, rotation and multi-window resizing without restarting, and the UI draws edge to edge.

## Where the app gets data (private vs public repo)

The app downloads `feed.json`, `other_local.json`, `brands_index.json` and `meta.json` from `BuildConfig.FEED_BASE_URL`, which defaults to `https://raw.githubusercontent.com/anggada-pujakarya/pakai-jalan/main/data/`.

- **Private repo:** `raw.githubusercontent.com` refuses anonymous requests, so the app can't sync live. It still works from the snapshot bundled in each APK (CI copies the latest `data/*.json` into the app's assets at build time) and tells you the live feed is unreachable.
- **Option A: make the repo public.** Live sync works with no other setup, and standard GitHub-hosted runners are free and unlimited for public repos. No secrets are stored in this repo.
- **Option B: keep the code private and publish only the data.** Create a public repo (e.g. `pakai-jalan-data`) and a fine-grained token with *Contents: read & write* on that repo only. Then set the repository variable `DATA_REPO=anggada-pujakarya/pakai-jalan-data`, the secret `DATA_REPO_TOKEN`, and the variable `FEED_BASE_URL=https://raw.githubusercontent.com/anggada-pujakarya/pakai-jalan-data/main/data/`. Finally, run **Build APK** once so the app points at it.

## Local development

```bash
pip install -r crawler/requirements.txt
python -m pytest crawler/tests -q          # crawler unit tests
python crawler/main.py --max-minutes 10    # full crawl → data/*.json
python crawler/main.py --brands kanky,brodo --no-write -v   # debug a few brands
python crawler/validate.py                 # same gate CI uses
python crawler/main.py --sync-assets       # also refresh android/app/src/main/assets/data
```

Android: open `android/` in Android Studio (JDK 17) or run `./gradlew :app:testDebugUnitTest :app:assembleDebug`. To point a local build at another feed, use `-PfeedBaseUrl=https://…/data/`.

## Notes and corrections to the original brief

- `official_url` in the brief's JSON example was markdown-mangled (`[https://…](https://…)`). The feed emits plain URLs.
- The metrics object keeps `hot_score` (the composite score) and adds a breakdown (`article_count_score`, `recency_factor`, `mentions_7d/30d`, `brand_site_confirmed`) for the detail screen.
- The image filter in `keywords.json` is applied per URL token, so `ads` no longer rejects every `/wp-content/uploads/` image and `icon` no longer rejects `silicone`. Keyword, material and size patterns match whole words only, so `cap` doesn't hit *capung*, `eva` doesn't hit *evaluasi*, and `eu` only matches as a standalone size prefix.
- *Santalum* (in the brief's #101+ list but missing from the attached JSON) was added to `brands_verified_extra.json` as a Jakarta brand.
- Crawl caches (decoded URLs, extracted articles) persist between runs via `actions/cache` instead of being committed, which keeps the repo small. `discovered_at` and the earliest `rumor_date` carry over from the previous `feed.json`.
- **Other Local** was widened from the brief's 3 + 5 cards to a single list of up to 100 (at most 8 cards per brand, kept for up to 60 days). The old `most_recent` / `most_anticipated` sections are still written for older app versions.
- Every decoded Google News link must belong to the RSS item's publisher, and an article whose page title doesn't match the headline is used for its RSS fields only. This guards against attaching one article's images or sources to another headline.
- Listicles ("7 Rekomendasi Sepatu …") are skipped, because they are roundups rather than single releases. Headline words only become a model name when they look like one (codes such as *R26* or *SS27*, collabs such as *Ardiles x Speedy Weedy*, or proper nouns the article repeats). Otherwise the card uses the headline itself.

## GitHub Actions usage

A crawl takes about 4–7 minutes and an APK build about 3–4 minutes. Twelve crawls a day would be about 1,500–2,500 minutes a month, more than the 2,000 free minutes a private repo gets. The repo is **public**, so standard runners are free and unlimited. If you ever make it private again, set the cron back to `'0 */8 * * *'` (3 a day).

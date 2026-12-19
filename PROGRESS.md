# Progress log

The coding agent's log: what's done, what's next, blockers, and decisions with reasons. Newest first.

## After M6: demo video, live OnePlus recording and the short write-up (20 Dec 2026)

**Done**
- Demo video uploaded: <https://youtu.be/O0o8VJi_d9c>. Linked from the README and the write-up.
- A live guided recording for the video: Asha's new OnePlus Nord CE 2 Lite order (ORD-1013, `seed.py --imports`). Phone, charger and cable observed; the SIM tool, left out on purpose, not observed, so the claim was supported; product matched; evidence weak (label unreadable, one upload gap); agent output accepted; manifest locked in S3 and the Verify page matches it. Added to the write-up's results (now 9 recordings).
- Short write-up for the submission: `docs/writeup-short.html`, printed to `docs/ParcelProof-writeup.pdf` (2 A4 pages) with `make writeup-pdf` (headless Chrome).
- The write-up's problem section cites the 19,815 "items or accessories missing" figure shown in the video (Clickpost's breakdown of the helpline data).
- Demo script rewritten to the video as recorded.

**Next**
- Submit. Afterwards, deactivate and delete the S3 upload key in IAM.

## After M6: submission docs (19 Dec 2026)

**Done**
- Write-up checked against the submission list: "Who uses it this winter" with both heater results, a new Impact section, the first limitation now says camera evidence can't prove fraud or non-delivery, and section 12 lists the AI tools, outside models (with licences) and footage credits.
- Results: the "[fill in]" golden-set table is gone. The write-up now says plainly that the 20-recording golden set wasn't recorded, keeps the threshold at 0.30, and lists all 8 recordings checked with the real models (two more live app recordings and the heaters added).
- README: a configuration table (`.env` settings, where secrets live, lock files) and a credits section.
- Demo script rewritten to the 7-part, 2:50 timeline, using cases already analysed (no GPU needed): live phone-accessory case, Usha and Mill heaters, the trace panel, the Verify page's S3 row and the S3 console's lock.

**Next**
- Record and upload the video; put its link in the README and write-up.

## After M6: a locked copy of each signed manifest in Amazon S3 (19 Dec 2026)

**Done**
- `core/cloud_archive.py`: after signing, the worker uploads `manifest.json` and `manifest.sig` to an S3 bucket with Object Lock (compliance mode, 30 days, SHA-256 checksum) and records the key and version in a write-once `cloud_archive` table, plus a `report_archived` audit entry. Off without `PP_S3_BUCKET`; a failure is audited (`report_archive_failed`) and never blocks the case.
- `GET /api/verify/{id}` compares the local manifest with the checksum S3 holds for the archived version; the Verify page shows "Matches the copy locked in Amazon S3" (or a failure, or "couldn't reach").
- `make archive` (`scripts/archive_reports.py`) locks cases signed before the bucket existed and prints each check.
- Tests: fake S3 client (`tests/fake_s3.py`); upload arguments, idempotence, write-once record, match, mismatch, unreachable, worker success and failure, Verify response, back-fill; web helper `lib/archive.ts`. 210 pytest, 28 web.

**Decisions**
- Only the manifest and signature leave the Mac: they pin every evidence file's hash without sending video or names (ADR-012).
- Compliance rather than governance mode, so the AWS account's root user can't remove a copy either. The upload key can put, get and list in that one bucket, nothing else.

**Next**
- Done the same evening: a bucket in ap-south-1 with Object Lock, an IAM user limited to it, and all 10 existing signed cases locked (`make archive`; each copy matches, compliance lock to 18 Jan 2027). README and write-up name S3. The bucket name, which includes the account ID in one variant, stays out of the audit log and the repo.

## After M6: trace panel fixes and winter screenshots (19 Dec 2026)

**Done**
- The reviewer's trace panel checked the whole audit log, so five entries forked on 18 Dec (two requests at once, before the atomic append in ae9397e) showed "Audit chain broken" on every case. `db.audit_chain_status` now follows the chain from the newest entry back to genesis and reports per case; all seven test cases are intact, and the panel says how many entries elsewhere are off the chain. An edit anywhere on the chain still fails every case. Tests: fork, a case's own entry off the chain, tampering, empty log.
- Phone layout: tool calls stack on small screens and nothing runs past the card; repeated audit lines collapse into one with a count (`lib/audit.ts`, tested); people show by name instead of user ID.
- README images of the heater report, heater review and trace panel retaken in the winter theme. Write-up limitations mention the five off-chain entries.

**Decisions**
- The forked entries stay: the log is append-only, and rewriting it would defeat its purpose.

## After M6: the pages on Vercel (19 Dec 2026)

**Done**
- `apps/web` deployed to Vercel (project `parcelproof`, production). Its `/api` rewrite points at the Mac's HTTPS link through `PP_API_ORIGIN`, so the database, evidence, signing key and model calls stay on the Mac. Steps in `docs/development.md`; `apps/web/.vercelignore` keeps the local build, tests and env files out of the upload.
- Checked on the live site: pages load; the demo password is refused and the demo buttons are hidden; an account's own password signs in and lists its orders; the camera opens on the capture page; the Verify page loads; no page errors.

**Decisions**
- Pages only, not a full move: moving the database, evidence and worker off the Mac would undo ADR-001 to ADR-004 and ADR-007, and was too much work before the deadline. The site works only while the Mac, the app and the tunnel run, and needs a redeploy when the tunnel's address changes.

## After M6: two heater unboxings from YouTube, imported for the demo (18 Dec 2026)

**Done**
- Test catalog (`seed.py --imports`): Usha 2 Rod Quartz Room Heater (ORD-1011) and Mill Instant 2000 W (ORD-1012). Both videos imported as labelled test cases: Usha with the claim "instruction manual missing" (the video shows it, so the expected outcome is contradicted), Mill with "all good". Each claim note says it's imported YouTube footage, not a live capture.
- Only the steps the videos contain are marked (label, sealed box, opening, unpacking). They have no flat-lay or empty-box shot, so an item can come out seen or can't tell, never not seen.

**Decisions**
- The user chose to show these in the demo video with on-screen credit to each channel and an "imported, not a live capture" label, knowing a copyright claim could block or mute the video.
- No model numbers invented: both listings have none.

**Next**: analysis waits for the Colab model host.

## After M6: an HTTPS link for any phone (18 Dec 2026)

**Done**
- A Cloudflare quick tunnel gives the running app a public HTTPS link, so the camera works on iPhone Safari as well as Android Chrome, with no Chrome flag. Steps in `docs/development.md`.
- On the public link the shared demo password is refused and the login page hides the demo buttons; each account has its own password (`scripts/set_public_passwords.py`, hashes and a private note in `~/.parcelproof`). This machine and the home network keep the demo password.

**Decisions**
- Not a Vercel deploy: Vercel can host the pages, but the database, recordings, worker and signing key live on the Mac (ADR-001 to ADR-004, ADR-007). A tunnel keeps all of that on the Mac.
- A request counts as public when it carries Cloudflare's headers (a visitor can't remove them) or its host isn't this machine or a private address. It fails closed: an unknown host is public, and with no password file there is no public sign-in.

**Checked**: 24 new tests (which requests are public, sign-in through the tunnel, the password script); 192 pytest; web tests 20/20; through the real link: demo password 401, own password 200, no demo buttons, HTTPS secure context, the camera opens; the home link still shows the demo buttons.

## After M6: phone header fix and normal-look polish (18 Dec 2026)

**Done**
- The top bar showed "P…" instead of the logo: its row was capped at 448 px, so the switch label and full name pushed the logo out. The row now uses the full width; the logo never shrinks and the user's name gives way first (first name only on phones).
- On phones the switch is a compact toggle with a snowflake in the knob (still named "Winter theme" for screen readers); from tablet width up it shows "Winter theme" in full.
- New font: Plus Jakarta Sans. Bolder titles, card headings and buttons; softer card shadows; the corner wave shows on wider screens only.
- Phone fixes: status badges stay on one line, the report's box picture is smaller so the result lines have room, and the Verify page stacks each label above its value so timestamps don't break.

**Checked**: logo whole and no sideways scroll at 320 to 1280 px in both looks; the 13 theme checks again; web unit tests 18/18; `next build`; 168 pytest. README screenshots retaken.

## After M6: winter theme and a new normal look (18 Dec 2026)

**Done**
- A **Winter theme** switch (top bar on every page, plus login and Verify). Off: the normal look, navy top bar, orange buttons and card icons. On: night sky, stars, snowfall, mountains with pines and a lit cabin, fairy lights along the top, frosted cards with snow caps, glowing blue buttons. Both follow the user's mockups.
- The choice is remembered on the device (`localStorage` "pp-theme") and applied by a small head script before the first paint, so a saved winter choice never flashes the normal look. Blocked storage still lets the switch work for the visit. Logic and script tested in `lib/theme.test.mjs`.
- Colours are theme values in `globals.css`, swapped under `data-theme="winter"`; a `winter:` variant covers tinted surfaces. Recording stays a plain camera view (it covers all decoration), and snow and lights stand still when the phone asks for reduced motion.

**Decisions**
- No Amazon logo marks (the smile arrow and swoosh in the normal-look mockup): plain open-box drawings instead, so the app never looks like an official Amazon product.
- Normal look: orange is the brand and the "footage backs your claim" colour, so "the footage shows something different" uses rose; winter uses green and amber.
- The mockup's Orders / Reports / Help links aren't added: those pages don't exist.

**Checked**: web unit tests 18/18, tsc and eslint clean, `next build`, capture e2e on a throwaway database, browser checks (switch, reload without flash, blocked storage, reduced motion, decoration never takes taps, camera covers it), 168 pytest.

## After M6: a friendlier interface and a clean README (18 Dec 2026)

**Done**
- Report page answers first: one card says what the footage shows about the claim ("The footage backs your claim", "backs part of", "shows something different", "can't confirm"; for an all-good claim, "Everything you expected was seen"), with Send to seller right below it. Bigger item photos open full screen. Evidence quality, product check, flat-lay photos and the signature sit in a folded Details section. The wording comes from `lib/verdict.ts`, tested with Node's built-in runner (`npm test` in `apps/web`).
- Orders show the next step ("Record unboxing" or "View report"). The order page and the start screen show the six steps as icons.
- Recording screen: bigger step text, a "Next: …" preview, and a centre ring that fills while the phone is held still, then ticks when the photo is taken. Recordings made on 18 Dec had no photos because the phone wasn't held still long enough; the old cue was a small bar.
- Reviewer page: a one-line summary (claim, evidence strength, integrity) above the evidence.
- Agent prompt: tips no longer ask the customer to submit a claim that is already locked (a real output did).
- README rewritten around the problem and how each risk is addressed; the command reference moved to `docs/development.md`.

**Fixed**
- The audit log could fork when two requests wrote at the same moment: `audit()` read the last hash and inserted in two separate autocommit steps. Seen on the test-imports database (rows 222 and 223, written 1 ms apart), whose history stays marked broken because the log is append-only. It now takes the write lock first. The demo database's chain is intact.
- `make e2e` passes the fake-camera file as an absolute path: Chrome 159 ignores a relative path and reports no camera.

**Checks:** 168 pytest, 9 web unit tests, tsc and eslint clean, `next build` passes, `make e2e` passes in Chrome.

## After M6: importing test videos (18 Dec 2026)

**Done**
- `scripts/import_video.py`: brings a video recorded outside the app into a case.
  - It re-encodes the video the way the phone's recorder writes it: fragmented MP4, an init chunk, then one fragment every 2 s.
  - It writes the ledger, the step marks from the given times, a label still and three flat-lay stills from the full-resolution source, the claim (checked against the order's items) and the job.
  - Server times are the import time, so the pace check fails: imports are never passed off as live captures. The audit log records `session_imported` with the source file's name, SHA-256 and creation time.
- `seed.py --imports` adds three real products from the team's own test unboxings for a separate test customer: OnePlus Nord CE 2 Lite 5G (CPH2381), Bosch GSB 450 and a blackhead remover. The demo seed is unchanged.
- The user's three iPhone recordings are imported into `data/imports` (git-ignored, 70 MB) with an "all good" claim. Their truth labels are in `data/imports/labels.csv`, covering only the items each video clearly shows. With stub models every stage runs: files ok, full step coverage, 40 frames and 4 stills each, pace failed (as it should), no ParcelProof label to bind.
- Tests: 164 pytest. New tests: an import splits into 2 s chunks that rejoin into the video, steps, stills, claim and audit are recorded, the pace check fails, claim items must be on the order, and unknown steps are refused.

**Checked with the real models** (Colab L4, 18 Dec)
- On the 8 items the three imports clearly show: 6 observed, 2 inconclusive, 0 wrong, at box thresholds 0.25–0.35 (0.40 drops two more to inconclusive). Items never shown: not observed.
- Main-product check (the real check pending since M5): match on all three. The model read "OnePlus Nord CE 2 Lite 5G" off the box and "BOSCH" on the drill.
- The worker signed all three, and the Strands agent's explanations were accepted on the first try (21–27 s). The earlier phone case is unchanged (4 of 4 absent items not observed).

**Found and fixed: product photos on the packaging.**
- *The problem.* The verifier confirmed the photo printed on the blackhead remover's box, and the drill on the Bosch box, as the real items. A missing item pictured on its box would have looked observed, and an honest "missing" claim contradicted.
- *What didn't work.* A prompt rule ("a picture of the item is not the item", prompt `v3-real-object`, kept) did not change those answers. Sending the whole photo with the crop outlined caught the drill but not the near-photographic blackhead remover art (tested on 8 crops; not adopted).
- *What did work.* The flat-lay check said "no" on photos showing only the box art, and "yes" with the real items there.
- *The fix.* New rule in `decide.py`: a confirmed box that the flat-lay check contradicts is `inconclusive` (`flatlay_disagrees`), never `observed`. AGENTS.md section 6 is updated. None of today's real results changed.

## M6: hardening, docs, submission prep (18 Dec 2026)

**Done**
- Security pass, written up as a checklist in `docs/security.md`. All 16 data routes take a token and ask Cedar (checked by walking the routers); login, health, `/me` (own profile), Verify (public by design) and media (capability token) are the exceptions, each for a stated reason.
- No uvicorn access log: media links carry their token in the path.
- Login throttle: 5 failed logins per email in 5 minutes gives 429; unknown emails cost the same scrypt check, so timing doesn't reveal accounts.
- Retention (`core/retention.py`, `scripts/cleanup.py`, `make cleanup [APPLY=1]`): cases older than 30 days and sessions left open over 24 hours, files and rows, each deletion audited; dry run by default. On the real data today it finds nothing to delete.
- Dependency audits: `pip-audit` (348 packages) and `npm audit`, both clean.
- Colab notebook clones this repo.
- Docs: `docs/writeup.md` (the section 14 outline; golden-set numbers left to fill), `docs/demo-script.md` (shot list, cases to record first, where AWS shows), README status and features.
- Tests: 161 pytest (new: login throttle, retention dry run and apply with the audit chain still intact).

**Fixed in the brief**
- The opening statistic: 91,248 is Amazon's complaint count, but 79,818 (non-delivery) is the figure across all platforms, not Amazon's (Lok Sabha reply via Inc42, 13 Aug 2026). AGENTS.md section 14, the write-up and the demo script now say so.

**Needs the user**
- Start the model host when convenient for a 10-minute real check of the main-product check.
- Print the labels, record the 20-session golden set, fill `tests/golden/labels.csv`, run `make golden`, and paste the tables into the write-up.
- Record cases A and B for the video (see `docs/demo-script.md`), record the video, upload it, add the link to the write-up and README, and submit before 22:00 IST on 20 Dec.
- Stop the Colab runtime after each session.

## M5: P1 features (18 Dec 2026)

**Done**
- Main-product check (`pipeline/verify.py` `run_product_check`, `decide.decide_main_product`): one verifier call on the clearest view of the main item (its confirmed crop, else the flat-lay still) asks whether it is the listed product (title and model number), naming what it sees and copying any printed text first. Tesseract reads the same image. *Mismatch* needs both a reasoned "no" and the listed model number missing from the text read (OCR misreads like O/0 tolerated); a "no" contradicted by the model number on the box is *inconclusive*. A "wrong" claim on the main item is supported on mismatch, contradicted on match, unverified otherwise; wrong claims on other items stay with the reviewer. The result is in `report.json` (`main_product`), on both case pages, in the agent's `get_case` and in the template brief. Answers are cached like crop checks. `PIPELINE_VERSION` 0.3.0.
- Reviewer Q&A with the evidence assistant and the customer's 30-day case count (with M4).
- QR seal labels: `GET /api/orders/{id}/seal` (Cedar `PrintSeal`), `GET /api/review/orders`, the `/review/orders` page; label drawing shared with `scripts/make_labels.py` (`core/labels.py`).
- `make e2e-review CASE=… [WHO=ravi]` runs `e2e/review-flow.mjs` (read-only by default).
- Tests: 159 pytest (21 new: every branch of the product rule, claim scoping to the main item, prompt parsing, model-number matching, a wrong-product claim supported, contradicted and left unverified through the pipeline, the signed report carrying the check; seal PNG decodes and verifies, customers refused).

**Not done (P1, left out on purpose)**
- Seller packing capture and the follow-up clip: each needs a new capture mode end to end, and neither is in the demo script. The agent already suggests optional clips; the reviewer judges from the footage.

**Needs the user**
- A 10-minute real check of the product check on Colab when convenient (I'll ask): start the model host and paste the new URL and token.

## M4: evidence assistant, reviewer, notifications (17 Dec 2026)

**Done**
- Strands agent (`agent/`): `OllamaModel` on the model host's `/api/chat` passthrough (bearer header, qwen3-vl:8b-instruct, temperature 0.2, 6 tool calls, 60 s per model call), typed output through `structured_output_model`. Six tools over an in-memory snapshot of the signed report (`get_case`, `get_item_evidence`, `get_coverage`, `get_integrity`, `draft_seller_notice`, `suggest_followup_capture`). Each call asks Cedar as `Agent::"evidence-assistant"` first, counts against the limit, must name this case, and is recorded. Before each run the agent's forbidden actions (Decide, SendNotice, SetItemStatus) are asked too, so the trace and the audit log show `agent-never-decides` at work.
- Guard (`agent/guard.py`): cited statuses must equal the report's; blocked words in the summary, suggestions or notice trigger one regeneration and then the template; reviewer bullets must name an item, step or integrity fact, must not put a wrong status word next to an item, and may only give frame times that the evidence lists. "Footage confirms" becomes "footage shows" and "is missing" becomes "was not seen" in the customer summary. Short briefs are topped up with template bullets.
- Templates (`agent/templates.py`) write the same four fields from the signed report alone; they are used when `AGENT=template`, the host is down, the run times out or the guard rejects the output. The agent never blocks a case.
- Worker: after signing, runs the agent once (stored in `agent_runs` with prompt hash, tool trace, accepted or fallback and why; Cedar decisions to the audit log), then marks the case ready and notifies the customer.
- API: `GET /api/media/{token}` (5-minute HMAC URLs for annotated stills and playback, Range for seeking), `POST /api/cases/{id}/send` (customer; the only way a notice reaches the seller; edits allowed), `GET /api/review/cases`, `POST /api/cases/{id}/decision` (reviewer, required reason, locked by the DB trigger, customer notified), `GET /api/cases/{id}/trace`, `POST /api/cases/{id}/ask` (P1 reviewer Q&A, same tools and guard), `GET /api/notifications` and `POST /api/notifications/read`. `GET /api/cases/{id}` cuts the case by Cedar: reviewers get risk signals, the brief, step marks and the customer's 30-day case count (P1); customers get the summary and suggestions only.
- Cedar: `ListNotifications` action and the `own-notifications` policy (13 policies).
- Web: customer report with the summary, annotated thumbnails and flat-lay stills, the editable notice and **Send to seller**, and the seller's decision. Reviewer queue (`/review`) and case page (`/review/cases/[id]`): video with step and evidence markers, stills, items with every verifier answer, integrity and reviewer-only signals, the brief, decision form, Q&A and the Access and agent trace panel. Notification bell on every page.
- Scripts: `explain_case.py` (rerun the assistant, print the trace), `e2e/review-flow.mjs`. `dev.sh` sets `PP_PUBLIC_URL` to the LAN address so verify links in notices open on the phone.
- Tests: 136 pytest (24 new: guard rules including the two failures seen with the real model, tools and Cedar decisions, call limit and wrong case, accepted output, blocked word regenerated once, status mismatch and errors falling back, `agent_runs` and audit rows, customer and reviewer cuts of a case, media tokens with Range, send, decision lock, notifications, trace, Q&A permissions).

**Checked with the real agent** (qwen3-vl:8b-instruct on the Colab L4): the phone case explained in 13–22 s with 4–5 tool calls, all allowed by `agent-read-and-draft`; the three permission checks denied by `agent-never-decides` (and `statuses-come-from-code`). Two real failures shaped the guard: a bullet said "SIM ejector tool: inconclusive" for a not-observed item (its cited statuses were right), and bullets carried made-up times ("0:00:00–0:00:15"). Both are now caught. One run of four fell back to the template after a model error and was shown as such in the trace. In Chrome, `e2e/review-flow.mjs` passed on a test case: summary and draft, Send, the case in the reviewer's queue with the notice, brief, items, integrity and the trace with the denials, the decision, and the customer seeing it.

**Decisions**
- *The agent reads a snapshot, not the database.* SQLite connections can't cross threads, Strands may run tools in parallel, and the agent should only ever see what was signed.
- *Customers never get the reviewer brief or risk signals*, decided by the same Cedar action (`ViewRiskSignals`) that hides them in the report.
- *Media links are capability URLs* minted only after Cedar allows `ViewCase`, good for one file for 5 minutes, so `<img>` and `<video>` work without the bearer token. The reviewer page fetches fresh links if the video errors after expiry.
- *Nothing reaches the seller without the customer's tap*, and a decision can't change once saved (DB trigger), shown as "locked".

**Next (M5, P1)**
- QR seal image for orders (`GET /api/orders/{id}/seal`), packing capture if time allows, follow-up clip, Playwright smoke for the review flow in `make`.

**Needs the user**
- Nothing new for M4. Still open: print the labels and record the golden set, then fill in `tests/golden/labels.csv`.

## M3: verifier, rules, signed report, Verify page (17 Dec 2026)

**Done**
- Verifier (`pipeline/verify.py`, `pipeline/prompts.py`, `ModelHostVerifier`): qwen3-vl on the model host checks each item's top 3 crops (flat-lay still first, then flat-lay, empty-box and unpack frames, highest score first), padded 15% and scaled to 256–768 px, plus one call on the sharpest flat-lay still for the whole expected list. JSON-schema output, temperature 0; anything invalid becomes `unsure`. Answers are cached per crop, item, model and prompt version.
- `decide.py`: pure rules for item status (observed, partial, not_observed, inconclusive), claim outcomes (supported, contradicted, unverified, plus a gentle note when "all good" but an item wasn't seen) and evidence strength (strong, moderate, weak). Every branch returns a reason code that the report explains in plain words.
- Parcel binding (`pipeline/binding.py`): the QR seal (`PP1|order|nonce|HMAC`) first, then Tesseract on the label frames, tolerant of O/0, I/1, S/5 and B/8 misreads. Other QR codes on product boxes are ignored. `make labels` prints mock labels with the order ID and the seal; both read back from a phone-sized image.
- Report and signature (`pipeline/report.py`, `pipeline/sign.py`): `report.json` (Pydantic `Report`), `manifest.json` (every chunk, original, chain head, claim hash, report hash; canonical JSON) and `manifest.sig` (ECDSA P-256, raw r‖s), written to a temporary folder and renamed into `evidence/cases/{id}/` in one step, read-only, then locked by the DB trigger. A crash between writing and recording is recovered by checking and adopting the files. A signed case is never analysed again.
- Annotated stills: green for confirmed boxes, red ("not SIM ejector tool") for boxes the verifier rejected, amber when unsure.
- API: `GET /api/verify/{case_id}` (public: signed bytes plus the server's re-hash of every listed file); `GET /api/cases/{id}` now includes the report, with reviewer-only risk signals removed for customers (Cedar `ViewRiskSignals`).
- Web: public Verify page (`/verify/[caseId]`) checks the signature in the browser with WebCrypto against the public key committed in `keys/`, not the one the server sends, then the report hash and the server re-hash, and names any file that changed. The case page shows evidence quality, claim outcomes and per-item results with a link to Verify.
- Scripts: `golden_run.py` (confusion tables and threshold sweeps; writes to `data/derived/golden/`, never over a signed case), `verify_case.py`, `tamper_test.py` (reversible one-byte flip for the demo), `make_labels.py`; `run_local` analyses without signing unless `--sign`. Make targets: `verify`, `tamper`, `golden`, `labels`, `e2e-verify`.
- Tests: 112 pytest (38 new: every rules-table row, prompt parsing, crop choice and scaling, OCR misreads, binding rules, a QR seal round trip, a strong signed report with a QR-bound label, a one-byte change in the video, report or manifest caught and named, crash recovery, the public endpoint, risk signals hidden from customers). `e2e/verify-page.mjs` passes in Chrome: Verified, then "Verification failed" naming `original-0.mp4`, then Verified after restoring.

**Checked with the real models** (Colab L4): the phone case (`01MA1E3SCBMR83DR7AM6QWAQM2`, a phone-case box recorded against the accessory order) is signed. All four items not observed: no boxes for the charger, cable or earphones, the 3 "SIM ejector tool" boxes rejected ("Not a SIM ejector tool; it's a phone."), and the flat-lay check says no to all four while listing what's really on the table. The three claimed-missing items are supported. Evidence moderate: the only weakness is that no shipping label was readable. 4 verifier calls, 12.5 s. `verify_case.py`: signature ok against `keys/signing-public.pem`, 72 files re-hashed, no problems. The golden runner on this case as a one-case set: 4 of 4 absent items correct at box thresholds 0.25, 0.30 and 0.35.

**Decisions**
- *The verifier names the object before answering.* Asked "is this a SIM ejector tool?", qwen3-vl answered `unsure` about a clearly visible phone; asked to name the object first, it answered `no` ("it's a phone") and still said `yes` when asked if the same crop was a smartphone. `PROMPT_VERSION` is in the cache key and the report.
- *A rejected box doesn't block "not observed"; an `unsure` crop does.* A box the verifier rejected was the detector guessing; an `unsure` crop means the item might be there.
- *A dead tunnel makes the job wait; only model-level failures become `unsure`* (ADR-011 amended). A signed report can't be redone, so signing one full of "inconclusive" because Colab blinked would be permanent.
- *The browser trusts the repo's key, not the server's.* A server that re-signed with another key fails the first check on the Verify page.
- *Customer quality is "good" only when the evidence is strong*, with the reasons and one tip. Reviewer-only risk signals (interruptions, upload gaps, pace, contradicted claims) are left out of the customer's copy of the report.
- *Binding never treats an unknown QR code as tampering*: only `PP1|` seals count, so product-box QR codes can't make honest evidence weak.
- *PIPELINE_VERSION 0.2.0.*

**Next (M4)**
- Customer report page with annotated thumbnails (5-minute media tokens), reviewer queue and case page with decision, in-app notifications, the Strands agent with its guard and trace panel.

**Needs the user**
- Print `data/labels/labels.pdf` (or `page-1.png` … `page-3.png`) and tape a label to each parcel before recording the golden set. Without a printer, write the order ID large in capitals on paper.
- Record the golden set on 18 Dec, then fill in `tests/golden/labels.csv`.
- The GitHub repo URL, to push the commits and tags.

## M2: analysis worker (17 Dec 2026)

**Done**
- `worker/main.py`: leased jobs (15 min lease, stale leases reclaimed), 3 attempts with back-off, then the case is marked failed with an audit entry. If the model host is down, the job waits and retries every 30 s without using up an attempt; the case page says so (`waiting_for_model_host`). `python -m parcelproof.worker` (`make worker`), `make analyse CASE=… [STUB=1]` for one case.
- Seal (`pipeline/ledger.py`): every chunk re-hashed against the ledger, missing seq numbers, chain head recomputed, arrival gaps within a segment, interruptions, and the pace check (wall time ≥ media time − 5 s).
- Assemble: each segment's chunks joined into a write-once original under `evidence/`, plus one `playback.mp4` (H.264, all segments in order) under `derived/`.
- Frames: 2 fps, scored for brightness and sharpness, DCT perceptual hash to drop near-duplicates, capped per step and in total (flat-lay and empty box first, at least 2 per step). Stills are always kept.
- Coverage per step (recorded, skipped, usable frames, stills, passed and why not); `full` needs both the flat-lay and the empty box.
- Detection through the model host (`providers/modelhost_client.py`): one prompt built from the expected items' phrases, batches of 8, results cached per image and query, labels mapped back to items, thresholds, too-large boxes dropped, NMS per item. A stub detector for tests and offline runs.
- Annotated stills: flat-lay stills and each item's best frame, boxes drawn in the candidate colour (they become green or red once M3 verifies them).
- The case page shows item names instead of IDs, and says "queued" until the worker starts.
- Tests: 74 pytest (16 new: phash, frame selection, coverage, label matching, NMS, a full pipeline run on a generated two-segment capture, tamper checks for a changed byte and a deleted ledger row, and the worker's lease, retry and wait rules).

**Checked on the phone recording** (case `01MA1E3SCBMR83DR7AM6QWAQM2`, stub detector): all 70 chunks re-hash, no gaps, pace ok (wall 150.2 s vs media 150.0 s), 300 frames decoded, 40 kept plus 4 stills, coverage full. About 12 s in all, 9 s of it building `playback.mp4`.

**Decisions**
- *The blur threshold stays at 60.* The empty-box frames scored a median of 26, and looking at them showed real motion blur, so the metric was right. Instead the empty-box step now asks the user to hold still and takes one automatic still, like the label step.
- *Arrival-gap threshold raised from 6 s to 10 s.* On the phone hotspot, the label still uploaded between two video chunks and made an honest 6.3 s gap. 10 s still catches a pause in the recording, and the pace check covers the rest.
- *The case stays "analyzing" after M2.* It becomes "ready" only when M3 writes the signed report, so the customer never sees a half-finished result.

**Checked with the real model host** (Grounding DINO Base on a Colab L4, through the tunnel): the running worker picked up the three queued cases as soon as `.env` pointed at the new host, and finished each in one attempt.
- Phone case: 32 unpack, flat-lay and empty-box frames in 4 requests, 17 s. No boxes for the charger, cable or earphones (the claim says all three are missing). 10 "SIM ejector tool" boxes at 0.31–0.46 that are really the phone: Grounding DINO's known habit of matching every prompt phrase to something. They stay amber candidates; the M3 verifier is there to reject them. This case goes into the M3 tests as a known false positive.
- Fake-camera cases (a photo of cats and two TV remotes) on the hamper and accessory orders: no boxes, as expected.
- Positive check: the same photo with the heater prompt finds the remote at 0.33 with the right box; the second remote scores 0.28, just under the 0.30 threshold. The pre-event benchmark scored them 0.44 and 0.33 with a two-phrase prompt; the order's seven-phrase prompt lowers scores. The golden-set sweep (0.25–0.40) will settle the threshold.
- While the host was down, the jobs waited (`model_host_unavailable`, no attempts used) and the case page said so.
- An old API test case whose "video" was 300 KB of random bytes fails at assembly ("moov atom not found") and is marked failed after 3 attempts, as intended.

**Next (M3)**
- Verifier (qwen3-vl crop and flat-lay checks through the Ollama passthrough), `decide.py` with a test per rules-table row, `report.json`, manifest and signature, Verify page, `golden_run.py`, tamper test.

## M1: capture flow (17 Dec 2026)

**Done**
- API: login and `/me`; orders list and detail; `POST /api/sessions` (server nonce and `started_at`, capture thresholds from `config/pipeline.yaml`); chunk upload; step events; finalize; `GET /api/cases/{id}`. Cedar on every route; denials and state changes go to the audit log.
- Chunk upload: Cedar check *before* the body is read, 8 MB cap, server SHA-256 against `X-Chunk-Sha256` (422 on mismatch), write-once file, ledger row only while the session is still open (a late chunk after finalize is removed and refused), idempotent retries, 409 for the same seq with different bytes. A file left behind by a crash between write and insert is adopted on retry if its bytes match.
- Finalize: the claim is checked against the order's items, then case, job and a `claim_locked` audit entry are written in one transaction.
- Web app (`apps/web`, Next.js 16): sign-in with demo accounts, my orders, order detail, capture notice, six guided steps, claim screen, case page with polling. Types generated from the OpenAPI schema (`make types`).
- Capture (`lib/capture/`): `controller.ts` (state machine), `recorder.ts` (MP4 first, WebM fallback, one recorder per segment), `uploader.ts` (one request in flight, WebCrypto SHA-256 of the exact bytes sent, backoff retries), `hints.ts` (brightness, Laplacian sharpness, motion on a 160×120 canvas; `BarcodeDetector` for the QR hint), `steps.ts`. Stills are taken automatically once the picture is steady (1 at the label, 3 at the flat-lay) and tagged with their step. Backgrounding the tab or losing the camera ends the segment and posts `interrupted`; Continue starts a new segment. Wake lock while recording; soft warning at 2:30, hard stop at 5:00.
- Tools: `scripts/dev.sh`, `scripts/lan_url.sh`, `scripts/inspect_case.py` (`make inspect`), `e2e/capture-smoke.mjs` (`make e2e`).
- Tests: 58 pytest (10 new API tests, including checksum mismatch, seq conflict, write-once, claim lock, the late-chunk race and the ledger migration). Browser smoke test passes in Chrome 159 with a fake camera: six steps with one interruption and one skip, claim, case page.

**M1 check (browser, fake camera):** case `01MA1B07GVC0A78JH4J1BJKZ0C`: 16 chunks (13 video, 3 stills) with seq 0..15 and no gaps; every file re-hashes to its ledger value; two segments, each joining into valid H.264 (6.94 s and 16.93 s, matching the client offsets to within 70 ms); full event timeline including the interruption and the skip; locked claim and a queued job.

**M1 check (Android phone, Chrome, 17 Dec 12:52 IST): passed.** Case `01MA1E3SCBMR83DR7AM6QWAQM2`: a 2:30 guided recording, 70 chunks (66 video, 4 stills) with seq 0..69 and no gaps, 32.9 MB; every file re-hashes to its ledger value; the segment joins into valid H.264 720×1280 (149.97 s vs the client's stop offset of 150.04 s); stills tagged label 1, flat-lay 3; all six step events. A video chunk arrived about every 2.3 s, so the keyframe option works on the phone's encoder too. The campus Wi-Fi blocked phone-to-Mac traffic (client isolation); the phone's hotspot worked, as ADR-008 planned.

**Decisions**
- *Keyframe every 2 s* (`videoKeyFrameIntervalDuration`). Chrome's MP4 muxer only closes a fragment at a keyframe, so with the default GOP each "2 s" chunk was about 6 s long (3 chunks for 7 s). With the option: one chunk about every 1.9 s, which keeps the "chunks reach the server before the next ones are recorded" property and the 6 s gap threshold meaningful.
- *Stills by canvas grab, not `ImageCapture.takePhoto()`.* On Android, `takePhoto()` can reconfigure the camera and stall the running recording; a full-resolution canvas grab never interrupts it.
- *Ledger `step` column* for stills (new `X-Chunk-Step` header), so the worker knows which step a still belongs to. Added last in the table with a small additive migration in `init_db`, so new and migrated databases have the same column order.
- *Capture thresholds come from the server* (`StartSessionResponse.capture`), so `config/pipeline.yaml` stays the single place to tune them.
- *Client-side data fetching* with the bearer token in `localStorage`: the HMAC bearer tokens from section 5 live in the browser, and every page is behind the same auth. The capture page is all browser APIs anyway. Dynamic pages are a server `page.tsx` (metadata) wrapping a client component in `<Suspense>`, as Cache Components requires for `useParams`.
- *One origin for the phone:* Next.js rewrites `/api/*` to FastAPI, which listens on localhost only (checked: port 8000 refuses LAN connections; port 3000 serves the app and the proxy).
- *No shadcn/ui yet:* a handful of Tailwind components covers M1; shadcn would add Radix dependencies for no visible gain so far.

**Next (M2)**
- Worker loop with leased jobs; seal (re-hash, gaps, chain, pace check); assemble originals and `playback.mp4`; frames at 2 fps with quality scores and DCT phash; coverage; model-host detection client; annotated stills.

**Found in the phone test, to fix with the report page (M3/M4)**
- The case page lists claim items by ID ("charger") instead of name ("wall charger").
- "Checking every item…" shows while the case is only queued; it should say it is waiting until the worker starts.

**Needs the user**
- Create the GitHub repo and send its URL so the local commits can be pushed.

## M0: scaffold and spikes (17 Dec 2026)

**Done**
- Repo created at 11:23 IST on 17 Dec, inside the build window. `AGENTS.md` is the brief; ADR-001 to ADR-011 are in `docs/adr/`.
- Backend package `parcelproof` (Python 3.12, uv): settings and pipeline config with SHA-256, ULIDs, server timestamps.
- `core/crypto.py`: chunk hash chain, ECDSA P-256 signing with raw r‖s signatures (the WebCrypto format), HMAC tokens, scrypt passwords, QR seal HMAC.
- `core/schema.sql`: 11 tables. Triggers lock the claim, the signed report and the decision; ledger rows are immutable; the audit log is append-only and hash-chained.
- Cedar: 12 policies in `policies/parcelproof.cedar`, all with `@id`, validated against `policies/schema.json`. `core/authz.py` maps Cedar's positional reasons (`policy0`…) back to the `@id`s for the audit log.
- `scripts/init_keys.py` (key and secrets in `~/.parcelproof`, public key in `keys/`), `scripts/seed.py` (3 users, 3 products, 6 orders, idempotent).
- Model host (`parcelproof.modelhost`) for Colab: `/health`, `/detect` (Grounding DINO Base), token-checked passthrough to Ollama for `chat/generate/show/tags/ps/version` only. Start script, notebook, and `scripts/check_model_host.py` for the end-to-end check.
- Tests: 47 passing (crypto, chain, signatures, tokens, seal, all 12 Cedar policies plus default-deny cases, DB triggers, audit chain tamper detection).

**Decisions**
- *Sync SQLite in FastAPI:* ADR-002 chose stdlib `sqlite3`, which is synchronous. Routes that touch the DB are plain `def`, which FastAPI runs in its threadpool; only the raw-body chunk upload is `async`. This is the supported FastAPI pattern for sync drivers.
- *Session events in their own table* (`session_events`) instead of a JSON column on `sessions`: events are append-only and arrive one at a time, so a table avoids read-modify-write races.
- *Verifier prompts stay on the Mac.* The model host exposes Ollama's chat API instead of `/verify/*` endpoints, so prompts and rules are versioned with the pipeline and the host stays generic. ADR-011 updated.
- *Model host port 8766*, because Colab helper tools often hold 8765.
- *No `imagehash` dependency:* the perceptual hash will be a short DCT implementation on OpenCV/numpy, avoiding scipy and PyWavelets on the Mac's tight disk.
- *Ledger rows can be deleted* (for the 30-day retention cleanup) but never updated. The audit log can be neither.
- *Demo password* `parcelproof-demo` for the three seeded accounts is in the repo on purpose: local demo data, documented in the README.

**Next (M1)**
- FastAPI app: auth, orders, sessions, chunk upload with server hash check, events, finalize with locked claim; Cedar on every route; audit rows.
- Next.js app: login, orders, order detail, guided capture (6 steps, hints, MediaRecorder 2 s chunks, upload queue), claim screen.
- LAN check on the Android phone (needs the user; see below).

**Needs the user**
- Create the GitHub repo and send its URL so the local commits can be pushed.
- Android phone on the same Wi-Fi for the M1 capture test.

# ParcelProof: a neutral witness for the unboxing

ParcelProof guides a customer through recording a parcel unboxing on their phone. It compares what the
order should contain with what the footage shows, and produces a signed evidence report that both the
customer and the seller can check. It backs an honest missing-item claim, and it flags claims the footage
contradicts, without calling anyone a fraud.

Repo: <https://github.com/ezylopx5/Parcel-proof> · Video: <https://youtu.be/O0o8VJi_d9c> ·
Short version: [ParcelProof-writeup.pdf](ParcelProof-writeup.pdf) (2 pages)

## 1. The problem

In 2025, Indians filed more than 5.1 lakh complaints about e-commerce and quick-commerce platforms on the
National Consumer Helpline, 14% more than in 2024. 91,248 of them named Amazon. Across all platforms, the
two largest categories were products not delivered (79,818) and wrong products delivered (75,426).
(Government reply in the Lok Sabha, reported by
[Inc42, 13 Aug 2026](https://inc42.com/buzz/5-1-lakh-complaints-filed-against-ecommerce-platforms-in-2025-govt/).)
A breakdown of the same helpline data puts 19,815 complaints under *items or accessories missing*
([Clickpost](https://www.clickpost.ai/blog/ecommerce-consumer-complaints-statistics-india)), the case ParcelProof is built for.

Behind each of these complaints is a dispute with two weak sides:

- **The customer** has no proof the item wasn't in the box. A phone video can be cut, restarted or
  recorded later.
- **The seller** can't tell an honest claim from a false one, so they either refund everyone or doubt
  everyone.

## 2. Who uses it this winter

December means heaters, gift hampers and sale orders. A room heater that arrives without its remote,
stand or manual means a return in the coldest weeks, and the seller can't tell whether the part was ever
packed. Both sides need the same thing: a record of what was in the box that neither of them controls.

Two winter heaters went through the full pipeline, from public YouTube unboxing videos (credited in
section 12):

- **Usha 2 Rod Quartz Room Heater, claim "instruction manual missing".** Grounding DINO found the heater
  and the manual and qwen3-vl confirmed both; the manual is seen at 76 s, as the booklet comes out of
  the box. The claim is *contradicted*: the reviewer gets the frame, and the customer's report says "the
  footage shows the item", not that anyone is lying.
- **Mill Instant 2000 W panel heater.** The heater and its stand are *observed*. The manual is never shown
  clearly, so it is *inconclusive*, not "missing": a "manual missing" claim would reach a person as
  *unverified* instead of being turned down.

Both reports are marked *weak* evidence, and say why: the videos weren't recorded in the app, so nothing
ties them to an order, they arrived faster than live, and they have no flat-lay or empty-box shot.

## 3. The solution

1. **Guided capture.** The customer records the unboxing in one take, following six steps on screen: the
   label, the sealed box, the opening, the unpacking, a flat-lay of every item, and the empty box.
2. **Server-checked upload.** The video streams to the server in 2-second chunks. The server checks each
   chunk's hash and stamps its arrival time.
3. **Locked claim.** The customer states their claim before seeing any result, and the claim is locked.
4. **Analysis.** A worker finds each expected item with a detector and has a second model confirm it.
   Deterministic rules then decide each item's status.
5. **Signed report.** The report is signed and can be checked by anyone on a public Verify page.
6. **Plain-language summary.** An agent explains the result. The customer chooses whether to send the
   notice to the seller.
7. **A person decides.** A reviewer on the seller's side makes the decision.

```mermaid
graph TD
    Phone["Android Chrome<br/>guided capture, 2 s chunks"] -->|"LAN"| Web["Next.js app"]
    Web -->|"/api/*"| API["FastAPI API"]
    API --> Cedar["Cedar policies"]
    API --> DB[("SQLite: ledger, cases,<br/>jobs, audit log")]
    API -->|"hash-checked, write-once"| Evid[("Evidence files")]
    Worker["Worker<br/>pipeline + rules"] --> DB
    Worker --> Evid
    Worker --> Agent["Strands agent<br/>(read-only tools)"]
    Agent -->|"every tool call"| Cedar
    Worker -->|"frames and crops, bearer token"| Host
    Agent -->|"chat, bearer token"| Host
    Worker -->|"signed manifest only"| S3[("Amazon S3<br/>Object Lock, compliance, 30 days")]
    subgraph Colab["Free Colab GPU (stateless)"]
        Host["Model host"] --> GDINO["Grounding DINO"]
        Host --> VLM["qwen3-vl:8b-instruct<br/>(Ollama)"]
    end
```

The app runs on an 8 GB M2 Mac. The two models run on a Colab GPU behind a tunnel with a bearer
token. The only cloud service is Amazon S3, which keeps a locked copy of each signed manifest.

## 4. Where AWS fits

**Strands Agents** runs the evidence assistant.

- It writes the customer summary, the reviewer brief, capture tips and a draft notice in the customer's
  own words.
- It also answers reviewer questions about a case.
- It works through six tools over a read-only snapshot of the signed report: the case, each item's
  evidence, coverage, integrity, drafting the notice and suggesting a follow-up clip.
- Its output is typed (Strands structured output).
- A code guard rejects any output whose statuses differ from the report's, that uses accusatory words,
  or that cites frame times the evidence does not list.

When the guard rejects an output or the model host is down, a template written from the signed report
takes over. The trace shows which one was used. The agent never blocks a case.

*Why Strands:* the agent loop, tool calling and typed output come from the framework. ParcelProof only
writes the tools, the prompt and the guard.

**Cedar** makes every access decision. Every API route that touches data, and every agent tool call,
asks the 13 policies in [policies/parcelproof.cedar](../policies/parcelproof.cedar).

- A customer can only reach their own orders and cases.
- A reviewer can only reach their own seller's cases.
- Customers never see the reviewer-only risk signals.
- The agent is a principal of its own. It may read and draft, and it is forbidden to decide, send or
  set an item's status.

Before each run, the app asks Cedar whether the agent may perform these forbidden actions. The denials
appear in the case's **Access and agent trace** panel and in the hash-chained audit log, next to every
tool call that was allowed.

*Why Cedar:* the rules are short, readable policy files rather than `if` statements spread through the
code. Default-deny and `forbid` mean a missing rule fails closed, and every decision names the policy
that made it.

**Amazon S3 Object Lock** keeps a copy of every signed manifest out of the operator's reach.

- After signing, the worker uploads `manifest.json` and `manifest.sig` to a bucket in Mumbai (ap-south-1)
  created with Object Lock. Each version is locked in compliance mode for 30 days: no one can overwrite or
  delete it, not even the AWS account's root user. S3 checks and stores a SHA-256 checksum of each upload.
- The Verify page compares the local manifest with the checksum S3 holds for that version. A report changed
  and re-signed on the Mac after the upload shows "Doesn't match the copy locked in Amazon S3".
- The upload key can only put, get and list in that one bucket. Every upload is a `report_archived` entry in
  the case's audit log. If S3 can't be reached, the case still finishes and the failure is logged.
- Only the manifest leaves the Mac: hashes, sizes and times of every evidence file, the order and session
  IDs and the model versions. No video, photos, names or report text.

*Why S3 Object Lock:* the signing key lives on the Mac (section 9), so the Mac alone can't prove it didn't
re-sign a report. A third party that refuses to change a file, by design, can.

## 5. Reliability: two signals, inconclusive by default

- **Two models must agree.** An item is *observed* only when Grounding DINO finds it and qwen3-vl
  confirms the crop. A detector box the verifier rejects becomes a red box on the annotated still
  ("not SIM ejector tool"). Anything uncertain is *inconclusive*, never a guess.
- **The flat-lay and empty-box steps** give the models a clear view of every item and of the empty
  box.
- **The claim is reconciled with the item statuses** by fixed rules:
  - *supported* when the claimed item was not seen in a good recording;
  - *contradicted* when it was seen, with the frame time;
  - *unverified* otherwise.
- **Main-product check.** One verifier call looks at the clearest view of the main item and asks
  whether it is the listed product. Tesseract reads the same image. A "wrong product" result needs
  both a reasoned "no" from the model and the listed model number missing from the text on the box.
- **Evidence strength** (strong, moderate or weak) comes from coverage, image quality, the label
  binding and the integrity checks.
- **A person decides.** The decision needs a reason and is locked once saved. Nothing reaches the
  seller until the customer taps **Send**.

## 6. Integrity

- **Chunk ledger.** Every 2-second chunk's SHA-256 is checked by the server, written once and stamped
  with the server's arrival time. The chunks form a hash chain, and gaps are recorded.
- **Pace check.** Video that arrives faster than real time was not filmed live. For example, 60 s of
  video arriving in 20 s fails the check and lowers the evidence strength.
- **Parcel binding.** A printed QR seal (the order ID with an HMAC) or the order ID read by OCR from
  the label ties the recording to the order. A seal for another order, or a forged seal, is a mismatch.
- **Signed manifest.** The manifest lists every chunk, the assembled originals, the chain head, the
  claim hash and the report hash. It is signed with ECDSA P-256. The database refuses changes to the
  claim, the signed report, the decision and the ledger. The audit log is append-only and hash-chained.
- **Verify page.** Anyone with the case ID can check the signature in their browser. The check uses
  the public key committed in the repo, not one the server sends. The server re-hashes every file.
  Changing one byte of the video makes verification fail and names the file.

**What "verified" proves:** the files are exactly the ones this installation signed, and the claim was
locked before the analysis.

**What it doesn't prove:** that the installation's operator is honest, or that the unboxing wasn't
staged. The copy locked in Amazon S3 (section 4) catches a report re-signed after its upload, but not
one re-signed before it. The cloud path (section 10) moves the key and the evidence out of any single
operator's hands.

## 7. Results

**The planned golden set was not recorded.** The plan was 20 app recordings with known contents and a pass
bar of zero wrong definite statuses. There wasn't time to record them, so there are no confusion tables
yet; `make golden` and `tests/golden/labels.csv` are ready for them. The detector threshold stays at
0.30, inside the range (0.25–0.35) that gave the same statuses on the first real recording.

**Everything checked with the real models** (Colab L4), on 9 recordings:

- **The live recording in the demo video** (the OnePlus Nord CE 2 Lite order, recorded in the app on a phone,
  20 Dec). The phone, charger and cable were *observed*. The SIM ejector tool, left out of the box on purpose,
  was *not observed* (absent from the flat-lay and the empty box), so the claim "SIM ejector tool missing" came
  out *supported*. The main-product check matched the listing. Evidence *weak*, with the reasons shown to the
  customer: the label couldn't be read and the upload had one gap. The Strands agent's text was accepted, and
  the manifest was locked in S3.
- **A real recording.** It was made against the phone-accessory order, but the box held a phone case.
  All four listed items were correctly *not observed*. The three detector boxes labelled "SIM ejector
  tool" were rejected by the verifier ("Not a SIM ejector tool; it's a phone.").
  - The three claimed-missing items came out *supported*.
  - This held at detector thresholds 0.25, 0.30 and 0.35.
  - Verification took 4 model calls in 12.5 s.
- **The Strands agent.** It explained that case in 13–22 s with 4–5 tool calls, all allowed by Cedar.
  The forbidden actions were denied by `agent-never-decides`.
  - Two real failures shaped the guard: a status word that contradicted the report, and invented frame
    times. Both are now caught.
  - One run in four fell back to the template after a model error, and the trace showed the fallback.

- **A second live recording in the app** (the phone-accessory order, 18 Dec). The charger was *observed*;
  the cable *inconclusive* (seen only in the flat-lay); the earphones and SIM tool *not observed*, so the
  claim "earphones and SIM tool missing" came out *supported*, evidence *moderate* (no shipping label in
  shot). The main-product check answered "different product" for that box.
- **A pair of women's trousers**, recorded live in the app: *observed*, the main product matched.
- **The two winter heaters** in section 2: 5 items, 4 *observed* and 1 *inconclusive*; each claim came
  out as expected.
- **Three real products** (a OnePlus Nord CE 2 Lite 5G, a Bosch GSB 450 drill and a blackhead remover),
  filmed with a phone's camera app and imported. Imported videos are always marked "faster than live".
  - Of the 8 items the videos clearly show, 6 were *observed*, 2 *inconclusive* (a small, blurry chuck key,
    and suction heads sharing a tray with the device) and none wrong.
  - Items never shown came out *not observed*.
  - The main-product check matched all three. It read "OnePlus Nord CE 2 Lite 5G" off the box.
  - The agent explained each case in 21–27 s.
- **A problem these videos found, and the fix.** The close-up check confirmed the product photos printed on
  the blackhead remover's and the drill's own boxes as the real items. If an item were missing but pictured on
  its box, it would have looked observed, and an honest "missing" claim would have looked contradicted.
  - Asking the model about pictures, even with the whole photo for context, did not catch the realistic box
    art.
  - The flat-lay check, which sees the whole table, did: shown only the boxes, it answered "no" ("box with
    image of drill").
  - So a confirmed close-up that the flat-lay check contradicts is now *inconclusive*, never *observed*.

**Tests:** 210 pytest tests, all runnable without a GPU because model calls are stubbed. They cover:

- every rule;
- every Cedar policy and the default-deny cases;
- the hash chains (including the audit log under concurrent writers), the signatures and the seal;
- the database triggers;
- the agent guard;
- the API permissions;
- the integrity tests: a one-byte flip, a pre-recorded upload pushed faster than real time, a reused
  video bound to the wrong order, a skipped chunk, a wrong chunk hash, an edited claim, and the agent
  trying to decide.

Browser tests in Chrome cover the capture flow with a fake camera, the Verify page's tamper check and
the reviewer flow. Web unit tests cover the one-line answer at the top of the report.

## 8. Impact

- **Customers** with an honest claim send signed, checkable evidence instead of arguing over email. Poor
  footage gets a warning and a tip, never a block.
- **Sellers** get claims already sorted: *supported*, *contradicted* with the exact frame, or *unverified*
  with the reason. A reviewer can spend time on the unclear ones instead of refunding everyone or doubting
  everyone.
- **Fairer outcomes:** the claim is locked before any result appears, uncertain items stay inconclusive,
  no wording accuses anyone, and a person makes every decision.
- **Anyone can check the record:** the Verify page needs no login, and the copy in Amazon S3 can't be
  quietly replaced.
- Of the two largest complaint categories in section 1, a recorded unboxing speaks directly to *wrong
  products delivered* (75,426) and to missing parts of a delivered order. A parcel that never arrived is
  outside what any unboxing can show.

## 9. Limitations

- **Camera evidence is not proof of fraud or of non-delivery.** It shows what the camera saw in one
  recording. An item hidden off camera, or removed before the recording, isn't caught; a parcel that never
  arrived can't be filmed. ParcelProof reports what the footage supports and leaves the decision to a
  person.
- **Staged unboxings** without packing evidence: if the item was removed before recording,
  ParcelProof sees an honest-looking video. Seller-side packing capture is designed but not built.
- **Virtual cameras** can feed pre-recorded video. The pace check catches uploads faster than real
  time, but not a replay played back in real time.
- **Product photos on packaging** can fool the close-up check. The flat-lay cross-check keeps such an item
  *inconclusive* rather than *observed*, so the customer must lay the real items out.
- **Small items in clutter** (a SIM pin, a cable) are often *inconclusive*. This is on purpose, but it
  means more cases go to a person.
- **Local key trust:** the signing key lives on the laptop that runs the app. The S3 copy is uploaded
  when the analysis finishes, within a minute of signing; a report re-signed before then isn't caught.
- **The model host** depends on a Colab session being up. Without it, cases wait in the queue.
- **Five audit entries are off the chain** in the test database. Before a fix on 18 Dec, two requests at the
  same moment could both chain onto the same entry. The log is append-only, so they stay. The reviewer page
  checks each case's entries against the chain from the newest entry back to the first; none of the five
  belong to a case.

## 10. What's next

- **Cloud path:**
  - the evidence files themselves in S3 with Object Lock (today only the manifest is there);
  - KMS for signing, so no operator holds the key;
  - Amazon Bedrock for the models;
  - the same Strands agent and Cedar policies (Amazon Verified Permissions).
- Record the 20-unboxing golden set and publish its tables.
- Seller packing capture, to close the staged-unboxing gap.
- Marketplace integration, so claims arrive with the order.
- SAM 3 for tighter item masks.

## 11. Try it

**Setup:** the [README](../README.md) quick start has the setup steps:

```bash
make setup
make keys
make seed
make test
```

Run the Colab notebook for the models, then start the app with `PROD=1 make dev`.

**Demo logins** (local demo data only, password `parcelproof-demo`):

- `asha@demo.parcelproof` and `ravi@demo.parcelproof` (customers);
- `meera@demo.parcelproof` (seller reviewer).

## 12. AI tools, outside models and footage

**AI coding tools.** Built with the assistance of Claude Code (Anthropic). I reviewed the work, tested it on
a real phone and real parcels, and made the design decisions recorded in [docs/adr](adr/README.md).

**Outside models** (not trained or fine-tuned by us):

- **Grounding DINO Base** (`IDEA-Research/grounding-dino-base`, IDEA Research, Apache 2.0), through
  Hugging Face `transformers`: finds each expected item.
- **qwen3-vl:8b-instruct** (Qwen team, Alibaba Cloud, Apache 2.0), through Ollama: confirms each item and
  runs the Strands agent.
- **Tesseract OCR** (Apache 2.0): reads label and box text.

Both neural models run on a Google Colab GPU; Colab is Google compute, not AWS.

**AWS:** Strands Agents and Cedar (open source, Apache 2.0) and Amazon S3 (Object Lock).

**Built with:** FastAPI, SQLite, OpenCV, FFmpeg, Next.js, React and Tailwind CSS.

**Footage:** the heater examples use the public YouTube videos "Usha 2 Rod Quartz Room Heater -800Watt -
UNBOXING | Demo || Best Room Heater for Winter" (channel watermark "ANUPAM") and "Mill Instant Led Portable
Heater (2000W) Unboxing, Setup and Review", imported to show the pipeline at work. They aren't live
ParcelProof captures, and the claims on them were set by us. All rights stay with their creators.

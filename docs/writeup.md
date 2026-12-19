# ParcelProof: a neutral witness for the unboxing

ParcelProof guides a customer through recording a parcel unboxing on their phone. It compares what the
order should contain with what the footage shows, and produces a signed evidence report that both the
customer and the seller can check. It backs an honest missing-item claim, and it flags claims the footage
contradicts, without calling anyone a fraud.

Repo: <https://github.com/ezylopx5/Parcel-proof> · Video: **[fill in]**

## 1. The problem

In 2025, Indians filed more than 5.1 lakh complaints about e-commerce and quick-commerce platforms on the
National Consumer Helpline, 14% more than in 2024. 91,248 of them named Amazon. Across all platforms, the
two largest categories were products not delivered (79,818) and wrong products delivered (75,426).
(Government reply in the Lok Sabha, reported by
[Inc42, 13 Aug 2026](https://inc42.com/buzz/5-1-lakh-complaints-filed-against-ecommerce-platforms-in-2025-govt/).)

Behind each of these complaints is a dispute with two weak sides:

- **The customer** has no proof the item wasn't in the box. A phone video can be cut, restarted or
  recorded later.
- **The seller** can't tell an honest claim from a false one, so they either refund everyone or doubt
  everyone.

## 2. Who uses it this season

Festive and winter sale buyers of heaters, gift hampers and phone accessories, where one missing remote
or charger means a return, and the sellers who ship them.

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

*Why S3 Object Lock:* the signing key lives on the Mac (section 8), so the Mac alone can't prove it didn't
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
one re-signed before it. The cloud path (section 9) moves the key and the evidence out of any single
operator's hands.

## 7. Results

**Golden set:** 20 real unboxings with known contents. They cover complete parcels, one item removed
before sealing, the wrong main product, substituted items, poor light and skipped steps. The pass bar
is **zero wrong definite statuses**. Labels are in `tests/golden/labels.csv`, and `make golden` replays
the set.

| Items | Observed | Inconclusive | Not observed |
| --- | --- | --- | --- |
| Present in the box | **[fill in]** | **[fill in]** | **[fill in]** |
| Absent from the box | **[fill in]** | **[fill in]** | **[fill in]** |

Chosen detector threshold: **[fill in]**, the lowest value of 0.25–0.40 that passed. Claim outcomes:
**[fill in]**.

**Checked so far with the real models** (Colab L4):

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

## 8. Limitations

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

## 9. What's next

- **Cloud path:**
  - the evidence files themselves in S3 with Object Lock (today only the manifest is there);
  - KMS for signing, so no operator holds the key;
  - Amazon Bedrock for the models;
  - the same Strands agent and Cedar policies (Amazon Verified Permissions).
- Seller packing capture, to close the staged-unboxing gap.
- Marketplace integration, so claims arrive with the order.
- SAM 3 for tighter item masks.

## 10. Try it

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

**AI tools used:** Claude Code (Anthropic) wrote most of the code from the project brief in
[AGENTS.md](../AGENTS.md). I reviewed it, tested it on a real phone and real parcels, and made the
design decisions recorded in [docs/adr](adr/README.md).

**Built with:**

- Strands Agents and Cedar (AWS open source);
- FastAPI, SQLite, OpenCV, Tesseract and FFmpeg;
- Next.js and React;
- Grounding DINO and qwen3-vl in Ollama, on Google Colab.

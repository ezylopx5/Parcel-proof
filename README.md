# ParcelProof

**A neutral witness for the unboxing.** ParcelProof guides a customer through recording a parcel unboxing on their
phone, compares what the order should contain with what the footage shows, and produces a signed evidence report
that both the customer and the seller can check. It backs an honest missing-item claim, and it flags claims the
footage contradicts, without ever calling anyone a fraud.

Built for WeMakeDevs Winter Hacks (17–20 Dec 2026) · [Worked example](#example-a-room-heater) ·
[Write-up](docs/writeup.md) · Demo video: *coming soon*

<p align="center">
  <img src="docs/images/start.png" width="250" alt="Before you start: the six guided steps, winter theme">
  <img src="docs/images/report.png" width="250" alt="Evidence report: the footage backs your claim, winter theme">
  <img src="docs/images/verify.png" width="250" alt="Verify page: the signature checks out, winter theme">
</p>

The **Winter theme** switch in the top bar turns the snow on and off; off gives the
[normal look](docs/images/report-normal.png). The phone remembers the choice.

## The problem

In 2025, Indians filed more than 5.1 lakh complaints about e-commerce and quick-commerce platforms on the National
Consumer Helpline, 91,248 of them against Amazon. Across all platforms, the two largest categories were products not
delivered (79,818) and wrong products delivered (75,426).
([Lok Sabha reply, reported by Inc42, 13 Aug 2026](https://inc42.com/buzz/5-1-lakh-complaints-filed-against-ecommerce-platforms-in-2025-govt/))

Every "the item wasn't in the box" dispute has two weak sides:

- **The customer** has no proof. A phone video can be cut, restarted, or recorded on another day, so it proves
  little, and an honest customer ends up arguing over email.
- **The seller** can't tell an honest claim from a false one, so they either refund everyone or doubt everyone.

So the real question isn't only "what was in the box?" but also "can anyone trust the evidence?"

## How ParcelProof addresses it

| The risk | What ParcelProof does |
| --- | --- |
| The item really wasn't there, but there's no proof | A guided recording in one take: label, sealed box, opening, unpacking, a flat-lay of every item, the empty box. The report says, item by item, what the footage shows. |
| A video from another day, or of another parcel | Recording happens only inside the app, in a session the server opens for that order. There is no file upload. The shipping label or QR seal ties the parcel to the order, and the main product is checked against the listing. |
| The video is cut or edited | Video streams to the server in 2-second pieces. The server checks each piece's SHA-256 and stamps its arrival time. Gaps and interruptions are logged, and a recording that arrives faster than real time is flagged. |
| The report is changed afterwards | The evidence manifest is signed (ECDSA P-256). Anyone can check it on a public Verify page, and changing one byte of any file makes verification fail. A copy of the signed manifest is locked in **Amazon S3** (Object Lock, compliance mode), so a report re-signed later no longer matches it. |
| The AI misses or misreads an item | Two independent models must agree before an item counts as seen. Anything uncertain is "Can't tell", never "missing". A picture of the item printed on its box doesn't count. |
| The result shapes the story | The customer states their claim before seeing any result, and the claim is locked. |
| An honest customer is treated as a cheat | No fraud wording anywhere. Outcomes are "the footage agrees", "the footage shows the item" or "can't be confirmed". A person at the seller decides. |
| The AI assistant oversteps | Cedar policies forbid the agent from deciding claims, setting statuses or sending anything. Code checks every status it cites against the pipeline's. |

What it doesn't solve (yet): an item removed before the parcel is sealed, a virtual camera playing a pre-made video
in real time, and trust in the machine that holds the signing key. The [write-up](docs/writeup.md) covers these
honestly.

## How it works

1. **Record.** The customer follows six on-screen steps in one take. The app takes photos by itself when the phone
   is held still.
2. **Upload as you go.** Each 2-second piece is hash-checked and time-stamped by the server.
3. **Lock the claim.** "All good" or "something's wrong", item by item, before any result is shown.
4. **Analyse.** Grounding DINO finds each expected item; qwen3-vl confirms it. Deterministic rules decide each
   item's status.
5. **Sign and lock.** The report and every file are signed; the Verify page checks the signature in the browser. A
   copy of the signed manifest goes to Amazon S3 under Object Lock, where no one can change or delete it for 30 days.
6. **Explain.** A Strands agent writes a plain-language summary and drafts the message to the seller. It can read
   the evidence but never change it.
7. **Decide.** A reviewer at the seller sees the video, the evidence, the integrity checks and the agent's trace,
   and makes the call.

```mermaid
graph LR
    Phone["Phone browser (Android or iPhone)<br/>guided capture"] --> Web["Next.js app"]
    Web --> API["FastAPI + Cedar"]
    API --> Store[("SQLite ledger +<br/>write-once evidence")]
    Worker["Worker: rules,<br/>signing, Strands agent"] --> Store
    Worker -->|"frames and crops"| Host["Model host on a Colab GPU<br/>Grounding DINO + qwen3-vl"]
    Worker -->|"signed manifest only"| S3[("Amazon S3<br/>Object Lock, 30 days")]
```

## Example: a room heater

<p align="center">
  <img src="docs/images/heater-report.png" width="270" alt="Evidence report for a room heater: the footage shows the manual that was claimed missing, winter theme">
  <img src="docs/images/heater-review.png" width="520" alt="Reviewer case page: claim contradicted, weak evidence, timeline marks, the Strands agent's brief, winter theme">
</p>

An order for an **Usha 2 Rod Quartz Room Heater** should contain the heater and its instruction manual. The claim
says the manual is missing.

- **What ParcelProof found:** Grounding DINO boxed both items and qwen3-vl confirmed them. The manual is seen at
  76 s, as the booklet comes out of the box.
- **The outcome:** the claim is **contradicted**, worded as "the footage shows the item", never as an accusation.
  The reviewer sees the exact frames on the timeline and makes the call.
- **Why the evidence is "weak":** this video wasn't recorded in the app. Nothing ties it to the order (no shipping
  label), it arrived faster than live, and it has no flat-lay or empty-box shot. ParcelProof says so rather than
  overstating its result, and the Strands agent's brief names the same three signals.

> Footage: the public YouTube video "Usha 2 Rod Quartz Room Heater -800Watt - UNBOXING | Demo || Best Room Heater
> for Winter" (channel watermark "ANUPAM"), imported with `scripts/import_video.py` to show the pipeline at work. It
> isn't a live ParcelProof capture, and the "manual missing" claim was set by us for this example. All rights to
> the footage stay with its creator.

## Where AWS fits

- **[Strands Agents](https://strandsagents.com)** runs the evidence assistant. It has read-only tools and typed
  output, and a code guard discards any answer that disagrees with the pipeline's statuses.
- **[Cedar](https://www.cedarpolicy.com)** authorizes every API route and every agent tool call, using the policies in
  [policies/parcelproof.cedar](policies/parcelproof.cedar). The reviewer's case page shows every decision, including
  the actions Cedar denied the agent:

<p align="center">
  <img src="docs/images/trace.png" width="820" alt="Access and agent trace: Cedar denies the agent Decide, SendNotice and SetItemStatus, winter theme">
</p>

- **[Amazon S3 Object Lock](https://docs.aws.amazon.com/AmazonS3/latest/userguide/object-lock.html)** keeps a
  write-once copy of every signed manifest in Mumbai (ap-south-1), in compliance mode for 30 days: no one can change
  or delete it, not even the AWS account's root user. The Verify page compares the local manifest with the locked
  copy. Only the manifest (file hashes, IDs and times) and its signature are uploaded; no video, photos or names
  ([ADR-012](docs/adr/ADR-012-a-locked-copy-of-each-signed-manifest-in-amazon-s3.md)).

Strands and Cedar are AWS open source and run on the laptop with the rest of the app. S3 holds a few kilobytes per
case, a few cents a month from the Winter Hacks AWS credits. The two models run on a Colab GPU (a free T4 is enough).

## Run it

You need macOS, Python 3.12 with uv, Node 22+, FFmpeg, Tesseract, Chrome, a phone (Android, or an iPhone through the
HTTPS link) and a Google account for Colab. `cloudflared` is only needed for the HTTPS link.

```bash
make setup && make keys && make seed && make test
```

1. Open [colab/model_host.ipynb](colab/model_host.ipynb) in Colab with a GPU and run all cells, then on the Mac:
   `scripts/set_model_host.sh <MODEL_HOST_URL> <MODEL_HOST_TOKEN>`.
2. `PROD=1 make dev` starts the API, the worker and the web app; `make lan` prints the link for the phone.
   For an HTTPS link that works on iPhone too, see
   [any phone over HTTPS](docs/development.md#any-phone-over-https-android-or-iphone).
3. Sign in with a demo account (password `parcelproof-demo`): `asha@demo.parcelproof` (customer) or
   `meera@demo.parcelproof` (seller reviewer).

**Configuration** lives in `.env` (git-ignored; copy [.env.example](.env.example)). Secrets stay in
`~/.parcelproof` (signing key, token and seal secrets, made by `make keys`) and `~/.aws/credentials`.

| Setting | Needed for |
| --- | --- |
| `MODEL_HOST_URL`, `MODEL_HOST_TOKEN` | Analysis: printed by the Colab notebook, set with `scripts/set_model_host.sh` |
| `PP_S3_BUCKET`, `PP_AWS_PROFILE` | Optional: the locked copy in Amazon S3 ([setup](docs/development.md#a-locked-copy-in-amazon-s3-optional)) |
| `DETECTOR=stub`, `VERIFIER=stub`, `AGENT=template` | Running without a GPU (fixture answers; the tests use these) |
| `PP_DATA_DIR` | Where evidence, the database and logs go (default `./data`) |

Dependencies are pinned in [backend/uv.lock](backend/uv.lock) and
[apps/web/package-lock.json](apps/web/package-lock.json); the main versions are listed in the
[development guide](docs/development.md#versions), along with phone setup, labels and QR seals, tamper tests and
every other command.

## Documentation

- [Write-up](docs/writeup.md): the problem, the build, results and limits
- [Development guide](docs/development.md): running, testing and inspecting
- [Security checklist](docs/security.md)
- [Architecture decisions](docs/adr/README.md) and the build brief, [AGENTS.md](AGENTS.md)
- [Demo video script](docs/demo-script.md) and [progress log](PROGRESS.md)

## Signing key

Reports are signed with the key whose public half is in [keys/signing-public.pem](keys/signing-public.pem).
Fingerprint: `f1e8:d57e:7c12:9944:b92c:dc96:05a3:9f39`

## Credits: AI tools, models and footage

- **AI coding tools:** Claude Code (Anthropic) wrote most of the code, tests and docs from the brief in
  [AGENTS.md](AGENTS.md); ChatGPT (OpenAI) and Gemini (Google) were used to discuss the idea, plan and pitch. I
  reviewed the work, tested it on a real phone and real parcels, and made the decisions in [docs/adr](docs/adr/README.md).
- **Outside models** (used as released, not trained by us): [Grounding DINO Base](https://huggingface.co/IDEA-Research/grounding-dino-base)
  (IDEA Research, Apache 2.0) through Hugging Face `transformers`; [qwen3-vl:8b-instruct](https://ollama.com/library/qwen3-vl)
  (Qwen team, Alibaba Cloud, Apache 2.0) through Ollama; Tesseract OCR. They run on a Google Colab GPU.
- **AWS:** Strands Agents and Cedar (open source), Amazon S3 Object Lock.
- **Built with:** FastAPI, SQLite, OpenCV, FFmpeg, Next.js, React and Tailwind CSS.
- **Footage:** the heater examples use public YouTube unboxing videos: "Usha 2 Rod Quartz Room Heater -800Watt -
  UNBOXING | Demo || Best Room Heater for Winter" (channel watermark "ANUPAM") and "Mill Instant Led Portable
  Heater (2000W) Unboxing, Setup and Review". All rights stay with their creators.

## License

MIT

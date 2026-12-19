# Development guide

Everything you need to run, test and inspect ParcelProof locally. The [README](../README.md) has the short version.

## Requirements

macOS with Python 3.12 and [uv](https://docs.astral.sh/uv/), Node 22+ (tested on 25), FFmpeg, Tesseract, Google
Chrome (for the browser tests), an Android phone with Chrome, and a Google account for the Colab model host.

```bash
make setup      # Python venv + web app dependencies
make keys       # signing key and secrets in ~/.parcelproof; public key in keys/
make seed       # demo users, catalog and orders (safe to re-run)
make test       # all Python tests; no GPU needed (stub providers)
cd apps/web && npm test   # web unit tests (Node's built-in runner)
```

## Model host (Colab)

The two models (Grounding DINO Base and qwen3-vl:8b-instruct) run on a Colab GPU behind a token-protected server
and a Cloudflare tunnel. Open [colab/model_host.ipynb](../colab/model_host.ipynb) with a GPU runtime and run all
cells. It prints two lines; on the Mac:

```bash
scripts/set_model_host.sh <MODEL_HOST_URL> <MODEL_HOST_TOKEN>
```

The tunnel URL changes with every Colab session. The worker reads `.env` when it starts, so restart `make dev`
after changing it. Stop the Colab runtime when you aren't using it. While the host is down, analysis waits in the
queue and the case page says so; nothing is lost.

## Run the app

```bash
make dev          # API on localhost:8000, worker, web app on port 3000
PROD=1 make dev   # production build: better on the phone
make lan          # prints the URL to open on the phone and the one-time Chrome setup
```

Chrome on Android only allows the camera on a secure origin. Open
`chrome://flags/#unsafely-treat-insecure-origin-as-secure`, add the URL `make lan` printed (for example
`http://192.168.1.11:3000`), enable it and relaunch Chrome. If the phone and the Mac can't see each other on Wi-Fi,
put the Mac on the phone's hotspot, or connect by USB and run `adb reverse tcp:3000 tcp:3000`, then open
`http://localhost:3000` on the phone.

`make dev` sets `PP_PUBLIC_URL` to the Mac's LAN address, so verify links in seller notices open on the phone.

### Any phone over HTTPS (Android or iPhone)

A Cloudflare quick tunnel gives the running app a public `https://….trycloudflare.com` link. Phones allow the
camera on HTTPS, so it works in iPhone Safari and Android Chrome with no flags. Nothing moves off the Mac: the
link only forwards to port 3000 while both are running.

```bash
brew install cloudflared                                   # once
backend/.venv/bin/python scripts/set_public_passwords.py   # once: own passwords for the public link
PROD=1 make dev                                            # in one terminal
cloudflared tunnel --no-autoupdate --url http://localhost:3000   # in another; prints the link
```

On the public link the shared demo password is refused and the login page hides the demo buttons: each
account signs in with its own password from `~/.parcelproof/public_passwords.txt` (running the script again makes
new ones). The Mac's own address and the home network keep the demo password. Requests count as public when they
carry Cloudflare's headers or come from any address that isn't this machine or a private network
(`backend/parcelproof/api/public_link.py`). The link changes every time the tunnel restarts; stop it with Ctrl-C
when you're done. Verify links in seller notices still use the home address.

### The pages on Vercel

Vercel can serve the pages under a fixed `vercel.app` address while everything else stays on the Mac: its `/api`
rewrite (`PP_API_ORIGIN`, read at build time) points at the HTTPS link above. Requests arrive through that link, so
the same public-link sign-in rules apply. The site works only while the Mac, the app and the tunnel are running, and
it must be redeployed whenever the tunnel's address changes.

```bash
cd apps/web
vercel link --project parcelproof                    # once
vercel env rm PP_API_ORIGIN production --yes          # skip the first time
vercel env add PP_API_ORIGIN production               # paste the tunnel's https:// address
vercel deploy --prod
```

Demo logins (local only, password `parcelproof-demo`): `asha@demo.parcelproof` and `ravi@demo.parcelproof`
(customers), `meera@demo.parcelproof` (seller reviewer).

## A locked copy in Amazon S3 (optional)

After signing a report, the worker can upload the signed manifest and its signature to an S3 bucket with Object
Lock, in compliance mode for 30 days, so no one can change or delete them ([ADR-012](adr/ADR-012-a-locked-copy-of-each-signed-manifest-in-amazon-s3.md)).
The Verify page then compares the local manifest with the locked copy. Only those two small files leave the Mac.

1. In the AWS console, region Asia Pacific (Mumbai), open CloudShell and run:

   ```bash
   REGION=ap-south-1
   B=parcelproof-reports-$(date +%s)
   aws s3api create-bucket --bucket "$B" --region $REGION \
     --create-bucket-configuration LocationConstraint=$REGION --object-lock-enabled-for-bucket
   aws iam create-user --user-name parcelproof-archiver
   aws iam put-user-policy --user-name parcelproof-archiver --policy-name parcelproof-archive \
     --policy-document "{\"Version\":\"2012-10-17\",\"Statement\":[{\"Effect\":\"Allow\",\"Action\":[\"s3:PutObject\",\"s3:PutObjectRetention\",\"s3:GetObject\",\"s3:GetObjectVersion\",\"s3:GetObjectRetention\"],\"Resource\":\"arn:aws:s3:::$B/*\"},{\"Effect\":\"Allow\",\"Action\":\"s3:ListBucket\",\"Resource\":\"arn:aws:s3:::$B\"}]}"
   aws iam create-access-key --user-name parcelproof-archiver --query 'AccessKey.[AccessKeyId,SecretAccessKey]' --output text
   echo "PP_S3_BUCKET=$B"
   ```

   The key it prints can upload and read in that bucket only; it can't delete anything.
   A bucket made in the console instead needs versioning and Object Lock turned on (both stay on):
   `aws s3api put-bucket-versioning --bucket "$B" --versioning-configuration Status=Enabled`, then
   `aws s3api put-object-lock-configuration --bucket "$B" --object-lock-configuration ObjectLockEnabled=Enabled`.
2. On the Mac, store the key as an AWS profile (typed at the prompt, never saved in the repo):

   ```bash
   mkdir -p ~/.aws && chmod 700 ~/.aws
   read "K?Access key ID: "; read -s "S?Secret access key: "; echo
   printf '\n[parcelproof]\naws_access_key_id = %s\naws_secret_access_key = %s\nregion = ap-south-1\n' "$K" "$S" >> ~/.aws/credentials
   chmod 600 ~/.aws/credentials; unset K S
   ```
3. Add `PP_S3_BUCKET=<bucket>` and `PP_AWS_PROFILE=parcelproof` to `.env` and restart the app. New reports are
   locked as they are signed. `make archive` locks the ones signed before (add `PP_DATA_DIR=data/imports` for the
   imported videos) and prints each copy's check.

Every upload appears in the case's audit log as `report_archived` (or `report_archive_failed`, which never blocks
the case). Objects locked in compliance mode can't be deleted until their retention date, even by the account's
root user.

## Labels and QR seals

`make labels` writes printable mock shipping labels (order ID plus a signed QR seal) to `data/labels/`. Reviewers
can also download one per order from `/review/orders`. Tape one to each parcel: the worker reads the seal or the
order ID to bind the recording to its order.

## Inspect, verify and tamper

- `make inspect` shows what the newest case stored: ledger, re-hashed files, step events, and whether each video
  segment decodes.
- Every signed case has a public page at `/verify/<case_id>` that checks the signature in the browser and has the
  server re-hash every file. `make verify CASE=<id>` does the same from the terminal.
- `make tamper CASE=<id>` flips one byte of the case's video so you can watch verification fail;
  `make tamper CASE=<id> RESTORE=1` flips it back.

## Analysis and the golden set

- `make analyse CASE=<id>` runs the pipeline and prints the statuses without signing.
- `make golden` replays the labelled golden set (`tests/golden/labels.csv`), optionally over several detector
  thresholds: `make golden BT=0.25,0.30,0.35,0.40`.

## Reviewer tools

Sign in as the reviewer for the queue at `/review`. Each case page has the playback video with step and evidence
markers, annotated stills, the item table, an integrity panel with reviewer-only signals, the assistant's brief, a
decision form (a person decides, with a reason) and the **Access and agent trace** panel: every Cedar decision
and every tool call the Strands agent made, including the actions Cedar denied it.

- `scripts/explain_case.py <id>` reruns the assistant on a signed case and prints the trace.

## Browser tests (Chrome)

- `make e2e` drives the whole capture flow with a fake camera: six steps, an interruption, a skip, a claim and
  the case page. It records one order, so on a reused database pick a fresh one: `ORDER_ID=ORD-1006 make e2e`.
- `make e2e-review CASE=<id> [WHO=ravi]` walks the customer and reviewer pages, read-only (the script also takes
  `--send` and `--decide`).
- `make e2e-verify CASE=<id>`: the Verify page passes, fails after a one-byte change, and passes again.

## Importing test videos

Videos recorded outside the app (for example with a phone's camera app) can be imported as cases, in a separate
data folder so the demo accounts stay as they are:

```bash
export PP_DATA_DIR=$PWD/data/imports
backend/.venv/bin/python scripts/seed.py --imports      # real test products, orders ORD-1007..1010
backend/.venv/bin/python scripts/import_video.py IMG_4789.MOV --order ORD-1007 \
    --steps label=0,sealed=4,open=22,unpack=26,empty_box=47,flatlay=50
backend/.venv/bin/python scripts/golden_run.py --labels data/imports/labels.csv
```

An import is never passed off as a live capture: every server time is the import time, so the report shows
"faster than live", and the audit log records the source file's name and SHA-256.

## Retention

`make cleanup` lists cases older than 30 days and capture sessions left open for more than a day;
`make cleanup APPLY=1` deletes them (files and rows) and records each deletion in the audit log.

## Versions

Backend: Python 3.12, FastAPI 0.168, Pydantic 2.14, cedarpy 4.12.2, cryptography 51, strands-agents 1.70.
Web: Next.js 16.5.3 (App Router, Cache Components), React 19.3, Tailwind CSS 4.3, TypeScript 5.

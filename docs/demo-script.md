# Demo video script (about 2:58)

The video: <https://youtu.be/O0o8VJi_d9c>. Judges see only what the video shows, so every claim below is on
screen: a live guided recording, the real pipeline, Strands, Cedar and Amazon S3.

## Before recording

1. **Models:** start the Colab notebook ([colab/model_host.ipynb](../colab/model_host.ipynb)) and put its two lines
   in `.env`, because the live recording is analysed on camera.
2. **App:** `PP_DATA_DIR=$PWD/data/imports PROD=1 make dev`, with the Winter theme on. For a phone, use the HTTPS
   link ([development guide](development.md#any-phone-over-https-android-or-iphone)).
3. **Order:** `seed.py --imports` gives Asha the OnePlus Nord CE 2 Lite order (ORD-1013): phone, power adapter,
   USB-C cable, SIM ejector tool. Leave the SIM tool out of the box.
4. **Keep off screen:** the IMEI and serial sticker on a phone box (cover it, or cut the label step), the AWS
   account ID, any access key and `.env`.

## Shot list

| Time | On screen | Say (about) |
| --- | --- | --- |
| 0:00–0:17 | Slide 1: the problem, with 5.1 lakh / 75,426 / 19,815 | "In 2025, Indians filed over five lakh online-shopping complaints: seventy-five thousand about wrong products, and almost twenty thousand about missing items. When a part is missing, the buyer has no proof, and the seller can't tell an honest claim from a false one." |
| 0:17–0:29 | Slide 2: guided capture → item checks → human review | "ParcelProof is a neutral witness for the unboxing. The customer records a guided unboxing, two AI models check every item, and the seller reviews a signed report. A person always makes the decision." |
| 0:29–0:52 | Slide 3: architecture | "The phone streams video to our server in two-second pieces, each checked by its SHA-256 hash. On a GPU, Grounding DINO finds the items and Qwen3-VL double-checks them. Fixed rules set each status, never the AI. A Strands agent explains the result, Cedar controls every access, and each signed report is locked in Amazon S3." |
| 0:52–1:09 | Sign in as Asha → My orders → the OnePlus order and its contents | "I sign in as Asha, a customer. Here are her orders. The OnePlus order lists what should be in the box: the phone, a charger, a cable and a SIM tool." |
| 1:09–1:52 | Start verified unboxing → the guided steps, at 3× | "The app guides her one step at a time, in a single take. It uses only the live camera, so there's no way to upload an old video. Every two seconds of video goes to the server, which checks its hash and stamps the time it arrived. For this demo, I left the SIM tool out of the box." |
| 1:52–2:00 | Something's wrong → SIM ejector tool missing → lock and analyse | "She says what's wrong before any result appears, and her answer is locked." |
| 2:00–2:24 | The evidence report, then Send to seller | "The footage backs her claim. The phone, charger and cable were seen and confirmed by both models; the SIM tool wasn't in the flat-lay or the empty box. Evidence quality is limited, and it says why. A Strands agent wrote this summary, and one tap sends it to the seller." |
| 2:24–2:32 | Verify an evidence report: all checks green, ending on the Amazon S3 row | "Anyone can check the report here. The signature is verified in the browser, and it matches the copy locked in Amazon S3." |
| 2:32–2:52 | Meera: review queue → the OnePlus case → assistant's brief → Access and agent trace (*Decide · deny*) | "The seller sees the claim, the evidence strength and what to check. Cedar checks every request: the agent can read the evidence, but it's denied any decision. Meera decides." |
| 2:52–2:58 | Slide 4: thank you, with the repo link | "ParcelProof: proof for honest claims, and a fair hearing for sellers. Thank you." |

## After recording

- Keep it under 3:00, upload it to YouTube (public or unlisted) and check the link in a signed-out window.
- Stop the app and the Colab runtime.

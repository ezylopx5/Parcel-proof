# Demo video script (2:50)

Judges see only what the video shows, so every claim below is on screen: the real pipeline, Strands, Cedar and
Amazon S3. Everything uses cases that are already analysed, so **no Colab GPU is needed** to record it.

## Before recording

1. **Start the app on the imported cases:** `PP_DATA_DIR=$PWD/data/imports PROD=1 make dev`. Sign in on the Mac
   at <http://localhost:3000> with the demo password `parcelproof-demo`. Switch the **Winter theme** on.
2. **Phone for the capture shot:** `make lan` and open the printed link on the Android phone (Chrome flag set), or
   use the HTTPS link for an iPhone ([development guide](development.md#any-phone-over-https-android-or-iphone)).
   Turn on the phone's screen recorder. Any small box will do for the first capture steps.
3. **Tabs to open in Chrome**, in this order:

   | Tab | Sign in as | Page |
   | --- | --- | --- |
   | A | asha | `/cases/01MA4J3T7HHNB87FWMQNQY1119` (live recording, phone-accessory box) |
   | B | none | `/verify/01MA4YG8DRDB7K7Q4EADVMSP8C` (Usha heater) |
   | C | meera (another Chrome profile or a private window) | `/review/cases/01MA4YG8DRDB7K7Q4EADVMSP8C` (Usha heater) |
   | D | meera | `/review/cases/01MA4YHE7WQJ4H9QECKPPW6BW6` (Mill heater) |
   | E | AWS console | S3 → `parcelproof-evidence-harsh` → `cases/01MA4YG8DRDB7K7Q4EADVMSP8C/manifest.json` → Properties, scrolled to **Object Lock retention** |
   | F | GitHub | [policies/parcelproof.cedar](../policies/parcelproof.cedar), the `agent-never-decides` policy |

4. **Keep off screen:** the AWS account ID and the browser's address bar on the AWS tab (crop or zoom), any
   access key, `.env`, and the OnePlus box label (it shows the phone's IMEI).
5. **Don't press Delete in S3 on camera.** The bucket keeps every version, so Delete only adds a "deleted" marker
   and looks as if it worked; the locked version stays. Show the lock in Properties instead.

## Shot list

| Time | On screen | Say (about) |
| --- | --- | --- |
| 0:00–0:20 | **Missing accessories.** Title card: *"5.1 lakh e-commerce complaints on India's National Consumer Helpline in 2025. 75,426 were wrong products delivered."* Then a heater box with its remote missing. | "In 2025 Indians filed over five lakh complaints about online orders, and wrong products were one of the two biggest kinds. When a part is missing, the customer has no proof and the seller can't tell an honest claim from a false one." |
| 0:20–0:45 | **Guided capture.** Phone screen recording, sped up: My orders → *Room Heater DH-2000 with Remote* ("should contain: heater, remote, power cord, manual") → **Start verified unboxing** → the notice → steps 1–3 (label, sealed box, opening) with the on-screen hints. | "ParcelProof guides the unboxing one instruction at a time, in one take, inside the app: there's no file upload. Every two seconds of video goes to the server, which checks its SHA-256 hash and stamps the time it arrived." |
| 0:45–1:15 | **The models find the items.** Tab A: the annotated still with the green box on the charger. Point at the item table: *observed*, *inconclusive*, *not observed*. | "Grounding DINO looks for every item on the order, and a second model, qwen3-vl, checks each crop. An item counts as seen only when both agree. Anything uncertain stays 'can't tell', never 'missing', and a picture printed on a box doesn't count." |
| 1:15–1:45 | **Missing items and the evidence report.** Tab A from the top: claim "earphones and SIM tool missing", **the footage agrees** for both, evidence *moderate* with its reason, the Strands agent's summary and the message it drafted for the seller (already sent). Then tab B: **Verified**, with the row *"Matches the copy locked in Amazon S3"*. | "The claim was locked before any result appeared. The footage agrees: the earphones and SIM tool were not in the parcel. The report is signed, and anyone can check it on this public page, which also compares it with a copy locked in Amazon S3." |
| 1:45–2:10 | **The seller reviews.** Tab C as Meera: claim "manual missing" → **contradicted**, the timeline marker at 76 s, the frame with the manual, evidence *weak* and why. Open the decision box, pick an action and type a reason. Saving locks the decision for good, so save it only in the take you keep. | "On the seller's side, this heater's claim says the manual was missing, but the footage shows it at 76 seconds. ParcelProof gives the frame and accuses nobody. A person makes the decision, with a reason, and it's locked once saved." |
| 2:10–2:35 | **AWS at work.** Tab C, **Access and agent trace**: the Strands tool calls (all *allow*), then *check only · Decide · deny · agent-never-decides*. Scroll the audit log to **report_archived · Amazon S3**. Tab E: *Object Lock: Compliance, retain until 18 Jan 2027*. Tab F for two seconds. | "The assistant is a Strands agent with read-only tools. Cedar authorizes every request and every tool call, and forbids the agent from deciding, sending or changing a status. Each signed report is also locked in Amazon S3 with Object Lock, so no one, not even us, can change or delete it." |
| 2:35–2:50 | **Winter heaters and impact.** Tab D: the Mill heater: heater and stand *observed*, the manual *Can't tell*. End card: the repo link and "Strands Agents · Cedar · Amazon S3". | "This winter, a heater missing its remote or manual means a cold week and a dispute. ParcelProof backs honest claims, shows the frame when the item was there, and sends the unclear ones to a person, with evidence both sides can check." |

Footage credit on the heater shots: "Heater unboxing footage: public YouTube videos, credited in the repo".

## After recording

- Keep it under 3:00 (aim for 2:50).
- Upload to YouTube as unlisted or public and check the link in a signed-out window.
- Put the link in the README (top line) and in the write-up (top line).
- Stop the app; stop Colab if you started it.

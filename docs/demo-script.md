# Demo video script (under 2:55)

The judges score this video. It must show where AWS fits: the Strands agent's trace and Cedar's denial.

## Before recording

1. **Model host.** Run all cells of `colab/model_host.ipynb` on a GPU runtime. Then on the Mac run
   `scripts/set_model_host.sh <URL> <TOKEN>`.
2. **App.** Run `PROD=1 make dev`, then `make lan`. On the phone, open the printed URL. The Chrome flag
   should already be set.
3. **Labels.** Run `make labels` and print `data/labels/`. Tape the matching label to each parcel.
4. **Two parcels.** Use real items. Pick one set:
   - **Heater set:** ORD-1001 (asha) and ORD-1004 (ravi): heater, remote, power cord, manual.
   - **Phone set:** ORD-1003 (asha) and ORD-1006 (ravi): wall charger, USB-C cable, earphones, SIM
     ejector tool.

   Choose the item to claim as missing (the remote, or the earphones). Make it an item a rehearsal
   recording showed clearly in the flat-lay.

   | Case | Log in as | Parcel contents | Claim | Expected result |
   | --- | --- | --- | --- | --- |
   | **A** | asha | everything except the claimed item | that item is missing | supported, strength strong or moderate |
   | **B** | ravi | everything | the same item is missing | contradicted, with the frame time |

5. **Record cases A and B before the video.** Wait until both reports are ready, which takes a couple
   of minutes each. If case B comes back "unverified" instead of "contradicted", record it again in
   better light, with the item alone in the flat-lay.
6. **Screen recording.** Turn on the phone's own screen recorder. Have a second camera (another phone)
   filming your hands for the capture shot.
7. **Tabs on the Mac.** Open these in Chrome before you start:
   - case A's customer page (asha);
   - case B's reviewer page (meera at `/review`);
   - `/verify/<case A id>`;
   - [policies/parcelproof.cedar](../policies/parcelproof.cedar) in the editor;
   - the architecture diagram in [docs/writeup.md](writeup.md) on GitHub.

## Shot list

| Time | On screen | Say (about) |
| --- | --- | --- |
| 0:00–0:15 | A sale parcel at a door. Text: *"91,248 complaints against Amazon on India's National Consumer Helpline in 2025"* | "Last year Indians filed over 5 lakh complaints about online orders. 91,248 named Amazon. Across all platforms, items not delivered and wrong items were the two biggest problems." |
| 0:15–0:30 | Split screen: a customer with an open box, a seller with a list of claims | "An honest customer has no proof. A seller can't tell a real claim from a false one. ParcelProof is a neutral witness for the unboxing." |
| 0:30–1:15 | Phone screen recording plus the hands camera, sped up 4x: open the order, the guided steps (label, sealed box, opening, unpacking, flat-lay, empty box), then the claim "\<item\> missing" | "One instruction at a time. Video uploads in 2-second chunks, each one hashed and time-stamped by the server. The claim is locked before any result appears." |
| 1:15–1:45 | Case A's report: annotated stills with green boxes, the item not observed, the claim supported, the strength, the assistant's summary, the draft notice and **Send to seller** | "Two models must agree before an item counts as seen. Anything uncertain stays inconclusive. The assistant explains the result in plain words, and the customer decides whether to send it." |
| 1:45–2:05 | Case B on the reviewer page: the video with markers, the item observed at its frame time, the claim contradicted | "Here the item is in the box. The report says the footage contradicts the claim, gives the frame, and accuses nobody. A person decides." |
| 2:05–2:20 | The Verify page shows Verified. In a terminal: `make tamper CASE=<A>`. Reload: "Verification failed" names the file. Then `make tamper CASE=<A> RESTORE=1` | "Anyone can check the signed report. Change one byte of the evidence and verification fails." |
| 2:20–2:45 | **Where AWS fits.** Case B's **Access and agent trace** panel: the Strands tool calls (all *allow*), then the row *check only · Decide · deny · agent-never-decides*, and the same denial in the audit log beside it. Then the Cedar file. Then the architecture diagram | "The evidence assistant is a Strands agent with read-only tools. Cedar authorizes every request and every agent tool call, and it forbids the agent from deciding or changing a status. All of it runs on a laptop plus a free Colab GPU, with no paid services." |
| 2:45–2:55 | The golden-set table from the write-up | "On our 20 recorded test unboxings: \<results\>. Next: S3 Object Lock and KMS signing, so no one can rewrite the evidence." |

## After recording

- Stop the Colab runtime.
- Upload the video to YouTube as unlisted or public, and put the link in the write-up and the README.

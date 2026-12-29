# Demo script (about 4 minutes)

**Before you start**

1. Overview, **Start over** (or `python -m app.seed --reset`).
2. Destinations, Shared Inbox, **Connect a folder or mailbox**. Run the command on your laptop with an empty folder. Leave it running.
3. Keep `samples/Lab_4_corrosion_results.pdf` ready, renamed to `party photos.pdf`. Zoom the browser so the back row can read it.

| Time | Do | Say |
|---|---|---|
| 0:00 | Sign-in screen. Move the pointer over the page: the lamp follows it | "One line from a confidential brief lands in a shared inbox. It has no filename, and a hash of the whole file won't match a fragment. Which file did it come from?" |
| 0:20 | Enter as owner. Follow the guide: **Register the brief** | "The original is stored untouched and fingerprinted." |
| 0:40 | Tap *The Jaipur pilot starts on 14 May.* **Mark line**. Shared Inbox: **Not allowed**. Team Folder: **Allowed** | "The date is hidden from analysts automatically. The line now carries a random code, twice. You can see one of them." Press **U**. "And here's the other, under the lamp." Press **U** again. |
| 1:05 | **Download marked copy**, open it, copy the line, paste it in Destinations, send to Shared Inbox | "Traced to the exact line. Not allowed here, so it's an alert." |
| 1:35 | **Send the same message to Team Folder** | "Same line, same source, different rule. Logged, no alert." |
| 1:50 | New message. Paste the line again and **delete the code in front of them**. Send | "A smart leaker deletes the code. Still caught: a second mark is hidden inside the words." Press **U** so the marks glow, and pause. |
| 2:20 | **Line retyped by hand**, send. **Look for similar text** | "Here's our blind spot, and we show it. Similarity suggests a source, marked unverified. It never raises an alert." |
| 2:45 | Go to Overview. Drop `party photos.pdf` into the real folder. Wait | "And this is a real folder on this laptop." The alert appears by itself. |
| 3:10 | Open it from the notice. **Report** | "Analysts see redacted evidence and the page's shape, never its text. This is the report they file." |
| 3:30 | Validation, **Run all checks** | "The five cases we promised, plus nine edge cases, running live." |

**Optional finish:** run `python -m scripts.tamper_demo`, then press **Check for tampering**. The app names the altered entry. Undo with `--undo`.

**On the projector:** use daylight in a bright room and save the lamp for its two moments. U does nothing while you are typing in a box, so click outside it first.

**If the network fails:** run it locally. Nothing in the app needs the internet.

**Rehearse with your own laptop and apps.** The live copy and paste depends on your PDF viewer and where you paste. Use Chrome, Edge or Firefox for the PDF. If you plan to paste through WhatsApp, Gmail or Slack, test that exact path first.

## Questions judges may ask

**Why not just hash the file?** A fragment has different bytes from the file, so a whole-file hash can't match it. We use both: hashes for files, marks for lines.

**Can't someone delete the code?** They can delete the one they see. The hidden copy stays inside the words. Retyping removes both, and we show that case.

**How does the hidden mark work?** The code is spelled in Unicode variation selectors, characters that display nothing, tucked after two words of the line. Neighbouring characters always differ, because PDF viewers drop repeats that nearly overlap.

**Do you catch the leaker?** No. We name the source document. The sender shown is only what the message reported.

**Isn't hidden marking sneaky?** The owner sees that it's there, and we recommend telling recipients that copies are marked. It carries a random code, nothing about a person.

**Is this AI?** No. Every decision is a fixed rule you can read on screen. Similarity is plain text statistics, not a trained model.

**Does it scale?** The marker lookup took about 1 ms with 100 markers and with 100,000, because it uses an index. We haven't load-tested the full system.

**Why a hash chain and not a blockchain?** It shows which entry was altered with no extra infrastructure. To expose the database owner rewriting everything, store the latest fingerprint somewhere independent.

**Is it ready for real documents?** The core is tested and hardened: isolated PDF processing, role checks on every route, redaction on the server. Real use still needs single sign-on, encryption with managed keys and an independent security review.

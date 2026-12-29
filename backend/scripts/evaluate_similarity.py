"""How often does text similarity recover a line that lost its marker, and how often is it wrong?

    python -m scripts.evaluate_similarity

The set is small and synthetic: 60 labelled messages written for this project.
Odd-numbered rows set the threshold; even-numbered rows are held out and give
the reported result.
"""
import pymupdf

from app import config
from app.services import pdf
from app.services.similar import Index, sentences

A, L, N = "Project_Aurora_brief.pdf", "Lab_4_corrosion_results.pdf", "Northstar_pricing_note.pdf"

COPIED = [
    ("The Jaipur pilot starts on 14 May.", A), ("The approved pilot budget is Rs 18.4 lakh.", A),
    ("Batch 7 failed the 90-day corrosion test on day 61.", L), ("The starter plan does not change.", N),
    ("The enterprise plan moves to Rs 4,20,000 a year from 1 April.", N),
    ("Train two field engineers for on-site support.", A),
    ("Repeat the Batch 7 run with sealed panel edges.", L), ("Send one failed panel for cross-section imaging.", L),
    ("Existing customers keep their current price until renewal.", N), ("Six pharmacies have agreed to take part.", A),
]
EDITED = [
    ("the jaipur pilot will start on 14 may", A), ("Jaipur pilot starts 14 May!!", A),
    ("approved pilot budget = Rs 18.4 lakh", A), ("batch 7 failed the corrosion test on day 61", L),
    ("fyi batch 7 has failed its 90 day corrosion test", L), ("enterprise plan is moving to Rs 4,20,000 from 1 April", N),
    ("enterprise plan moves to 4,20,000 a year", N), ("six pharmacies agreed to take part, four sensors each", A),
    ("Existing customers will keep the current price until they renew", N),
    ("hold the supplier discussion until the repeat run is done", L),
]
PARAPHRASED = [
    ("We go live in Jaipur in the middle of May", A), ("Launch in Rajasthan's capital is two weeks into May", A),
    ("They have about eighteen lakh to spend on the trial", A), ("One of the coatings rusted a month too early", L),
    ("The seventh sample did not survive salt spray", L), ("Big accounts will pay over four lakh from the new financial year", N),
    ("Nothing changes for people on the cheapest tier", N), ("Half a dozen chemists said yes to the trial", A),
    ("We are not talking to the vendor before retesting", L), ("Current clients are safe from the price rise for now", N),
]
UNRELATED = [
    "Lunch is at one today. Bring your ID card.", "The Pune pilot starts on 3 June.", "Our Jaipur office is closed on Monday.",
    "The approved travel budget is Rs 40,000.", "Batch 12 passed the 30-day humidity test.", "The basic plan stays the same this year.",
    "Please review the pull request before standup.", "Six students have agreed to take part in the survey.",
    "Send one sample for imaging by Friday.", "Train two volunteers for the registration desk.",
    "The library closes at nine during exams.", "The enterprise team moves to the third floor from 1 March.",
    "Existing members keep their lockers until December.", "Do not share your password with anyone.",
    "The workshop runs for two weeks and ends with a quiz.", "Hold the elevator for the delivery team.",
    "Finish the lab report and upload the file.", "Customers can call support before noon.",
    "The hostel mess fee goes up from 1 April.", "The test server failed on day 3 of the trial.",
    "Field trip starts at 7 am from the main gate.", "Hardware lab bookings open on Tuesday.",
    "Our starter kit does not include batteries.", "The review meeting is moved to 4 pm.",
    "Each team receives one board and four cables.", "Spending above Rs 500 needs a bill.",
    "Send the agenda to the programme office.", "Results for semester five are out.",
    "The gateway router needs a restart.", "We will review the design again next week.",
]


def main():
    passages = []
    for name in (A, L, N):
        with pymupdf.open(config.SAMPLES_DIR / name) as doc:
            passages += [(name, s) for page in doc for s in sentences(pdf.page_text(page))]
    index = Index([s for _, s in passages])

    rows = []
    for kind, items in (("copied", COPIED), ("edited", EDITED), ("paraphrased", PARAPHRASED), ("unrelated", [(u, None) for u in UNRELATED])):
        for i, (message, source) in enumerate(items):
            scores = index.scores(message)
            best = max(range(len(scores)), key=scores.__getitem__)
            rows.append({"kind": kind, "source": source, "found": passages[best][0], "score": scores[best], "held_out": i % 2 == 1})

    def measure(subset, threshold):
        flagged = [r for r in subset if r["score"] >= threshold]
        right = sum(r["found"] == r["source"] for r in flagged)
        real = sum(r["source"] is not None for r in subset)
        precision = right / len(flagged) if flagged else 1.0
        recall = right / real if real else 0.0
        return precision, recall, len(flagged) - right

    tune, held = [r for r in rows if not r["held_out"]], [r for r in rows if r["held_out"]]

    def f1(t):
        p, r, _ = measure(tune, t)
        return 2 * p * r / (p + r) if p + r else 0

    grid = [round(0.20 + 0.05 * i, 2) for i in range(13)]
    best = max(f1(t) for t in grid)
    threshold = max(t for t in grid if f1(t) == best)
    print(f"{len(passages)} registered passages, {len(tune)} tuning messages, {len(held)} held-out messages")
    print(f"Threshold chosen on the tuning half: {threshold}")
    p, r, wrong = measure(held, threshold)
    print(f"Held-out half: precision {p:.2f}, recall {r:.2f}, wrong suggestions {wrong}")
    for kind in ("copied", "edited", "paraphrased", "unrelated"):
        part = [x for x in held if x["kind"] == kind]
        hits = sum(x["score"] >= threshold and (x["source"] is None or x["found"] == x["source"]) for x in part)
        print(f"  {kind:12} {'wrongly flagged' if kind == 'unrelated' else 'recovered':16} {hits} of {len(part)}")


if __name__ == "__main__":
    main()

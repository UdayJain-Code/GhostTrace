"""Builds the synthetic PDFs used by the demo and the tests. All content is invented."""
from pathlib import Path

import pymupdf

CSS = """
* { font-family: sans-serif; }
body { font-size: 10.5pt; line-height: 1.5; color: #1b2a30; }
h1 { font-size: 23pt; line-height: 1.15; margin: 0 0 4pt 0; color: #0a2a33; }
h2 { font-size: 12.5pt; margin: 17pt 0 4pt 0; color: #0a2a33; }
p { margin: 0 0 8pt 0; }
.meta { color: #5c6f76; font-size: 9pt; margin-bottom: 14pt; }
li { margin-bottom: 4pt; }
"""

DOCS = {
    "Project_Aurora_brief.pdf": """
<h1>Project Aurora</h1>
<p class="meta">Launch brief, version 3. Confidential: product and operations leads only.</p>
<p>Aurora brings our cold-chain sensor kit to hospital pharmacies. This brief covers the first
city, the people involved and what has to be true before we ship.</p>
<h2>Pilot</h2>
<p>The Jaipur pilot starts on 14 May.</p>
<p>Six pharmacies have agreed to take part. Each one receives four sensors, one gateway and a
printed quick-start card. The pilot runs for eight weeks and ends with a joint review.</p>
<h2>Budget</h2>
<p>The approved pilot budget is Rs 18.4 lakh.</p>
<p>Hardware takes the largest share, followed by field support. Spending above the approved
amount needs a written note from the programme lead.</p>
<h2>Before launch</h2>
<ul><li>Finish the enclosure drop test and file the report.</li>
<li>Train two field engineers for on-site support.</li>
<li>Agree the data-handling terms with each pharmacy.</li></ul>
<h2>Communication</h2>
<p>Do not share dates or partner names outside the launch team until the announcement is
approved. Questions go to the programme lead.</p>
""",
    "Lab_4_corrosion_results.pdf": """
<h1>Lab 4 corrosion results</h1>
<p class="meta">Internal test summary. Not for release before the review meeting.</p>
<p>We exposed three coating batches to a salt-spray chamber and checked them every week for
blistering, rust creep and loss of adhesion.</p>
<h2>Findings</h2>
<p>Batch 7 failed the 90-day corrosion test on day 61.</p>
<p>Batches 5 and 6 finished the full period with light surface marks and no loss of adhesion.
The failure in Batch 7 began at the panel edge and spread inward.</p>
<h2>Next steps</h2>
<ul><li>Repeat the Batch 7 run with sealed panel edges.</li>
<li>Send one failed panel for cross-section imaging.</li>
<li>Hold the supplier discussion until the repeat run is complete.</li></ul>
""",
    "Northstar_pricing_note.pdf": """
<h1>Northstar pricing note</h1>
<p class="meta">Draft for the leadership team. Do not forward.</p>
<p>This note sets out the plan changes for the coming financial year and the order in which
customers will hear about them.</p>
<h2>Enterprise plan</h2>
<p>The enterprise plan moves to Rs 4,20,000 a year from 1 April.</p>
<p>Existing customers keep their current price until renewal. Account managers will call each
customer before any written notice goes out.</p>
<h2>Starter plan</h2>
<p>The starter plan does not change. We will review it again after two quarters of usage data.</p>
""",
}


def build(html: str) -> bytes:
    import io

    buf = io.BytesIO()
    story = pymupdf.Story(html=html, user_css=CSS)
    writer = pymupdf.DocumentWriter(buf)
    page = pymupdf.paper_rect("a4")
    area = page + (64, 62, -64, -62)
    more = 1
    while more:
        dev = writer.begin_page(page)
        more, _ = story.place(area)
        story.draw(dev)
        writer.end_page()
    writer.close()
    return buf.getvalue()


if __name__ == "__main__":
    out = Path(__file__).parent
    for name, html in DOCS.items():
        (out / name).write_bytes(build(html))
        print(name)

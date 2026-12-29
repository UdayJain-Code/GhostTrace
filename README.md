# GhostTrace

[**Open the live demo ↗**](https://ghosttrace-fau8.onrender.com/) · [Architecture](#architecture) · [Results](#results) · [Run locally](#run-locally) · [Team](#team-contributions)

[![CI](https://github.com/UdayJain-Code/GhostTrace/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/UdayJain-Code/GhostTrace/actions/workflows/ci.yml)

> “The Jaipur pilot starts on 14 May.”

**One sentence lands in a shared inbox. Which PDF did it come from?**

GhostTrace can trace a copied sentence back to a marked line in a PDF. It checks whether the owner allowed that document at the destination and shows the analyst redacted evidence. A visible code and a second copy embedded in the words let the trace survive deletion of the visible code in supported viewers.

![GhostTrace UV view showing the hidden marker and the source line in Project Aurora](docs/screenshots/hidden-mark.png)

## Try it with Project Aurora

[Open GhostTrace](https://ghosttrace-fau8.onrender.com/) and choose **Enter as document owner**. The shared demo uses synthetic files. Allow about a minute for the first visit if Render is asleep.

1. On **Overview**, select **Register the brief**. Select the Jaipur sentence and click **Mark line**.
2. Set **Shared Inbox** to **Not allowed** and **Team Folder** to **Allowed**.
3. Download the marked copy. Open it in Chrome or Firefox, copy the Jaipur line, and paste it into **Destinations**.
4. Send it to **Shared Inbox** to trigger an alert. Send the same message to **Team Folder** to see a logged event.
5. Paste the marked line again, delete the visible code, and send it to **Shared Inbox**. Press **U** outside the text box to reveal the hidden mark.

**Try the boundary case.** Retype the sentence by hand. Both marks disappear. A similarity search may suggest a source, but that suggestion alone never triggers an alert.

| Document owner | Security analyst |
| --- | --- |
| ![Overview mapping documents to the shared inbox and team folder](docs/screenshots/overview.png) | ![Incident review with redacted evidence](docs/screenshots/incident.png) |
| Follow a document across destinations. | Review the evidence and the rule that applied at the time. |

## Architecture

```mermaid
flowchart TD
    UI["React + TypeScript dashboard"] --> API["FastAPI routes and role checks"]
    API --> REG["PDF registration and line marking"]
    REG --> DB[("PostgreSQL registry")]
    API -->|Test message| IN["Message and attachment processing"]
    CON["Python folder or IMAP connector"] --> IN
    IN --> MATCH["Marker and file fingerprint lookup"]
    DB --> MATCH
    MATCH -->|Registered match| POL{"Owner permits sharing here?"}
    POL -->|Yes| LOG["Log event"]
    POL -->|No or missing rule| ALERT["Incident with redacted evidence"]
    LOG --> AUDIT["Hash-chained audit history"]
    ALERT --> AUDIT
```

Follow a message through [ingestion](backend/app/services/monitoring.py), [source matching](backend/app/services/matching.py), [sharing rules](backend/app/services/policy.py) and [audit history](backend/app/services/audit.py).

1. **Mark.** Each marked line gets a random 128-bit code. The registry stores only the code's SHA-256. The marked copy is redrawn from the original with a new text layer, and the code sits directly after the line, so copying the line from a PDF viewer copies the code too. The same code is also spelled in invisible characters inside two of the line's words. The original is never changed.
2. **Match.** Incoming text and attachments (PDF, Word, PowerPoint, Excel, saved emails, text) are checked for visible and hidden codes with one indexed lookup. Attachments are also compared by SHA-256, so a renamed file still matches.
3. **Decide.** For active markers and matched files, allowed destinations are logged. A missing or restrictive rule opens an incident. The rule in force is saved with the decision.
4. **Prove.** Every step joins a hash-chained audit history. *Check for tampering* recomputes the chain and names the first altered entry.

Analysts see redacted evidence and a page's layout, never its text. The server enforces this, not only the interface.

## Results

**14 of 14 checks passed on the live deployment.** To reproduce the run, sign in as owner and select **Validation → Run all checks**. The [validation service](backend/app/services/validation.py) rolls back its test transaction so the demo stays clean.

<details>
<summary>View validation screenshot</summary>

![Validation cases with expected and observed outcomes](docs/screenshots/validation.png)

</details>

Measured on 29 December 2026 on a 2-core Linux machine with Python 3.13 and PostgreSQL 19. All documents and messages are synthetic.

**The five cases from our pitch: all behave as planned.** The *Validation* screen reruns them live.

| Test input | Destination | Match | Action |
|---|---|---|---|
| Unrelated message | Shared inbox | None | No alert |
| Renamed original file | Shared inbox | File hash | Alert |
| Marked Jaipur line | Shared inbox | Marker | Alert |
| Same marked line | Team folder | Marker | Log only |
| Jaipur line without its marker (retyped) | Shared inbox | None | No alert (known miss) |

**The hidden mark survives copying.** We marked 112 lines in 9 PDFs, with font sizes from 6 to 26 points, and read them back with the engines that Chrome (PDFium) and Firefox (pdf.js) use. All 112 kept the hidden code in both. In our Jaipur test, copying only the first two words or only the last five was enough. Viewers built on Poppler, common on Linux, keep the visible code but lose the hidden one. We have not tested Adobe Acrobat, Apple Preview or every chat app; some may strip invisible characters.

**Median lookup stayed near 1 ms in this test.** 500 marker lookups at each size (`python -m scripts.benchmark_lookup`):

| Registered markers | Median | 95th percentile |
|---:|---:|---:|
| 100 | 1.10 ms | 1.48 ms |
| 1,000 | 1.12 ms | 1.56 ms |
| 10,000 | 1.23 ms | 1.56 ms |
| 100,000 | 0.95 ms | 1.22 ms |

This is the lookup alone, not the whole request. We have not yet timed a person searching by hand, so we make no "times faster" claim.

**Can text similarity recover a line that lost both marks?** Partly. The analyst can ask for similar lines, which are shown as unverified and never raise an alert. On 30 held-out messages (`python -m scripts.evaluate_similarity`): precision 0.91, recall 0.67.

| Message type | Result |
|---|---|
| Copied word for word | 5 of 5 recovered |
| Lightly edited | 5 of 5 recovered |
| Paraphrased | 0 of 5 recovered |
| Unrelated | 1 of 15 wrongly suggested |

We wrote this small set ourselves, so treat it as a first signal, not a benchmark.

**Tests.** 54 backend tests pass on both PostgreSQL and SQLite, plus 7 frontend tests. They run the connector against a live server, a real folder and a small mail server. GitHub Actions repeats them on every push and also builds and starts the Docker image:

```bash
cd backend
pip install -r requirements-dev.txt
pytest
cd ../frontend
npm ci
npm test
```

Set `TEST_DATABASE_URL` to an **empty, throwaway** PostgreSQL database to run them there. The tests erase it.

## Run locally

**Docker with PostgreSQL**

```bash
git clone https://github.com/UdayJain-Code/GhostTrace.git
cd GhostTrace
docker compose up --build
```

Open http://localhost:8000.

**Without Docker** (Python 3.11+ and Node 20.19+; uses a local SQLite file unless `DATABASE_URL` is set):

```bash
cd frontend
npm install
npm run build
cd ../backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
alembic upgrade head
python -m app.seed
uvicorn app.main:app --port 8000
```

The Overview has a four-step guided demo. Enter with one click as the document owner or the security analyst. The password for `owner@ghosttrace.demo` and `analyst@ghosttrace.demo` is `ghosttrace-demo`. `python -m app.seed --reset` restores the starting data.

Press **U**, or use the switch in the sidebar, to turn on the UV lamp. It is the dark theme, and it is also how you see the hidden marks. Each row of bars is drawn from the real code.

For frontend work, run `npm run dev` in `frontend/` beside the backend. It forwards `/api` to port 8000.

## Connect a real folder or mailbox

In **Destinations**, choose **Connect a folder or mailbox**. The app gives you one Python file and the exact command. It needs Python 3.9 or newer and nothing else:

```bash
python ghosttrace_connector.py folder "C:/Shared/Team" --server http://localhost:8000 --key gtk_...
python ghosttrace_connector.py mailbox --host imap.gmail.com --user you@example.com --server http://localhost:8000 --key gtk_...
```

Files are only read, and mail stays unread. New alerts appear in the open dashboard within seconds, and in Slack-style chat if `ALERT_WEBHOOK_URL` is set. Use your own deployment for connected sources. Only monitor folders and mailboxes you own or are authorized to monitor.

## Limits

- Retyping or paraphrasing a line, or photographing the page, defeats both marks. So does an app that strips invisible characters after someone deletes the visible code.
- Tell people that copies are marked. Hidden marks in documents given to staff may need notice or consent where you work.
- Changing one byte of a file changes its SHA-256. Markers inside an edited copy still match.
- A match names the registered source. It does not identify who shared it, and a marker does not prove the words around it are unchanged.
- Test messages are simulations. Real folders and mailboxes are covered only where someone runs the connector. We tested the mailbox side against our own small mail server, not yet against Gmail or Outlook.
- *Request access restriction* records a request. It changes nothing in other systems.
- Someone who controls the database could rewrite the whole audit chain. Keeping the latest fingerprint elsewhere exposes that.
- Marked copies lose links, form fields and bookmarks, because each page is redrawn.
- Before real confidential documents go in, it still needs single sign-on, encryption of stored files with managed keys, backups, automatic retention rules and an independent security review.

## Security

- Every route checks the session and the role. Another owner's documents answer "not found".
- PDFs are processed in a separate process with time and memory limits, to limit resource use.
- Passwords use scrypt and guessing is slowed. Sessions are HTTP-only cookies, and requests from other sites are refused.
- Only digests of codes and connection keys are stored. Messages are checked, then discarded.
- Deleting a document erases its files and text. Incidents keep redacted evidence only.
- Logs hold paths, timings and request ids, never content. `/api/health` also checks the database.
- With `ENVIRONMENT=production`, demo mode is off unless you turn it on. Create real accounts with `python -m app.users`.

## Where things are

```
backend/app/services/   pdf, markers, matching, policy, monitoring, extract, sandbox, report, audit, similar, validation
backend/app/routers/    API routes (interactive docs at /docs)
backend/app/models.py   database tables, with migrations in backend/alembic/
backend/tests/          pitch cases, detection, access control and file handling
frontend/src/pages/     one file per screen
frontend/src/components GhostPage (a page without its text), Threads (the traced line), Signature (a hidden mark, drawn)
frontend/src/index.css  colours and motion for both themes
connector/              the one-file program that watches a real folder or mailbox
samples/                synthetic PDFs and the script that makes them
docs/DEMO.md            demo script and judge questions
```

Two choices differ from our Round 2 plan. File bytes live in a private database table rather than on disk, because free hosts wipe their disks. Several matches for one document in one message share a single incident, so one leak is one item to review.

## Deploy

`render.yaml` sets up the app and PostgreSQL on Render: push this repository to GitHub, then choose **New > Blueprint** in Render. The free database expires after 30 days, and a free service sleeps when idle, so open it a few minutes before a demo. The public demo lets anyone sign in: use synthetic documents only.

## Team contributions

**Team Low_Cortisol** · NSUT CodeSolstice · Wildcard track

| Contributor | Work |
| --- | --- |
| Team Low_Cortisol | Built the PDF marking and detection prototype, dashboard, connectors and validation cases. |
| [Uday Jain](https://github.com/UdayJain-Code) | Configured the local Docker setup, published the repository, coordinated collaborator access and deployed the web service and PostgreSQL database on Render. |

### Proposed Round 2 review assignments

| Team member | Review focus | What to verify |
| --- | --- | --- |
| [@Ansh-Goyal01](https://github.com/Ansh-Goyal01) | Frontend and PDF interaction | Select the Jaipur line, toggle UV view and check the downloaded PDF. |
| [@Rahul09-hash](https://github.com/Rahul09-hash) | Detection and sharing rules | Compare both destinations, remove the visible code and test a renamed file. |
| [@shivansh-star](https://github.com/shivansh-star) | Validation and analyst workflow | Run all 14 checks and inspect the redacted incident report and audit history. |
| [@UdayJain-Code](https://github.com/UdayJain-Code) | Deployment and integration | Check the public link, both demo accounts and the end-to-end walkthrough. |

[Demo walkthrough and judge questions](docs/DEMO.md) · [Contributor history](https://github.com/UdayJain-Code/GhostTrace/graphs/contributors)

## AI disclosure

Detection uses fixed rules and runs no AI model. We used ChatGPT and Codex for the pitch, and Claude to help build this prototype and its documentation. ChatGPT also assisted with the README, deployment guidance and demo video editing.

Fonts: Mona Sans, Newsreader and Geist Mono, all under the SIL Open Font License.

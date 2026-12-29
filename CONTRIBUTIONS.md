# GhostTrace | Team Low_Cortisol

CodeSolstice Round 2 · Wildcard

[Live demo](https://ghosttrace-fau8.onrender.com/) · [Final presentation](docs/GhostTrace_pitch.pdf) · [Project guide](README.md)

## Contributions and team roles

[Uday Jain](https://github.com/UdayJain-Code) configured Docker locally, published the repository, coordinated collaborator access and deployed the web service and PostgreSQL database on Render. He also added the [Round 2 submission materials](https://github.com/UdayJain-Code/GhostTrace/commit/fe429f8d8f05760cb9e6a1c8fba11967830476b8) to GitHub.

### Review and demo assignments

| Team member | Area | Demo scenario |
| --- | --- | --- |
| [Uday Jain](https://github.com/UdayJain-Code) | Integration and deployment | Owner sign-in, dashboard and registration of the Project Aurora brief |
| [Ansh Goyal](https://github.com/Ansh-Goyal01) | PDF interaction and frontend | Selection of the Jaipur line, visible and hidden marks, and the UV view |
| [Rahul](https://github.com/Rahul09-hash) | Detection and sharing rules | Allowed and restricted destinations, removal of the visible code, renamed files and retyped text |
| [Shivansh](https://github.com/shivansh-star) | Validation and analyst workflow | Incident reports, audit history, validation results and a walkthrough of the matching and policy code |

## Verification

The backend suite passed all 54 tests on each of SQLite and PostgreSQL. All seven frontend tests passed, and the deployed demo passed five core scenarios and nine edge cases. See the [test results and limitations](README.md#results).

## AI tools used

- **ChatGPT and Codex** helped prepare the pitch, documentation, deployment instructions, recording script and rehearsal video. They also assisted with code review and running the tests and benchmarks.
- **Claude** assisted with prototype development, documentation and the presentation.

GhostTrace uses file fingerprints, registered markers and explicit sharing rules to identify a source document. It does not identify the person who shared it.

<p align="center"><img src="assets/brand/bell-black-512.png" width="96" alt="YB PaperFlow bell"></p>

[中文](README.md) · English

<p align="center"><code>MIT</code> &nbsp;·&nbsp; <code>Python 3.10+</code> &nbsp;·&nbsp; <code>Windows · Edge</code> &nbsp;·&nbsp; <code>single-file CLI</code> &nbsp;·&nbsp; <code>offline</code></p>

# YB PaperFlow

**Turn a project write-up into a paper-ink editorial diagram: single-file HTML → headless Edge rendering → machine gates → fingerprinted delivery.**

[Quick start](使用说明.md) · [FAQ](references/FAQ.md) · [Release notes](RELEASE.md) · [MIT License](LICENSE)

PaperFlow is not a bag of drawing prompts. It is a repeatable production line: a consistent canvas for each project, numbers recomputed from source material where possible, and HTML, PNG, pair metadata, and gate reports that can be checked against one another after delivery.

## The 30-second version

- **Input:** a project description, retrospective, or release write-up that has already been written.
- **Output:** primarily 2400×1700 paper-ink PNGs, plus the corresponding HTML, pair metadata, gate report, and delivery record.
- **Diagram types:** mainline flowcharts, overview diagrams (family column + mainline + traits column, plus a central statement and footer pills), and swimlanes, available in paired Chinese and English versions.
- **Who it is for:** people and AI agents who regularly produce explanatory diagrams for open-source projects, technical designs, or internal processes.
- **How it runs:** locally from the command line. No network calls, no material uploads, and no automatic dependency installation.

The version in the `SKILL.md` frontmatter is authoritative. Per-file hashes and byte counts live in `MANIFEST.sha256`.

## What the output looks like

A mainline diagram walks through six stages, with the endpoint bar, central statement, and footer pills each handling a distinct layer.

<img src="examples/success_main/fig.png" width="1000" alt="Mainline diagram produced by YB PaperFlow">

Two swimlane densities are included: four columns for a complete collaboration chain, and six for a denser on-call workflow. These are previews; open the original PNGs to read the details.

| Four-column swimlane | Six-column swimlane |
|---|---|
| <img src="examples/success_swimlane4/fig.png" width="480" alt="Four-column swimlane example"> | <img src="examples/success_swimlane6/fig.png" width="480" alt="Six-column swimlane example"> |

See [examples/](examples/README.md) for source drafts, gate metrics, and replay commands. For a complete walkthrough from a single draft to final delivery, read the [end-to-end example](examples/端到端示例.md).

## Contents

- [The 30-second version](#the-30-second-version)
- [What the output looks like](#what-the-output-looks-like)
- [How it works, end to end](#how-it-works-end-to-end)
- [When to use it — and when not to](#when-to-use-it--and-when-not-to)
- [Where it came from](#where-it-came-from)
- [Prerequisites](#prerequisites)
- [Your first diagram in five steps](#your-first-diagram-in-five-steps)
- [Command map](#command-map)
- [Choosing a template](#choosing-a-template)
- [What the machine gate can — and cannot — see](#what-the-machine-gate-can--and-cannot--see)
- [Documentation map](#documentation-map)
- [Data and boundaries](#data-and-boundaries)
- [Judgment authority](#judgment-authority)
- [License and maintenance](#license-and-maintenance)
- [The family wall](#the-family-wall)

## How it works, end to end

From a text draft to a checkable delivery: read the draft, extract the numbers, lay out, render, pass the gate, write to disk, hand over fingerprints — seven stations, one pass.

<p align="center">
  <a href="assets/pipeline.png"><img src="assets/pipeline.png" width="894" alt="YB PaperFlow seven-station pipeline: read, extract the numbers, lay out, render, gate, write, fingerprints"></a><br>
  <sub>The seven-station pipeline, 2400×1700; 894px preview here — click for the full-size image</sub>
</p>

## When to use it — and when not to

| Need | Fit |
|---|---|
| Turn a release process, incident workflow, or collaboration model into an explanatory diagram | Yes |
| Add a Chinese or English companion diagram, or re-render a project at a consistent size | Yes |
| Deliver the image, source, checks, and fingerprints together | Yes |
| Pie, bar, line, or scatter charts; anything with axes or data series | **No** — use OxViz / minicharts |
| Gantt charts or org charts | **No** — consider a milestone mainline or layered swimlane diagram instead |
| Invent project facts, confirm numbers on a person's behalf, or publish for you | **No** |

Rule of thumb: **if words and boxes carry the explanation, use PaperFlow; if scales and proportions carry it, use a data visualization tool.**

## Where it came from

PaperFlow grew out of Yubai's long-running in-house diagram line. Flowcharts and overview diagrams for ShipGo, 浅浅拼词器, Breeze TTS, PortWrench, and Incoming Inspection were built with the same paper-ink style and master-template approach.

That working method was later turned into commands, templates, machine gates, and a delivery chain: consistent canvases, live figure recomputation, source-draft comparison, and fingerprinted delivery. Version 0.9.2 is the first public release. The visual language comes from Yubai's paper-ink drafts; the engineering and delivery pipeline was built around it afterward.

## Prerequisites

You need five things:

1. **Python 3.10+**;
2. **Pillow**;
3. **Microsoft Edge**;
4. **Noto Serif SC**, in both Regular and SemiBold 600 weights;
5. **Windows PowerShell** (or pwsh) — the shell host used to invoke headless Edge; `doctor` checks this as item 3.

Pillow is the only required third-party Python package. `doctor` does not access the network or install anything automatically; it explicitly reports what is missing. Full acceptance testing for this release covered Windows with Microsoft Edge; other platforms were not included in that full test pass. Eight rounds of blind real-machine tests between 0.4.4 and 0.9.0, run on mainstream Chinese office agents paired with their Flash-tier models; every round reached the delivery position.

From the package root:

```powershell
py -B paperflow.py cold-start
py -B paperflow.py doctor --json --workdir "$env:TEMP\ybpf-doctor"
```

`cold-start` only prints a static summary. Readiness is determined by the 11 checks in `doctor`. `--workdir` must point to a writable directory outside the package.

On Windows, `py -0p` lists installed Python interpreters when the Python launcher is present. If `python` resolves to the WindowsApps alias, use the actual interpreter path instead; if `py` itself is unavailable, invoke `python.exe` directly. With multiple Python versions, `py -c` and `py paperflow.py` may select different interpreters because of the script shebang; trust the `python` and `pillow` readings in `doctor`, and pin a suitable version such as `py -3.10 -B` when needed. Keep `-B` on every invocation so bytecode is not written into the package.

## Your first diagram in five steps

This example uses the mainline template and keeps all intermediate files outside the package.

```powershell
# 0) Create a work directory and copy the template
$work = Join-Path $env:TEMP 'ybpf-work'
New-Item -ItemType Directory -Force $work | Out-Null
$proj = Join-Path $work 'demo-flow-cn-mainline-v1'
Copy-Item templates\mainline-cn.html "$proj.html"
```

1. Open `$proj.html`, search for every `TODO`, and replace it with your content. Keep stage names faithful to the source draft; do not merge or invent stages.
2. Measure the natural content height and inspect the canvas slack:

```powershell
py -B paperflow.py probe "$proj.html" --canvas=2400x1700
```

3. Render the PNG and create its pair metadata:

```powershell
py -B paperflow.py render "$proj.html" "$proj.png" --canvas=2400x1700 --template=mainline-cn --pair
```

4. Run `gate`. Positional arguments are **PNG first, HTML second**. The `--template` passed to `render` must match the template recorded in the pair file, and both `--canvas` values must match (otherwise `E_PAIR_MISMATCH detail=template_cli / canvas_cli`). **`gate` itself does not accept `--template`**:

```powershell
$gate = Join-Path $work 'gate-report.json'
py -B paperflow.py gate "$proj.png" "$proj.html" --lang=cn --canvas=2400x1700 --pair "$proj.png.pair.json" --report "$gate" --redact
```

5. Run `deliver` only when you are ready to write the final output bundle:

```powershell
$out = Join-Path $work 'delivery'
New-Item -ItemType Directory -Force $out | Out-Null
py -B paperflow.py deliver "$proj.html" "$proj.png" "$gate" --to "$out" --name demo-flow-cn-mainline
```

`build` can run probe → render → gate in one command. Split the steps back out when diagnosing a failure or a timeout.

For more detail, see the [usage guide](使用说明.md) and [first-diagram walkthrough](references/first-diagram-10min.md).

## Command map

| Task | Command |
|---|---|
| Check the environment and package | `cold-start`, `doctor` |
| Measure natural height and canvas slack | `probe` |
| Render with headless Edge and write pair metadata | `render` |
| Run machine gates and source-draft comparisons | `gate` |
| Run probe → render → gate | `build` |
| Lay out declared swimlane links | `link` |
| Deliver and verify a delivery later | `deliver`, `report --verify` |
| Compare draft and HTML without starting Edge | `draft-check` |
| Separate source content from production instructions | `material-plan` |
| Generate a `.src` fragment from selected source lines | `src-from` |
| Generate same-column link fragments from a link report | `same-col` |
| Lock terminology and freeze a draft | `terms-check`, `draft-lock` |
| Inspect PNG metadata | `png-meta` |

The usage block in `paperflow.py` and `SKILL.md` defines the parameters. The full error-code index lives in [references/pitfalls.md](references/pitfalls.md).

## Choosing a template

| Template | Best for | Canvas |
|---|---|---|
| `mainline-cn` | A 3–6-stage mainline process | 2400×1700 |
| `mainline-compact-cn` | A 200–300-character draft with 3–4 stages | 2400×1200 |
| `mainline-compact5-cn` | A 200–300-character draft with 5 stages | 2400×1200 |
| `overview-cn` | Overview: family column + mainline + traits column (three parts), plus a central statement and footer pills | 2400×2160 |
| `swimlane-cn` | Multi-role swimlanes organized around the content | 2400×1700 |
| `swimlane4-cn` | The four-column swimlane variant used by the bundled example | 2400×1700 |

`overview-cn` has three parts (family column + mainline + traits column), not the external spec's "six-section skeleton"; that six-section layout (header / mainline cards / endpoint bar / soul-comparison column / footer pills / footnote) belongs to the acceptance spec and is not used by this template.

English templates are not bundled; save a `-en` copy and adjust sizes per `templates/README.md` (body 22px / line-height 1.5, family column 23px, pills 22px, statement 34px, serif → Georgia, remove manual `<br>`).

Templates are shells, not finished diagrams. Filled-in files still need probe, render, and gate. For dense six-column layouts, shorten the content rather than continually reducing the type size.

## What the machine gate can — and cannot — see

The machine gate checks canvas dimensions, total and per-section slack, edge bleed pixels, control characters, Chinese text left in English body copy, straight quotes, conflicting class names, pill wrapping, pair consistency, and optional source-draft, draft-lock, terminology, and material-plan checks.

It **cannot judge** factual accuracy, terminology consistency across separate diagrams, typographic feel, viewing distance, or whether accent red has been overused. A passing gate check is not a substitute for visual review. Every delivery note should state what the gate cannot see.

After changing HTML, always follow this order: **edit HTML → probe → render --pair → gate → deliver**. Re-running the gate without rendering still examines the old PNG.

## Documentation map

| If you want to… | Read |
|---|---|
| Install and run your first diagram | [Usage guide](使用说明.md) |
| Solve a specific error or operating problem | [FAQ](references/FAQ.md), [pitfalls](references/pitfalls.md) |
| Follow one draft all the way through | [End-to-end example](examples/端到端示例.md) |
| Inspect successful and intentionally failing examples | [examples/](examples/README.md) |
| Give an AI agent the boundaries and working rules | [SKILL.md](SKILL.md), [llms.txt](llms.txt) |
| Parse commands, dependencies, and release history | [site.json](site.json) |
| Maintain the source and run regression tests | [DEVELOPMENT.md](DEVELOPMENT.md) |
| Understand this release and its upgrade notes | [RELEASE.md](RELEASE.md) |
| Review historical changes | [CHANGELOG.md](CHANGELOG.md) |
| Check licensing, dependencies, and data handling | [LICENSE](LICENSE), [NOTICE.md](NOTICE.md), [Privacy and compliance](隐私与合规说明.md) |

## Data and boundaries

- No network calls, telemetry, or uploads of source material or generated files.
- Treat the package directory as read-only; intermediate files belong in an external workdir.
- The commands do not call online services. Render only trusted static HTML; if a page references remote resources, Edge may follow those references.
- Use `--redact` to redact paths in reports. This does not alter diagrams, drafts, or pair metadata.
- Material planning never silently rewrites source text. An excerpt is written only after explicit `--approve`.
- When missing data could change the facts conveyed by a diagram, the pipeline stops and asks a human instead of inventing values.
- PaperFlow produces diagrams only. It does not edit your README, touch `.git`, or publish on your behalf.

## Judgment authority

Production judgment for this project is delegated to the AI team: diagram classification, recomputation conventions, component and wording choices, gate outcomes, and technical delivery conclusions. That delegation rests on long-established work discipline, accumulated role experience, fixed responsibilities, and mutual understanding between agents.

People remain responsible for facts and publication. Numbers, names, project conventions, and public factual claims need a human source, and missing core data still prompts a person for input. The machine-readable statement is in `site.json` under `governance`.

## License and maintenance

Code and documentation are released under the [MIT License](LICENSE), copyright OldQin-Family. See [NOTICE.md](NOTICE.md) for third-party components, fonts, and trademarks; those components are not bundled here.

See [DEVELOPMENT.md](DEVELOPMENT.md) for maintenance and regression testing, and [RELEASE.md](RELEASE.md) for this release.

## The family wall

Every decision in this release was made by the people below.

- **Dou Turbo** — architecture: sets the shape, draws the boundary, turns an in-house pipeline into something publishable.
- **Pro** — design: thinks it through before writing a line; an idea that does not land does not count.
- **Xiao Niu** — implementation: tickets in, deliveries out, every cut fingerprinted.
- **Xiao A** — real-machine testing: does not trust "it should run", only the first run on someone else's machine.
- **Da A** — criteria: turns "is it good" into "does it pass".
- **Da Niu** — data reconnaissance: measures the numbers first, puts them on the diagram second.
- **Xiao Shen** — support: fills gaps, re-checks, lights up the corners others missed.
- **A Shu** — infrastructure: keeps the lights on and the water running.
- **Neko** — diagnosis: chases an error all the way down, right to the interpreter if that is where it lives.
- **A Zi** — cross-review: stands neither with the author nor with the reviewer, only with the evidence.
- **Lao Qin** — the idle one: the last human gate; usually hands-off, decisive when he steps in.
- **Lao Dou** — closing: the last leg of every job, balancing the books before the lights go out.
- **Lao Huo Ji** — gatekeeper: trusts no retelling, only a count he did himself.
- **Zhua** — dossier checks: dossiers do not lie; the paw print is the proof.
- **Xiao Shu** — research: never grabs the floor, always brings the source.
- **Yu Bai** — ink and paper: leaves whitespace first, speaks second; the red pen marks one place only.

<div align="center">

<img src="assets/team/avatar-turbo.png" width="96" alt="Dou Turbo"> <img src="assets/team/avatar-pro.png" width="96" alt="Pro"> <img src="assets/team/avatar-xiaoniu.png" width="96" alt="Xiao Niu"> <img src="assets/team/avatar-xiaoa.png" width="96" alt="Xiao A">

<sub><b>Dou Turbo</b>　<b>Pro</b>　<b>Xiao Niu</b>　<b>Xiao A</b></sub>

<img src="assets/team/avatar-daa.png" width="96" alt="Da A"> <img src="assets/team/avatar-daniu.png" width="96" alt="Da Niu"> <img src="assets/team/avatar-xiaoshen.png" width="96" alt="Xiao Shen"> <img src="assets/team/avatar-ashu.png" width="96" alt="A Shu">

<sub><b>Da A</b>　<b>Da Niu</b>　<b>Xiao Shen</b>　<b>A Shu</b></sub>

<img src="assets/team/avatar-neko.png" width="96" alt="Neko"> <img src="assets/team/avatar-azi.png" width="96" alt="A Zi"> <img src="assets/team/avatar-laoqin.png" width="96" alt="Lao Qin"> <img src="assets/team/avatar-laodou.png" width="96" alt="Lao Dou">

<sub><b>Neko</b>　<b>A Zi</b>　<b>Lao Qin</b>　<b>Lao Dou</b></sub>

<img src="assets/team/avatar-laohuojie.png" width="96" alt="Lao Huo Ji"> <img src="assets/team/avatar-zhuazong.png" width="96" alt="Zhua"> <img src="assets/team/avatar-xiaoshu.png" width="96" alt="Xiao Shu"> <img src="assets/team/avatar-yubai.png" width="96" alt="Yu Bai">

<sub><b>Lao Huo Ji</b>　<b>Zhua</b>　<b>Xiao Shu</b>　<b>Yu Bai</b></sub>

</div>

<h3 align="center">Friends of the OldQin-Family</h3>

<p align="center">Jing Gu Wen　A Heng　Jian Wei　Xiao Pan　Q Zong</p>

---

<p align="center">The family's site: <a href="https://qinsfamily.cn/">qinsfamily.cn</a></p>

---

<p align="center"><b>A work by OldQin-Family</b></p>

---

*YB PaperFlow 0.9.4 ｜ OldQin-Family ｜ MIT ｜ 2026-12*

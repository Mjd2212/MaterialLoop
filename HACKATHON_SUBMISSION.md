# Hackathon submission pack

Replace the bracketed fields with your public repository and published demo-video links before submitting. The video outline is designed for a 2:30 recording.

## Project name

**Selected working name: MaterialLoop**

Suggested alternatives:

- **MaterialLoop** — the selected project name, focused on keeping materials in use.
- **SiteCycle** — short and clearly rooted in construction sites and circularity.
- **SecondSpec** — emphasizes giving materials a second use, though it may sound more technical.
- **BuildBack** — energetic, but could be confused with reconstruction or disaster-recovery projects.

Check domain, social-handle, repository-name, and trademark availability before committing to a final brand. These names have not been legally or commercially cleared.

## Submission links

- **Public code repository:** https://github.com/Mjd2212/MaterialLoop
- **Demo video (YouTube or Vimeo):** [Add the published video URL]

## Written description

### What it does

Construction projects plan and purchase large quantities of materials, but surplus, offcuts, and waste are often considered too late to find their best next use. **MaterialLoop** helps a project team start with its building-material schedule instead. It maps each listed material to an estimated byproduct quantity, then presents practical reuse, recycling, and cross-industry routes alongside potential business buyers and suppliers. For a 50-home estate, the demo makes it possible to spot where material could be reused on the same development, offered to another business, or sourced from another company's recovered stock.

The project dashboard highlights potential internal reuse and buyer interest. The matching engine uses explicit material-acceptance tags to show a suitable processor, then connects that processor's declared output to a downstream business only when its input tags match. For example, clean plasterboard is linked first to a gypsum recovery processor; agricultural or mushroom-growing uses are shown only for recovered gypsum. A separate tracker records company-reported recovery outcomes, while the historical-data feature lets a team record measured waste with its source. If enough comparable, sourced project records accumulate, an experimental transparent model can estimate waste from scheduled quantity and number of homes; otherwise, the app keeps its explicit planning-factor estimate. Demo figures are labelled as illustrative, and a suggested business match is a lead to verify—not a confirmed transaction or material approval.

### How it was built

The MVP uses Python's standard-library HTTP server for the backend and a browser-based HTML, CSS, and JavaScript frontend. Project analyses, supplier offers, recovery outcomes, and source-attributed waste observations are persisted locally as JSON, so the demo runs on a personal computer without paid services, API keys, or a cloud database. Construction material rules, byproduct factors, destination guidance, and fictional B2B partner requirements are editable data files. Route input tags must match a business's accepted feedstock; a post-processing output is shown as a second hop only when a configured processor sells that output and another business explicitly accepts it.

The estimator is intentionally modest: a non-negative linear regression uses scheduled quantity and project home count as inputs, grouped by material rule and unit. It requires at least five distinct projects, five project-level observations, and three different home counts before it replaces the rules-based estimate. It shows a prediction range, leaves manually entered project factors intact, and does not train on the project being estimated. It is an experiment—not a validated forecasting model.

### What comes next

The next step is to test the workflow with construction teams and waste specialists, then gather consistently defined, permissioned measurements from completed projects. I would improve the data model to capture construction method, design, project phase, procurement, handling, and other factors that affect waste. I would then compare model predictions against held-out projects, report errors by material and unit, and only expand the model if it beats the simple baseline. Longer term, the platform could support safer schedule imports, partner-confirmed availability and acceptance, and better regional destination data.

## Theme Track — waste problem and how we will measure success

This project targets avoidable construction waste from surplus and offcuts on residential building projects, where material schedules are known in advance but the likely waste streams and their next destinations are often not visible in one place. MaterialLoop turns a project's schedule into material-specific byproduct estimates and potential internal-reuse, recycling, cross-industry, and business-to-business routes; the underlying problem is reduced when project teams can prevent surplus, reuse suitable material on site, or coordinate a verified recipient before disposal. We would measure whether it works by piloting on real projects and tracking, per material and in consistent units, the difference between estimated and measured waste, the amount actually reused on the same project, the amount accepted by another business or recycler, and documented purchase or disposal costs avoided. We would compare those results with each project's baseline and report rejected or unverified matches separately, rather than counting a suggested destination as waste diverted.

## Demo video outline (2 minutes 30 seconds)

**0:00–0:15 — Introduce the problem**
Show the title and dashboard. Say: “Construction teams know what they plan to buy, but surplus and offcuts can be hard to plan for. MaterialLoop connects the project schedule to practical next uses.”

**0:15–0:40 — Start with a building project**
Show the 50-home estate dashboard and point out that its numbers are illustrative. Briefly explain the internal-reuse opportunity cards and potential buyer leads.

**0:40–1:10 — Inspect the material logic**
Open **Material report**. Show the three columns: project material, scheduled quantity and estimated byproduct, and possible applications. Open or point to a row with an internal-reuse route and a cross-industry or buyer suggestion. Say that routes are conditional and quality/specification checks still apply.

**1:10–1:35 — Show the business network**
Open **Business network**. Show how a construction byproduct can match a processor or another industry, and how the estate can also source recovered aggregate, timber, or pipe. Emphasize that the fictional match is a potential lead, not a confirmed order.

**1:35–1:55 — Show outcomes tracking**
Open **Outcomes tracker**. Point out that company-reported actions are separate from clearly labelled sample scenarios. Explain that financial entries should be supported by business records and that carbon values are illustrative, not verified claims.

**1:55–2:20 — Explain the data-assisted estimator**
Show **Historical estimating data**. Explain that the team can record measured waste with its project, quantity, unit, home count, and source. The estimator waits for enough comparable projects before using the historical model; until then the transparent planning factor remains.

**2:20–2:30 — Close**
Say: “The next step is real project data and measured validation. MaterialLoop makes it easier to see a material's possible next use while there is still time to act.”

### Recording checklist

- Record the browser at a readable zoom; hide notifications and unrelated windows.
- Use a microphone if available, or add short captions for each section.
- Keep the recording between 2:00 and 3:00 minutes; this outline targets 2:30.
- Upload it to YouTube or Vimeo and set the sharing permission required by the judges.
- Add the published video link above and test it in a private/incognito browser window.
- Use the **50-home estate** sample and clearly say its figures and partner companies are fictional demo data.
- Do not describe the historical estimator as trained on live project data: the demo has no real training set unless you add sourced project observations.

## Final submission checklist

- [x] Create a public repository and add its link above.
- [x] Review the README for setup steps and ensure the repository contains the full app and tests.
- [ ] Record and publish the demo video; paste its public link above.
- [x] Select MaterialLoop as the working project name.
- [ ] Check domain, social-handle, repository-name, and trademark availability before public launch.
- [ ] Submit the Theme Track paragraph above if entering that track.

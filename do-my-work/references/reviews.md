# Independent reviews

Read this before running a review that step 6, a stage end or spec review ([multi-stage.md](multi-stage.md)), or a workstream ([director.md](director.md)) requires. Without subagents, [runtimes.md](runtimes.md) says how to review instead.

## Lenses and reviewers

Choose lenses by what the change touches: correctness always; security when it touches authentication, authorisation, secrets, payments, or untrusted input reaching queries, shells, file paths, or HTML; user experience and visual consistency when users will see it. Run each selected lens as its own fresh adversarial reviewer with the reviewer brief ([briefs/reviewer.md](briefs/reviewer.md)), in parallel where supported, and wait for all of them before acting on findings.

Give each reviewer the requirements, acceptance criteria, relevant code and the diff, constraints, the test, lint, type-check, and build results, any accepted-issues record, the decisions log when there is one (model C), and its lens, **not the implementer's reasoning or conclusions**. Call a decision agreed, or say it was presented, only when it appeared in a message you sent the user or a question they answered; list your other technical decisions, without their reasoning, under a heading marking them as the implementer's, for the reviewer to challenge. Take the diff:

- From the commit the work started from: its branch's base commit, or the step 1 baseline for work in the user's checkout, so the user's own uncommitted work stays out of it.
- For a later stage's review, from the commit the previous stage's review covered; the final review uses the effort branch's base commit (`multi-stage.md`, "Stage ends").
- For a model C workstream, from where it last met the effort branch: `git diff <effort branch>...<commit>`.

## Acting on findings

Reviewers grade each finding blocking (it breaks an acceptance criterion, or adds a regression or security problem; for the plan lens, also the further grounds the reviewer brief gives) or non-blocking. The responsible implementer fixes code; you decide integration and disposition.

- Reject a finding only with evidence it is wrong that the reviewer could have checked: a file, test output, the specification, the accepted-issues record, or the decisions log. If only something the reviewer was not given refutes it, such as a remark from the user in chat, ask the user whether the finding stands.
- Never downgrade a blocking finding yourself. Fix it, reject it with evidence (including evidence that it meets none of the blocking grounds for its lens), or get the user's acceptance as below.
- A finding you rejected that a later review raises again stays rejected unless it brings new evidence or the code it concerns has changed since.
- A confirmed blocking finding left unfixed needs the user's acceptance; record it and its assumptions in the progress file for multi-stage work, otherwise in the report, and never in the approved specification.
- Fix a non-blocking finding when it is in scope and the benefit justifies the effort and regression risk; otherwise leave it for the final report.
- Retest confirmed blocking defects, and have the lens that raised a blocking finding review its fix: the finding and the code the fix changed, including whether the fix adds more than the finding needs, not the whole change again.
- Respect explicitly accepted issues only while their documented assumptions hold; do not accept risks on the user's behalf.

Repeated review rounds can stall; SKILL.md step 6, "Stalls", says when.

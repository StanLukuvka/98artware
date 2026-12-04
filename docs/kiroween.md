# How Kiro was used to build art98

A summary of the development journal kept for the
[Kiroween 2026](https://kiroween.devpost.com/) hackathon (category: Resurrection). The journal
recorded every Kiro run as it happened: what it was asked, how long it took, what it got right
and wrong, and what was checked afterwards. This page keeps the facts and drops the detail.

The prompts, logs and timings behind it are private working files. What they produced is
public: the specs, steering and hooks in [`.kiro/`](../.kiro/), and the Kiro Crew app's in
[98artware-kirocrew](https://github.com/StanLukuvka/98artware-kirocrew/tree/main/.kiro).

## Who did what

- **6 to 16 November: Claude Code.** The first version of art98 was built with Claude Code: the
  VM preparation and the `ready` snapshot, the guest agent, the Scene API and `art98 render`,
  saved states and sections, the docs and the gallery. No Kiro was involved. The repository
  started empty on 6 November, with no starter kit or template.
- **From 17 November: Kiro joins.** Steering first, then hooks, then the first spec.
- **20 to 25 November: mixed.** Claude Code built the desktop and taskbar options from Kiro's
  spec (#44) and the first desktop-and-names change (#45).
- **From 26 November: Kiro builds.** After the A/B test below, the owner asked that Kiro alone
  write feature code. Claude Code writes Kiro's prompts, checks its claims against the code and
  the VM, runs the renders, and makes the GIFs and stills.

Other tools: Claude Code ran with the owner's lean-adversarial-dev workflow plugin, and Hermes
Agent with free hosted models did some bounded tasks before 26 November.

## How Kiro was run

- kiro-cli 3.3.0 to 3.8.2, almost always headless (`--no-interactive`), with a narrow
  `--trust-tools` list and no shell unless a build needed one.
- `/spec new <name>` works as the first line of a headless prompt, and `/spec <name>` reopens a
  spec for the next round.
- Headless runs need `disclose_context` trusted, or auto-loaded steering is denied.
- Every run was timed, with `/proc/pressure/cpu` noted beside it because the host is shared.
- Kiro IDE, Kiro Web and Kiro powers were not used.

## Steering (17 and 18 November)

Seven files in `.kiro/steering/`: one always loaded, five that load for matching files, and
one loaded by its description for design questions. Claude Code drafted them from the agent
guide; they were then tested against kiro-cli.

- **A control test.** Asked to bake a wallpaper into the snapshot, Kiro without steering
  recommended the edit. With steering it said no, pointed to the supported way, and found a
  real bug the idea would cause.
- **A description that was too broad** made Kiro load a 440-line file on every task. Narrowing
  it fixed that.
- **Stale steering is worse than none.** A version written on an old branch made Kiro deny that
  art98 could save a scene's state. It could.

## Hooks (18 November)

- A PreToolUse guard blocks starting a Windows install, killing QEMU, and writing into or
  committing the folder that holds the installed OS.
- A Stop hook runs ruff, the guest build and the unit tests for the areas a change touched.
- **Measured:** a failing save hook ran, but its message never reached the agent, so every
  check moved to the Stop hook. A Stop hook's message reached the agent on exit 1 but not on 2.
- In the first `/spec run`, the guard checked 268 tool calls and blocked none of them wrongly.
  In a later run, the Stop hook caught a module-name clash and Kiro fixed it in the same run.

## Specs

Eight specs, about 13,700 lines: seven in this repository and one in the Crew app's. Kiro wrote
five. The five were written in rounds, each a separate headless run: a requirements draft that
ended with open questions, the owner's answers, a rewrite, then design, then tasks. Claude Code
wrote each brief and checked each round's claims against the code.

| Spec | Lines | Written by | Rounds | Built by |
| --- | --- | --- | --- | --- |
| state-file-hashing | 1,289 | Kiro | 4 | Kiro, `/spec run` |
| desktop-taskbar-options | 1,463 | Kiro | 5 | Claude Code |
| desktop-and-names | 401 | Claude Code | 1 | Claude Code (part 1), Kiro (part 2) |
| desktop-icons | 807 | not recorded | not recorded | Kiro |
| shake-jump | 1,182 | Kiro | 4 | Kiro, `/spec run` |
| big-text | 2,001 | Kiro | 7 | Kiro, `/spec run` |
| test-suite | 560 | Claude Code | 1 | Kiro |
| art98-crew-app | 6,018 | Kiro | 3, then sprints | Kiro, `/spec run` |

**State file hashing (18 and 19 November).** Requirements took 201 seconds and ended with seven
open questions. Kiro found the three gaps Claude Code had listed as a control, and one more
that the control missed. After the owner's answers it replaced the questions with dated owner
decisions. The design listed six correctness properties, and the tasks file had 16 tasks in 9
waves. `/spec run` then did all 16 in one 33-minute session. Unit tests went from 826 to 900,
with Hypothesis property tests. With the new recording patched out, 10 tests failed, so the
tests really guard it.

**Desktop and taskbar options (19 to 22 November).** The first draft had 9 open questions. The
owner changed the shape twice, once after the requirements and once after the design, and Kiro
rewrote both times. Its design found that 13,122 cases are few enough to test every one.
Claude Code probed the real taskbar on the VM between rounds, and built the feature.

**Shake and Hop (1 to 4 December).** The first draft had 17 open questions and a list of what
it could not verify. Kiro fitted the hop curve by hand with no shell; recomputed, every value
matched to 0.01 pixels. The build took three runs. After seeing the demo the owner dropped a
third motion, Scatter, and Kiro removed it everywhere.

**BigText (2 to 4 December).** Seven rounds. The first draft had 18 open questions. In round
four the owner said it was overbuilt ("this is an abstraction over an image window tool"), and
Kiro cut it to a thin layer over the existing picture window. The design round left three
unmeasured facts as placeholders, each designed for every possible result. Claude Code measured
them on the VM, and the next round folded the results in and removed the code they made
unnecessary. The build took two runs and 15 VM tests pass.

**Desktop icons (30 November).** Three Kiro runs. The second found a real bug the earlier probe
had missed. The third proved on the VM that the Windows 98 shell caches icons by file name, so
two different icons showed the same picture, and fixed it.

**Test suite (4 December).** Kiro built the quick default, the areas and the Stop hook by area
in four waves, each followed by a short fix run.

## The A/B test (25 and 26 November)

Part 2 of desktop-and-names had already been built by three coordinated Claude workers when the
owner made it an A/B test. Kiro built the same task alone, from the same commit, on the same
model.

| | Three Claude workers | Kiro alone |
| --- | --- | --- |
| Corrections during the run | 4 | 0 |
| VM tests | 36 of 36 | 36 of 36 |
| Seeded naming mistakes caught | 15 of 17 | 15 of 17 |
| Name test | 48 tests, 838 lines | 13 tests, 245 lines |

Two blind reviewers split, and neither would merge either version as it was. The owner chose
Kiro's. Kiro fixed the review findings in three runs and it merged as #46 and #47.

The test has faults, and the journal lists them: one run each, and Claude Code wrote the spec,
coached the Claude workers, chose the seeded mistakes and judged. Two earlier Kiro attempts
failed because of setup mistakes by Claude Code and are not counted.

## Other Kiro builds

- **Remote render (3 December).** Kiro first compared six designs and recommended one. The
  build took 234 seconds; it had estimated seven hours. A reviewer then found five serious
  faults, the worst a secret sent on to another host after a redirect. Kiro fixed all five, and
  one more that a second review found.
- **The render server (3 December).** Kiro rewrote
  [98artware-server](https://github.com/StanLukuvka/98artware-server) to the owner's four-line
  spec, wrote its one-file client and tests, and in two more runs made it installable from zero.
- **The false "old agent" warning (3 December).** Every render warned that the guest agent was
  out of date. The check compared dates. Kiro replaced it with a hash of the agent on the guest.
- **0.3.0 release review (4 December).** Five reviewers found the faults and Kiro fixed them in
  five runs. One fix, which came from Claude Code's brief, broke the shipped recipes and was
  reverted.

## The Kiro Crew app (from 2 December)

[Artware98](https://github.com/StanLukuvka/98artware-kirocrew) gives a Kiro Crew agent this
desktop. Kiro specced it and built it.

- **The spec** took three rounds. While writing it Kiro read Kiro Crew's own source and found
  that the proxy header's real name differs from the documented one. Round two folded in the
  owner's direction (scenes live in git, plus two bots) and reached 4,320 lines. Round three
  split the tasks into five sprints.
- **Sprint 1** took 51 minutes; Kiro had estimated 27 hours at a person's pace. On the first
  try Kiro wrote the guard hook before the script it runs. The missing script failed every tool
  call, including the write that would have fixed it. Kiro diagnosed this, stopped and proposed
  the fix.
- **More than 30 runs followed:** the page, takes, the bots, a storage redesign, and fixes from
  walkthroughs in which an agent drove the page like a person. One run cut the test suite from
  1,358 to 1,096 tests and listed every removal.
- **The app's Scene director made this project's clips** (4 December): four headless chats, 25
  renders on the hosted render server, with no human in the chat. The scene guide didn't cover
  display modes, so the director wrote a scene that fails on purpose to print art98's
  internals, and found the answer in eight probe renders.

## What went wrong

- **Kiro's time estimates were far off.** Seven hours estimated, four minutes taken; 27 hours
  estimated, 51 minutes taken.
- **Without a shell, Kiro sometimes kept trying it.** One run looped until it was killed. A
  prompt line saying there is no shell fixed that.
- **A prompt that asked Kiro to raise anything new as a question** turned defaults into
  questions. The rule became: write defaults as requirements, and ask only real product choices.
- **Kiro's reports had wrong claims** in most rounds, usually small: a wrong path, a wrong
  size, a fact not checked. Each was caught by checking against the code or the VM.
- **Claude Code's prompts had mistakes too,** and Kiro followed them. The journal records which
  were which.
- **Several runs were killed** by a session ending, a network error or a reboot, and were rerun.

## Cost

On 4 December the hackathon's 4,000 bonus credits showed 1,150 used. The four director chats
that made the clips used 11 credits.

# ux-workflow

A skill for Claude Code and Cursor that walks a UX designer through a task step by step, from the first request to developer handoff. It asks questions, files the answers where they belong, and remembers which stage you stopped at.

[Русская версия](README.md)

![The skill has created the project structure and asks the first questions of stage 01](docs/screenshot.png)

*The skill at work in Cursor: project folders on the left, the first block of questions on the right. The interface language is Russian.*

> **Language note.** The skill is written in Russian: it talks to you in Russian and keeps all project files in Russian. To use it in another language, translate `SKILL.md` and the files in `references/`.

## Why

On a long UX task the context scatters: the brief is in one chat, the decisions in another, the interview results in a third. A month later it is hard to recall why an option was chosen and what comes next.

The skill keeps everything in the project folder. At the start of each session it reads `project-state.md` and reports the current stage, the status and the next step.

## What it does

- Creates the project folder structure and starter files.
- Leads you through 15 stages and never skips ahead without your confirmation.
- Asks questions in small blocks and saves each answer to the right file straight away.
- Tracks everything that comes into the project from outside: documents, meeting recordings, exports. A materials register and a check script show new, missing and unprocessed files.
- On "process the recording" it turns a raw meeting transcription into a transcript split by speaker and a summary.
- On "process the interview" it turns a respondent interview into a transcript split by speaker and a summary organised by the interview guide questions and the hypotheses. Quotes are checked against the transcript by a script; disputed passages are listed with timestamps so you can check them against the recording.
- Keeps decisions apart from events: the reasoning lives in one file, the timeline in another.
- At the end of a session it lists the pending edits and writes them only after you confirm.
- Checks interview quotes against the source word for word before writing them down.
- Names its version at the start of a session, so you can see which copy of the skill is running.
- Keeps `project-state.md` from bloating on long projects.

## Install

Run this in a terminal (requires Node.js):

```bash
npx skills add antonshappo/ux-workflow-skill
```

Or manually:

```bash
git clone https://github.com/antonshappo/ux-workflow-skill.git
cp -R ux-workflow-skill/skills/ux-workflow ~/.claude/skills/
```

## Usage

Open your project folder in Claude Code or Cursor and type `/ux-workflow`, or just describe the task: "we need to redo the onboarding, where do I start?"

- **New project.** The skill creates the folders and starts at stage 01.
- **Returning to a project.** The skill reads `project-state.md` and offers to continue where you left off.
- **End of work.** Ask it to close the session, and it updates the state, the change log and the open questions.

## The 15 stages

| # | Stage | When it applies |
|---|-------|-----------------|
| 01 | Task intake | Always |
| 02 | Task type | Always |
| 03 | Rationale for the task | Always |
| 04 | Requester and stakeholders | Always |
| 05 | Data analysis and follow-up questions | Always |
| 06 | References | Internal always, external optional |
| 07 | Current state | Only when improving something existing |
| 08 | Goals and success criteria | Always |
| 09 | Hypotheses and solution options | Always |
| 10 | Solution structure | Depends on complexity |
| 11 | Research | When hypotheses need testing |
| 12 | Solution artifacts | Always |
| 13 | Testing | When there is something to test |
| 14 | Handoff | Always |
| 15 | Outcomes and lessons | As needed |

The skill recognises four task types, which can be combined: improving something existing, building something new, a concept, and research. The type decides which stages apply and which questions are asked.

It also records how well the task is grounded (low, medium or high confidence), so you can see the quality of the brief you are working from.

## What appears in your project folder

Folder and file names are in Russian or English exactly as shown; the comments are translations.

```
00-материалы/                    ← everything that came from outside
00-обсуждения/                   ← meetings and chats: recording, transcript, summary

01-вход-в-задачу/                ← task intake
02-тип-задачи/                   ← task type
03-основание-задачи/             ← rationale for the task
04-стейкхолдеры/                 ← stakeholders
05-анализ/                       ← analysis
06-референсы/                    ← references
07-текущее-состояние/            ← current state, only when improving something existing
08-цели/                         ← goals
09-гипотезы/                     ← hypotheses
10-структура/                    ← solution structure
11-исследование/                 ← research
12-артефакты/                    ← artifacts
13-тестирование/                 ← testing
14-передача-в-разработку/        ← handoff
15-итоги-и-знания/               ← outcomes and lessons
16-архив/                        ← archive

управление-проектом/             ← project management
  project-state.md               ← where I am and what comes next
  реестр-материалов.md           ← materials register: what came in
  реестр-артефактов.md           ← artifacts register: what was made
  решения-и-обоснования.md       ← decisions and their reasoning
  журнал-изменений.md            ← change log

инструкция.md                    ← guide: what lives where
```

Files inside the stage folders are created as the work reaches them, not all at once.

**Projects started on version 1** use the old folder names (`01-intake`, `11-research`, `project-management`). The skill recognises them and keeps working with the old names without renaming anything. Moving a project to the new names happens only on an explicit command, with a dry run first.

## What is inside the skill

```
skills/ux-workflow/
  SKILL.md                          ← rules and order of work
  references/
    stages-detail.md                ← instructions for each stage
    questions-bank.md               ← questions for each stage
    folder-structure.md             ← folder structure
    project-state-template.md       ← template of the state file
    materials.md                    ← rules for materials and discussions
    recordings.md                   ← processing a meeting recording
    interviews.md                   ← processing a respondent interview
    layout-v1.md                    ← working in a project with the old folder names
    user-guide-template.md          ← template of the "what lives where" guide
  scripts/
    check_materials.py              ← checks the project against the registers, read-only
    migrate_layout.py               ← moves a project to the new folder names
    verify_quotes.py                ← checks summary quotes against the transcript
```

The scripts need Python 3 and no third-party packages. Without Python the skill still works, but does the checks by hand.

## Versions and rollback

Every version is a GitHub release with a `ux-workflow.zip` archive. To go back to an earlier version:

```bash
gh release download v2.0.0 -R antonshappo/ux-workflow-skill -p ux-workflow.zip
rm -rf ~/.claude/skills/ux-workflow && unzip ux-workflow.zip -d ~/.claude/skills/
```

Without `gh`, download the archive from the release page.

## Author

Anton Shappo, UX designer. I write about UX and working with AI in my Telegram channel [UX фактор](https://t.me/uxfaktor) (in Russian). Updates about the skill are posted there too.

## License

MIT

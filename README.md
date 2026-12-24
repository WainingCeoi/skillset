# Skillset

Reusable skills for AI agents to translate documents, refactor Python apps, and standardize Makefiles.

## Install a skill

You need [Node.js 22.20 or newer](https://nodejs.org/) and an AI agent supported by the
[skills CLI](https://github.com/vercel-labs/skills).

Copy a command below into your terminal, then select your agent when prompted.
The `-g` flag makes the skill available across your projects; omit it to install only in the current project.
After installing, open your agent and try the example request.

### Translate documents

Translate PDFs, images, Office files, and text while preserving their layout.
Get an English copy and a bilingual English–Chinese copy.

```bash
npx skills add WainingCeoi/skillset --skill translate-documents -g
```

**Try:** “Translate this PDF into English and a bilingual English–Chinese copy.”

[Skill details](skills/translate-documents/SKILL.md)

### Refactor to FastAPI + React

Turn an existing Python app, such as Streamlit or Gradio, into a FastAPI backend and React frontend.

```bash
npx skills add WainingCeoi/skillset --skill refactor-to-fastapi-react -g
```

**Try:** “Refactor this Streamlit app into FastAPI and React.”

[Skill details](skills/refactor-to-fastapi-react/SKILL.md)

### Standardize Makefile commands

Consolidate a project's Make commands into `make help`, `make dev`, `make init` and
`make test`. The skill reuses existing scripts, migrates callers and retires old targets.
It adapts startup to the project and requires confirmation before a local reset.

You can also update just `make test`. Backend workers take cases from one queue
while the frontend runs independently. Parallel backends default to 6 workers
locally and 3 in CI when resources allow. Use `TEST_WORKERS=auto` to size the pool
from available resources, `TEST_WORKERS=2` to request two workers, or `TEST_WORKERS=0`
for serial execution. Live progress shows completed tests and busy workers.

```bash
npx skills add WainingCeoi/skillset --skill standardize-makefile -g
```

**Try** “Update only `make test` to share work across workers and show live progress.”

[Skill details](skills/standardize-makefile/SKILL.md) · [Test scheduling and progress](skills/standardize-makefile/references/testing.md)

## Install all skills

```bash
npx skills add WainingCeoi/skillset --skill '*' -g
```

Select the agent you want to use when prompted.

<details>
<summary>Maintainer commands</summary>

Run from the repository root. The full test suite requires `uv`, Node.js 22.6+, and `make`.

```bash
uv run --with pymupdf python -m unittest discover -s tests -v
```

</details>

## License

[GNU General Public License v3.0](LICENSE).

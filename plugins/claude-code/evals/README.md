# Skill evals

Each case is a real task in a small starter project: Claude writes code
into files, and graders check those files.

```
<case>/
├── case.yaml        # the prompt, turn and time limits, allowed tools, the scaffold
├── scaffold.sh      # creates the starter project in the run's empty working directory
└── graders/
    ├── file-written.md   # file_exists: the expected file was created
    ├── *.md              # regex on the written file (match: contains / not_contains)
    ├── criteria.md       # llm judge; it reads the final reply, so prompts ask for the final files
    └── skill-loaded.md   # tool_used Skill with input_match: did the right skill load?
```

Every case runs twice, with and without the plugin. The report shows the
score difference, and `skill-loaded` shows whether a skill actually fired
(it is an indicator and does not count toward the score).

```bash
# Check the cases without spending anything
claude plugin eval plugins/claude-code --max-cost-usd 0 --runs 1 --no-publish \
  --trust-plugin --scaffold --allow-tools Write Edit

# Real run (uses API credits): 5 cases x 2 arms x 3 runs, plus haiku judges
make evals
claude plugin eval plugins/claude-code --case async-fetch --scaffold --allow-tools Write Edit
```

`--scaffold` runs the cases' `scaffold.sh` scripts on your machine; read them
first (they only write a `pyproject.toml` and a few source files).
Results are written to `evals/results/` (git-ignored).

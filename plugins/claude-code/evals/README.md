# Skill evals

Cases that check the skills change what Claude writes. Each case has a
`prompt.md` and `graders/` (regex, tool_used, llm). By default every case
runs twice, with and without the plugin, so the report shows the plugin's
effect on the score.

```bash
# Validate the cases without spending anything
claude plugin eval plugins/claude-code --max-cost-usd 0 --runs 1 --no-publish --trust-plugin

# Real run (costs API usage: 5 cases x 2 arms, plus haiku judges)
make evals
claude plugin eval plugins/claude-code --case async-fetch   # one case
```

Results are written to `evals/results/` (git-ignored).

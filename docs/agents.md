[Docs home](README.md) › Connecting other tools

# AI agents

Let Claude Code, Codex, OpenCode or another agent run your screens and read the accounts.

There are two ways. **The MCP server** gives the agent a few tools that can only read. **The skill** teaches
it the command line, which can also manage the data. You can use both.

Either way, install the command and get the data first: [Use the command line](run/cli.md).

## The MCP server

`crible mcp` speaks MCP over stdio. Register it with your agent's own command:

```bash
claude mcp add crible -e CRIBLE_DATA_DIR=$HOME/.crible-data -- crible mcp         # Claude Code
codex mcp add crible --env CRIBLE_DATA_DIR=$HOME/.crible-data -- crible mcp       # Codex
opencode mcp add crible --env CRIBLE_DATA_DIR=$HOME/.crible-data -- crible mcp    # OpenCode
```

Any other MCP client: have it run `crible mcp`, with `CRIBLE_DATA_DIR` set.

| Tool | What it gives |
|---|---|
| `screen` | The companies that pass a [filter](guide/screening.md), 200 at most per call |
| `search` | The symbol of a company, from its name |
| `company` | One company over its fiscal years |
| `stats` | How a figure is spread in a group, and where one company stands |
| `fields` | Every field that a filter can use |
| `presets` | The [ready-made screens](guide/presets.md) |
| `prices` | The daily prices of a listing. Empty with the light dataset |
| `status` | What the data covers |

The [fields of your own crible](guide/screening.md#fields-of-your-own-crible), such as `price_age_days`, work here
too. Alerts and the watchlist do not.

They only read: no tool crawls, computes, deletes or publishes.

Then ask in your own words: « With crible, which European industrial companies have a Piotroski score of 8 or
more and little debt? » `screen` and `stats` count every exchange unless the agent asks for the main listings,
so say « one row per company » if you see doubles.

## The skill

The [`crible-cli` skill](../skills/crible-cli/SKILL.md) teaches an agent the filters, the traps (decimals,
missing values, currencies) and the commands that manage a dataset. Install it with the [skills
CLI](https://skills.sh), which knows Claude Code, Codex, OpenCode and others:

```bash
npx skills add maxgfr/crible -g     # choose your agents when asked
npx skills update -g -y             # later: get the latest version
```

In a clone, `npx skills add .` installs the skill of the clone (its source is `skills/crible-cli`); add
`-a <agent>` for one agent. The installed copies (`.agents/skills/`, `.claude/skills/`, `skills-lock.json`)
are not committed.

## Skill invocation: on request or explicit-only

The skill is made to be used **when you ask for it**: its description tells the agent to call it only on an
explicit request. You can always call it by name, `$crible-cli` in Codex or `/crible-cli` in Claude Code and
OpenCode.

To stop the agent from ever choosing it by itself, change one setting in the **installed** copy. Claude Code
and OpenCode read it:

| Host | As shipped, on request | Explicit-only |
| --- | --- | --- |
| Claude Code, OpenCode | no `disable-model-invocation` in `SKILL.md` | add `disable-model-invocation: true` |

Claude Code can do it without touching the file: `"skillOverrides": { "crible-cli": "user-invocable-only" }`
in `settings.json` keeps `/crible-cli` and hides the skill from the model. Updating or reinstalling brings the
shipped setting back, so do it again afterwards.

## A word of care

An agent can misread a figure as a person can. Ask it for the filter it ran and the date of the prices, and
check what matters in [the company panel](guide/company-panel.md). Neither crible nor an agent that uses it
gives investment advice.

## Next

- [Writing filters](guide/screening.md) — to check what the agent wrote
- [HTTP API](api.md) — for your own programs

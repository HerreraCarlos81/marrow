# Agent Build Guide — Marrow on Linux/macOS

Written for an AI coding agent compiling and verifying Marrow from a clean
clone. Follow the steps in order; each step lists the expected result and the
common failure modes. Repository: https://github.com/HerreraCarlos81/marrow

## Step 0 — Prerequisites

- Linux x86-64/arm64 (glibc 2.27+) or macOS 15+ on Apple Silicon.
- Clang 16+ on PATH (`clang --version`). Ubuntu/Debian: `sudo apt install clang`.
  macOS: `xcode-select --install`.
- `git` and `curl`.

## Step 1 — Install Blood

```sh
curl -fsSL https://blood-lang.org/install.sh | sh
export PATH="$HOME/.blood/bin:$PATH"
blood --version
```

Expected: `blood 0.0.27` or newer. Marrow targets Blood **0.0.27+**; older
toolchains will reject current syntax/signatures.

> Do **not** use the old installer URL
> `raw.githubusercontent.com/anomalyco/blood/main/tools/install/install.sh` —
> it returns 404 (the default branch is not `main`). Use
> `https://blood-lang.org/install.sh`. And use `anomalyco/blood`, not
> `jkindrix/blood`.

Before editing any `.blood` file, consult the offline references bundled with
the toolchain:

```sh
blood guide                 # language rules on one screen
blood map 'std.text.*' --docs
blood map 'sql.*' --docs
blood map 'cli.*' --docs
```

The toolchain also ships an agent skill at
`~/.blood/toolchains/<version>/share/skill/SKILL.md`.

## Step 2 — Clone and lock dependencies

```sh
git clone https://github.com/HerreraCarlos81/marrow.git
cd marrow
blood pkg lock
```

Expected: `pkg: 8 verified dependencies` and a `package.lock` file.

If Blood reports updated capability requirements for `sql`, `sql.sqlite`,
`http` or `tls`, update `caps`/`grants` in `package.blood` to match the
compiler's exact prompt. Notes from the 0.0.27 adaptation:

- `cli` is part of the standard library, **not** a package dependency.
- `Grant` entries require a `source: .Blood` field.
- `sql.sqlite`/`bsqlite` require caps `[.Clock, .Fs, .Random, .Stdio]`.

## Step 3 — Check and test

```sh
blood check
blood test
```

Expected: `ok: check` and **17/17 tests passing** (Base62 round-trip
properties, vault isolation, canonical remapping convergence, accent folding,
fuzzy weights/ranking).

If `blood check` reports signature mismatches after a Blood upgrade, confirm
exact names with `blood map '<pattern>' --docs` before editing. Signatures
that already bit us once (pre-alpha churn):

| Assumed | Actual (0.0.27) |
|---|---|
| `x as u64` cast | `x.to_u64()` (no `as` operator) |
| field named `namespace` | `r#namespace` (keyword) |
| `std.str.from_utf8_unchecked` | `std.text.from_utf8_lossy` |
| `s.bytes()` | `std.bytes.of_str(s)` |
| `s.to_ascii_lowercase()` | `std.text.ascii_lower_str(s)` |
| `vec.join(" ")` | `std.text.join(vec, " ")` |
| `Map.get` | `get_cloned` / `get_view` |
| `std.sys.Env.get` | `std.sys.Env.var` |
| `Clock.now_unix_ms()` | `Clock.wall().ns / 1000000` |
| `Stdio.read_line()` | `std.io.StdinLineReader` |
| `Command.parse()` | `cli.parse<Command>(std.os.args())` |
| `sql.sqlite.Open { path }` | layer `sql.sqlite.Open(path, .{})` |
| `exec_script("BEGIN …")` | `sql.Db.begin(sql.TxMode.Immediate)` + `provide { sql.InTx(tx_id) }` |

## Step 4 — Build

```sh
blood build --release
```

Expected: `ok: built marrow.main -> marrow` and a `./marrow` binary
(~7 MB). Optional cross-builds:

```sh
BLOOD_CPU=generic blood build --release --target x86_64-unknown-linux-musl
blood build --release --target aarch64-unknown-linux-musl
```

Or run `./install.sh`, which does steps 1–4 and prints a ready-to-paste MCP
config with absolute paths.

## Step 5 — Smoke test

Use a throwaway data directory so you never touch real memories:

```sh
export MARROW_DIR="$(mktemp -d)"
./marrow save "The agent prefers Blood with api key sk-proj-1234567890" --ns test
./marrow search "blood"            # exact
./marrow search "blod"             # fuzzy typo -> still finds it
./marrow search "memoria"          # accent-insensitive
./marrow list --ns test
./marrow stats
./marrow mcp                       # MCP JSON-RPC over stdio; Ctrl+C to stop
```

Expected: the save output shows the secret replaced by `{{v:…}}` and a short
Base62 payload; searches return the memory with a score; stats show
compression savings.

## Step 6 — Wire it into an agent

Point any MCP client at the binary (absolute path) with args `["mcp"]` and
`MARROW_DIR` set. Ready-made snippets for Claude Code, Codex, OpenCode,
Cursor/VS Code and generic stdio clients are in the
[README](README.md#connect-your-agent-mcp). A generic example is in
[`examples/mcp.json`](examples/mcp.json). Agents that read skills can load
[SKILL.md](SKILL.md).

## Troubleshooting

- **`blood: command not found`** — `export PATH="$HOME/.blood/bin:$PATH"`.
- **Installer 404** — you used the old `raw.githubusercontent.com/.../main/...`
  URL; use `https://blood-lang.org/install.sh`.
- **`Grant needs a field 'source'`** — add `source: .Blood` to each `Grant`
  in `package.blood` (Blood 0.0.27+ requirement).
- **`official package 'cli' not found`** — remove `cli` from deps; it is
  stdlib.
- **Search returns nothing for a word you saved** — check stopwords (EN/PT
  filler is stripped), namespace filter, and remember synonyms don't match;
  typos/prefixes do (fuzzy), accents don't matter.
- **Old database with accented vocabulary** (pre-folding builds) — run
  `python3 tools/migrate_accent_folding.py <path-to-memory.db> --dry-run`
  first; it backs up, merges folded entries and re-encodes memories
  idempotently.
- **Sync errors** — Firebase sync needs `MARROW_FIREBASE_PROJECT`,
  `MARROW_FIREBASE_UID` and `MARROW_FIREBASE_TOKEN`; it is experimental and
  not yet validated end-to-end. Everything else works fully offline.

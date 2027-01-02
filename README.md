# Hemomnesis

**Compact, canonical memory for AI agents — written in [Blood](https://github.com/anomalyco/blood).**

Hemomnesis gives any agent a persistent memory it can save to and search in
milliseconds, without a server, an account, or an API key. Memories are
compressed into short Base62 codes; secrets (API keys, emails, URLs, UUIDs)
are automatically isolated into a separate vault database and never enter the
searchable vocabulary.

The name: *hemo* (blood) + *anamnesis* — the amplified memory response on
second exposure, when the body remembers and reacts stronger. Written in
Blood, Hemomnesis gives agents that same second-exposure recall.
(Formerly Marrow, renamed 2027-01-01 after name collisions with existing
memory MCPs.)

- **One binary, zero services.** CLI + MCP server (JSON-RPC 2.0 over stdio).
- **~67% smaller payloads** in benchmarks: each distinct word becomes a short
  Base62 code (`0`, `1`, …, `9`, `a`–`z`, `A`–`Z`, `10`, …).
- **Search that forgives:** accent-insensitive (`memoria` finds `memória`),
  ranked by how many query terms match, with fuzzy fallback for typos and
  prefixes — all local and deterministic, no embeddings, no network.
- **Secrets stay out:** sensitive tokens are extracted to `vault.db` and shown
  only as `{{v:<id>}}` placeholders until explicitly revealed.
- **Public domain.** [Unlicense](LICENSE) — fork it, sell it, embed it, no
  restrictions.

> ⚠️ **Pre-alpha.** Hemomnesis is built on Blood, which is early pre-alpha with no
> backward-compatibility guarantee before 1.0. Blood's cryptography and TLS
> are unaudited — do not rely on them in production. The optional Firebase
> sync compiles but has not been exercised end-to-end yet (see
> [Limitations](#limitations)).

## Quickstart (< 1 minute)

Requirements: Linux x86-64/arm64 or macOS on Apple Silicon, Clang 16+.

```sh
# 1. Install the Blood toolchain
curl -fsSL https://blood-lang.org/install.sh | sh
export PATH="$HOME/.blood/bin:$PATH"

# 2. Clone and build Hemomnesis
git clone https://github.com/HerreraCarlos81/hemomnesis.git
cd hemomnesis
./install.sh
```

`install.sh` locks dependencies, checks, tests, builds the release binary and
prints a ready-to-paste MCP config with absolute paths. Prefer doing it by
hand? The manual equivalent is:

```sh
blood pkg lock && blood check && blood test && blood build --release
```

First memory:

```sh
./hemomnesis save "The agent prefers Blood with api key sk-proj-1234567890" --ns test
# Saved m_… [test]
#   raw    : 55 bytes
#   encoded: 31 bytes -> 0 1 2 3 4 5 {{v:a_…}}
#   decoded: agent prefers blood with api key {{v:a_…}}

./hemomnesis search "blood"
./hemomnesis list --ns test
./hemomnesis stats
```

Note what happened: stopwords were stripped, the API key was isolated into
the vault, and the rest became Base62 codes. Data lives in `~/.hemomnesis` by
default (`memory.db` + `vault.db`); set `HEMOMNESIS_DIR` to move it.

## Connect your agent (MCP)

Hemomnesis speaks MCP over stdio: `hemomnesis mcp`. Every MCP-capable agent uses the
same shape — a command, `["mcp"]` as args, and optionally `HEMOMNESIS_DIR`. Use
absolute paths (run `./install.sh` and copy its output). Tools exposed:
`memory_save`, `memory_search`, `memory_list`, `memory_delete`,
`memory_stats`, `vault_reveal`, `memory_sync`.

### Claude Code

```sh
claude mcp add hemomnesis -- /absolute/path/to/hemomnesis mcp
```

Or in `.mcp.json` at your project root:

```json
{
  "mcpServers": {
    "hemomnesis": {
      "command": "/absolute/path/to/hemomnesis",
      "args": ["mcp"],
      "env": { "HEMOMNESIS_DIR": "/absolute/path/to/.hemomnesis" }
    }
  }
}
```

### Codex

In `~/.codex/config.toml`:

```toml
[mcp_servers.hemomnesis]
command = "/absolute/path/to/hemomnesis"
args = ["mcp"]
env = { HEMOMNESIS_DIR = "/absolute/path/to/.hemomnesis" }
```

### OpenCode

In `opencode.json`:

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "hemomnesis": {
      "type": "local",
      "command": ["/absolute/path/to/hemomnesis", "mcp"],
      "environment": { "HEMOMNESIS_DIR": "/absolute/path/to/.hemomnesis" },
      "enabled": true
    }
  }
}
```

### Cursor / VS Code / generic `mcpServers`

Cursor (`.cursor/mcp.json`) and most other MCP clients accept the generic
shape; VS Code uses the same fields under `"servers"` in `.vscode/mcp.json`:

```json
{
  "mcpServers": {
    "hemomnesis": {
      "command": "/absolute/path/to/hemomnesis",
      "args": ["mcp"],
      "env": { "HEMOMNESIS_DIR": "/absolute/path/to/.hemomnesis" }
    }
  }
}
```

### Hermes / any stdio MCP client

Point the client at the binary with the `mcp` subcommand; no port, no daemon,
no credentials:

```json
{
  "mcpServers": {
    "hemomnesis": {
      "command": "/absolute/path/to/hemomnesis",
      "args": ["mcp"],
      "env": { "HEMOMNESIS_DIR": "/absolute/path/to/.hemomnesis" }
    }
  }
}
```

Sharing one `HEMOMNESIS_DIR` between agents shares one memory (SQLite locking
applies); give each agent its own directory for isolation, and use namespaces
to separate projects inside one store.

### No MCP? Use the CLI

```sh
hemomnesis save "Carlos prefers ethanol: measured 11.8 km/l vs 12.5 gasoline" --ns global
hemomnesis search "ethanol consumption"          # ranked (BM25 + MMR), accent-insensitive, fuzzy
hemomnesis search "notebook orcameto"            # typo? fuzzy still finds "orcamento"
hemomnesis search "deploy" --lambda 1.0          # disable MMR for pure BM25 order
hemomnesis list --ns global --limit 20
hemomnesis delete m_xxxxxxxx
hemomnesis vault-reveal '{{v:a_xxxxxxxx}}'       # only when you truly need the secret
hemomnesis stats
hemomnesis sync setup                            # guided BYO Firebase setup (~5 min)
hemomnesis sync status                           # verify auth + Firestore rules (no secrets printed)
hemomnesis sync                                  # sync memory deltas (auto-refreshes ID token)
```

## How it works

**Saving** runs a 3-stage pipeline:

1. **Vault extraction** — code spans, URLs, API-key prefixes (`sk-`, `pk_`, …),
   secret assignments, JWTs, emails, UUIDs, IPs, long hashes and high-entropy
   tokens are moved to `vault.db` and replaced by `{{v:<id>}}` placeholders.
2. **Normalization** — words are lowercased, outer punctuation stripped,
   **accents folded** (`memória` → `memoria`, `ç` → `c`, `ñ` → `n`), and
   English/Portuguese stopwords removed (negations are kept).
3. **Base62 encoding** — each remaining word maps to its dictionary code,
   allocating the next sequential code for unseen words. Codes are
   space-separated, so token lookup is exact and unambiguous.

**Searching** converts query words to codes the same way and ranks matching
memories via an inverted postings index with BM25 (`k1=1.2`, `b=0.75`,
non-negative IDF) multiplied by match weights, followed by **Maximal Marginal
Relevance (MMR)** diversification:

- Exact term match: weight **1.0**; known morphological singular/plural
  variants: **0.7**.
- Unknown term (typo, prefix…): fuzzy expansion over the vocabulary —
  direct prefix **0.5**, edit distance 1 **0.4**, edit distance 2 **0.3**
  (long terms only). So `orcameto` still finds `orcamento`, ranked below an
  exact hit.
- **MMR diversification:** after BM25 scoring, top-`k` results are selected
  iteratively via `lambda * norm_bm25 - (1 - lambda) * max_jaccard`, where
  similarity is **Jaccard overlap over encoded Base62 code sets** (keeping
  near-duplicate memories from dominating top-`k` when diverse relevant
  alternatives exist). Default `lambda` is **0.7** (configurable via MCP
  `memory_search` `lambda` or CLI `--lambda`); `lambda = 1.0` reproduces pure
  BM25 order (`score DESC`, then recency).
- Accents never matter, in either direction. Synonyms do not match — search
  with words from the memory itself.

**MCP output cap:** `memory_search` and `memory_list` return a JSON object
`{"results": [...], "returned": N, "total": M, "truncated": bool}` capped by
`max_chars` (serialized UTF-8 character length as a token proxy at ~4
chars/token; default **8000** chars ≈ **2000** tokens). Whole results beyond
the cap are dropped — text is never cut mid-string and JSON is never emitted
partially. The first result is always included even if it alone exceeds
`max_chars`, signaling `"truncated": true`.

**Storage** is two plain SQLite files (pure-Blood driver): `memory.db`
(vocabulary + encoded memories) and `vault.db` (secrets). Back them up like
any file; inspect them with any SQLite tool.

**Delta sync (optional):** with Firebase configured, `hemomnesis sync`
exchanges only memory deltas — never vocabulary tables, Base62 codes, or
vault secrets.

### Sync protocol (strictly-local vocabulary)

- **What is exchanged:** paginated memory deltas in Firestore under
  `users/{uid}/hemomnesis_memories/{memory_id}` (paginated with
  `nextPageToken`). Each document carries strictly:
  `id`, `namespace`, `tags`, faithful sanitized `content`, `updated_at` (ms),
  and `deleted` (boolean tombstone flag).
- **Vocabulary is strictly local:** Base62 codes are a purely local search
  index detail per device — never synced, never globally allocated, and never
  re-encoded across devices. When a replica receives a remote live memory, it
  stores `content` as the source of truth and derives its local `encoded`
  Base62 representation against its own local vocabulary.
- **Tombstones & conflict resolution:** deleting a memory locally records a
  tombstone (`deleted = 1`, `synced = 0`, scrubbed content/encoded) so
  deletions propagate across devices.
  - *Live vs. live:* strictly newer `updated_at` wins
    (`remote.updated_at > local.updated_at`).
  - *Tombstone vs. live:* tombstones win over older **or equal** live updates
    (`tombstone.updated_at >= live.updated_at`), so a stale replica can never
    resurrect a deleted memory.
  - *Revival:* only a **strictly newer** live save of the same ID
    (`live.updated_at > tombstone.updated_at`) may revive a tombstoned memory.
  - *Idempotence:* pulling runs before pushing (so stale local copies never
    overwrite a newer remote tombstone), and re-applying the same delta batch
    is a no-op.
- **Vault is NEVER synced:** `vault.db` stays strictly local on each device
  (`--sync-vault` / `sync_vault` are not supported). Synced `content` only
  contains redacted `{{v:<id>}}` placeholders.
- **Breaking change vs. previous sync protocol:** this redesign replaces the
  earlier experimental canonical-vocabulary sync (`hemomnesis_vocab_words`,
  `hemomnesis_vocab_codes`, `hemomnesis_vault`, and `encoded`/`vocab_epoch`
  fields on memory documents). Existing Firestore data written by the old
  protocol is not wire-compatible — clear old Firestore collections and
  redeploy [`firebase/firestore.rules`](firebase/firestore.rules) before
  syncing. Local SQLite `memory.db` files migrate automatically and
  idempotently (adding the `deleted` column).

## Sync setup (5 minutes, your own Firebase)

Hemomnesis is open source and **BYO Firebase (Bring Your Own Firebase)**:
there is **no Hemomnesis server in the middle** — the binary talks directly to
your own Firebase project, so your synced memories live exclusively in your
own Firebase account (while `vault.db` and the local Base62 vocabulary never
leave your machine).

- **Cost:** runs on Firebase's **free Spark plan** (no credit card required for
  Email/Password Authentication and Cloud Firestore's free quota).
- **Native CLI wizard:** `hemomnesis sync setup` runs directly inside the Blood
  binary (using Blood's `StdinLineReader` and `std.sys.Tty.prompt_no_echo` for
  hidden password input — no companion script required).
- **Why Email/Password auth:** Anonymous Auth permanently orphans your synced
  memories under `users/{uid}/hemomnesis_memories` if your local refresh token
  is ever lost, and prevents connecting a second device to the same `uid`.
  Email/Password gives you the exact same `uid` across machines and trivial
  recovery if `config.toml` is ever deleted, with zero OAuth callback servers.

Run the guided wizard:

```sh
hemomnesis sync setup
```

The wizard prints exact Firebase Console links, tells you what to click at each
step, and validates pasted values immediately:

1. **Create a Firebase project (Spark free plan)** at
   `https://console.firebase.google.com/` and paste your **Project ID**.
2. **Enable Email/Password Authentication** at
   `https://console.firebase.google.com/project/<project-id>/authentication/providers`.
3. **Create a Cloud Firestore database** (production mode) at
   `https://console.firebase.google.com/project/<project-id>/firestore`.
4. **Register a Web App (`</>`)** at
   `https://console.firebase.google.com/project/<project-id>/settings/general`
   and paste its **Web API Key** (`AIza...`).
5. **Create or sign in** (`[c]` on your first device, `[s]` on additional
   devices to share the same `uid`) via Firebase Auth REST
   (`identitytoolkit.googleapis.com`). If creating an email that already exists,
   setup automatically falls back to sign-in.
6. **Publish [`firebase/firestore.rules`](firebase/firestore.rules)**: if the
   `firebase` CLI is on `PATH`, the wizard offers to deploy rules automatically;
   otherwise it prints the exact rules and Console URL
   (`.../firestore/rules`) to paste and publish.

### Durable credentials and automatic refresh

- Setup writes `project_id`, `api_key`, `uid`, and the durable `refresh_token`
  to `$HEMOMNESIS_DIR/config.toml` with strict **`0600`** permissions (owner
  read/write only).
- **Your password is NEVER saved** and tokens/passwords are never logged.
- `hemomnesis sync` (and MCP `memory_sync`) exchanges the `refresh_token` for a
  short-lived ID token via `securetoken.googleapis.com` automatically whenever
  needed or on HTTP `401` (and persists any rotated refresh token back to
  `config.toml` with `0600`). You never have to paste an expiring 1-hour ID
  token again.

### Verify your connection

```sh
hemomnesis sync status
```

`sync status` displays the configured `project_id`, `uid`, config source, and
auth mode (never printing secrets), tests authentication + a Firestore read
probe, and reports actionable causes on failure:

- **HTTP `403`** → Firestore security rules not published yet (or UID mismatch)
- **HTTP `404`** → Cloud Firestore `(default)` database not created yet (or wrong `project_id`)
- **Auth errors (`CONFIGURATION_NOT_FOUND` / `OPERATION_NOT_ALLOWED` / `API_KEY_INVALID` / `INVALID_REFRESH_TOKEN`)** → Email/Password provider disabled, invalid API key, or revoked refresh token

## Configuration

Firebase sync reads `$HEMOMNESIS_DIR/config.toml` (created with mode `0600` by
`hemomnesis sync setup`). Environment variables always take precedence over
`config.toml` (**`env > config.toml`**):

| Variable | Meaning |
|---|---|
| `HEMOMNESIS_DIR` | Data directory (default `~/.hemomnesis`; stores `memory.db`, `vault.db`, `config.toml`) |
| `HEMOMNESIS_FIREBASE_PROJECT` | Firestore project id override (sync only) |
| `HEMOMNESIS_FIREBASE_UID` | Firebase user id override (sync only) |
| `HEMOMNESIS_FIREBASE_API_KEY` | Firebase Web API key override (sync only) |
| `HEMOMNESIS_FIREBASE_REFRESH_TOKEN` | Durable Firebase refresh token override (auto-refreshes ID tokens) |
| `HEMOMNESIS_FIREBASE_TOKEN` | Static Firebase ID token override (optional; takes precedence over refresh flow) |
| `HEMOMNESIS_FIREBASE_BASE_URL` | Override Firestore endpoint (e.g. an audited TLS proxy) |
| `HEMOMNESIS_FIREBASE_AUTH_BASE_URL` | Override Identity Toolkit Auth endpoint (default `https://identitytoolkit.googleapis.com`) |
| `HEMOMNESIS_FIREBASE_TOKEN_BASE_URL` | Override Secure Token refresh endpoint (default `https://securetoken.googleapis.com`) |

Firestore rules isolating each user under `users/{uid}/…` are in
[`firebase/firestore.rules`](firebase/firestore.rules):
`firebase deploy --only firestore:rules`.

## Security notes

- The vault is **isolation, not encryption**: `vault.db` is a local SQLite
  file. Protect it with filesystem permissions; never commit it (`.gitignore`
  already excludes `*.db`).
- Search results and decodings always show secrets redacted as `{{v:<id>}}`.
  `vault_reveal` / `hemomnesis vault-reveal` is the only way back, and agents
  should call it only when the user explicitly needs the value used.
- Offline by default: no network call runs unless you configure and invoke
  sync. Blood's TLS/crypto are unaudited; route sync through
  `HEMOMNESIS_FIREBASE_BASE_URL` with an audited proxy if that matters to you.

## Limitations

- Blood is pre-alpha; syntax and stdlib signatures may change between
  releases. Hemomnesis targets Blood 0.0.27+.
- Firebase sync is implemented and compiles, but has not been validated
  end-to-end against a live project yet. Treat it as experimental.
- No semantic/synonym search, by design: exact + fuzzy over your own words.
- Decoded text shows the normalized form (lowercase, accents folded,
  stopwords removed) — Hemomnesis stores meaning-bearing keywords, not prose.
- One writer at a time per data directory (SQLite). For many agents, prefer
  one directory per agent plus sync, or serialize writes.

## For agents building from source

See [AGENT_BUILD_GUIDE.md](AGENT_BUILD_GUIDE.md) — a step-by-step build and
verification guide written for coding agents. Agents that read skills can use
[SKILL.md](SKILL.md) directly.

## License

[Unlicense](LICENSE) — public domain. Copy, modify, publish, sell, embed:
no restrictions, no attribution required.

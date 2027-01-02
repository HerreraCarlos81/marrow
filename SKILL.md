---
name: hemomnesis-memory
description: Persistent, Base62-compressed memory for AI agents with an isolated secret vault, accent-insensitive ranked search and fuzzy fallback. Use whenever you need to remember user preferences, decisions, commands or project context across sessions via the Hemomnesis MCP tools.
---

# Hemomnesis Memory Skill

Hemomnesis is a local memory store for agents: one binary, MCP over stdio
(`hemomnesis mcp`), data in `HEMOMNESIS_DIR` (default `~/.hemomnesis`). No account, no
network, no API key. Repository: https://github.com/HerreraCarlos81/hemomnesis

## Tools (via MCP)

- `memory_save(content, namespace?, tags?, strip_stopwords?)` — store one
  concise, factual sentence. Stopwords (EN/PT) are stripped, accents folded,
  and sensitive items (emails, API keys, URLs, UUIDs, secrets) are
  automatically isolated in a separate vault DB as `{{v:<id>}}`.
- `memory_search(query, namespace?, limit?)` — ranked keyword search. Exact
  terms weigh 1.0; unknown terms expand fuzzy (prefix 0.5, edit distance 1 =
  0.4, distance 2 = 0.3), so typos still find memories. Accents never matter.
  Vault references stay redacted.
- `memory_list(namespace?, limit?)` — recent memories, newest first.
- `memory_delete(id)` — delete by ID. Only on the user's explicit request.
- `memory_stats()` — counts, vocabulary size, compression ratio.
- `vault_reveal(ref_id)` — reveal a `{{v:<id>}}` secret. Call only when the
  user explicitly needs the value used; never log or repeat it unnecessarily.
- `memory_sync()` — optional BYO Firebase delta sync (your own free Spark
  project, no central server). Uses durable refresh credentials in
  `$HEMOMNESIS_DIR/config.toml` (`0600`) with automatic ID token refresh, or
  `HEMOMNESIS_FIREBASE_*` env overrides (`env > config.toml`). Exchanges memory
  deltas with tombstones; local Base62 vocabulary and `vault.db` are strictly
  local and never synced.

## Best practices

- One fact or decision per memory; write the words you would later search for.
- Namespaces: `global` for cross-project preferences, `<project-name>` for
  project facts.
- Search with content words from the memory itself — synonyms do not match,
  but typos, prefixes, plurals and missing accents do.
- Prefer searching before asking the user to repeat context.
- Never save credentials on purpose; if one slips into content, Hemomnesis vaults
  it automatically, but treat `vault_reveal` as sensitive.

## CLI equivalent

```sh
hemomnesis save "..." --ns global
hemomnesis search "keywords"
hemomnesis list --ns global
hemomnesis stats
hemomnesis sync setup   # interactive BYO Firebase setup -> $HEMOMNESIS_DIR/config.toml (0600)
hemomnesis sync status  # verify auth + Firestore rules (never prints secrets)
hemomnesis sync         # sync deltas (auto-refreshes ID token)
```

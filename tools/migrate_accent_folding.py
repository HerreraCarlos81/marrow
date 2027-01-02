#!/usr/bin/env python3
"""Migrate a Hemomnesis memory.db to accent-folded vocabulary.

Mirrors hemomnesis.codec.normalize_word (Blood): Latin diacritics fold to base
letters (memória -> memoria), combining marks U+0300-U+036F are dropped,
ASCII is lowercased. Existing vocab entries that fold to the same word are
merged: the earliest-seq entry keeps its code, every other code is remapped
to it, and all memories are re-encoded (vault placeholders {{v:...}} pass
through untouched). Changed memories are marked synced=0 so they re-push on
the next Firebase sync; vocab_epoch is left unchanged.

Safety: a timestamped backup copy of memory.db is written next to the
original before any change, everything runs in one transaction, and the
script is idempotent (a second run reports no changes). Use --dry-run to
preview without touching the file.

Usage: migrate_accent_folding.py <path-to-memory.db> [--dry-run]
"""
import argparse
import shutil
import sqlite3
import sys
import time
import unicodedata

# Special foldings that NFKD decomposition does not produce, mirroring
# fold_pair in src/codec.blood.
SPECIAL = {
    "Æ": "ae", "æ": "ae",
    "Ð": "d", "ð": "d", "Đ": "d", "đ": "d",
    "Ø": "o", "ø": "o",
    "ß": "ss",
    "Œ": "oe", "œ": "oe",
    "Š": "s", "š": "s",
    "Ž": "z", "ž": "z",
    "Ÿ": "y",
    "Ł": "l", "ł": "l",
}


def fold(word: str) -> str:
    out = []
    for ch in word:
        if ch in SPECIAL:
            out.append(SPECIAL[ch])
            continue
        decomposed = unicodedata.normalize("NFKD", ch)
        base = "".join(c for c in decomposed if not (0x0300 <= ord(c) <= 0x036F))
        # Only fold when decomposition lands in plain ASCII (Latin diacritics);
        # anything else (þ, ×, CJK, emoji...) passes through like the Blood code.
        if base and all(ord(c) < 128 for c in base):
            out.append(base)
        elif 0x0300 <= ord(ch) <= 0x036F:
            continue  # stray combining mark
        else:
            out.append(ch)
    return "".join(out).lower()


def is_placeholder(tok: str) -> bool:
    return tok.startswith("{{v:") and tok.endswith("}}") and len(tok) > 6


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("db", help="path to memory.db")
    ap.add_argument("--dry-run", action="store_true", help="preview only, write nothing")
    args = ap.parse_args()

    con = sqlite3.connect(args.db)
    con.row_factory = sqlite3.Row
    vocab = con.execute("SELECT code, word, seq, is_canonical FROM vocab ORDER BY seq").fetchall()
    memories = con.execute("SELECT id, encoded FROM memories").fetchall()

    # Group vocab by folded word; earliest seq wins and keeps its code.
    winners = {}          # folded word -> row
    remap = {}            # old code -> winning code (only when different)
    dropped = []          # codes whose word folds to empty (tokens removed)
    for row in vocab:
        folded = fold(row["word"])
        if not folded:
            dropped.append(row["code"])
            continue
        if folded not in winners:
            winners[folded] = row
        elif winners[folded]["code"] != row["code"]:
            remap[row["code"]] = winners[folded]["code"]

    renamed = {r["code"]: fold(r["word"]) for r in winners.values() if fold(r["word"]) != r["word"]}
    merged = len(remap)

    # Re-encode memories through the remap.
    changed = []
    for mem in memories:
        tokens = mem["encoded"].split()
        new_tokens = []
        for tok in tokens:
            if is_placeholder(tok):
                new_tokens.append(tok)
            elif tok in dropped:
                continue
            else:
                new_tokens.append(remap.get(tok, tok))
        new_encoded = " ".join(new_tokens)
        if new_encoded != mem["encoded"]:
            changed.append((mem["id"], new_encoded))

    print(f"vocab: {len(vocab)} entries -> {len(winners)} folded "
          f"({merged} merged away, {len(renamed)} renamed, {len(dropped)} dropped empty)")
    print(f"memories: {len(memories)} total, {len(changed)} re-encoded")
    for code, new_word in sorted(renamed.items())[:10]:
        old = next(r["word"] for r in vocab if r["code"] == code)
        print(f"  rename {code}: {old!r} -> {new_word!r}")
    for old_code, new_code in sorted(remap.items())[:10]:
        old = next(r["word"] for r in vocab if r["code"] == old_code)
        print(f"  merge  {old_code} ({old!r}) -> {new_code}")

    if not renamed and not remap and not dropped and not changed:
        print("nothing to do: vocabulary already accent-folded")
        return 0
    if args.dry_run:
        print("dry-run: no changes written")
        return 0

    backup = f"{args.db}.bak-{time.strftime('%Y%m%d-%H%M%S')}"
    shutil.copy2(args.db, backup)
    print(f"backup: {backup}")

    with con:  # single transaction
        con.execute("DELETE FROM vocab")
        for folded, row in winners.items():
            con.execute(
                "INSERT INTO vocab(code, word, seq, is_canonical) VALUES(?,?,?,?)",
                (row["code"], folded, row["seq"], row["is_canonical"]),
            )
        for mem_id, new_encoded in changed:
            con.execute(
                "UPDATE memories SET encoded=?, encoded_bytes=?, synced=0 WHERE id=?",
                (new_encoded, len(new_encoded.encode()), mem_id),
            )

    ok = con.execute("PRAGMA integrity_check").fetchone()[0]
    vocab_after = con.execute("SELECT COUNT(*) FROM vocab").fetchone()[0]
    print(f"done: integrity_check={ok}, vocab now {vocab_after} entries")
    return 0 if ok == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())

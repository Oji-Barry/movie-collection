"""Fill movies.json "jellyfinId" from a Jellyfin movie export.

Export (tab separated, one movie per line, header optional):
    jellyfinId  name  year  imdbId  tmdbId

Get it from Jellyfin with an API key (never commit the key):
    GET /Items?IncludeItemTypes=Movie&Recursive=true&Fields=ProviderIds,ProductionYear

Matching order: IMDb id, then TMDB id (via the "tmdb" field if present),
then normalized title plus year (year may be off by one).
Usage: python tools/jellyfin-match.py export.tsv [movies.json]
"""
import json
import re
import sys
import unicodedata


def norm(title):
    t = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode().lower()
    t = t.replace("&", " and ")
    t = re.sub(r"^(the|a|an) ", "", t)
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return " ".join(t.split())


def imdb_of(url):
    m = re.search(r"tt\d{6,9}", url or "")
    return m.group(0) if m else ""


def main():
    export_path = sys.argv[1]
    movies_path = sys.argv[2] if len(sys.argv) > 2 else "movies.json"
    items = []
    with open(export_path, encoding="utf-8-sig") as f:
        for line in f:
            parts = line.rstrip("\r\n").split("\t")
            if len(parts) < 3 or parts[0].lower() == "jellyfinid":
                continue
            parts += [""] * (5 - len(parts))
            jid, name, year, imdb, tmdb = (p.strip() for p in parts[:5])
            items.append({"id": jid, "name": name, "year": int(year) if year.isdigit() else None,
                          "imdb": imdb, "tmdb": tmdb, "used": False})

    by_imdb, by_tmdb, by_title = {}, {}, {}
    for it in items:
        if it["imdb"]:
            by_imdb.setdefault(it["imdb"], []).append(it)
        if it["tmdb"]:
            by_tmdb.setdefault(it["tmdb"], []).append(it)
        by_title.setdefault(norm(it["name"]), []).append(it)

    with open(movies_path, encoding="utf-8") as f:
        movies = json.load(f)

    matched, unmatched, doubles = 0, [], []
    for m in movies:
        if m.get("isShow"):
            continue
        cands = by_imdb.get(imdb_of(m.get("imdb")), [])
        if not cands and m.get("tmdb"):
            cands = by_tmdb.get(str(m["tmdb"]), [])
        if not cands:
            same = by_title.get(norm(m["title"]), [])
            cands = [c for c in same if c["year"] and abs(c["year"] - int(m["year"])) <= 1]
        if not cands:
            m.pop("jellyfinId", None)
            unmatched.append(f'{m["title"]} ({m["year"]})')
            continue
        if len(cands) > 1:
            doubles.append(f'{m["title"]} ({m["year"]}): ' + ", ".join(c["id"] for c in cands))
        m["jellyfinId"] = cands[0]["id"]
        for c in cands:
            c["used"] = True
        matched += 1

    with open(movies_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(movies, f, indent=2)
        f.write("\n")

    print(f"Matched {matched}, unmatched {len(unmatched)}")
    print("\nIn movies.json but not found in Jellyfin:")
    print("\n".join(unmatched) or "(none)")
    print("\nMore than one Jellyfin item (first one used):")
    print("\n".join(doubles) or "(none)")
    extra = [f'{it["name"]} ({it["year"]})' for it in items if not it["used"]]
    print("\nIn Jellyfin but not in movies.json:")
    print("\n".join(extra) or "(none)")


if __name__ == "__main__":
    main()

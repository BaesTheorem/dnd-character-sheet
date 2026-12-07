"""The brew books that 2.192.0 put in #source-data (tests/splice_brew.py), for the tests that judge the official data.
tests/test_brew.py judges the brew books. A test that compares the data with the 5etools files or with an older build
takes them out first with no_brew(d)."""

BOOKS = ("The Griffon's Saddlebag, Book 1", "The Griffon's Saddlebag, Book 2")
NAMED = ("races", "backgrounds", "feats", "spells", "weapons", "armor", "monsters")
KEYED = ("acItems", "spellBonusItems")
STRINGS = ("itemNames", "magicItems", "attuneItems", "containers", "languages", "tools", "attackSpells")
MAPS = ("itemWeights", "itemText", "itemSpells", "itemAdvText", "magicWeapons", "itemVariantAffixes", "packs", "spellUpcast", "optionalFeatures")


def no_brew(d):
    """The same data without the brew books: their names, their per-book copies and each entry they put in the main
    lists. Writes new top-level values into d (never into the lists it holds) and returns d."""
    m = d.get("_meta") or {}
    raw = m.get("raw") or {}
    books = [raw[b] for b in BOOKS if b in raw]
    if not books:
        return d
    d["_meta"] = dict(m, books=[b for b in m.get("books", []) if b not in BOOKS], raw={k: v for k, v in raw.items() if k not in BOOKS})
    for cat in NAMED:
        own = {x.get("name") for r in books for x in r.get(cat) or []}
        if cat in d and own:
            d[cat] = [x for x in d[cat] if x.get("name") not in own]
    subs = {(cn, s.get("name")) for r in books for cn, L in (r.get("subclasses") or {}).items() for s in L}
    if "classes" in d and subs:
        d["classes"] = [dict(c, subclasses=[s for s in c["subclasses"] if (c.get("name"), s.get("name")) not in subs]) if "subclasses" in c else c for c in d["classes"]]
    for cat in KEYED:
        own = {x.get("n") for r in books for x in r.get(cat) or []}
        if cat in d and own:
            d[cat] = [x for x in d[cat] if x.get("n") not in own]
    for cat in STRINGS:
        own = {n for r in books for n in r.get(cat) or []}
        if cat in d and own:
            d[cat] = [n for n in d[cat] if n not in own]
    for cat in MAPS:
        own = {k for r in books for k in r.get(cat) or {}}
        if isinstance(d.get(cat), dict) and own:
            d[cat] = {k: v for k, v in d[cat].items() if k not in own}
    return d

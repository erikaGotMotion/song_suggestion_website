def recommend(seed_artists, limit=12, exclude=None):
    seed_names = {s["name"].lower() for s in seed_artists}
    excluded = {n.lower() for n in (exclude or [])}
    scores = {}

    for seed in seed_artists:
        for sim in seed["similar"]:
            if sim["name"].lower() in seed_names or sim["name"].lower() in excluded:
                continue  

            entry = scores.setdefault(sim["name"], {"name": sim["name"], "score": 0.0, "matched_seeds": []})
            entry["score"] += sim["match"]
            entry["matched_seeds"].append(seed["name"])

    suggestions = sorted(scores.values(), key=lambda e: (e["score"], len(e["matched_seeds"])), reverse=True)[:limit]
    
    for s in suggestions:

        s["matched_seeds"] = s["matched_seeds"][:3]  
        s["score"] = round(s["score"], 2)

    tag_totals = {}

    for seed in seed_artists:
        for tag, weight in seed["tags"].items():
            tag_totals[tag] = tag_totals.get(tag, 0) + weight

    taste_tags = [t for t, _ in sorted(tag_totals.items(), key=lambda kv: kv[1], reverse = True)[:6]]

    return suggestions, taste_tags
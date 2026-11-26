"""Chooses foods and portions that fill what is left of today's targets, without passing the calorie target."""
import diversity

# key: (label, unit, weight)
NUTRIENTS = {"kcal": ("Calories", "kcal", 1.5), "protein": ("Protein", "g", 3), "carb": ("Carbs", "g", 1),
             "fat": ("Fat", "g", .5), "fiber": ("Fiber", "g", 2.5), "iron": ("Iron", "mg", 1.5),
             "calcium": ("Calcium", "mg", 1.5), "fruit": ("Fruit", "g", 2.5)}
PORTIONS = (.5, 1.0, 1.5)
BIGGEST = 2.0            # largest portion, in servings, when topping up
MAX_ITEMS, MAX_PER_GROUP = 8, {"grain": 3, "nut": 1, "dairy": 2, "pulse": 2, "egg": 1, "flesh": 1, "fruit": 3}

MEALS = (("breakfast", 11, .25), ("lunch", 15, .30), ("snack", 18, .15), ("dinner", 24, .30))   # name, until hour, share of the day

def meals_ahead(hour): return [m for m, end, _ in MEALS if hour < end]

def budget(hour, target_kcal, eaten_kcal):
    """Calories worth suggesting now: what is left, but no more than a generous amount for the meals still ahead."""
    share = sum(s for m, _, s in MEALS if m in meals_ahead(hour))
    return max(0, min(target_kcal - eaten_kcal, target_kcal*min(1, share*1.25)))

def fill(targets, eaten, foods, allowed, fruits, nut, hour=0, had=(), had_groups=(), liked=(), local=()):
    """foods: the food table; allowed: names this user may eat. Returns (items, added totals)."""
    goal = {k: targets["fruit_g" if k == "fruit" else k] for k in NUTRIENTS}
    have = {k: eaten.get(k, 0) for k in NUTRIENTS}
    added = {k: 0.0 for k in NUTRIENTS}
    items, groups, count = [], set(had_groups), {}
    ahead = meals_ahead(hour); room = budget(hour, goal["kcal"], have["kcal"]); stop = have["kcal"] + room
    allowed = [n for n in allowed if any(m[0] in foods[n][9] for m in ahead)]   # no breakfast dishes in the evening
    most = min(MAX_ITEMS, 2 + 2*len(ahead))
    cap = {"kcal": 1.03, "protein": 1.5, "fat": 1.15, "carb": 1.2}
    while len(items) < most and stop - have["kcal"] - added["kcal"] > 50:
        best = None
        # a balanced plate starts with a staple grain and a vegetable, when suitable ones exist
        first = ({"grain"}, {"veg", "leafy"})[len(items)] if room > 300 and len(items) < 2 else None
        wanted = [n for n in allowed if first and first & set(diversity.groups_for(n) or ())]
        for name in sorted(wanted or allowed):
            if any(i["food"] == name for i in items): continue
            if "rice" in name and any("rice" in i["food"] for i in items): continue   # one rice dish is enough
            g = diversity.groups_for(name) or ()
            if any(count.get(x, 0) >= MAX_PER_GROUP.get(x, 9) for x in g): continue
            if foods[name][9] == "b" and any(foods[i["food"]][9] == "b" for i in items): continue   # one breakfast-only dish
            for size in PORTIONS:
                grams = round(foods[name][7]*size)
                n = nut(name, grams); n["fruit"] = grams if name in fruits else 0
                now = {k: have[k] + added[k] for k in NUTRIENTS}
                if now["kcal"] + n["kcal"] > min(stop*1.03, goal["kcal"]*cap["kcal"]): continue
                if n["protein"] > 0 and now["protein"] + n["protein"] > goal["protein"]*cap["protein"]: continue
                gain = sum(w*min(n[k], max(goal[k] - now[k], 0))/goal[k] for k, (_, _, w) in NUTRIENTS.items() if goal[k] > 0)
                if gain <= .02: continue
                over = sum(max(now[k] + n[k] - max(goal[k]*cap[k], now[k]), 0)/goal[k] for k in ("fat", "carb"))
                score = gain/(n["kcal"]/goal["kcal"] + .12) - 12*over
                score *= 1 + .12*bool(set(g) - groups) + .15*(name in liked) + .15*(name in local)
                if name in had: score *= .6
                if score > 0 and (not best or score > best[0]): best = (score, name, grams, n, g, now)
        if not best: break
        _, name, grams, n, g, now = best
        why = sorted((k for k, (_, _, w) in NUTRIENTS.items() if k != "kcal" and goal[k] > 0 and min(n[k], goal[k] - now[k])/goal[k] >= .08),
                     key=lambda k: -min(n[k], goal[k] - now[k])/goal[k])[:3]
        items.append({"food": name, "grams": grams, **{k: round(n[k], 1) for k in NUTRIENTS},
                      "why": [NUTRIENTS[k][0].lower() for k in why]})
        for k in NUTRIENTS: added[k] += n[k]
        groups |= set(g)
        for x in g: count[x] = count.get(x, 0) + 1
    # still well short of the calories: enlarge chosen portions, taking the most useful half serving each time
    while items and added["kcal"] < .92*room:
        best = None
        for it in items:
            name, base = it["food"], foods[it["food"]][7]
            grams = round(it["grams"] + base*.5)
            if grams > base*BIGGEST or name in fruits: continue
            n = nut(name, grams); more = {k: n.get(k, 0) - (it[k] if k != "fruit" else it["fruit"]) for k in NUTRIENTS}
            if have["kcal"] + added["kcal"] + more["kcal"] > min(stop*1.03, goal["kcal"]*cap["kcal"]): continue
            if more["protein"] > 0 and have["protein"] + added["protein"] + more["protein"] > goal["protein"]*cap["protein"]: continue
            score = sum(w*min(more[k], max(goal[k] - have[k] - added[k], 0))/goal[k] for k, (_, _, w) in NUTRIENTS.items() if goal[k] > 0)
            score -= 12*sum(max(have[k] + added[k] + more[k] - max(goal[k]*cap[k], have[k] + added[k]), 0)/goal[k] for k in ("fat", "carb"))
            score /= more["kcal"]/goal["kcal"] + .02
            if not best or score > best[0]: best = (score, it, grams, more)
        if not best: break
        _, it, grams, more = best
        it["grams"] = grams
        for k in NUTRIENTS: added[k] += more[k]; it[k] = round(it[k] + more[k], 1)
    return items, {k: round(v, 1) for k, v in added.items()}

def assign_meals(items, hour, foods):
    """Spreads the suggested foods over the meals that are still ahead today."""
    ahead = meals_ahead(hour)
    load = {m: 0.0 for m in ahead}
    for it in sorted(items, key=lambda i: -i["kcal"]):
        fits = [m for m in ahead if m[0] in foods[it["food"]][9]] or ahead
        it["meal"] = min(fits, key=lambda m: load[m]/(.6 if m == "snack" else 1)); load[it["meal"]] += it["kcal"]
    return sorted(items, key=lambda i: ahead.index(i["meal"]))

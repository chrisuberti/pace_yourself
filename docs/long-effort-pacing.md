# How Pace Yourself paces long efforts

*This page describes planned long-course features that are not yet available. Last updated 2026-12-31.*

---

## Short efforts and long efforts are different sports

A 5-minute climb and a 4-hour gravel race both happen on a bike, but your body pays for them in different currencies.

- **For efforts up to about 20–30 minutes**, the limiting factor is well described by two numbers: your **Critical Power (CP)** — the boundary between "hard but stabilisable" and "the clock is ticking" — and **W′** (pronounced "W prime"), a finite budget of work you can do *above* CP. Spend it and you have to ease off; ride below CP and it slowly refills. Pace Yourself's original engine is built on exactly this, and for a KOM attempt it is the right tool.
- **For efforts of 2–4+ hours**, those two numbers are only the *starting* point. CP itself drifts downward as the hours and kilojoules accumulate — sports scientists call this **durability** — and how much carbohydrate you eat has a large effect on how much it drifts. A plan that assumes your first-hour physiology is still available in hour four will set targets you cannot hold.

Pace Yourself handles both with one engine. You give it a course; it works out which regime the effort is in and blends the constraints accordingly. You don't pick a mode.

## What changes on a long course

**1. Your ceiling decays — and food defends it.**
After about two hours of hard riding, the power you can sustain drops by roughly 9% if you don't eat. Eating about 60 grams of carbohydrate per hour essentially cancels that drop in controlled studies. That's why Pace Yourself asks about fueling on long courses and shows you a *suggested* intake (for a 3–4 hour race, typically around 90 g/h of a glucose + fructose mix) alongside your pacing plan — and why the plan gets more conservative if you tell it you'll eat less.

One important subtlety: **carbs defend your sustainable power, but they don't refill your surge budget.** Your W′ still shrinks over a long ride — by roughly a quarter after two hours — no matter how well you eat. Late-race climbs are planned against that smaller budget, not the fresh one.

**2. Surges become a scarce resource.**
A typical W′ budget buys you, in total, about 9 minutes at 30 watts above CP — or under 3 minutes at 100 watts above. A rolling gravel course can have twenty climbs. The math only works if most climbs are ridden *at or below* your (decaying) sustainable ceiling, reserving genuine surges for the moments that decide a race: the start, a selection, the final. On long courses Pace Yourself therefore plans climbs conservatively and treats W′ as a tactical reserve, not the main pacing tool.

**3. Average power lies on rolling terrain.**
On a lumpy course, two rides with the same average power can cost very different amounts — the spiky one costs more. So for long efforts the plan is built around **Normalized Power and a variability target**, the same approach used by other long-course pacing tools, rather than average power alone.

**4. Recovery between efforts is uncertain — so we plan pessimistically.**
How fast W′ refills when you ease off is genuinely unsettled science: published models disagree by several-fold. Pace Yourself plans your long-course surges against the *pessimistic* end of that range and can show you the range, so a plan never depends on the most optimistic recovery assumption being right.

## What you'll see in a long-course plan

- **One power target per terrain type** (steep climb, climb, flat, headwind, descent…), as always — but on long courses those targets are set against your *fatigued* ceiling in the second half, so late targets are honestly lower than early ones.
- **A fueling suggestion**: grams per hour, total grams, and — for courses with feed zones — how much to carry between them.
- **A range, not false precision**: where the science gives a band (recovery speed, durability), the plan shows the band and is built to survive the pessimistic end.

## The honest limits

- CP is not FTP. They are different measurements that can differ by 20+ watts in either direction for the same rider. Pace Yourself states which one each number in your plan is based on.
- Durability varies a lot between riders. If you've done long rides with a power meter, your own "power after 2,000 kJ" is a better guide than any population average — and Pace Yourself can use it if you provide it.
- These models give *indicative* pacing guidance: targets that point your effort in the right places. They are not a guarantee of a finish time.

## Sources

- Poole et al. (2016), *Critical Power: An Important Fatigue Threshold in Exercise Physiology*, Medicine & Science in Sports & Exercise.
- Jones et al. (2019), *The maximal metabolic steady state*, Physiological Reports.
- Clark et al. (2019), *Carbohydrate ingestion preserves CP during prolonged exercise*, Journal of Applied Physiology.
- Mateo-March et al. (2022), durability in professional cyclists, International Journal of Sports Physiology and Performance.
- Bartram et al. (2018) and Skiba et al. (2012/2015), W′ recovery models, IJSPP / MSSE.
- Thomas et al. (2016), ACSM/AND/DC position stand on nutrition and athletic performance.

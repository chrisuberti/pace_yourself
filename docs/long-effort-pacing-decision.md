# Decision record: long-effort pacing

**Status:** Design direction for a later implementation; the [rider-facing page](long-effort-pacing.md) is not yet deployed.

## Decision

For long efforts, plan against fatigued rather than fresh critical power and W′, account for fueling, and treat surges as a limited tactical reserve. Use Normalized Power and variability as planning aids on rolling terrain rather than relying on average power alone. Present uncertainty and plan recovery conservatively; do not promise a finish time.

**CHO defends CP_eff; it never refills W'_eff.**

Here CHO is carbohydrate, CP_eff is the fatigue-adjusted sustainable-power ceiling, and W'_eff is the fatigue-adjusted capacity for work above it. This is a conservative **design rule**, not a claim that carbohydrate can never affect W′ physiology. Recovery below CP remains a separate process and is not a carbohydrate-driven refill.

## Research and implications

- CP and W′ describe the boundary between exercise domains and finite work above CP; CP should not be equated with FTP or assumed sustainable indefinitely ([Poole 2016](https://pubmed.ncbi.nlm.nih.gov/27031742/); [Jones 2019](https://doi.org/10.14814/phy2.14098)).
- After two hours of heavy cycling, 60 g/h carbohydrate preserved end-test power, a CP proxy, but not work above it, a W′ proxy. This supports separating carbohydrate's effect on the ceiling from the surge reserve ([Clark 2019](https://doi.org/10.1152/japplphysiol.00207.2019)). Fatigue-related power declines also vary with accumulated work and between riders ([Mateo-March 2022](https://doi.org/10.1123/ijspp.2021-0403)).
- W′ recovery depends on recovery conditions, and published models differ ([Skiba 2012](https://doi.org/10.1249/MSS.0b013e3182517a80); [Skiba 2015](https://www.springermedicine.com/intramuscular-determinants-of-the-ability-to-recover-work-capaci/21071604); [Bartram 2018](https://doi.org/10.1123/ijspp.2017-0034)). Bartram's equation was fitted to four elite cyclists; its [erratum](https://europepmc.org/article/MED/36626652) matters when implementing it. A later comparison found existing equations did not reliably predict exhaustion across intermittent protocols ([Welburn 2025, online publication](https://doi.org/10.1007/s00421-025-05912-0)). Use a conservative recovery scenario and expose uncertainty, rather than selecting the most optimistic model.
- Nutrition recommendations inform fueling guidance, not a guarantee of preserved performance ([Thomas, Erdman and Burke 2016](https://pubmed.ncbi.nlm.nih.gov/26891166/)). Rider-specific durability and fueling tolerance vary; population estimates are indicative.

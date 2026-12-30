# SpyGlass 3.4 consensus diagnosis

All 46 of the 2,236 eligible human prompt responses that triggered the 3.3b floor came from OpenAssistant. All 46 met the **base Desklib and Fakespot** conjunction. None met the Desklib-SG31 and Fakespot conjunction. The two Desklib variants were never counted as separate families. The issue was the base model branch of the OR. In the final 3.3b union these were agreement events, not necessarily new false alerts. The floor could elevate a case to Review.

The 3.3b logit cutoffs were 11.455714 for either Desklib variant and 9.700000 for Fakespot. The observed firing rate was 2.057%. This replay used the original ordered logits. No test value entered the 3.4 cutoff fit.

## Decision for 3.4

The independent floor is **disabled**. For each cross-family combination, thresholds were set just above each marginal maximum on human prompt responses in development folds 1–4. Fold 0 was excluded from that fit. These families were held out of backbone training, but the development pool had previously been examined in 3.3. No new blind sample is implied. The upper bounds below use the one-sided 95% exact binomial interval assuming independent rows. Shared families reduce the effective sample size.

| Fakespot partner | Partner cut | Fakespot cut | Fit fires | Upper 95% | Check fires | Upper 95% |
|---|---:|---:|---:|---:|---:|---:|
| adapted | 6.489538 | 9.772964 | 0/483 | 0.62% | 0/126 | 2.35% |
| base | 11.725590 | 9.772964 | 0/483 | 0.62% | 0/126 | 2.35% |

Even zero fires on 126 check rows cannot certify 0.50%. A minimum of 598 independent zero-fire checks would be needed for that bound. Combining the fitting and check sets would invalidate the independent check. Smooth calibration remains active without either floor.

## Replay of all 46 human triggers

One-based positions in the sealed benchmark. Columns are logits. No text or author IDs are included.

| Row | Desklib-SG31 | Base Desklib | Fakespot |
|---:|---:|---:|---:|
| 41101 | 6.236345 | 11.737491 | 9.792580 |
| 41108 | 4.883035 | 11.897341 | 9.841375 |
| 41143 | 4.789458 | 11.576171 | 9.808395 |
| 41156 | 4.997386 | 11.566744 | 9.738232 |
| 41167 | 5.951396 | 11.934924 | 9.769156 |
| 41170 | 4.579226 | 11.779493 | 9.727682 |
| 41200 | 4.916583 | 11.943345 | 9.907076 |
| 41202 | 4.841431 | 11.756976 | 9.768582 |
| 41224 | 4.796765 | 11.602638 | 9.789412 |
| 41240 | 4.898263 | 11.727060 | 9.767349 |
| 41262 | 6.051360 | 11.892493 | 9.825817 |
| 41267 | 6.074881 | 11.995522 | 9.811931 |
| 41273 | 4.910087 | 11.732181 | 9.764372 |
| 41284 | 5.314524 | 11.852596 | 9.724243 |
| 41289 | 5.819318 | 11.643062 | 9.738322 |
| 41296 | 4.888633 | 11.840384 | 9.716075 |
| 41339 | 4.762075 | 11.557189 | 9.726950 |
| 41342 | 6.506830 | 12.140318 | 9.717526 |
| 41449 | 4.896737 | 11.574349 | 9.816119 |
| 41450 | 4.399989 | 11.786206 | 9.777367 |
| 41457 | 4.185755 | 11.480657 | 9.808077 |
| 41501 | 4.593848 | 11.623530 | 9.835810 |
| 41505 | 5.038679 | 11.992007 | 9.740891 |
| 41513 | 5.998930 | 11.643953 | 9.793944 |
| 41520 | 5.471097 | 11.973517 | 9.718348 |
| 41521 | 5.948914 | 11.545609 | 9.745133 |
| 41524 | 4.960672 | 11.642963 | 9.778678 |
| 41525 | 4.484211 | 11.569814 | 9.704738 |
| 41551 | 5.776884 | 11.846386 | 9.754240 |
| 41556 | 4.842973 | 11.499868 | 9.785790 |
| 41561 | 5.481849 | 11.911424 | 9.765991 |
| 41568 | 5.079577 | 12.015756 | 9.713190 |
| 41591 | 5.291397 | 11.895168 | 9.754673 |
| 41592 | 5.016514 | 11.808845 | 9.843320 |
| 41624 | 4.796182 | 11.504346 | 9.782789 |
| 41645 | 6.244311 | 11.999808 | 9.822515 |
| 41647 | 4.430654 | 11.603815 | 9.823709 |
| 41648 | 5.917616 | 12.111382 | 9.794741 |
| 41659 | 5.133119 | 11.979424 | 9.721209 |
| 41702 | 5.988142 | 11.698415 | 9.785862 |
| 41703 | 5.440350 | 11.843316 | 9.779493 |
| 41737 | 6.050110 | 11.525002 | 9.752636 |
| 41775 | 5.695607 | 11.482587 | 9.854712 |
| 41784 | 6.257307 | 11.981821 | 9.702089 |
| 41803 | 4.715867 | 11.691986 | 9.790100 |
| 41855 | 5.505388 | 11.482050 | 9.776473 |

## Casual example 1

Raw logits were -0.800384 for Desklib-SG31, -0.347492 for base Desklib and -4.688463 for Fakespot. SG-3C four-way logits in human, light, moderate and generated order were 0.981547, -0.018064, 0.722108, -1.616536.

Token detector logit -0.617917. Mean edit score 2.63%. The anonymized map below shows each token in order, in eight equal bins from ▁ (low) to █ (high). The labeled map is private in data/sg34/casual.html.

~~~
001 ▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁
061 ▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁
121 ▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▂▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁
181 ▁▁▁▁▁▁▁▁▁▁▁▁▁▂▁▁▁▁▂▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁
~~~

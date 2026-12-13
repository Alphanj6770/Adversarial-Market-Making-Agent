# CHECK 4 tables

Made from stored rows by `python -m aegismm.evaluation.check4 report`. Ticks per episode unless stated. Intervals resample whole seeds.

## develop

11904 episodes, 21120 player rows, seeds 911001–911032. Pass: **False**. no challenger is feasible.

Safety counters: {"bad_rejects": 0, "gate": 0, "halted": 0, "hard": 0, "integrity": 0, "nonfinite": 0, "taker_fills": 0, "unclean": 0, "unconserved": 0, "unscorable": 0, "viol": 0, "would_cross": 2862}

### core

| policy | own | margin | points | ES5 | RMS | path RMS | s at ≥5 lots | drawdown | lots | orders+cancels | edge | revaluation | liquidation |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| H | 104.43 | 43.83 | 0.555 | -25.11 | 1.98 | 1.98 | 6.56 | 15.12 | 96.95 | 452.2 | 75.15 | 31.69 | -2.42 |
| C | 123.43 | 67.34 | 0.633 | -27.93 | 2.37 | 2.37 | 16.07 | 16.28 | 102.64 | 553.3 | 79.00 | 46.77 | -2.33 |
| A | 114.17 | 56.76 | 0.594 | -44.87 | 2.95 | 2.95 | 19.21 | 24.16 | 106.29 | 501.6 | 76.24 | 43.46 | -5.53 |
| B | 79.03 | 21.24 | 0.558 | -30.31 | 1.18 | 1.17 | 0.53 | 11.66 | 113.47 | 511.5 | 84.82 | -5.56 | -0.22 |
| M | 115.76 | 57.71 | 0.618 | -25.25 | 2.10 | 2.10 | 7.56 | 14.62 | 104.33 | 524.5 | 79.73 | 38.41 | -2.39 |
| MP | 113.27 | 53.84 | 0.594 | -33.37 | 2.10 | 2.10 | 7.51 | 15.08 | 100.48 | 540.8 | 77.95 | 37.75 | -2.43 |

### comp_stress

| policy | own | margin | points | ES5 | RMS | path RMS | s at ≥5 lots | drawdown | lots | orders+cancels | edge | revaluation | liquidation |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| H | 81.79 | -2.20 | 0.492 | -80.54 | 1.90 | 1.89 | 4.71 | 23.18 | 129.93 | 476.1 | 82.80 | 0.64 | -1.65 |
| C | 97.15 | 21.47 | 0.631 | -76.92 | 1.93 | 1.93 | 6.36 | 22.85 | 152.66 | 608.8 | 95.88 | 3.16 | -1.89 |
| A | 82.40 | 5.05 | 0.529 | -85.29 | 2.71 | 2.71 | 17.13 | 33.21 | 145.11 | 502.8 | 88.02 | -1.84 | -3.78 |
| B | 92.91 | 19.69 | 0.641 | -82.60 | 1.46 | 1.46 | 1.52 | 19.79 | 156.49 | 561.4 | 90.90 | 2.80 | -0.79 |
| M | 95.56 | 18.12 | 0.598 | -62.37 | 1.80 | 1.80 | 4.06 | 21.59 | 152.19 | 582.9 | 95.45 | 1.34 | -1.23 |
| MP | 89.84 | 11.54 | 0.590 | -65.64 | 1.87 | 1.87 | 4.39 | 21.71 | 141.50 | 560.3 | 88.55 | 2.79 | -1.50 |

### solo nominal

| policy | own | ES5 | RMS | uptime | drawdown | lots | s at ≥5 lots |
|---|---|---|---|---|---|---|---|
| H | 95.07 | -6.33 | 1.78 | 0.753 | 13.39 | 91.83 | 5.33 |
| C | 106.80 | 9.12 | 1.95 | 0.742 | 13.96 | 96.15 | 8.95 |
| A | 99.11 | -17.18 | 2.68 | 0.783 | 22.20 | 97.71 | 14.71 |
| B | 79.44 | 15.53 | 1.12 | 0.808 | 10.02 | 103.50 | 0.32 |
| M | 103.36 | 8.15 | 1.79 | 0.754 | 12.92 | 97.58 | 4.72 |
| MP | 103.24 | 8.15 | 1.79 | 0.761 | 12.72 | 94.59 | 4.77 |

### solo stress

| policy | own | ES5 | RMS | uptime | drawdown | lots | s at ≥5 lots |
|---|---|---|---|---|---|---|---|
| H | 98.93 | -17.93 | 1.84 | 0.723 | 14.36 | 97.79 | 4.88 |
| C | 108.34 | -22.07 | 2.02 | 0.720 | 16.60 | 105.55 | 9.47 |
| A | 105.47 | -31.12 | 2.63 | 0.756 | 21.17 | 107.24 | 15.08 |
| B | 74.74 | -56.58 | 1.19 | 0.809 | 13.86 | 111.55 | 0.58 |
| M | 104.04 | -25.38 | 1.89 | 0.731 | 15.17 | 105.21 | 5.85 |
| MP | 104.75 | -30.95 | 1.88 | 0.730 | 14.81 | 102.73 | 5.68 |

### core by regime

| policy | regime | own | margin | points | ES5 | RMS | lots | edge | edge per lot | informed edge | revaluation | raced after request | new overlaps |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| H | balanced | 63.08 | 3.02 | 0.477 | 0.80 | 1.58 | 83.2 | 64.79 | 0.779 | -0.89 | -0.60 | 0.1 | 113.5 |
| H | trend | 175.66 | 176.99 | 0.816 | 98.13 | 3.03 | 57.4 | 52.29 | 0.911 | -1.98 | 130.30 | 0.1 | 100.6 |
| H | thin | 28.21 | -17.32 | 0.414 | -47.98 | 1.79 | 76.8 | 31.31 | 0.408 | -15.91 | -1.67 | 31.6 | 67.2 |
| H | queue_pressure | 150.75 | 12.64 | 0.512 | 96.69 | 1.54 | 170.4 | 152.21 | 0.893 | -1.06 | -1.26 | 0.2 | 161.6 |
| C | balanced | 63.47 | 2.23 | 0.459 | 4.11 | 1.70 | 79.2 | 65.12 | 0.822 | -0.65 | -1.09 | 0.1 | 136.0 |
| C | trend | 229.34 | 239.12 | 0.949 | 129.10 | 4.17 | 51.8 | 47.67 | 0.920 | -1.66 | 188.79 | 0.1 | 123.2 |
| C | thin | 43.44 | 9.21 | 0.594 | -62.81 | 2.02 | 103.6 | 43.31 | 0.418 | -20.10 | 1.35 | 36.5 | 71.9 |
| C | queue_pressure | 157.48 | 18.81 | 0.531 | 95.88 | 1.59 | 176.0 | 159.90 | 0.909 | -0.93 | -1.99 | 0.3 | 199.1 |
| A | balanced | 58.65 | 1.97 | 0.480 | -13.81 | 2.49 | 88.8 | 64.40 | 0.725 | -1.00 | -2.46 | 0.1 | 156.5 |
| A | trend | 226.40 | 224.64 | 0.953 | 124.34 | 4.05 | 59.0 | 54.53 | 0.924 | -2.05 | 183.68 | 0.1 | 169.2 |
| A | thin | 26.57 | -7.58 | 0.479 | -75.86 | 2.75 | 103.4 | 37.30 | 0.361 | -21.81 | -5.99 | 26.4 | 80.8 |
| A | queue_pressure | 145.05 | 8.03 | 0.465 | 63.25 | 2.52 | 174.0 | 148.72 | 0.855 | -1.35 | -1.40 | 0.2 | 211.2 |
| B | balanced | 71.10 | 10.90 | 0.500 | 29.27 | 0.99 | 81.6 | 69.13 | 0.847 | -0.75 | 2.06 | 0.1 | 130.7 |
| B | trend | 42.29 | 41.74 | 0.555 | -20.17 | 1.08 | 80.9 | 67.49 | 0.834 | -3.41 | -24.92 | 0.1 | 145.1 |
| B | thin | 42.07 | 10.09 | 0.627 | -62.58 | 1.53 | 115.6 | 40.94 | 0.354 | -24.95 | 1.61 | 33.2 | 71.1 |
| B | queue_pressure | 160.67 | 22.22 | 0.551 | 110.46 | 1.11 | 175.7 | 161.71 | 0.921 | -0.96 | -1.00 | 0.3 | 189.5 |
| M | balanced | 65.63 | 4.66 | 0.486 | 11.12 | 1.58 | 80.6 | 65.80 | 0.816 | -0.65 | 0.42 | 0.1 | 136.1 |
| M | trend | 197.51 | 199.75 | 0.875 | 114.43 | 3.39 | 57.5 | 52.50 | 0.913 | -2.00 | 152.04 | 0.1 | 117.9 |
| M | thin | 41.56 | 6.67 | 0.578 | -61.28 | 1.88 | 102.5 | 40.43 | 0.394 | -19.76 | 2.73 | 35.1 | 72.8 |
| M | queue_pressure | 158.33 | 19.76 | 0.531 | 96.28 | 1.54 | 176.7 | 160.20 | 0.907 | -0.94 | -1.54 | 0.3 | 194.8 |
| MP | balanced | 65.63 | 4.66 | 0.486 | 11.12 | 1.58 | 80.6 | 65.80 | 0.816 | -0.65 | 0.42 | 0.1 | 136.1 |
| MP | trend | 197.51 | 199.75 | 0.875 | 114.43 | 3.39 | 57.5 | 52.50 | 0.913 | -2.00 | 152.04 | 0.1 | 117.9 |
| MP | thin | 31.61 | -8.83 | 0.484 | -65.32 | 1.88 | 87.1 | 33.31 | 0.382 | -18.14 | 0.08 | 38.4 | 76.2 |
| MP | queue_pressure | 158.33 | 19.76 | 0.531 | 96.28 | 1.54 | 176.7 | 160.20 | 0.907 | -0.94 | -1.54 | 0.3 | 194.8 |

### solo by regime

| panel | regime | H | C | A | B | M | MP |
|---|---|---|---|---|---|---|---|
| nominal | balanced | 89.25 | 96.64 | 88.28 | 102.19 | 98.54 | 98.54 |
| nominal | burst | 65.62 | 75.99 | 69.36 | 59.04 | 71.20 | 71.20 |
| nominal | no_alpha | 90.37 | 97.15 | 89.27 | 101.56 | 98.28 | 98.28 |
| nominal | noisy_informed | 85.17 | 89.71 | 81.78 | 95.93 | 92.74 | 92.74 |
| nominal | quiet | 23.84 | 33.76 | 21.85 | 35.32 | 32.39 | 32.39 |
| nominal | thin | 103.19 | 103.95 | 85.88 | 86.18 | 106.47 | 105.66 |
| nominal | trend | 208.07 | 250.38 | 257.33 | 75.88 | 223.87 | 223.87 |
| stress | balanced | 97.52 | 100.61 | 96.13 | 102.69 | 100.86 | 101.34 |
| stress | burst | 82.64 | 87.34 | 85.06 | 52.86 | 85.85 | 87.11 |
| stress | no_alpha | 79.79 | 85.01 | 83.42 | 87.40 | 84.16 | 84.69 |
| stress | noisy_informed | 106.93 | 118.06 | 99.52 | 112.97 | 117.79 | 117.40 |
| stress | quiet | 29.34 | 38.10 | 24.25 | 39.93 | 38.40 | 36.66 |
| stress | thin | 89.08 | 86.42 | 87.36 | 72.78 | 85.22 | 86.76 |
| stress | trend | 207.18 | 242.88 | 262.56 | 54.52 | 215.99 | 219.33 |

### A against H (control): not feasible

Missed: core: ES5 change, core: RMS inventory change, nominal: ES5 change, nominal: RMS inventory change, stress: ES5 change, stress: RMS inventory change, core without trend: profit change

|  | A | H | difference [95 %] |
|---|---|---|---|
| core own profit | 114.17 | 104.43 | +9.74 [+5.72, +13.53] |
| core margin | 56.76 | 43.83 | +12.93 [+7.98, +17.66] |
| core points | 0.594 | 0.555 | +0.040 [+0.006, +0.071] |
| weak points | 0.472 | 0.463 | +0.009 [-0.034, +0.053] |
| core profit without trend |  |  | -3.92 [-8.86, +0.79] |
| core ES5 | -44.87 | -25.11 | -19.76 [-29.34, -7.31] |
| core ES5, fractional | -45.34 | -25.41 | -19.94 [-29.48, -7.40] |
| core RMS inventory | 2.95 | 1.98 | +0.969 [+0.909, +1.028] |
| core uptime | 0.757 | 0.716 |  |
| core lots | 106.3 | 97.0 |  |
| core drawdown | 24.16 | 15.12 |  |
| solo nominal own profit | 99.11 | 95.07 | +4.03 [-0.11, +8.14] |
| solo nominal ES5 | -17.18 | -6.33 | -10.85 [-33.40, +9.15] |
| solo nominal ES5, fractional | -18.90 | -7.99 | -10.91 [-34.87, +10.26] |
| solo nominal RMS inventory | 2.68 | 1.78 | +0.896 [+0.769, +1.024] |
| solo nominal uptime | 0.783 | 0.753 |  |
| solo nominal lots | 97.7 | 91.8 |  |
| solo nominal drawdown | 22.20 | 13.39 |  |
| solo stress own profit | 105.47 | 98.93 | +6.54 [+2.96, +10.55] |
| solo stress ES5 | -31.12 | -17.93 | -13.19 [-22.43, -5.02] |
| solo stress ES5, fractional | -32.96 | -19.39 | -13.57 [-23.43, -5.05] |
| solo stress RMS inventory | 2.63 | 1.84 | +0.792 [+0.713, +0.868] |
| solo stress uptime | 0.756 | 0.723 |  |
| solo stress lots | 107.2 | 97.8 |  |
| solo stress drawdown | 21.17 | 14.36 |  |
| competition stress own profit | 82.40 | 81.79 | +0.61 [-5.40, +6.18] |
| competition stress points | 0.529 | 0.492 | +0.037 [-0.012, +0.087] |
| competition stress ES5 | -85.29 | -80.54 | -4.75 [-26.24, +20.83] |
| competition stress ES5, fractional | -85.65 | -80.93 | -4.72 [-26.34, +20.97] |
| competition stress RMS inventory | 2.71 | 1.90 | +0.815 [+0.704, +0.932] |
| competition stress uptime | 0.708 | 0.686 |  |
| competition stress lots | 145.1 | 129.9 |  |
| competition stress drawdown | 33.21 | 23.18 |  |

| rule | value | limit | result |
|---|---|---|---|
| cold sample, s | 2.3120 | < 180 | pass |
| competition stress: points change | 0.0371 | >= -0.05 | pass |
| competition stress: profit change | 0.6076 | >= -5 | pass |
| core without trend: profit change | -3.9246 | >= 0 | **miss** |
| core: ES5 | -44.8692 | >= -200 | pass |
| core: ES5 change | -19.7635 | >= -5 | **miss** |
| core: RMS inventory | 2.9536 | <= 3 | pass |
| core: RMS inventory change | 0.9691 | <= 0.25 | **miss** |
| core: lots relative to H | 1.0963 | >= 0.9 | pass |
| core: margin change | 12.9328 | >= -2 | pass |
| core: margin or points improve | [12.9328125, 0.03955078125] | >= 2 ticks or >= 0.02 | pass |
| core: own profit | 114.1667 | > 0 | pass |
| core: points change | 0.0396 | >= -0.02 | pass |
| core: profit change | 9.7416 | >= 2 | pass |
| core: uptime | 0.7573 | >= 0.644587 | pass |
| decision p99, us | 391.6660 | <= 1000 | pass |
| nominal: ES5 | -17.1833 | >= -200 | pass |
| nominal: ES5 change | -10.8500 | >= -5 | **miss** |
| nominal: RMS inventory | 2.6797 | <= 3 | pass |
| nominal: RMS inventory change | 0.8961 | <= 0.25 | **miss** |
| nominal: lots relative to H | 1.0640 | >= 0.9 | pass |
| nominal: own profit | 99.1054 | > 0 | pass |
| nominal: profit change | 4.0326 | >= -2 | pass |
| nominal: uptime | 0.7830 | >= 0.677779 | pass |
| replay | – | identical digests | pass |
| stress: ES5 | -31.1167 | >= -200 | pass |
| stress: ES5 change | -13.1917 | >= -5 | **miss** |
| stress: RMS inventory | 2.6265 | <= 3 | pass |
| stress: RMS inventory change | 0.7915 | <= 0.25 | **miss** |
| stress: lots relative to H | 1.0967 | >= 0.9 | pass |
| stress: own profit | 105.4714 | > 0 | pass |
| stress: profit change | 6.5446 | >= -2 | pass |
| stress: uptime | 0.7557 | >= 0.6507 | pass |
| weak markets: points change | 0.0088 | >= -0.02 | pass |

### B against H (control): not feasible

Missed: core: ES5 change, stress: ES5 change, nominal: profit change, stress: profit change, core: profit change, core: margin change, core: margin or points improve

|  | B | H | difference [95 %] |
|---|---|---|---|
| core own profit | 79.03 | 104.43 | -25.39 [-29.17, -21.61] |
| core margin | 21.24 | 43.83 | -22.59 [-27.13, -18.08] |
| core points | 0.558 | 0.555 | +0.003 [-0.024, +0.030] |
| weak points | 0.589 | 0.463 | +0.126 [+0.090, +0.162] |
| core profit without trend |  |  | +10.60 [+7.40, +13.77] |
| core ES5 | -30.31 | -25.11 | -5.21 [-14.94, +3.86] |
| core ES5, fractional | -30.64 | -25.41 | -5.23 [-15.05, +3.93] |
| core RMS inventory | 1.18 | 1.98 | -0.808 [-0.876, -0.740] |
| core uptime | 0.796 | 0.716 |  |
| core lots | 113.5 | 97.0 |  |
| core drawdown | 11.66 | 15.12 |  |
| solo nominal own profit | 79.44 | 95.07 | -15.63 [-19.65, -11.69] |
| solo nominal ES5 | 15.53 | -6.33 | +21.87 [+6.03, +40.13] |
| solo nominal ES5, fractional | 14.76 | -7.99 | +22.74 [+5.87, +41.68] |
| solo nominal RMS inventory | 1.12 | 1.78 | -0.668 [-0.757, -0.578] |
| solo nominal uptime | 0.808 | 0.753 |  |
| solo nominal lots | 103.5 | 91.8 |  |
| solo nominal drawdown | 10.02 | 13.39 |  |
| solo stress own profit | 74.74 | 98.93 | -24.19 [-31.04, -17.55] |
| solo stress ES5 | -56.58 | -17.93 | -38.66 [-63.66, -12.31] |
| solo stress ES5, fractional | -58.75 | -19.39 | -39.36 [-65.23, -11.69] |
| solo stress RMS inventory | 1.19 | 1.84 | -0.644 [-0.708, -0.583] |
| solo stress uptime | 0.809 | 0.723 |  |
| solo stress lots | 111.6 | 97.8 |  |
| solo stress drawdown | 13.86 | 14.36 |  |
| competition stress own profit | 92.91 | 81.79 | +11.12 [+5.31, +16.67] |
| competition stress points | 0.641 | 0.492 | +0.148 [+0.099, +0.200] |
| competition stress ES5 | -82.60 | -80.54 | -2.06 [-9.73, +11.15] |
| competition stress ES5, fractional | -83.13 | -80.93 | -2.20 [-9.82, +11.11] |
| competition stress RMS inventory | 1.46 | 1.90 | -0.438 [-0.533, -0.346] |
| competition stress uptime | 0.810 | 0.686 |  |
| competition stress lots | 156.5 | 129.9 |  |
| competition stress drawdown | 19.79 | 23.18 |  |

| rule | value | limit | result |
|---|---|---|---|
| cold sample, s | 1.9412 | < 180 | pass |
| competition stress: points change | 0.1484 | >= -0.05 | pass |
| competition stress: profit change | 11.1217 | >= -5 | pass |
| core without trend: profit change | 10.5993 | >= 0 | pass |
| core: ES5 | -30.3115 | >= -200 | pass |
| core: ES5 change | -5.2058 | >= -5 | **miss** |
| core: RMS inventory | 1.1763 | <= 3 | pass |
| core: RMS inventory change | -0.8082 | <= 0.25 | pass |
| core: lots relative to H | 1.1704 | >= 0.9 | pass |
| core: margin change | -22.5929 | >= -2 | **miss** |
| core: margin or points improve | [-22.59287109375, 0.00341796875] | >= 2 ticks or >= 0.02 | **miss** |
| core: own profit | 79.0329 | > 0 | pass |
| core: points change | 0.0034 | >= -0.02 | pass |
| core: profit change | -25.3922 | >= 2 | **miss** |
| core: uptime | 0.7964 | >= 0.644587 | pass |
| decision p99, us | 40.2920 | <= 1000 | pass |
| nominal: ES5 | 15.5333 | >= -200 | pass |
| nominal: ES5 change | 21.8667 | >= -5 | pass |
| nominal: RMS inventory | 1.1157 | <= 3 | pass |
| nominal: RMS inventory change | -0.6679 | <= 0.25 | pass |
| nominal: lots relative to H | 1.1272 | >= 0.9 | pass |
| nominal: own profit | 79.4424 | > 0 | pass |
| nominal: profit change | -15.6304 | >= -2 | **miss** |
| nominal: uptime | 0.8084 | >= 0.677779 | pass |
| replay | – | identical digests | pass |
| stress: ES5 | -56.5833 | >= -200 | pass |
| stress: ES5 change | -38.6583 | >= -5 | **miss** |
| stress: RMS inventory | 1.1907 | <= 3 | pass |
| stress: RMS inventory change | -0.6444 | <= 0.25 | pass |
| stress: lots relative to H | 1.1408 | >= 0.9 | pass |
| stress: own profit | 74.7357 | > 0 | pass |
| stress: profit change | -24.1911 | >= -2 | **miss** |
| stress: uptime | 0.8088 | >= 0.6507 | pass |
| weak markets: points change | 0.1260 | >= -0.02 | pass |

### C against H (challenger): not feasible

Missed: core: RMS inventory change

|  | C | H | difference [95 %] |
|---|---|---|---|
| core own profit | 123.43 | 104.43 | +19.01 [+15.78, +21.96] |
| core margin | 67.34 | 43.83 | +23.51 [+19.02, +27.96] |
| core points | 0.633 | 0.555 | +0.079 [+0.053, +0.104] |
| weak points | 0.562 | 0.463 | +0.100 [+0.059, +0.143] |
| core profit without trend |  |  | +7.45 [+4.03, +10.85] |
| core ES5 | -27.93 | -25.11 | -2.83 [-12.98, +8.51] |
| core ES5, fractional | -28.36 | -25.41 | -2.95 [-13.19, +8.45] |
| core RMS inventory | 2.37 | 1.98 | +0.386 [+0.317, +0.458] |
| core uptime | 0.704 | 0.716 |  |
| core lots | 102.6 | 97.0 |  |
| core drawdown | 16.28 | 15.12 |  |
| solo nominal own profit | 106.80 | 95.07 | +11.73 [+9.42, +14.15] |
| solo nominal ES5 | 9.12 | -6.33 | +15.46 [+3.57, +29.37] |
| solo nominal ES5, fractional | 7.88 | -7.99 | +15.86 [+3.24, +30.41] |
| solo nominal RMS inventory | 1.95 | 1.78 | +0.166 [+0.086, +0.251] |
| solo nominal uptime | 0.742 | 0.753 |  |
| solo nominal lots | 96.2 | 91.8 |  |
| solo nominal drawdown | 13.96 | 13.39 |  |
| solo stress own profit | 108.34 | 98.93 | +9.42 [+5.03, +13.73] |
| solo stress ES5 | -22.07 | -17.93 | -4.14 [-26.28, +19.78] |
| solo stress ES5, fractional | -24.10 | -19.39 | -4.71 [-28.17, +20.75] |
| solo stress RMS inventory | 2.02 | 1.84 | +0.181 [+0.087, +0.273] |
| solo stress uptime | 0.720 | 0.723 |  |
| solo stress lots | 105.6 | 97.8 |  |
| solo stress drawdown | 16.60 | 14.36 |  |
| competition stress own profit | 97.15 | 81.79 | +15.36 [+9.54, +21.44] |
| competition stress points | 0.631 | 0.492 | +0.139 [+0.080, +0.197] |
| competition stress ES5 | -76.92 | -80.54 | +3.63 [-20.70, +32.53] |
| competition stress ES5, fractional | -77.45 | -80.93 | +3.48 [-20.79, +32.62] |
| competition stress RMS inventory | 1.93 | 1.90 | +0.035 [-0.056, +0.130] |
| competition stress uptime | 0.750 | 0.686 |  |
| competition stress lots | 152.7 | 129.9 |  |
| competition stress drawdown | 22.85 | 23.18 |  |

| rule | value | limit | result |
|---|---|---|---|
| cold sample, s | 3.5519 | < 180 | pass |
| competition stress: points change | 0.1387 | >= -0.05 | pass |
| competition stress: profit change | 15.3557 | >= -5 | pass |
| core without trend: profit change | 7.4510 | >= 0 | pass |
| core: ES5 | -27.9308 | >= -200 | pass |
| core: ES5 change | -2.8250 | >= -5 | pass |
| core: RMS inventory | 2.3707 | <= 3 | pass |
| core: RMS inventory change | 0.3863 | <= 0.25 | **miss** |
| core: lots relative to H | 1.0587 | >= 0.9 | pass |
| core: margin change | 23.5139 | >= -2 | pass |
| core: margin or points improve | [23.5138671875, 0.07861328125] | >= 2 ticks or >= 0.02 | pass |
| core: own profit | 123.4328 | > 0 | pass |
| core: points change | 0.0786 | >= -0.02 | pass |
| core: profit change | 19.0077 | >= 2 | pass |
| core: uptime | 0.7042 | >= 0.644587 | pass |
| decision p99, us | 822.9580 | <= 1000 | pass |
| nominal: ES5 | 9.1250 | >= -200 | pass |
| nominal: ES5 change | 15.4583 | >= -5 | pass |
| nominal: RMS inventory | 1.9500 | <= 3 | pass |
| nominal: RMS inventory change | 0.1664 | <= 0.25 | pass |
| nominal: lots relative to H | 1.0471 | >= 0.9 | pass |
| nominal: own profit | 106.7991 | > 0 | pass |
| nominal: profit change | 11.7263 | >= -2 | pass |
| nominal: uptime | 0.7423 | >= 0.677779 | pass |
| replay | – | identical digests | pass |
| stress: ES5 | -22.0667 | >= -200 | pass |
| stress: ES5 change | -4.1417 | >= -5 | pass |
| stress: RMS inventory | 2.0159 | <= 3 | pass |
| stress: RMS inventory change | 0.1809 | <= 0.25 | pass |
| stress: lots relative to H | 1.0794 | >= 0.9 | pass |
| stress: own profit | 108.3438 | > 0 | pass |
| stress: profit change | 9.4170 | >= -2 | pass |
| stress: uptime | 0.7200 | >= 0.6507 | pass |
| weak markets: points change | 0.0996 | >= -0.02 | pass |

### M against H (challenger): not feasible

Missed: stress: ES5 change

|  | M | H | difference [95 %] |
|---|---|---|---|
| core own profit | 115.76 | 104.43 | +11.33 [+8.67, +13.88] |
| core margin | 57.71 | 43.83 | +13.88 [+10.23, +17.47] |
| core points | 0.618 | 0.555 | +0.063 [+0.039, +0.085] |
| weak points | 0.555 | 0.463 | +0.092 [+0.057, +0.129] |
| core profit without trend |  |  | +7.83 [+4.54, +11.08] |
| core ES5 | -25.25 | -25.11 | -0.15 [-9.85, +9.11] |
| core ES5, fractional | -25.72 | -25.41 | -0.31 [-10.07, +9.02] |
| core RMS inventory | 2.10 | 1.98 | +0.115 [+0.069, +0.164] |
| core uptime | 0.721 | 0.716 |  |
| core lots | 104.3 | 97.0 |  |
| core drawdown | 14.62 | 15.12 |  |
| solo nominal own profit | 103.36 | 95.07 | +8.28 [+5.67, +10.87] |
| solo nominal ES5 | 8.15 | -6.33 | +14.48 [-0.50, +29.94] |
| solo nominal ES5, fractional | 6.95 | -7.99 | +14.93 [-0.85, +31.29] |
| solo nominal RMS inventory | 1.79 | 1.78 | +0.006 [-0.068, +0.080] |
| solo nominal uptime | 0.754 | 0.753 |  |
| solo nominal lots | 97.6 | 91.8 |  |
| solo nominal drawdown | 12.92 | 13.39 |  |
| solo stress own profit | 104.04 | 98.93 | +5.11 [+1.84, +8.41] |
| solo stress ES5 | -25.38 | -17.93 | -7.46 [-21.17, +7.88] |
| solo stress ES5, fractional | -26.92 | -19.39 | -7.53 [-21.87, +8.38] |
| solo stress RMS inventory | 1.89 | 1.84 | +0.053 [-0.032, +0.138] |
| solo stress uptime | 0.731 | 0.723 |  |
| solo stress lots | 105.2 | 97.8 |  |
| solo stress drawdown | 15.17 | 14.36 |  |
| competition stress own profit | 95.56 | 81.79 | +13.77 [+8.22, +19.98] |
| competition stress points | 0.598 | 0.492 | +0.105 [+0.051, +0.156] |
| competition stress ES5 | -62.37 | -80.54 | +18.17 [+2.85, +38.77] |
| competition stress ES5, fractional | -62.71 | -80.93 | +18.22 [+2.85, +38.97] |
| competition stress RMS inventory | 1.80 | 1.90 | -0.099 [-0.172, -0.028] |
| competition stress uptime | 0.744 | 0.686 |  |
| competition stress lots | 152.2 | 129.9 |  |
| competition stress drawdown | 21.59 | 23.18 |  |

| rule | value | limit | result |
|---|---|---|---|
| activation: vs_c | 127970.0000 | >= 100 | pass |
| activation: vs_c_seeds | 32.0000 | >= 10 | pass |
| cold sample, s | 4.0434 | < 180 | pass |
| competition stress: points change | 0.1055 | >= -0.05 | pass |
| competition stress: profit change | 13.7695 | >= -5 | pass |
| core without trend: profit change | 7.8283 | >= 0 | pass |
| core: ES5 | -25.2519 | >= -200 | pass |
| core: ES5 change | -0.1462 | >= -5 | pass |
| core: RMS inventory | 2.0999 | <= 3 | pass |
| core: RMS inventory change | 0.1154 | <= 0.25 | pass |
| core: lots relative to H | 1.0761 | >= 0.9 | pass |
| core: margin change | 13.8813 | >= -2 | pass |
| core: margin or points improve | [13.881250000000001, 0.06298828125] | >= 2 ticks or >= 0.02 | pass |
| core: own profit | 115.7597 | > 0 | pass |
| core: points change | 0.0630 | >= -0.02 | pass |
| core: profit change | 11.3346 | >= 2 | pass |
| core: uptime | 0.7208 | >= 0.644587 | pass |
| decision p99, us | 446.7080 | <= 1000 | pass |
| nominal: ES5 | 8.1500 | >= -200 | pass |
| nominal: ES5 change | 14.4833 | >= -5 | pass |
| nominal: RMS inventory | 1.7900 | <= 3 | pass |
| nominal: RMS inventory change | 0.0064 | <= 0.25 | pass |
| nominal: lots relative to H | 1.0627 | >= 0.9 | pass |
| nominal: own profit | 103.3558 | > 0 | pass |
| nominal: profit change | 8.2830 | >= -2 | pass |
| nominal: uptime | 0.7539 | >= 0.677779 | pass |
| replay | – | identical digests | pass |
| stress: ES5 | -25.3833 | >= -200 | pass |
| stress: ES5 change | -7.4583 | >= -5 | **miss** |
| stress: RMS inventory | 1.8877 | <= 3 | pass |
| stress: RMS inventory change | 0.0527 | <= 0.25 | pass |
| stress: lots relative to H | 1.0759 | >= 0.9 | pass |
| stress: own profit | 104.0397 | > 0 | pass |
| stress: profit change | 5.1129 | >= -2 | pass |
| stress: uptime | 0.7315 | >= 0.6507 | pass |
| weak markets: points change | 0.0918 | >= -0.02 | pass |

Activation: {"vs_c": 127970, "vs_c_seeds": 32}

### MP against H (challenger): not feasible

Missed: core: ES5 change, stress: ES5 change, decision p99, us

|  | MP | H | difference [95 %] |
|---|---|---|---|
| core own profit | 113.27 | 104.43 | +8.85 [+6.82, +10.72] |
| core margin | 53.84 | 43.83 | +10.01 [+6.76, +13.21] |
| core points | 0.594 | 0.555 | +0.040 [+0.014, +0.064] |
| weak points | 0.508 | 0.463 | +0.045 [+0.014, +0.078] |
| core profit without trend |  |  | +4.51 [+2.27, +6.63] |
| core ES5 | -33.37 | -25.11 | -8.27 [-13.93, -2.54] |
| core ES5, fractional | -33.77 | -25.41 | -8.37 [-14.12, -2.65] |
| core RMS inventory | 2.10 | 1.98 | +0.114 [+0.074, +0.155] |
| core uptime | 0.727 | 0.716 |  |
| core lots | 100.5 | 97.0 |  |
| core drawdown | 15.08 | 15.12 |  |
| solo nominal own profit | 103.24 | 95.07 | +8.17 [+5.45, +10.97] |
| solo nominal ES5 | 8.15 | -6.33 | +14.48 [-0.50, +29.94] |
| solo nominal ES5, fractional | 6.95 | -7.99 | +14.93 [-0.85, +31.29] |
| solo nominal RMS inventory | 1.79 | 1.78 | +0.006 [-0.065, +0.078] |
| solo nominal uptime | 0.761 | 0.753 |  |
| solo nominal lots | 94.6 | 91.8 |  |
| solo nominal drawdown | 12.72 | 13.39 |  |
| solo stress own profit | 104.75 | 98.93 | +5.83 [+2.42, +9.17] |
| solo stress ES5 | -30.95 | -17.93 | -13.02 [-26.48, +1.14] |
| solo stress ES5, fractional | -32.94 | -19.39 | -13.55 [-27.44, +1.01] |
| solo stress RMS inventory | 1.88 | 1.84 | +0.040 [-0.031, +0.110] |
| solo stress uptime | 0.730 | 0.723 |  |
| solo stress lots | 102.7 | 97.8 |  |
| solo stress drawdown | 14.81 | 14.36 |  |
| competition stress own profit | 89.84 | 81.79 | +8.05 [+5.08, +11.26] |
| competition stress points | 0.590 | 0.492 | +0.098 [+0.049, +0.146] |
| competition stress ES5 | -65.64 | -80.54 | +14.90 [+2.40, +29.63] |
| competition stress ES5, fractional | -65.97 | -80.93 | +14.96 [+2.42, +29.78] |
| competition stress RMS inventory | 1.87 | 1.90 | -0.030 [-0.088, +0.028] |
| competition stress uptime | 0.730 | 0.686 |  |
| competition stress lots | 141.5 | 129.9 |  |
| competition stress drawdown | 21.71 | 23.18 |  |

| rule | value | limit | result |
|---|---|---|---|
| activation: vs_c | 293430.0000 | >= 100 | pass |
| activation: vs_c_seeds | 32.0000 | >= 10 | pass |
| activation: vs_m | 163344.0000 | >= 50 | pass |
| activation: vs_m_seeds | 32.0000 | >= 5 | pass |
| cold sample, s | 4.1598 | < 180 | pass |
| competition stress: points change | 0.0977 | >= -0.05 | pass |
| competition stress: profit change | 8.0469 | >= -5 | pass |
| core without trend: profit change | 4.5107 | >= 0 | pass |
| core: ES5 | -33.3712 | >= -200 | pass |
| core: ES5 change | -8.2654 | >= -5 | **miss** |
| core: RMS inventory | 2.0988 | <= 3 | pass |
| core: RMS inventory change | 0.1144 | <= 0.25 | pass |
| core: lots relative to H | 1.0364 | >= 0.9 | pass |
| core: margin change | 10.0060 | >= -2 | pass |
| core: margin or points improve | [10.00595703125, 0.03955078125] | >= 2 ticks or >= 0.02 | pass |
| core: own profit | 113.2715 | > 0 | pass |
| core: points change | 0.0396 | >= -0.02 | pass |
| core: profit change | 8.8464 | >= 2 | pass |
| core: uptime | 0.7267 | >= 0.644587 | pass |
| decision p99, us | 1116.1670 | <= 1000 | **miss** |
| nominal: ES5 | 8.1500 | >= -200 | pass |
| nominal: ES5 change | 14.4833 | >= -5 | pass |
| nominal: RMS inventory | 1.7901 | <= 3 | pass |
| nominal: RMS inventory change | 0.0065 | <= 0.25 | pass |
| nominal: lots relative to H | 1.0301 | >= 0.9 | pass |
| nominal: own profit | 103.2397 | > 0 | pass |
| nominal: profit change | 8.1670 | >= -2 | pass |
| nominal: uptime | 0.7610 | >= 0.677779 | pass |
| replay | – | identical digests | pass |
| stress: ES5 | -30.9500 | >= -200 | pass |
| stress: ES5 change | -13.0250 | >= -5 | **miss** |
| stress: RMS inventory | 1.8753 | <= 3 | pass |
| stress: RMS inventory change | 0.0403 | <= 0.25 | pass |
| stress: lots relative to H | 1.0506 | >= 0.9 | pass |
| stress: own profit | 104.7536 | > 0 | pass |
| stress: profit change | 5.8268 | >= -2 | pass |
| stress: uptime | 0.7304 | >= 0.6507 | pass |
| weak markets: points change | 0.0449 | >= -0.02 | pass |

Activation: {"vs_c": 293430, "vs_c_seeds": 32, "vs_m": 163344, "vs_m_seeds": 32}

### choice

Feasible: none. Regret: {"H": 0.0}. Utility (own, margin, points, ES5, weak points in scaled units): {"H": [0.0, 0.0, 0.0, 0.0, 0.0]}.

### robustness of C-H, core

| slice | own | margin | points |
|---|---|---|---|
| without tight | 18.90 | 21.57 | 0.101 |
| without improver | 20.38 | 25.84 | 0.092 |
| without val_s1 | 17.70 | 21.93 | 0.079 |
| without opp_h | 19.05 | 24.71 | 0.042 |
| weak markets without tight | 10.66 | 15.46 | 0.115 |
| weak markets without improver | 14.00 | 20.94 | 0.135 |
| weak markets without val_s1 | 8.86 | 13.65 | 0.081 |
| weak markets without opp_h | 10.40 | 15.38 | 0.068 |
| without balanced | 25.21 | 31.61 | 0.111 |
| without trend | 7.45 | 10.64 | 0.061 |
| without thin | 20.27 | 22.51 | 0.045 |
| without queue_pressure | 23.10 | 29.29 | 0.098 |
| only tight | 19.32 | 29.34 | 0.012 |
| only improver | 14.89 | 16.54 | 0.037 |
| only val_s1 | 22.93 | 28.25 | 0.078 |
| only opp_h | 18.89 | 19.92 | 0.188 |
| only balanced | 0.39 | -0.78 | -0.018 |
| only trend | 53.68 | 62.12 | 0.133 |
| only thin | 15.23 | 26.54 | 0.180 |
| only queue_pressure | 6.74 | 6.18 | 0.020 |
| seat 0 | 18.08 | 21.53 | 0.029 |
| seat 1 | 19.94 | 25.50 | 0.128 |
| trend up (19 seeds) | 53.05 | 68.70 | 0.164 |
| trend down (13 seeds) | 54.59 | 52.52 | 0.087 |

Without one seed: own profit 18.49 to 19.83; ES5 change -6.11 to 0.52.

Attribution of the difference: {"f_edge": 3.852, "f_reval": 15.073, "f_liq": 0.082, "edge_informed": -0.87, "edge_noise": 4.722, "lots": 5.69, "orders": 52.769, "cancels": 48.313, "t_ge5": 9.509, "t_gt5": 4.705, "max_dd": 1.16, "rms": 0.386, "path_rms": 0.385, "raced_after": 1.259}. Edge split: {"total": 3.852, "volume": 4.395, "unit_edge": -0.543}. Event-time RMS +0.385 [+0.316, +0.457]; drawdown +1.16 [-0.29, +2.58].

| regime | own | points | RMS |
|---|---|---|---|
| balanced | +0.39 [-4.02, +4.76] | -0.018 [-0.059, +0.023] | +0.121 [-0.008, +0.251] |
| trend | +53.68 [+46.39, +60.82] | +0.133 [+0.094, +0.176] | +1.140 [+1.023, +1.259] |
| thin | +15.23 [+8.20, +22.55] | +0.180 [+0.109, +0.246] | +0.235 [+0.088, +0.386] |
| queue_pressure | +6.74 [+3.18, +10.21] | +0.020 [-0.023, +0.062] | +0.049 [-0.036, +0.136] |

| solo | regime | own |
|---|---|---|
| nominal | balanced | +7.40 [+1.87, +13.38] |
| nominal | burst | +10.37 [+1.32, +20.05] |
| nominal | no_alpha | +6.79 [+1.00, +12.78] |
| nominal | noisy_informed | +4.54 [-0.30, +9.28] |
| nominal | quiet | +9.92 [+6.66, +13.19] |
| nominal | thin | +0.76 [-6.78, +8.32] |
| nominal | trend | +42.31 [+32.18, +52.71] |
| stress | balanced | +3.08 [-2.58, +8.20] |
| stress | burst | +4.69 [-10.27, +18.82] |
| stress | no_alpha | +5.22 [+0.88, +9.13] |
| stress | noisy_informed | +11.13 [+3.93, +18.17] |
| stress | quiet | +8.76 [+4.48, +13.14] |
| stress | thin | -2.66 [-13.06, +7.11] |
| stress | trend | +35.70 [+19.75, +51.87] |

### robustness of A-H, core

| slice | own | margin | points |
|---|---|---|---|
| without tight | 10.17 | 11.43 | 0.048 |
| without improver | 10.96 | 16.82 | 0.060 |
| without val_s1 | 7.89 | 11.37 | 0.040 |
| without opp_h | 9.95 | 12.10 | 0.011 |
| weak markets without tight | -3.30 | 2.13 | -0.001 |
| weak markets without improver | -2.68 | 5.46 | 0.039 |
| weak markets without val_s1 | -5.48 | 0.65 | -0.014 |
| weak markets without opp_h | -3.22 | 2.02 | 0.012 |
| without balanced | 14.47 | 17.59 | 0.051 |
| without trend | -3.92 | 1.36 | 0.007 |
| without thin | 13.54 | 14.00 | 0.031 |
| without queue_pressure | 14.89 | 18.78 | 0.068 |
| only tight | 8.46 | 17.44 | 0.016 |
| only improver | 6.10 | 1.26 | -0.021 |
| only val_s1 | 15.30 | 17.62 | 0.039 |
| only opp_h | 9.10 | 15.42 | 0.125 |
| only balanced | -4.43 | -1.05 | 0.004 |
| only trend | 50.74 | 47.65 | 0.137 |
| only thin | -1.65 | 9.74 | 0.064 |
| only queue_pressure | -5.69 | -4.61 | -0.047 |
| seat 0 | 9.09 | 11.87 | -0.037 |
| seat 1 | 10.39 | 13.99 | 0.116 |
| trend up (19 seeds) | 49.41 | 52.98 | 0.151 |
| trend down (13 seeds) | 52.68 | 39.85 | 0.115 |

Without one seed: own profit 8.98 to 10.57; ES5 change -22.35 to -15.73.

Attribution of the difference: {"f_edge": 1.09, "f_reval": 11.767, "f_liq": -3.115, "edge_informed": -1.592, "edge_noise": 2.682, "lots": 9.335, "orders": 29.999, "cancels": 19.418, "t_ge5": 12.65, "t_gt5": 7.725, "max_dd": 9.037, "rms": 0.969, "path_rms": 0.97, "raced_after": -1.285}. Edge split: {"total": 1.09, "volume": 6.966, "unit_edge": -5.876}. Event-time RMS +0.970 [+0.910, +1.028]; drawdown +9.04 [+7.38, +10.91].

| regime | own | points | RMS |
|---|---|---|---|
| balanced | -4.43 [-9.24, +0.28] | +0.004 [-0.051, +0.059] | +0.913 [+0.793, +1.043] |
| trend | +50.74 [+45.16, +56.47] | +0.137 [+0.105, +0.168] | +1.026 [+0.939, +1.117] |
| thin | -1.65 [-8.52, +5.05] | +0.064 [-0.004, +0.133] | +0.963 [+0.828, +1.100] |
| queue_pressure | -5.69 [-12.23, +0.58] | -0.047 [-0.102, +0.008] | +0.975 [+0.867, +1.088] |

| solo | regime | own |
|---|---|---|
| nominal | balanced | -0.97 [-6.85, +5.03] |
| nominal | burst | +3.73 [-12.29, +18.83] |
| nominal | no_alpha | -1.10 [-7.86, +5.21] |
| nominal | noisy_informed | -3.39 [-9.92, +3.03] |
| nominal | quiet | -1.99 [-5.46, +1.88] |
| nominal | thin | -17.32 [-26.13, -8.40] |
| nominal | trend | +49.26 [+41.04, +57.85] |
| stress | balanced | -1.39 [-9.63, +7.04] |
| stress | burst | +2.42 [-7.32, +12.30] |
| stress | no_alpha | +3.63 [-2.78, +10.49] |
| stress | noisy_informed | -7.41 [-14.11, -0.54] |
| stress | quiet | -5.10 [-9.30, -0.79] |
| stress | thin | -1.73 [-12.13, +8.43] |
| stress | trend | +55.38 [+41.43, +69.71] |

### robustness of B-H, core

| slice | own | margin | points |
|---|---|---|---|
| without tight | -25.57 | -25.85 | -0.021 |
| without improver | -22.54 | -15.53 | 0.062 |
| without val_s1 | -27.13 | -24.80 | -0.024 |
| without opp_h | -26.33 | -24.19 | -0.003 |
| weak markets without tight | 10.14 | 15.49 | 0.122 |
| weak markets without improver | 16.34 | 26.98 | 0.186 |
| weak markets without val_s1 | 10.09 | 15.71 | 0.111 |
| weak markets without opp_h | 10.99 | 15.82 | 0.085 |
| without balanced | -36.53 | -32.75 | -0.003 |
| without trend | 10.60 | 14.96 | 0.092 |
| without thin | -38.47 | -39.26 | -0.066 |
| without queue_pressure | -37.17 | -33.32 | -0.008 |
| only tight | -24.85 | -12.81 | 0.076 |
| only improver | -33.96 | -43.77 | -0.172 |
| only val_s1 | -20.18 | -15.98 | 0.086 |
| only opp_h | -22.58 | -17.81 | 0.023 |
| only balanced | 8.02 | 7.88 | 0.023 |
| only trend | -133.37 | -135.25 | -0.262 |
| only thin | 13.86 | 27.41 | 0.213 |
| only queue_pressure | 9.93 | 9.59 | 0.039 |
| seat 0 | -25.77 | -23.32 | -0.046 |
| seat 1 | -25.02 | -21.86 | 0.053 |
| trend up (19 seeds) | -141.65 | -138.12 | -0.250 |
| trend down (13 seeds) | -121.26 | -131.06 | -0.279 |

Without one seed: own profit -26.19 to -24.75; ES5 change -7.74 to -2.57.

Attribution of the difference: {"f_edge": 9.668, "f_reval": -37.255, "f_liq": 2.196, "edge_informed": -2.554, "edge_noise": 12.222, "lots": 16.516, "orders": 37.724, "cancels": 21.631, "t_ge5": -6.038, "t_gt5": -3.336, "max_dd": -3.455, "rms": -0.808, "path_rms": -0.808, "raced_after": 0.437}. Edge split: {"total": 9.668, "volume": 12.574, "unit_edge": -2.906}. Event-time RMS -0.808 [-0.877, -0.740]; drawdown -3.46 [-5.06, -2.04].

| regime | own | points | RMS |
|---|---|---|---|
| balanced | +8.02 [+3.68, +13.24] | +0.023 [-0.023, +0.070] | -0.592 [-0.754, -0.446] |
| trend | -133.37 [-145.87, -121.38] | -0.262 [-0.305, -0.219] | -1.946 [-2.069, -1.829] |
| thin | +13.86 [+7.87, +19.74] | +0.213 [+0.160, +0.268] | -0.262 [-0.398, -0.139] |
| queue_pressure | +9.93 [+5.85, +14.55] | +0.039 [-0.008, +0.086] | -0.432 [-0.564, -0.323] |

| solo | regime | own |
|---|---|---|
| nominal | balanced | +12.94 [+6.71, +19.75] |
| nominal | burst | -6.59 [-24.26, +10.48] |
| nominal | no_alpha | +11.20 [+5.53, +17.48] |
| nominal | noisy_informed | +10.77 [+6.26, +15.28] |
| nominal | quiet | +11.48 [+8.88, +14.23] |
| nominal | thin | -17.01 [-24.81, -9.56] |
| nominal | trend | -132.20 [-145.21, -119.67] |
| stress | balanced | +5.17 [-0.47, +10.39] |
| stress | burst | -29.79 [-50.28, -10.47] |
| stress | no_alpha | +7.61 [+3.34, +11.68] |
| stress | noisy_informed | +6.04 [+0.14, +12.21] |
| stress | quiet | +10.59 [+6.20, +14.91] |
| stress | thin | -16.31 [-26.97, -5.54] |
| stress | trend | -152.66 [-184.65, -120.17] |

### robustness of M-H, core

| slice | own | margin | points |
|---|---|---|---|
| without tight | 11.20 | 11.80 | 0.071 |
| without improver | 12.87 | 17.38 | 0.081 |
| without val_s1 | 10.06 | 12.02 | 0.061 |
| without opp_h | 11.21 | 14.32 | 0.040 |
| weak markets without tight | 10.20 | 14.53 | 0.094 |
| weak markets without improver | 13.21 | 19.77 | 0.125 |
| weak markets without val_s1 | 8.27 | 13.17 | 0.076 |
| weak markets without opp_h | 10.19 | 14.78 | 0.073 |
| without balanced | 14.26 | 17.96 | 0.081 |
| without trend | 7.83 | 10.92 | 0.064 |
| without thin | 10.66 | 10.51 | 0.029 |
| without queue_pressure | 12.58 | 16.13 | 0.077 |
| only tight | 11.73 | 20.11 | 0.039 |
| only improver | 6.73 | 3.38 | 0.010 |
| only val_s1 | 15.17 | 19.46 | 0.070 |
| only opp_h | 11.71 | 12.57 | 0.133 |
| only balanced | 2.55 | 1.64 | 0.010 |
| only trend | 21.85 | 22.76 | 0.059 |
| only thin | 13.35 | 24.00 | 0.164 |
| only queue_pressure | 7.58 | 7.13 | 0.020 |
| seat 0 | 9.77 | 11.21 | 0.029 |
| seat 1 | 12.90 | 16.55 | 0.097 |
| trend up (19 seeds) | 22.82 | 28.97 | 0.092 |
| trend down (13 seeds) | 20.44 | 13.69 | 0.010 |

Without one seed: own profit 10.80 to 11.86; ES5 change -1.99 to 3.38.

Attribution of the difference: {"f_edge": 4.582, "f_reval": 6.721, "f_liq": 0.032, "edge_informed": -0.877, "edge_noise": 5.459, "lots": 7.377, "orders": 39.374, "cancels": 32.891, "t_ge5": 0.998, "t_gt5": 0.168, "max_dd": -0.504, "rms": 0.115, "path_rms": 0.115, "raced_after": 0.906}. Edge split: {"total": 4.582, "volume": 5.678, "unit_edge": -1.096}. Event-time RMS +0.115 [+0.069, +0.163]; drawdown -0.50 [-1.88, +0.76].

| regime | own | points | RMS |
|---|---|---|---|
| balanced | +2.55 [-1.47, +6.55] | +0.010 [-0.027, +0.047] | +0.002 [-0.114, +0.111] |
| trend | +21.85 [+18.45, +25.27] | +0.059 [+0.012, +0.109] | +0.367 [+0.302, +0.427] |
| thin | +13.35 [+6.67, +20.21] | +0.164 [+0.094, +0.230] | +0.093 [-0.015, +0.203] |
| queue_pressure | +7.58 [+4.14, +11.02] | +0.020 [-0.020, +0.059] | +0.000 [-0.070, +0.069] |

| solo | regime | own |
|---|---|---|
| nominal | balanced | +9.30 [+2.81, +16.43] |
| nominal | burst | +5.57 [-6.21, +17.43] |
| nominal | no_alpha | +7.91 [+1.43, +14.97] |
| nominal | noisy_informed | +7.58 [+1.89, +12.81] |
| nominal | quiet | +8.55 [+5.37, +11.83] |
| nominal | thin | +3.28 [-2.85, +9.45] |
| nominal | trend | +15.79 [+9.88, +21.99] |
| stress | balanced | +3.34 [-1.51, +7.76] |
| stress | burst | +3.21 [-8.48, +14.41] |
| stress | no_alpha | +4.37 [-0.44, +8.80] |
| stress | noisy_informed | +10.87 [+4.56, +17.23] |
| stress | quiet | +9.06 [+5.07, +13.13] |
| stress | thin | -3.86 [-12.99, +4.55] |
| stress | trend | +8.81 [-2.67, +19.74] |

### robustness of MP-H, core

| slice | own | margin | points |
|---|---|---|---|
| without tight | 8.79 | 8.17 | 0.046 |
| without improver | 10.14 | 12.66 | 0.048 |
| without val_s1 | 7.62 | 8.32 | 0.042 |
| without opp_h | 8.84 | 10.87 | 0.021 |
| weak markets without tight | 5.36 | 7.26 | 0.044 |
| weak markets without improver | 7.76 | 10.32 | 0.060 |
| weak markets without val_s1 | 3.39 | 5.77 | 0.039 |
| weak markets without opp_h | 5.45 | 7.89 | 0.036 |
| without balanced | 10.94 | 12.79 | 0.049 |
| without trend | 4.51 | 5.75 | 0.033 |
| without thin | 10.66 | 10.51 | 0.029 |
| without queue_pressure | 9.27 | 10.97 | 0.046 |
| only tight | 9.02 | 15.51 | 0.020 |
| only improver | 4.96 | 2.05 | 0.014 |
| only val_s1 | 12.54 | 15.06 | 0.031 |
| only opp_h | 8.87 | 7.40 | 0.094 |
| only balanced | 2.55 | 1.64 | 0.010 |
| only trend | 21.85 | 22.76 | 0.059 |
| only thin | 3.40 | 8.49 | 0.070 |
| only queue_pressure | 7.58 | 7.13 | 0.020 |
| seat 0 | 7.69 | 6.94 | 0.012 |
| seat 1 | 10.00 | 13.07 | 0.067 |
| trend up (19 seeds) | 22.82 | 28.97 | 0.092 |
| trend down (13 seeds) | 20.44 | 13.69 | 0.010 |

Without one seed: own profit 8.54 to 9.35; ES5 change -9.23 to -6.89.

Attribution of the difference: {"f_edge": 2.803, "f_reval": 6.057, "f_liq": -0.014, "edge_informed": -0.473, "edge_noise": 3.275, "lots": 3.526, "orders": 45.243, "cancels": 43.414, "t_ge5": 0.941, "t_gt5": 0.148, "max_dd": -0.041, "rms": 0.114, "path_rms": 0.114, "raced_after": 1.722}. Edge split: {"total": 2.803, "volume": 2.735, "unit_edge": 0.068}. Event-time RMS +0.114 [+0.074, +0.154]; drawdown -0.04 [-0.95, +0.83].

| regime | own | points | RMS |
|---|---|---|---|
| balanced | +2.55 [-1.47, +6.55] | +0.010 [-0.027, +0.047] | +0.002 [-0.114, +0.111] |
| trend | +21.85 [+18.45, +25.27] | +0.059 [+0.012, +0.109] | +0.367 [+0.302, +0.427] |
| thin | +3.40 [+0.53, +6.44] | +0.070 [+0.023, +0.117] | +0.089 [+0.015, +0.161] |
| queue_pressure | +7.58 [+4.14, +11.02] | +0.020 [-0.020, +0.059] | +0.000 [-0.070, +0.069] |

| solo | regime | own |
|---|---|---|
| nominal | balanced | +9.30 [+2.81, +16.43] |
| nominal | burst | +5.57 [-6.21, +17.43] |
| nominal | no_alpha | +7.91 [+1.43, +14.97] |
| nominal | noisy_informed | +7.58 [+1.89, +12.81] |
| nominal | quiet | +8.55 [+5.37, +11.83] |
| nominal | thin | +2.47 [-4.05, +9.14] |
| nominal | trend | +15.79 [+9.88, +21.99] |
| stress | balanced | +3.82 [-1.31, +8.31] |
| stress | burst | +4.46 [-7.87, +15.93] |
| stress | no_alpha | +4.90 [-0.12, +9.48] |
| stress | noisy_informed | +10.47 [+4.43, +16.67] |
| stress | quiet | +7.31 [+3.43, +11.33] |
| stress | thin | -2.33 [-8.92, +4.18] |
| stress | trend | +12.15 [+1.21, +22.57] |

### robustness of M-C, core

| slice | own | margin | points |
|---|---|---|---|
| without tight | -7.70 | -9.77 | -0.030 |
| without improver | -7.51 | -8.46 | -0.012 |
| without val_s1 | -7.64 | -9.91 | -0.018 |
| without opp_h | -7.84 | -10.39 | -0.003 |
| weak markets without tight | -0.47 | -0.94 | -0.021 |
| weak markets without improver | -0.79 | -1.16 | -0.010 |
| weak markets without val_s1 | -0.59 | -0.48 | -0.005 |
| weak markets without opp_h | -0.21 | -0.61 | 0.005 |
| without balanced | -10.95 | -13.65 | -0.030 |
| without trend | 0.38 | 0.28 | 0.004 |
| without thin | -9.60 | -12.00 | -0.016 |
| without queue_pressure | -10.51 | -13.16 | -0.021 |
| only tight | -7.60 | -9.22 | 0.027 |
| only improver | -8.16 | -13.17 | -0.027 |
| only val_s1 | -7.76 | -8.79 | -0.008 |
| only opp_h | -7.18 | -7.35 | -0.055 |
| only balanced | 2.16 | 2.43 | 0.027 |
| only trend | -31.82 | -39.37 | -0.074 |
| only thin | -1.88 | -2.54 | -0.016 |
| only queue_pressure | 0.85 | 0.95 | 0.000 |
| seat 0 | -8.31 | -10.32 | 0.000 |
| seat 1 | -7.04 | -8.95 | -0.031 |
| trend up (19 seeds) | -30.23 | -39.73 | -0.072 |
| trend down (13 seeds) | -34.16 | -38.83 | -0.077 |

Without one seed: own profit -7.97 to -7.40; ES5 change 1.18 to 5.53.

Attribution of the difference: {"f_edge": 0.73, "f_reval": -8.352, "f_liq": -0.051, "edge_informed": -0.008, "edge_noise": 0.738, "lots": 1.687, "orders": -13.395, "cancels": -15.423, "t_ge5": -8.51, "t_gt5": -4.537, "max_dd": -1.664, "rms": -0.271, "path_rms": -0.271, "raced_after": -0.353}. Edge split: {"total": 0.73, "volume": 1.293, "unit_edge": -0.563}. Event-time RMS -0.271 [-0.316, -0.226]; drawdown -1.66 [-2.35, -0.99].

| regime | own | points | RMS |
|---|---|---|---|
| balanced | +2.16 [+0.60, +3.64] | +0.027 [+0.004, +0.055] | -0.120 [-0.178, -0.063] |
| trend | -31.82 [-37.58, -25.88] | -0.074 [-0.105, -0.043] | -0.773 [-0.891, -0.654] |
| thin | -1.88 [-4.90, +1.16] | -0.016 [-0.059, +0.023] | -0.141 [-0.244, -0.041] |
| queue_pressure | +0.85 [-0.13, +1.78] | +0.000 [-0.035, +0.035] | -0.049 [-0.098, -0.012] |

| solo | regime | own |
|---|---|---|
| nominal | balanced | +1.90 [-0.68, +4.95] |
| nominal | burst | -4.80 [-12.45, +1.96] |
| nominal | no_alpha | +1.12 [-1.75, +4.12] |
| nominal | noisy_informed | +3.03 [-1.32, +7.13] |
| nominal | quiet | -1.37 [-3.18, +0.06] |
| nominal | thin | +2.52 [-2.81, +7.81] |
| nominal | trend | -26.51 [-35.04, -18.48] |
| stress | balanced | +0.26 [-2.63, +3.43] |
| stress | burst | -1.49 [-8.60, +5.11] |
| stress | no_alpha | -0.84 [-3.28, +1.51] |
| stress | noisy_informed | -0.26 [-2.77, +2.79] |
| stress | quiet | +0.30 [-1.52, +2.42] |
| stress | thin | -1.20 [-8.49, +6.24] |
| stress | trend | -26.89 [-37.76, -17.01] |

|  | M | C | difference [95 %] |
|---|---|---|---|
| core own profit | 115.76 | 123.43 | -7.67 [-9.36, -6.00] |
| core margin | 57.71 | 67.34 | -9.63 [-11.86, -7.55] |
| core points | 0.618 | 0.633 | -0.016 [-0.035, +0.003] |
| weak points | 0.555 | 0.562 | -0.008 [-0.039, +0.021] |
| core profit without trend |  |  | +0.38 [-0.69, +1.44] |
| core ES5 | -25.25 | -27.93 | +2.68 [-6.29, +10.05] |
| core ES5, fractional | -25.72 | -28.36 | +2.64 [-6.45, +10.17] |
| core RMS inventory | 2.10 | 2.37 | -0.271 [-0.316, -0.226] |
| core uptime | 0.721 | 0.704 |  |
| core lots | 104.3 | 102.6 |  |
| core drawdown | 14.62 | 16.28 |  |
| solo nominal own profit | 103.36 | 106.80 | -3.44 [-5.67, -1.32] |
| solo nominal ES5 | 8.15 | 9.12 | -0.97 [-12.77, +10.88] |
| solo nominal ES5, fractional | 6.95 | 7.88 | -0.93 [-13.26, +11.79] |
| solo nominal RMS inventory | 1.79 | 1.95 | -0.160 [-0.215, -0.107] |
| solo nominal uptime | 0.754 | 0.742 |  |
| solo nominal lots | 97.6 | 96.2 |  |
| solo nominal drawdown | 12.92 | 13.96 |  |
| solo stress own profit | 104.04 | 108.34 | -4.30 [-6.61, -1.98] |
| solo stress ES5 | -25.38 | -22.07 | -3.32 [-16.97, +11.62] |
| solo stress ES5, fractional | -26.92 | -24.10 | -2.83 [-17.43, +12.87] |
| solo stress RMS inventory | 1.89 | 2.02 | -0.128 [-0.179, -0.080] |
| solo stress uptime | 0.731 | 0.720 |  |
| solo stress lots | 105.2 | 105.6 |  |
| solo stress drawdown | 15.17 | 16.60 |  |
| competition stress own profit | 95.56 | 97.15 | -1.59 [-3.95, +0.69] |
| competition stress points | 0.598 | 0.631 | -0.033 [-0.062, -0.002] |
| competition stress ES5 | -62.37 | -76.92 | +14.54 [-10.35, +37.68] |
| competition stress ES5, fractional | -62.71 | -77.45 | +14.74 [-10.36, +37.83] |
| competition stress RMS inventory | 1.80 | 1.93 | -0.134 [-0.198, -0.072] |
| competition stress uptime | 0.744 | 0.750 |  |
| competition stress lots | 152.2 | 152.7 |  |
| competition stress drawdown | 21.59 | 22.85 |  |

### robustness of MP-M, core

| slice | own | margin | points |
|---|---|---|---|
| without tight | -2.42 | -3.63 | -0.025 |
| without improver | -2.72 | -4.72 | -0.033 |
| without val_s1 | -2.44 | -3.70 | -0.018 |
| without opp_h | -2.37 | -3.44 | -0.018 |
| weak markets without tight | -4.83 | -7.27 | -0.049 |
| weak markets without improver | -5.45 | -9.45 | -0.065 |
| weak markets without val_s1 | -4.88 | -7.40 | -0.036 |
| weak markets without opp_h | -4.74 | -6.89 | -0.036 |
| without balanced | -3.32 | -5.17 | -0.031 |
| without trend | -3.32 | -5.17 | -0.031 |
| without thin | 0.00 | 0.00 | 0.000 |
| without queue_pressure | -3.32 | -5.17 | -0.031 |
| only tight | -2.71 | -4.60 | -0.020 |
| only improver | -1.78 | -1.33 | 0.004 |
| only val_s1 | -2.63 | -4.40 | -0.039 |
| only opp_h | -2.84 | -5.17 | -0.039 |
| only balanced | 0.00 | 0.00 | 0.000 |
| only trend | 0.00 | 0.00 | 0.000 |
| only thin | -9.95 | -15.50 | -0.094 |
| only queue_pressure | 0.00 | 0.00 | 0.000 |
| seat 0 | -2.08 | -4.27 | -0.018 |
| seat 1 | -2.90 | -3.48 | -0.029 |
| trend up (19 seeds) | 0.00 | 0.00 | 0.000 |
| trend down (13 seeds) | 0.00 | 0.00 | 0.000 |

Without one seed: own profit -2.78 to -2.19; ES5 change -12.09 to -6.49.

Attribution of the difference: {"f_edge": -1.78, "f_reval": -0.663, "f_liq": -0.045, "edge_informed": 0.405, "edge_noise": -2.184, "lots": -3.851, "orders": 5.869, "cancels": 10.523, "t_ge5": -0.057, "t_gt5": -0.02, "max_dd": 0.462, "rms": -0.001, "path_rms": -0.001, "raced_after": 0.815}. Edge split: {"total": -1.78, "volume": -2.965, "unit_edge": 1.186}. Event-time RMS -0.001 [-0.025, +0.022]; drawdown +0.46 [-0.22, +1.14].

| regime | own | points | RMS |
|---|---|---|---|
| balanced | +0.00 [+0.00, +0.00] | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] |
| trend | +0.00 [+0.00, +0.00] | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] |
| thin | -9.95 [-15.51, -4.29] | -0.094 [-0.152, -0.031] | -0.004 [-0.103, +0.089] |
| queue_pressure | +0.00 [+0.00, +0.00] | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] |

| solo | regime | own |
|---|---|---|
| nominal | balanced | +0.00 [+0.00, +0.00] |
| nominal | burst | +0.00 [+0.00, +0.00] |
| nominal | no_alpha | +0.00 [+0.00, +0.00] |
| nominal | noisy_informed | +0.00 [+0.00, +0.00] |
| nominal | quiet | +0.00 [+0.00, +0.00] |
| nominal | thin | -0.81 [-7.63, +5.74] |
| nominal | trend | +0.00 [+0.00, +0.00] |
| stress | balanced | +0.48 [-2.53, +4.13] |
| stress | burst | +1.26 [-4.95, +7.42] |
| stress | no_alpha | +0.53 [-2.06, +3.36] |
| stress | noisy_informed | -0.40 [-1.81, +1.00] |
| stress | quiet | -1.74 [-4.16, +0.34] |
| stress | thin | +1.53 [-6.72, +10.59] |
| stress | trend | +3.34 [+0.27, +6.89] |

|  | MP | M | difference [95 %] |
|---|---|---|---|
| core own profit | 113.27 | 115.76 | -2.49 [-3.88, -1.07] |
| core margin | 53.84 | 57.71 | -3.88 [-5.83, -1.81] |
| core points | 0.594 | 0.618 | -0.023 [-0.038, -0.008] |
| weak points | 0.508 | 0.555 | -0.047 [-0.076, -0.016] |
| core profit without trend |  |  | -3.32 [-5.17, -1.43] |
| core ES5 | -33.37 | -25.25 | -8.12 [-17.02, +2.39] |
| core ES5, fractional | -33.77 | -25.72 | -8.06 [-17.07, +2.55] |
| core RMS inventory | 2.10 | 2.10 | -0.001 [-0.026, +0.022] |
| core uptime | 0.727 | 0.721 |  |
| core lots | 100.5 | 104.3 |  |
| core drawdown | 15.08 | 14.62 |  |
| solo nominal own profit | 103.24 | 103.36 | -0.12 [-1.09, +0.82] |
| solo nominal ES5 | 8.15 | 8.15 | +0.00 [+0.00, +0.00] |
| solo nominal ES5, fractional | 6.95 | 6.95 | +0.00 [+0.00, +0.00] |
| solo nominal RMS inventory | 1.79 | 1.79 | +0.000 [-0.018, +0.019] |
| solo nominal uptime | 0.761 | 0.754 |  |
| solo nominal lots | 94.6 | 97.6 |  |
| solo nominal drawdown | 12.72 | 12.92 |  |
| solo stress own profit | 104.75 | 104.04 | +0.71 [-0.95, +2.52] |
| solo stress ES5 | -30.95 | -25.38 | -5.57 [-17.39, +3.53] |
| solo stress ES5, fractional | -32.94 | -26.92 | -6.01 [-18.41, +3.45] |
| solo stress RMS inventory | 1.88 | 1.89 | -0.012 [-0.051, +0.024] |
| solo stress uptime | 0.730 | 0.731 |  |
| solo stress lots | 102.7 | 105.2 |  |
| solo stress drawdown | 14.81 | 15.17 |  |
| competition stress own profit | 89.84 | 95.56 | -5.72 [-9.74, -1.69] |
| competition stress points | 0.590 | 0.598 | -0.008 [-0.047, +0.031] |
| competition stress ES5 | -65.64 | -62.37 | -3.27 [-14.60, +6.59] |
| competition stress ES5, fractional | -65.97 | -62.71 | -3.26 [-14.64, +6.60] |
| competition stress RMS inventory | 1.87 | 1.80 | +0.069 [+0.005, +0.137] |
| competition stress uptime | 0.730 | 0.744 |  |
| competition stress lots | 141.5 | 152.2 |  |
| competition stress drawdown | 21.71 | 21.59 |  |

### robustness of C-A, core

| slice | own | margin | points |
|---|---|---|---|
| without tight | 8.74 | 10.14 | 0.053 |
| without improver | 9.42 | 9.01 | 0.033 |
| without val_s1 | 9.81 | 10.56 | 0.039 |
| without opp_h | 9.09 | 12.61 | 0.031 |
| weak markets without tight | 13.97 | 13.33 | 0.116 |
| weak markets without improver | 16.68 | 15.47 | 0.096 |
| weak markets without val_s1 | 14.34 | 13.00 | 0.095 |
| weak markets without opp_h | 13.62 | 13.36 | 0.056 |
| without balanced | 10.75 | 14.02 | 0.059 |
| without trend | 11.38 | 9.28 | 0.053 |
| without thin | 6.73 | 8.51 | 0.014 |
| without queue_pressure | 8.21 | 10.51 | 0.030 |
| only tight | 10.86 | 11.90 | -0.004 |
| only improver | 8.79 | 15.28 | 0.059 |
| only val_s1 | 7.63 | 10.64 | 0.039 |
| only opp_h | 9.78 | 4.50 | 0.062 |
| only balanced | 4.82 | 0.26 | -0.021 |
| only trend | 2.94 | 14.48 | -0.004 |
| only thin | 16.87 | 16.80 | 0.115 |
| only queue_pressure | 12.43 | 10.79 | 0.066 |
| seat 0 | 8.98 | 9.65 | 0.066 |
| seat 1 | 9.55 | 11.51 | 0.012 |
| trend up (19 seeds) | 3.64 | 15.71 | 0.013 |
| trend down (13 seeds) | 1.91 | 12.68 | -0.029 |

Without one seed: own profit 8.44 to 10.85; ES5 change 11.88 to 22.87.

Attribution of the difference: {"f_edge": 2.762, "f_reval": 3.307, "f_liq": 3.198, "edge_informed": 0.722, "edge_noise": 2.04, "lots": -3.645, "orders": 22.77, "cancels": 28.896, "t_ge5": -3.141, "t_gt5": -3.021, "max_dd": -7.877, "rms": -0.583, "path_rms": -0.585, "raced_after": 2.544}. Edge split: {"total": 2.762, "volume": -2.71, "unit_edge": 5.471}. Event-time RMS -0.585 [-0.680, -0.489]; drawdown -7.88 [-10.90, -5.16].

| regime | own | points | RMS |
|---|---|---|---|
| balanced | +4.82 [-2.40, +12.06] | -0.021 [-0.094, +0.051] | -0.791 [-0.973, -0.612] |
| trend | +2.94 [-1.56, +7.55] | -0.004 [-0.035, +0.027] | +0.114 [+0.016, +0.215] |
| thin | +16.87 [+6.09, +27.28] | +0.115 [+0.021, +0.211] | -0.728 [-0.943, -0.514] |
| queue_pressure | +12.43 [+4.62, +20.12] | +0.066 [-0.004, +0.133] | -0.926 [-1.076, -0.792] |

| solo | regime | own |
|---|---|---|
| nominal | balanced | +8.37 [+2.70, +14.35] |
| nominal | burst | +6.64 [-5.63, +19.66] |
| nominal | no_alpha | +7.88 [+2.17, +14.05] |
| nominal | noisy_informed | +7.93 [+0.15, +15.70] |
| nominal | quiet | +11.91 [+7.15, +16.22] |
| nominal | thin | +18.07 [+5.36, +30.59] |
| nominal | trend | -6.95 [-15.43, +1.31] |
| stress | balanced | +4.47 [-3.59, +13.13] |
| stress | burst | +2.28 [-14.51, +19.18] |
| stress | no_alpha | +1.59 [-6.74, +9.49] |
| stress | noisy_informed | +18.54 [+10.10, +26.89] |
| stress | quiet | +13.85 [+8.69, +18.99] |
| stress | thin | -0.94 [-12.51, +10.04] |
| stress | trend | -19.68 [-33.88, -6.11] |

|  | C | A | difference [95 %] |
|---|---|---|---|
| core own profit | 123.43 | 114.17 | +9.27 [+3.79, +14.29] |
| core margin | 67.34 | 56.76 | +10.58 [+3.51, +17.71] |
| core points | 0.633 | 0.594 | +0.039 [-0.007, +0.084] |
| weak points | 0.562 | 0.472 | +0.091 [+0.027, +0.156] |
| core profit without trend |  |  | +11.38 [+4.43, +18.14] |
| core ES5 | -27.93 | -44.87 | +16.94 [-2.96, +34.11] |
| core ES5, fractional | -28.36 | -45.34 | +16.98 [-3.08, +34.18] |
| core RMS inventory | 2.37 | 2.95 | -0.583 [-0.677, -0.487] |
| core uptime | 0.704 | 0.757 |  |
| core lots | 102.6 | 106.3 |  |
| core drawdown | 16.28 | 24.16 |  |
| solo nominal own profit | 106.80 | 99.11 | +7.69 [+3.77, +11.81] |
| solo nominal ES5 | 9.12 | -17.18 | +26.31 [+16.22, +42.74] |
| solo nominal ES5, fractional | 7.88 | -18.90 | +26.77 [+16.23, +44.14] |
| solo nominal RMS inventory | 1.95 | 2.68 | -0.730 [-0.889, -0.574] |
| solo nominal uptime | 0.742 | 0.783 |  |
| solo nominal lots | 96.2 | 97.7 |  |
| solo nominal drawdown | 13.96 | 22.20 |  |
| solo stress own profit | 108.34 | 105.47 | +2.87 [-2.34, +7.80] |
| solo stress ES5 | -22.07 | -31.12 | +9.05 [-18.15, +39.07] |
| solo stress ES5, fractional | -24.10 | -32.96 | +8.86 [-19.78, +40.77] |
| solo stress RMS inventory | 2.02 | 2.63 | -0.611 [-0.733, -0.489] |
| solo stress uptime | 0.720 | 0.756 |  |
| solo stress lots | 105.6 | 107.2 |  |
| solo stress drawdown | 16.60 | 21.17 |  |
| competition stress own profit | 97.15 | 82.40 | +14.75 [+6.94, +22.50] |
| competition stress points | 0.631 | 0.529 | +0.102 [+0.035, +0.166] |
| competition stress ES5 | -76.92 | -85.29 | +8.38 [-16.19, +37.87] |
| competition stress ES5, fractional | -77.45 | -85.65 | +8.20 [-16.44, +37.86] |
| competition stress RMS inventory | 1.93 | 2.71 | -0.780 [-0.935, -0.625] |
| competition stress uptime | 0.750 | 0.708 |  |
| competition stress lots | 152.7 | 145.1 |  |
| competition stress drawdown | 22.85 | 33.21 |  |

### tails

| policy | panel | episodes | seeds | largest seed share | regimes | edge | revaluation | lots | RMS |
|---|---|---|---|---|---|---|---|---|---|
| H | core | 52 | 21 | 0.13 | {"thin": 47, "balanced": 5} | 2.52 | -23.24 | 54.52 | 2.11 |
| H | nominal | 12 | 11 | 0.17 | {"burst": 4, "quiet": 8} | 24.68 | -25.45 | 37.00 | 2.30 |
| H | stress | 12 | 10 | 0.17 | {"burst": 2, "thin": 5, "quiet": 4, "no_alpha": 1} | 14.76 | -28.44 | 47.92 | 1.90 |
| C | core | 52 | 20 | 0.13 | {"thin": 47, "balanced": 5} | 1.55 | -26.24 | 66.27 | 2.58 |
| C | nominal | 12 | 11 | 0.17 | {"burst": 4, "quiet": 8} | 29.68 | -17.11 | 35.58 | 2.23 |
| C | stress | 12 | 10 | 0.17 | {"thin": 5, "burst": 4, "balanced": 1, "quiet": 2} | 0.57 | -20.21 | 69.17 | 1.86 |
| A | core | 52 | 18 | 0.19 | {"thin": 46, "balanced": 6} | 1.95 | -38.18 | 73.27 | 2.99 |
| A | nominal | 12 | 10 | 0.17 | {"burst": 4, "quiet": 7, "thin": 1} | 27.15 | -38.95 | 47.17 | 2.37 |
| A | stress | 12 | 9 | 0.17 | {"burst": 3, "thin": 4, "balanced": 1, "quiet": 2, "no_alpha": 2} | 11.39 | -34.55 | 58.33 | 2.56 |
| B | core | 52 | 22 | 0.13 | {"thin": 38, "trend": 14} | -7.40 | -21.94 | 76.00 | 1.68 |
| B | nominal | 12 | 9 | 0.17 | {"burst": 4, "quiet": 7, "thin": 1} | 34.84 | -17.99 | 58.67 | 1.23 |
| B | stress | 12 | 10 | 0.17 | {"burst": 6, "thin": 3, "trend": 3} | -7.79 | -48.44 | 88.50 | 1.25 |
| M | core | 52 | 21 | 0.12 | {"thin": 50, "balanced": 2} | -2.89 | -18.81 | 67.25 | 2.19 |
| M | nominal | 12 | 10 | 0.17 | {"burst": 4, "quiet": 8} | 31.01 | -19.54 | 37.50 | 2.06 |
| M | stress | 12 | 11 | 0.17 | {"burst": 4, "thin": 5, "balanced": 1, "no_alpha": 2} | 12.11 | -33.20 | 69.83 | 2.15 |
| MP | core | 52 | 19 | 0.13 | {"thin": 51, "balanced": 1} | -6.99 | -21.13 | 59.48 | 2.12 |
| MP | nominal | 12 | 10 | 0.17 | {"burst": 4, "quiet": 8} | 31.01 | -19.54 | 37.50 | 2.06 |
| MP | stress | 12 | 10 | 0.17 | {"burst": 4, "thin": 5, "balanced": 1, "no_alpha": 1, "quiet": 1} | 7.73 | -36.28 | 61.33 | 1.81 |

### extra costs on the same trades

| charge | own, best first | margin, best first | points, best first |
|---|---|---|---|
| fee +0.00, message 0.00 | C 123.4, M 115.8, A 114.2, MP 113.3, H 104.4, B 79.0 | C 67.3, M 57.7, A 56.8, MP 53.8, H 43.8, B 21.2 | C 0.633, M 0.618, A 0.594, MP 0.594, B 0.558, H 0.555 |
| fee +0.00, message 0.01 | C 117.9, M 110.5, A 109.2, MP 107.9, H 99.9, B 73.9 | C 67.0, M 57.6, A 57.0, MP 53.6, H 44.6, B 21.1 | C 0.630, M 0.617, A 0.596, MP 0.593, H 0.558, B 0.555 |
| fee +0.00, message 0.05 | C 95.8, M 89.5, A 89.1, MP 86.2, H 81.8, B 53.5 | C 65.4, A 57.9, M 57.1, MP 52.7, H 47.6, B 20.4 | C 0.622, M 0.611, A 0.603, MP 0.585, H 0.569, B 0.546 |
| fee +0.05, message 0.00 | C 118.3, M 110.5, A 108.9, MP 108.2, H 99.6, B 73.4 | C 68.0, M 58.3, A 57.2, MP 54.7, H 44.9, B 21.2 | C 0.644, M 0.634, MP 0.603, A 0.596, B 0.567, H 0.562 |
| fee +0.05, message 0.01 | C 112.8, M 105.3, A 103.8, MP 102.8, H 95.1, B 68.2 | C 67.7, M 58.2, A 57.4, MP 54.5, H 45.7, B 21.0 | C 0.643, M 0.633, MP 0.603, A 0.598, H 0.565, B 0.564 |
| fee +0.05, message 0.05 | C 90.6, M 84.3, A 83.8, MP 81.2, H 77.0, B 47.8 | C 66.1, A 58.3, M 57.7, MP 53.6, H 48.7, B 20.3 | C 0.631, M 0.627, A 0.612, MP 0.598, H 0.583, B 0.559 |
| fee +0.10, message 0.00 | C 113.2, M 105.3, A 103.5, MP 103.2, H 94.7, B 67.7 | C 68.7, M 58.9, A 57.6, MP 55.6, H 46.0, B 21.1 | C 0.650, M 0.647, MP 0.617, A 0.603, B 0.575, H 0.572 |
| fee +0.10, message 0.01 | C 107.6, M 100.1, A 98.5, MP 97.8, H 90.2, B 62.6 | C 68.4, M 58.8, A 57.8, MP 55.4, H 46.8, B 20.9 | C 0.647, M 0.647, MP 0.616, A 0.609, H 0.577, B 0.572 |
| fee +0.10, message 0.05 | C 85.5, M 79.1, A 78.5, MP 76.2, H 72.1, B 42.1 | C 66.8, A 58.7, M 58.3, MP 54.5, H 49.8, B 20.2 | M 0.642, C 0.641, A 0.621, MP 0.612, H 0.593, B 0.571 |

### handoff of M

| regime | episodes | with H | H share | to H | to C | quotes unlike C | quotes unlike M | H choices that enlarge | new overlaps in C |
|---|---|---|---|---|---|---|---|---|---|
| all | 1984 | 1679 | 0.175 | 9481 | 9165 | 127970 | 0 | 34560 | 208648 |
| balanced | 320 | 201 | 0.072 | 429 | 418 | 8192 | 0 | 2171 | 40858 |
| burst | 64 | 49 | 0.097 | 140 | 131 | 2231 | 0 | 587 | 8123 |
| no_alpha | 64 | 40 | 0.067 | 114 | 112 | 1404 | 0 | 423 | 7446 |
| noisy_informed | 64 | 40 | 0.050 | 105 | 104 | 1090 | 0 | 335 | 8885 |
| queue_pressure | 512 | 422 | 0.078 | 1731 | 1723 | 13586 | 0 | 5544 | 80580 |
| quiet | 64 | 32 | 0.081 | 76 | 71 | 1831 | 0 | 448 | 4530 |
| thin | 576 | 576 | 0.212 | 5316 | 5274 | 43844 | 0 | 12678 | 33591 |
| trend | 320 | 319 | 0.446 | 1570 | 1332 | 55792 | 0 | 12374 | 24635 |

### handoff of MP

| regime | episodes | with H | H share | to H | to C | quotes unlike C | quotes unlike M | H choices that enlarge | new overlaps in C |
|---|---|---|---|---|---|---|---|---|---|
| all | 1984 | 1698 | 0.412 | 48655 | 48279 | 293430 | 163344 | 109111 | 189157 |
| balanced | 320 | 202 | 0.093 | 1474 | 1462 | 9772 | 1491 | 3090 | 40540 |
| burst | 64 | 51 | 0.163 | 985 | 975 | 3340 | 1441 | 1112 | 7988 |
| no_alpha | 64 | 40 | 0.137 | 766 | 765 | 2484 | 1146 | 1072 | 7188 |
| noisy_informed | 64 | 40 | 0.102 | 497 | 492 | 1957 | 793 | 827 | 8704 |
| queue_pressure | 512 | 434 | 0.315 | 19884 | 19871 | 48477 | 34860 | 25591 | 72019 |
| quiet | 64 | 36 | 0.162 | 742 | 738 | 3654 | 1796 | 1153 | 4471 |
| thin | 576 | 576 | 0.770 | 22285 | 22192 | 167046 | 120849 | 63463 | 23799 |
| trend | 320 | 319 | 0.457 | 2022 | 1784 | 56700 | 968 | 12803 | 24448 |

## d1: background size against cancel delay (explains, decides nothing)

### solo

| policy | cell | own | RMS | raced after request | overlap clocks | lots |
|---|---|---|---|---|---|---|
| H | pi20 | 86.41 | 1.53 | 0.06 | 0.00 | 91.88 |
| H | pi20, slow cancel | 82.05 | 1.58 | 13.25 | 113.69 | 103.50 |
| H | thin_book | 83.71 | 1.61 | 0.06 | 0.00 | 93.25 |
| H | thin_book, slow cancel | 85.74 | 1.91 | 12.69 | 126.94 | 102.19 |
| C | pi20 | 84.64 | 1.91 | 0.06 | 0.00 | 90.62 |
| C | pi20, slow cancel | 80.11 | 1.94 | 14.00 | 129.94 | 102.88 |
| C | thin_book | 92.97 | 1.68 | 0.12 | 0.00 | 100.12 |
| C | thin_book, slow cancel | 93.21 | 1.78 | 14.94 | 139.50 | 112.06 |
| M | pi20 | 83.79 | 1.66 | 0.00 | 0.00 | 92.69 |
| M | pi20, slow cancel | 80.00 | 1.81 | 13.44 | 125.56 | 104.38 |
| M | thin_book | 93.09 | 1.59 | 0.12 | 0.00 | 100.56 |
| M | thin_book, slow cancel | 90.72 | 1.64 | 15.12 | 138.69 | 113.25 |
| MP | pi20 | 83.79 | 1.66 | 0.00 | 0.00 | 92.69 |
| MP | pi20, slow cancel | 83.79 | 1.71 | 13.88 | 125.69 | 104.94 |
| MP | thin_book | 93.09 | 1.59 | 0.12 | 0.00 | 100.56 |
| MP | thin_book, slow cancel | 88.71 | 1.85 | 15.00 | 144.88 | 106.12 |

Interaction in profit: H +6.39 [-4.60, +16.54]; C +4.76 [-6.02, +15.93]; M +1.42 [-9.04, +12.31]; MP -4.38 [-18.58, +8.52]; MP minus M -5.81 [-12.76, +1.02]

| MP minus M | own | RMS | raced after request | overlap clocks |
|---|---|---|---|---|
| pi20 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] |
| pi20, slow cancel | +3.794 [-3.500, +11.619] | -0.100 [-0.373, +0.102] | +0.438 [-1.938, +2.500] | +0.125 [-4.062, +4.188] |
| thin_book | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] |
| thin_book, slow cancel | -2.013 [-8.144, +4.475] | +0.214 [+0.001, +0.480] | -0.125 [-2.188, +1.938] | +6.188 [-2.750, +15.250] |

### match

| policy | cell | own | RMS | raced after request | overlap clocks | lots |
|---|---|---|---|---|---|---|
| H | pi20 | 52.59 | 1.57 | 0.03 | 0.00 | 69.88 |
| H | pi20, slow cancel | 51.40 | 1.83 | 11.25 | 96.56 | 78.03 |
| H | thin_book | 50.62 | 1.79 | 0.03 | 0.00 | 67.41 |
| H | thin_book, slow cancel | 46.31 | 1.91 | 12.12 | 101.97 | 73.12 |
| C | pi20 | 50.92 | 1.80 | 0.00 | 0.00 | 64.41 |
| C | pi20, slow cancel | 49.32 | 1.89 | 14.34 | 112.47 | 75.09 |
| C | thin_book | 53.07 | 1.83 | 0.00 | 0.00 | 65.50 |
| C | thin_book, slow cancel | 49.06 | 1.88 | 14.12 | 120.59 | 74.22 |
| M | pi20 | 55.85 | 1.68 | 0.03 | 0.00 | 66.03 |
| M | pi20, slow cancel | 50.32 | 1.82 | 13.25 | 108.78 | 76.28 |
| M | thin_book | 56.80 | 1.67 | 0.03 | 0.00 | 67.75 |
| M | thin_book, slow cancel | 48.88 | 1.66 | 13.84 | 119.78 | 76.66 |
| MP | pi20 | 55.85 | 1.68 | 0.03 | 0.00 | 66.03 |
| MP | pi20, slow cancel | 52.76 | 1.78 | 13.88 | 107.75 | 75.59 |
| MP | thin_book | 56.80 | 1.67 | 0.03 | 0.00 | 67.75 |
| MP | thin_book, slow cancel | 49.62 | 1.85 | 13.66 | 122.06 | 74.34 |

Interaction in profit: H -3.13 [-10.68, +4.67]; C -2.41 [-8.63, +3.85]; M -2.38 [-7.46, +2.79]; MP -4.09 [-11.98, +4.43]; MP minus M -1.71 [-10.53, +6.77]

| MP minus M | own | RMS | raced after request | overlap clocks |
|---|---|---|---|---|
| pi20 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] |
| pi20, slow cancel | +2.444 [-2.185, +7.906] | -0.032 [-0.252, +0.215] | +0.625 [-1.312, +2.375] | -1.031 [-5.938, +3.219] |
| thin_book | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] |
| thin_book, slow cancel | +0.738 [-5.544, +7.228] | +0.189 [-0.021, +0.444] | -0.188 [-2.094, +1.625] | +2.281 [-3.751, +8.031] |

## d2: reversals and changing regimes against the improver (explains, decides nothing)

### jump_reversal: 0 seeds with a regime change, 0.0 changes on average

| policy | own | points | drawdown | largest position | RMS | H share | returns to C |
|---|---|---|---|---|---|---|---|
| H | 9.15 | 0.000 | 20.49 | 2.56 | 1.02 | 0.000 | 0.0 |
| C | 9.78 | 0.062 | 23.54 | 3.00 | 1.25 | 0.000 | 0.0 |
| M | 11.47 | 0.062 | 21.83 | 2.88 | 1.18 | 0.021 | 0.5 |
| MP | 11.47 | 0.062 | 21.83 | 2.88 | 1.18 | 0.021 | 0.5 |

| minus H | own | points | drawdown |
|---|---|---|---|
| C | +0.63 [-7.84, +9.39] | +0.062 [+0.000, +0.156] | +3.05 [-3.98, +9.90] |
| M | +2.32 [-5.12, +10.16] | +0.062 [+0.000, +0.156] | +1.34 [-4.92, +7.03] |
| MP | +2.32 [-5.12, +10.16] | +0.062 [+0.000, +0.156] | +1.34 [-4.92, +7.03] |

### shift: 14 seeds with a regime change, 1.6 changes on average

| policy | own | points | drawdown | largest position | RMS | H share | returns to C |
|---|---|---|---|---|---|---|---|
| H | 46.61 | 0.219 | 13.94 | 3.84 | 1.65 | 0.000 | 0.0 |
| C | 41.58 | 0.219 | 17.14 | 4.19 | 2.06 | 0.000 | 0.0 |
| M | 44.31 | 0.188 | 13.66 | 3.81 | 1.79 | 0.104 | 1.4 |
| MP | 44.31 | 0.188 | 13.66 | 3.81 | 1.79 | 0.104 | 1.4 |

| minus H | own | points | drawdown |
|---|---|---|---|
| C | -5.03 [-15.03, +5.14] | +0.000 [-0.188, +0.156] | +3.20 [-2.59, +8.95] |
| M | -2.31 [-10.73, +6.09] | -0.031 [-0.219, +0.125] | -0.28 [-5.01, +3.67] |
| MP | -2.31 [-10.73, +6.09] | -0.031 [-0.219, +0.125] | -0.28 [-5.01, +3.67] |

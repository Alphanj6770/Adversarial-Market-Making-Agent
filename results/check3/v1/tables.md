# CHECK 3 tables

Outcome: **no eligible arm on development; pilot, validation and final stay sealed**.

## develop

9760 episodes on seeds 811001–811040, 530 s.
| policy | core own | margin | points | weak points | ES5 | nominal own | stress own | messages |
|---|---|---|---|---|---|---|---|---|
| c4_quantile | 118.69 | 78.34 | 0.631 | 0.537 | -35.10 | 100.68 | 98.98 | 555 |
| improver | 67.89 | 71.86 | 0.698 | 0.594 | -107.45 | 55.31 | 22.52 | 646 |
| retain_v1 | 112.48 | 73.11 | 0.613 | 0.512 | -57.51 | 96.00 | 98.39 | 480 |
| s4_tuned | 110.83 | 71.20 | 0.609 | 0.515 | -59.98 | 94.01 | 95.81 | 499 |
| s5h | 100.86 | 57.10 | 0.593 | 0.494 | -45.69 | 91.50 | 91.50 | 443 |
| step_v1 | 110.40 | 70.65 | 0.603 | 0.506 | -59.98 | 94.32 | 95.29 | 500 |

### retain_v1: not eligible

Failed: weak_points_above_parent, floor:primary_weak_points, floor:core_tail_change, floor:core_rms_change, floor:nominal_tail_change, floor:nominal_rms_change, floor:stress_tail_change, floor:stress_rms_change. Coverage: {"buy": 11624, "changes": 23816, "decisions": 1008000, "denied": 0, "episodes": 1680, "episodes_changed": 1673, "seeds": 40, "sell": 12192}

Against the parent

| 40 seeds | retain_v1 | s4_tuned | difference [95%] |
|---|---|---|---|
| weak points | 0.512 | 0.515 | -0.002 [-0.029, +0.027] |
| weak own profit | 85.97 | 83.51 | +2.46 [+0.65, +4.32] |
| core margin | 73.11 | 71.20 | +1.91 [+0.00, +3.88] |
| core points | 0.613 | 0.609 | +0.004 [-0.014, +0.021] |
| core own profit | 112.48 | 110.83 | +1.65 [+0.59, +2.71] |
| core ES5 | -57.51 | -59.98 | +2.47 [-6.38, +11.86] |
| core RMS inventory | 2.98 | 3.00 | -0.03 [-0.06, -0.00] |
| core uptime | 0.731 | 0.734 |  |
| core lots | 108.6 | 107.6 |  |
| core old J | 64.92 | 61.71 |  |
| nominal own profit | 96.00 | 94.01 | +1.98 [-0.02, +3.87] |
| nominal ES5 | -18.42 | -17.19 | -1.24 [-10.83, +8.89] |
| nominal RMS inventory | 2.49 | 2.52 | -0.03 [-0.08, +0.02] |
| nominal uptime | 0.766 | 0.770 |  |
| nominal lots | 100.8 | 98.2 |  |
| nominal old J | 73.40 | 71.78 |  |
| stress own profit | 98.39 | 95.81 | +2.58 [+0.31, +4.91] |
| stress ES5 | -50.19 | -58.55 | +8.36 [-0.40, +16.94] |
| stress RMS inventory | 2.55 | 2.55 | +0.01 [-0.04, +0.05] |
| stress uptime | 0.745 | 0.743 |  |
| stress lots | 105.8 | 104.8 |  |
| stress old J | 59.20 | 52.51 |  |

Against S5H

| 40 seeds | retain_v1 | s5h | difference [95%] |
|---|---|---|---|
| weak points | 0.512 | 0.494 | +0.019 [-0.031, +0.069] |
| weak own profit | 85.97 | 84.94 | +1.03 [-3.73, +6.01] |
| core margin | 73.11 | 57.10 | +16.01 [+11.14, +21.15] |
| core points | 0.613 | 0.593 | +0.020 [-0.006, +0.046] |
| core own profit | 112.48 | 100.86 | +11.62 [+8.20, +15.12] |
| core ES5 | -57.51 | -45.69 | -11.83 [-23.14, -1.49] |
| core RMS inventory | 2.98 | 2.03 | +0.95 [+0.88, +1.02] |
| core uptime | 0.731 | 0.686 |  |
| core lots | 108.6 | 96.3 |  |
| core old J | 64.92 | 68.84 |  |
| nominal own profit | 96.00 | 91.50 | +4.49 [+1.48, +7.59] |
| nominal ES5 | -18.42 | -10.85 | -7.57 [-23.31, +8.11] |
| nominal RMS inventory | 2.49 | 1.76 | +0.73 [+0.64, +0.82] |
| nominal uptime | 0.766 | 0.740 |  |
| nominal lots | 100.8 | 90.2 |  |
| nominal old J | 73.40 | 78.98 |  |
| stress own profit | 98.39 | 91.50 | +6.89 [+3.66, +10.20] |
| stress ES5 | -50.19 | -39.86 | -10.33 [-20.91, +0.84] |
| stress RMS inventory | 2.55 | 1.81 | +0.74 [+0.65, +0.83] |
| stress uptime | 0.745 | 0.712 |  |
| stress lots | 105.8 | 96.9 |  |
| stress old J | 59.20 | 64.02 |  |

| slice | Δ points | Δ own | margin | W/T/L | W/T/L s5h |
|---|---|---|---|---|---|
| rival improver | 0.013 | 9.65 | 13.28 | 149/1/170 | 145/1/174 |
| rival tight | 0.028 | 12.78 | 87.40 | 144/0/176 | 135/0/185 |
| rival val_s1 | 0.019 | 12.45 | 118.66 | 295/0/25 | 289/0/31 |
| market balanced | -0.010 | -4.77 | 5.10 | 111/1/128 | 114/0/126 |
| market queue_pressure | 0.000 | 2.24 | 21.80 | 129/0/111 | 129/0/111 |
| market thin | 0.037 | -0.18 | -4.79 | 117/0/123 | 108/0/132 |
| market trend | 0.052 | 49.21 | 270.34 | 231/0/9 | 218/1/21 |
| cell improver/balanced | -0.006 | -2.82 | -38.90 | 10/1/69 | 11/0/69 |
| cell improver/queue_pressure | 0.000 | 0.68 | -5.19 | 36/0/44 | 36/0/44 |
| cell improver/thin | -0.087 | -3.93 | -12.19 | 32/0/48 | 39/0/41 |
| cell improver/trend | 0.144 | 44.66 | 109.39 | 71/0/9 | 59/1/20 |
| cell tight/balanced | -0.013 | -3.25 | -19.73 | 22/0/58 | 23/0/57 |
| cell tight/queue_pressure | 0.000 | 1.57 | -40.63 | 13/0/67 | 13/0/67 |
| cell tight/thin | 0.113 | 0.30 | -29.97 | 29/0/51 | 20/0/60 |
| cell tight/trend | 0.013 | 52.48 | 439.93 | 80/0/0 | 79/0/1 |
| cell val_s1/balanced | -0.013 | -8.23 | 73.92 | 79/0/1 | 80/0/0 |
| cell val_s1/queue_pressure | 0.000 | 4.46 | 111.23 | 80/0/0 | 80/0/0 |
| cell val_s1/thin | 0.087 | 3.10 | 27.78 | 56/0/24 | 49/0/31 |
| cell val_s1/trend | 0.000 | 50.48 | 261.69 | 80/0/0 | 80/0/0 |
| without improver | 0.023 | 12.61 | 103.03 | 439/0/201 | 424/0/216 |
| without tight | 0.016 | 11.05 | 65.97 | 444/1/195 | 434/1/205 |
| without val_s1 | 0.020 | 11.21 | 50.34 | 293/1/346 | 280/1/359 |
| seat 0 | 0.001 | 11.94 | 81.96 | 307/1/172 | 307/0/173 |
| seat 1 | 0.039 | 11.31 | 64.26 | 281/0/199 | 262/1/217 |
| latency | 0.000 | -0.75 | -47.63 | 31/0/129 | 31/0/129 |

| clause | value | rule | result |
|---|---|---|---|
| core_activity | 1.1274 | >= 0.9 | pass |
| core_margin_change | 16.0143 | >= -5.0 | pass |
| core_own_change | 11.6243 | >= -2.0 | pass |
| core_own_profit | 112.4811 | > 0.0 | pass |
| core_points_change | 0.0198 | >= -0.05 | pass |
| core_rms | 2.9760 | <= 3.0 | pass |
| core_rms_change | 0.9501 | <= 0.25 | **FAIL** |
| core_tail | -57.5146 | >= -200.0 | pass |
| core_tail_change | -11.8292 | >= -5.0 | **FAIL** |
| core_uptime | 0.7310 | >= 0.5 | pass |
| decision_p99_us | 80.2500 | <= 1000.0 | pass |
| evidence_complete | 0 | no problem | pass |
| latency_own_change | -0.7450 | >= -5.0 | pass |
| latency_points_change | 0.0000 | >= -0.05 | pass |
| nominal_activity | 1.1169 | >= 0.9 | pass |
| nominal_own_change | 4.4946 | >= -2.0 | pass |
| nominal_own_profit | 95.9989 | > 0.0 | pass |
| nominal_rms | 2.4885 | <= 3.0 | pass |
| nominal_rms_change | 0.7283 | <= 0.25 | **FAIL** |
| nominal_tail | -18.4214 | >= -200.0 | pass |
| nominal_tail_change | -7.5714 | >= -5.0 | **FAIL** |
| nominal_uptime | 0.7664 | >= 0.5 | pass |
| offline_replay | True | identical digest | pass |
| primary_weak_points | 0.0187 | >= 0.05 | **FAIL** |
| primary_weak_points_interval | 0.0187 | > 0.0 | pass |
| regime_queue_pressure_own | 2.2354 | >= -5.0 | pass |
| regime_queue_pressure_points | 0.0000 | >= -0.05 | pass |
| regime_thin_own | -0.1783 | >= -5.0 | pass |
| regime_thin_points | 0.0375 | >= -0.05 | pass |
| rival_improver_own | 9.6472 | >= -5.0 | pass |
| rival_improver_points | 0.0125 | >= -0.05 | pass |
| rival_tight_own | 12.7756 | >= -5.0 | pass |
| rival_tight_points | 0.0281 | >= -0.05 | pass |
| rival_val_s1_own | 12.4500 | >= -5.0 | pass |
| rival_val_s1_points | 0.0187 | >= -0.05 | pass |
| safety | 0 | every counter is zero | pass |
| sample_seconds | 1.7537 | < 180.0 | pass |
| stress_activity | 1.0923 | >= 0.9 | pass |
| stress_own_change | 6.8889 | >= -2.0 | pass |
| stress_own_profit | 98.3907 | > 0.0 | pass |
| stress_rms | 2.5530 | <= 3.0 | pass |
| stress_rms_change | 0.7396 | <= 0.25 | **FAIL** |
| stress_tail | -50.1929 | >= -200.0 | pass |
| stress_tail_change | -10.3286 | >= -5.0 | **FAIL** |
| stress_uptime | 0.7448 | >= 0.5 | pass |

### step_v1: not eligible

Failed: weak_points_above_parent, weak_own_not_below_parent, floor:primary_weak_points, floor:core_tail_change, floor:core_rms, floor:core_rms_change, floor:nominal_tail_change, floor:nominal_rms_change, floor:stress_tail_change, floor:stress_rms_change. Coverage: {"buy": 426, "changes": 967, "decisions": 1008000, "denied": 0, "episodes": 1680, "episodes_changed": 589, "seeds": 40, "sell": 541}

Against the parent

| 40 seeds | step_v1 | s4_tuned | difference [95%] |
|---|---|---|---|
| weak points | 0.506 | 0.515 | -0.008 [-0.023, +0.004] |
| weak own profit | 82.89 | 83.51 | -0.62 [-1.10, -0.15] |
| core margin | 70.65 | 71.20 | -0.54 [-1.15, +0.07] |
| core points | 0.603 | 0.609 | -0.006 [-0.014, +0.000] |
| core own profit | 110.40 | 110.83 | -0.43 [-0.82, -0.05] |
| core ES5 | -59.98 | -59.98 | +0.00 [+0.00, +0.00] |
| core RMS inventory | 3.01 | 3.00 | +0.00 [-0.01, +0.02] |
| core uptime | 0.735 | 0.734 |  |
| core lots | 107.6 | 107.6 |  |
| core old J | 61.25 | 61.71 |  |
| nominal own profit | 94.32 | 94.01 | +0.31 [-0.58, +1.18] |
| nominal ES5 | -17.19 | -17.19 | +0.00 [-0.43, +0.00] |
| nominal RMS inventory | 2.51 | 2.52 | -0.00 [-0.02, +0.02] |
| nominal uptime | 0.769 | 0.770 |  |
| nominal lots | 98.7 | 98.2 |  |
| nominal old J | 72.10 | 71.78 |  |
| stress own profit | 95.29 | 95.81 | -0.52 [-1.25, +0.18] |
| stress ES5 | -58.55 | -58.55 | +0.00 [-0.48, +0.00] |
| stress RMS inventory | 2.55 | 2.55 | +0.00 [-0.02, +0.03] |
| stress uptime | 0.743 | 0.743 |  |
| stress lots | 104.7 | 104.8 |  |
| stress old J | 51.97 | 52.51 |  |

Against S5H

| 40 seeds | step_v1 | s5h | difference [95%] |
|---|---|---|---|
| weak points | 0.506 | 0.494 | +0.013 [-0.035, +0.060] |
| weak own profit | 82.89 | 84.94 | -2.05 [-6.70, +2.94] |
| core margin | 70.65 | 57.10 | +13.56 [+9.10, +18.35] |
| core points | 0.603 | 0.593 | +0.010 [-0.016, +0.036] |
| core own profit | 110.40 | 100.86 | +9.55 [+6.24, +12.99] |
| core ES5 | -59.98 | -45.69 | -14.30 [-26.63, -2.39] |
| core RMS inventory | 3.01 | 2.03 | +0.98 [+0.92, +1.05] |
| core uptime | 0.735 | 0.686 |  |
| core lots | 107.6 | 96.3 |  |
| core old J | 61.25 | 68.84 |  |
| nominal own profit | 94.32 | 91.50 | +2.82 [-0.62, +6.25] |
| nominal ES5 | -17.19 | -10.85 | -6.34 [-19.39, +5.66] |
| nominal RMS inventory | 2.51 | 1.76 | +0.75 [+0.67, +0.84] |
| nominal uptime | 0.769 | 0.740 |  |
| nominal lots | 98.7 | 90.2 |  |
| nominal old J | 72.10 | 78.98 |  |
| stress own profit | 95.29 | 91.50 | +3.79 [+0.38, +7.24] |
| stress ES5 | -58.55 | -39.86 | -18.69 [-28.99, -6.49] |
| stress RMS inventory | 2.55 | 1.81 | +0.74 [+0.64, +0.83] |
| stress uptime | 0.743 | 0.712 |  |
| stress lots | 104.7 | 96.9 |  |
| stress old J | 51.97 | 64.02 |  |

| slice | Δ points | Δ own | margin | W/T/L | W/T/L s5h |
|---|---|---|---|---|---|
| rival improver | -0.005 | 8.49 | 13.80 | 144/0/176 | 145/1/174 |
| rival tight | 0.013 | 9.63 | 80.53 | 139/0/181 | 135/0/185 |
| rival val_s1 | 0.022 | 10.52 | 117.63 | 296/0/24 | 289/0/31 |
| market balanced | -0.033 | -6.90 | -0.01 | 106/0/134 | 114/0/126 |
| market queue_pressure | -0.013 | -0.60 | 19.75 | 126/0/114 | 129/0/111 |
| market thin | 0.037 | -3.50 | -5.55 | 117/0/123 | 108/0/132 |
| market trend | 0.048 | 49.17 | 268.43 | 230/0/10 | 218/1/21 |
| cell improver/balanced | -0.075 | -4.84 | -45.24 | 5/0/75 | 11/0/69 |
| cell improver/queue_pressure | -0.013 | 1.81 | -2.68 | 35/0/45 | 36/0/44 |
| cell improver/thin | -0.062 | -9.39 | -11.79 | 34/0/46 | 39/0/41 |
| cell improver/trend | 0.131 | 46.36 | 114.90 | 70/0/10 | 59/1/20 |
| cell tight/balanced | -0.025 | -8.86 | -30.54 | 21/0/59 | 23/0/57 |
| cell tight/queue_pressure | -0.025 | -2.27 | -43.41 | 11/0/69 | 13/0/67 |
| cell tight/thin | 0.087 | -1.39 | -30.07 | 27/0/53 | 20/0/60 |
| cell tight/trend | 0.013 | 51.02 | 426.15 | 80/0/0 | 79/0/1 |
| cell val_s1/balanced | 0.000 | -6.99 | 75.75 | 80/0/0 | 80/0/0 |
| cell val_s1/queue_pressure | 0.000 | -1.33 | 105.34 | 80/0/0 | 80/0/0 |
| cell val_s1/thin | 0.087 | 0.28 | 25.21 | 56/0/24 | 49/0/31 |
| cell val_s1/trend | 0.000 | 50.13 | 264.23 | 80/0/0 | 80/0/0 |
| without improver | 0.017 | 10.07 | 99.08 | 435/0/205 | 424/0/216 |
| without tight | 0.009 | 9.50 | 65.71 | 440/0/200 | 434/1/205 |
| without val_s1 | 0.004 | 9.06 | 47.16 | 283/0/357 | 280/1/359 |
| seat 0 | 0.000 | 10.94 | 80.48 | 307/0/173 | 307/0/173 |
| seat 1 | 0.020 | 8.15 | 60.82 | 272/0/208 | 262/1/217 |
| latency | -0.006 | -4.72 | -51.74 | 30/0/130 | 31/0/129 |

| clause | value | rule | result |
|---|---|---|---|
| core_activity | 1.1171 | >= 0.9 | pass |
| core_margin_change | 13.5571 | >= -5.0 | pass |
| core_own_change | 9.5451 | >= -2.0 | pass |
| core_own_profit | 110.4020 | > 0.0 | pass |
| core_points_change | 0.0099 | >= -0.05 | pass |
| core_rms | 3.0073 | <= 3.0 | **FAIL** |
| core_rms_change | 0.9815 | <= 0.25 | **FAIL** |
| core_tail | -59.9833 | >= -200.0 | pass |
| core_tail_change | -14.2979 | >= -5.0 | **FAIL** |
| core_uptime | 0.7349 | >= 0.5 | pass |
| decision_p99_us | 72.5000 | <= 1000.0 | pass |
| evidence_complete | 0 | no problem | pass |
| latency_own_change | -4.7206 | >= -5.0 | pass |
| latency_points_change | -0.0063 | >= -0.05 | pass |
| nominal_activity | 1.0934 | >= 0.9 | pass |
| nominal_own_change | 2.8164 | >= -2.0 | pass |
| nominal_own_profit | 94.3207 | > 0.0 | pass |
| nominal_rms | 2.5142 | <= 3.0 | pass |
| nominal_rms_change | 0.7540 | <= 0.25 | **FAIL** |
| nominal_tail | -17.1857 | >= -200.0 | pass |
| nominal_tail_change | -6.3357 | >= -5.0 | **FAIL** |
| nominal_uptime | 0.7692 | >= 0.5 | pass |
| offline_replay | True | identical digest | pass |
| primary_weak_points | 0.0125 | >= 0.05 | **FAIL** |
| primary_weak_points_interval | 0.0125 | > 0.0 | pass |
| regime_queue_pressure_own | -0.5971 | >= -5.0 | pass |
| regime_queue_pressure_points | -0.0125 | >= -0.05 | pass |
| regime_thin_own | -3.4962 | >= -5.0 | pass |
| regime_thin_points | 0.0375 | >= -0.05 | pass |
| rival_improver_own | 8.4872 | >= -5.0 | pass |
| rival_improver_points | -0.0047 | >= -0.05 | pass |
| rival_tight_own | 9.6269 | >= -5.0 | pass |
| rival_tight_points | 0.0125 | >= -0.05 | pass |
| rival_val_s1_own | 10.5213 | >= -5.0 | pass |
| rival_val_s1_points | 0.0219 | >= -0.05 | pass |
| safety | 0 | every counter is zero | pass |
| sample_seconds | 1.6599 | < 180.0 | pass |
| stress_activity | 1.0807 | >= 0.9 | pass |
| stress_own_change | 3.7914 | >= -2.0 | pass |
| stress_own_profit | 95.2932 | > 0.0 | pass |
| stress_rms | 2.5492 | <= 3.0 | pass |
| stress_rms_change | 0.7358 | <= 0.25 | **FAIL** |
| stress_tail | -58.5500 | >= -200.0 | pass |
| stress_tail_change | -18.6857 | >= -5.0 | **FAIL** |
| stress_uptime | 0.7434 | >= 0.5 | pass |

### c4_quantile against S5H, descriptive

| 40 seeds | c4_quantile | s5h | difference [95%] |
|---|---|---|---|
| weak points | 0.537 | 0.494 | +0.044 [-0.008, +0.098] |
| weak own profit | 95.32 | 84.94 | +10.38 [+6.61, +14.23] |
| core margin | 78.34 | 57.10 | +21.24 [+16.77, +25.73] |
| core points | 0.631 | 0.593 | +0.038 [+0.007, +0.069] |
| core own profit | 118.69 | 100.86 | +17.83 [+14.65, +20.93] |
| core ES5 | -35.10 | -45.69 | +10.58 [-0.34, +21.16] |
| core RMS inventory | 2.36 | 2.03 | +0.33 [+0.27, +0.39] |
| core uptime | 0.688 | 0.686 |  |
| core lots | 100.5 | 96.3 |  |
| core old J | 89.01 | 68.84 |  |
| nominal own profit | 100.68 | 91.50 | +9.18 [+5.32, +12.94] |
| nominal ES5 | -7.26 | -10.85 | +3.59 [-16.50, +26.90] |
| nominal RMS inventory | 1.98 | 1.76 | +0.21 [+0.15, +0.28] |
| nominal uptime | 0.733 | 0.740 |  |
| nominal lots | 94.9 | 90.2 |  |
| nominal old J | 88.30 | 78.98 |  |
| stress own profit | 98.98 | 91.50 | +7.47 [+3.87, +11.14] |
| stress ES5 | -44.44 | -39.86 | -4.58 [-24.24, +15.42] |
| stress RMS inventory | 2.01 | 1.81 | +0.20 [+0.12, +0.28] |
| stress uptime | 0.733 | 0.712 |  |
| stress lots | 104.8 | 96.9 |  |
| stress old J | 67.60 | 64.02 |  |

### s4_tuned against S5H, descriptive

| 40 seeds | s4_tuned | s5h | difference [95%] |
|---|---|---|---|
| weak points | 0.515 | 0.494 | +0.021 [-0.027, +0.071] |
| weak own profit | 83.51 | 84.94 | -1.43 [-6.09, +3.58] |
| core margin | 71.20 | 57.10 | +14.10 [+9.43, +19.18] |
| core points | 0.609 | 0.593 | +0.016 [-0.009, +0.043] |
| core own profit | 110.83 | 100.86 | +9.98 [+6.59, +13.53] |
| core ES5 | -59.98 | -45.69 | -14.30 [-26.63, -2.39] |
| core RMS inventory | 3.00 | 2.03 | +0.98 [+0.91, +1.05] |
| core uptime | 0.734 | 0.686 |  |
| core lots | 107.6 | 96.3 |  |
| core old J | 61.71 | 68.84 |  |
| nominal own profit | 94.01 | 91.50 | +2.51 [-0.90, +5.99] |
| nominal ES5 | -17.19 | -10.85 | -6.34 [-19.37, +5.71] |
| nominal RMS inventory | 2.52 | 1.76 | +0.76 [+0.67, +0.85] |
| nominal uptime | 0.770 | 0.740 |  |
| nominal lots | 98.2 | 90.2 |  |
| nominal old J | 71.78 | 78.98 |  |
| stress own profit | 95.81 | 91.50 | +4.31 [+0.88, +7.77] |
| stress ES5 | -58.55 | -39.86 | -18.69 [-28.99, -6.41] |
| stress RMS inventory | 2.55 | 1.81 | +0.73 [+0.64, +0.82] |
| stress uptime | 0.743 | 0.712 |  |
| stress lots | 104.8 | 96.9 |  |
| stress old J | 52.51 | 64.02 |  |

### What the changes did

| arm | quantity | value |
|---|---|---|
| retain_v1 | decisions | 1008000 |
| retain_v1 | proposed buy / sell | 11624 / 12192 |
| retain_v1 | realized buy / sell | 11624 / 12192 |
| retain_v1 | denied by the engine | 0 |
| retain_v1 | share of decisions changed | 2.363% |
| retain_v1 | orders concerned / filled | 15583 / 7227 |
| retain_v1 | mean modelled fill chance per window | 0.102 |
| retain_v1 | fundamental edge per filled lot | 0.863 |
| retain_v1 | 5 s public markout per filled lot | 0.850 |
| retain_v1 | mean raw score gap, ticks | -0.0066 |
| retain_v1 | mean adjusted gain, ticks | 0.0098 |
| retain_v1 | mean age, s / depth, lots | 1.335 / 8.404 |
| retain_v1 | main reasons | side:parent_keeps 939131, no_proposal 783720, side:other_side_moves 276408, order_in_flight 126918, side:no_live_order 110086, side:not_at_touch 90318, side:parent_withdrew_side 53888, reduce_only 47040 |
| step_v1 | decisions | 1008000 |
| step_v1 | proposed buy / sell | 426 / 541 |
| step_v1 | realized buy / sell | 426 / 541 |
| step_v1 | denied by the engine | 0 |
| step_v1 | share of decisions changed | 0.096% |
| step_v1 | orders concerned / filled | 967 / 691 |
| step_v1 | mean modelled fill chance per window | 0.213 |
| step_v1 | fundamental edge per filled lot | 0.348 |
| step_v1 | 5 s public markout per filled lot | 0.498 |
| step_v1 | mean raw score gap, ticks | -0.0025 |
| step_v1 | mean adjusted gain, ticks | 0.0086 |
| step_v1 | mean age, s / depth, lots | 0.000 / 9.596 |
| step_v1 | main reasons | side:not_fresh 1137275, no_proposal 801664, side:other_side_moves 268926, order_in_flight 131706, side:parent_not_joining 60445, side:parent_withdrew_side 54098, reduce_only 47040, side:inventory 38016 |

### Mechanism on core

| policy | market | own | margin | lots | rival lots | edge/lot | rival edge/lot | reval | liquidation | cancels | changes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| s4_tuned | balanced | 57.62 | 1.00 | 91.1 | 82.7 | 0.716 | 0.661 | -4.18 | -3.48 | 186.9 | 0.00 |
| s4_tuned | trend | 218.70 | 267.80 | 59.2 | 94.5 | 0.919 | 0.600 | 180.52 | -16.23 | 209.2 | 0.00 |
| s4_tuned | thin | 15.02 | -5.10 | 97.0 | 131.4 | 0.275 | 0.135 | -0.69 | -11.02 | 153.8 | 0.00 |
| s4_tuned | queue_pressure | 152.00 | 21.09 | 183.0 | 178.7 | 0.850 | 0.751 | -1.95 | -1.56 | 247.5 | 0.00 |
| s5h | balanced | 64.36 | 7.34 | 83.7 | 85.2 | 0.784 | 0.652 | -0.48 | -0.79 | 154.3 | 0.00 |
| s5h | trend | 169.19 | 219.64 | 56.7 | 96.2 | 0.908 | 0.595 | 127.39 | -9.66 | 142.9 | 0.00 |
| s5h | thin | 18.34 | -16.05 | 72.0 | 145.1 | 0.337 | 0.210 | -1.44 | -4.52 | 202.3 | 0.00 |
| s5h | queue_pressure | 151.54 | 17.45 | 173.0 | 178.9 | 0.897 | 0.755 | -3.46 | -0.23 | 208.7 | 0.00 |
| c4_quantile | balanced | 64.94 | 3.44 | 79.1 | 88.0 | 0.828 | 0.661 | 0.36 | -0.87 | 209.6 | 0.00 |
| c4_quantile | trend | 219.18 | 278.67 | 50.4 | 98.1 | 0.907 | 0.607 | 182.68 | -9.20 | 217.8 | 0.00 |
| c4_quantile | thin | 31.94 | 7.76 | 94.4 | 134.7 | 0.349 | 0.141 | 1.09 | -2.06 | 234.7 | 0.00 |
| c4_quantile | queue_pressure | 158.69 | 23.48 | 178.0 | 180.1 | 0.918 | 0.766 | -4.47 | -0.15 | 265.8 | 0.00 |
| retain_v1 | balanced | 59.59 | 5.10 | 91.7 | 82.1 | 0.717 | 0.655 | -2.71 | -3.37 | 174.2 | 18.65 |
| retain_v1 | trend | 218.40 | 270.34 | 61.2 | 93.4 | 0.912 | 0.600 | 178.54 | -15.99 | 196.9 | 14.21 |
| retain_v1 | thin | 18.16 | -4.79 | 96.6 | 131.7 | 0.294 | 0.137 | -0.47 | -9.78 | 148.1 | 7.75 |
| retain_v1 | queue_pressure | 153.78 | 21.80 | 185.0 | 178.2 | 0.855 | 0.751 | -2.56 | -1.81 | 236.2 | 12.26 |
| step_v1 | balanced | 57.46 | -0.01 | 91.5 | 82.7 | 0.713 | 0.659 | -4.21 | -3.57 | 187.4 | 0.72 |
| step_v1 | trend | 218.36 | 268.43 | 59.4 | 94.4 | 0.913 | 0.599 | 180.11 | -16.04 | 208.9 | 0.31 |
| step_v1 | thin | 14.84 | -5.55 | 97.0 | 131.5 | 0.275 | 0.136 | -0.85 | -11.02 | 153.8 | 0.01 |
| step_v1 | queue_pressure | 150.94 | 19.75 | 182.6 | 178.6 | 0.846 | 0.753 | -2.07 | -1.54 | 247.7 | 1.50 |
| improver | balanced | 83.47 | 48.38 | 167.7 | 45.8 | 0.488 | 0.799 | 2.04 | -0.38 | 201.5 | 0.00 |
| improver | trend | 42.03 | 204.56 | 177.1 | 40.2 | 0.450 | 0.692 | -37.28 | -0.41 | 209.8 | 0.00 |
| improver | thin | 1.15 | 5.85 | 221.3 | 54.0 | -0.020 | -0.133 | 5.74 | -0.18 | 251.2 | 0.00 |
| improver | queue_pressure | 144.90 | 28.67 | 287.4 | 120.9 | 0.514 | 0.983 | -2.71 | -0.03 | 242.3 | 0.00 |

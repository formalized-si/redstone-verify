Growth: OLS fit of log2(value) against the number of miter inputs over every finished observation (each CaDiCaL seed is a point; enumeration is one min-of-3 point per size). slope = doublings per added input, i.e. the value grows by 2^slope per input; +- is the 95% half-width (t distribution), blank when the range has only 2 sizes. Points below 0.05 s are dropped. LRAT size is in MB.

| spec | method | requested range | data range | sizes / points | slope | R^2 |
|---|---|---|---|--:|--:|--:|
| star | enumeration, total | 18-22 inputs | 18-22 | 3 / 3 | 0.38 +-0.83 | 0.97 |
| star | enumeration, total | 10-22 inputs | 10-22 | 7 / 7 | 0.27 +-0.04 | 0.98 |
| star | enumeration, total | all inputs | 10-32 | 12 / 12 | 0.60 +-0.14 | 0.91 |
| star | enumeration, simulation only | 18-22 inputs | 18-22 | 3 / 3 | 1.05 +-0.57 | 1.00 |
| star | enumeration, simulation only | 10-22 inputs | 18-22 | 3 / 3 | 1.05 +-0.57 | 1.00 |
| star | enumeration, simulation only | all inputs | 18-32 | 8 / 8 | 1.11 +-0.02 | 1.00 |
| star | CaDiCaL | 18-22 inputs | 18-22 | 3 / 9 | 1.32 +-0.08 | 1.00 |
| star | CaDiCaL | 10-22 inputs | 10-22 | 7 / 21 | 0.78 +-0.11 | 0.92 |
| star | CaDiCaL | all inputs | 10-22 | 7 / 21 | 0.78 +-0.11 | 0.92 |
| star | rup_check | 18-22 inputs | 18-20 | 2 / 6 | 1.11  | 1.00 |
| star | rup_check | 10-22 inputs | 10-20 | 6 / 18 | 0.65 +-0.09 | 0.93 |
| star | rup_check | all inputs | 10-20 | 6 / 18 | 0.65 +-0.09 | 0.93 |
| star | lrat-check | 18-22 inputs | 18-22 | 3 / 9 | 1.05 +-0.02 | 1.00 |
| star | lrat-check | 10-22 inputs | 10-22 | 7 / 21 | 0.71 +-0.08 | 0.95 |
| star | lrat-check | all inputs | 10-22 | 7 / 21 | 0.71 +-0.08 | 0.95 |
| star | cake_lpr | 18-22 inputs | 18-22 | 3 / 9 | 1.05 +-0.04 | 1.00 |
| star | cake_lpr | 10-22 inputs | 10-22 | 7 / 21 | 0.64 +-0.08 | 0.93 |
| star | cake_lpr | all inputs | 10-22 | 7 / 21 | 0.64 +-0.08 | 0.93 |
| star | LRAT size (MB) | 18-22 inputs | 18-22 | 3 / 9 | 1.07 +-0.03 | 1.00 |
| star | LRAT size (MB) | 10-22 inputs | 10-22 | 7 / 21 | 0.74 +-0.08 | 0.95 |
| star | LRAT size (MB) | all inputs | 10-22 | 7 / 21 | 0.74 +-0.08 | 0.95 |
| wallace | enumeration, total | 18-22 inputs | 18-22 | 3 / 3 | 0.36 +-0.93 | 0.96 |
| wallace | enumeration, total | 10-22 inputs | 10-22 | 7 / 7 | 0.27 +-0.04 | 0.98 |
| wallace | enumeration, total | all inputs | 10-28 | 10 / 10 | 0.48 +-0.14 | 0.89 |
| wallace | enumeration, simulation only | 18-22 inputs | 18-22 | 3 / 3 | 1.05 +-0.58 | 1.00 |
| wallace | enumeration, simulation only | 10-22 inputs | 18-22 | 3 / 3 | 1.05 +-0.58 | 1.00 |
| wallace | enumeration, simulation only | all inputs | 18-28 | 6 / 6 | 1.12 +-0.04 | 1.00 |
| wallace | CaDiCaL | 18-22 inputs | 18-22 | 3 / 9 | 1.19 +-0.27 | 0.94 |
| wallace | CaDiCaL | 10-22 inputs | 10-22 | 7 / 21 | 0.71 +-0.11 | 0.91 |
| wallace | CaDiCaL | all inputs | 10-22 | 7 / 21 | 0.71 +-0.11 | 0.91 |
| wallace | rup_check | 18-22 inputs | 18-20 | 2 / 6 | 0.72  | 0.99 |
| wallace | rup_check | 10-22 inputs | 10-20 | 6 / 18 | 0.54 +-0.09 | 0.91 |
| wallace | rup_check | all inputs | 10-20 | 6 / 18 | 0.54 +-0.09 | 0.91 |
| wallace | lrat-check | 18-22 inputs | 18-22 | 3 / 9 | 0.92 +-0.19 | 0.95 |
| wallace | lrat-check | 10-22 inputs | 10-22 | 7 / 21 | 0.61 +-0.08 | 0.93 |
| wallace | lrat-check | all inputs | 10-22 | 7 / 21 | 0.61 +-0.08 | 0.93 |
| wallace | cake_lpr | 18-22 inputs | 18-22 | 3 / 9 | 0.93 +-0.19 | 0.95 |
| wallace | cake_lpr | 10-22 inputs | 10-22 | 7 / 21 | 0.55 +-0.08 | 0.92 |
| wallace | cake_lpr | all inputs | 10-22 | 7 / 21 | 0.55 +-0.08 | 0.92 |
| wallace | LRAT size (MB) | 18-22 inputs | 18-22 | 3 / 9 | 0.90 +-0.20 | 0.94 |
| wallace | LRAT size (MB) | 10-22 inputs | 10-22 | 7 / 21 | 0.64 +-0.08 | 0.93 |
| wallace | LRAT size (MB) | all inputs | 10-22 | 7 / 21 | 0.64 +-0.08 | 0.93 |
| array | enumeration, total | 18-22 inputs | 18-22 | 3 / 3 | 0.39 +-0.76 | 0.98 |
| array | enumeration, total | 10-22 inputs | 10-22 | 7 / 7 | 0.27 +-0.04 | 0.98 |
| array | enumeration, total | all inputs | 10-28 | 10 / 10 | 0.48 +-0.14 | 0.89 |
| array | enumeration, simulation only | 18-22 inputs | 18-22 | 3 / 3 | 1.05 +-0.54 | 1.00 |
| array | enumeration, simulation only | 10-22 inputs | 18-22 | 3 / 3 | 1.05 +-0.54 | 1.00 |
| array | enumeration, simulation only | all inputs | 18-28 | 6 / 6 | 1.12 +-0.04 | 1.00 |
| array | CaDiCaL | 18-22 inputs | 18-22 | 3 / 9 | 0.25 +-0.05 | 0.95 |
| array | CaDiCaL | 10-22 inputs | 10-22 | 7 / 21 | 0.19 +-0.01 | 0.97 |
| array | CaDiCaL | all inputs | 10-32 | 12 / 36 | 0.16 +-0.01 | 0.94 |
| array | rup_check | 18-22 inputs | 18-22 | 3 / 9 | 0.29 +-0.05 | 0.96 |
| array | rup_check | 10-22 inputs | 10-22 | 7 / 21 | 0.17 +-0.02 | 0.94 |
| array | rup_check | all inputs | 10-32 | 12 / 36 | 0.14 +-0.01 | 0.92 |
| array | lrat-check | 18-22 inputs | 18-22 | 3 / 9 | 0.24 +-0.03 | 0.99 |
| array | lrat-check | 10-22 inputs | 10-22 | 7 / 21 | 0.19 +-0.02 | 0.97 |
| array | lrat-check | all inputs | 10-32 | 12 / 36 | 0.15 +-0.01 | 0.95 |
| array | cake_lpr | 18-22 inputs | 18-22 | 3 / 9 | 0.21 +-0.06 | 0.91 |
| array | cake_lpr | 10-22 inputs | 10-22 | 7 / 21 | 0.17 +-0.01 | 0.98 |
| array | cake_lpr | all inputs | 10-32 | 12 / 36 | 0.13 +-0.01 | 0.94 |
| array | LRAT size (MB) | 18-22 inputs | 18-22 | 3 / 9 | 0.25 +-0.01 | 1.00 |
| array | LRAT size (MB) | 10-22 inputs | 10-22 | 7 / 21 | 0.19 +-0.01 | 0.98 |
| array | LRAT size (MB) | all inputs | 10-32 | 12 / 36 | 0.15 +-0.01 | 0.94 |

Local growth: slope of log2(median) between consecutive sizes (`a-b` = from a to b inputs), doublings per input. A fitted slope over a wide range hides that the local slope moves.

| spec | method | local slopes |
|---|---|---|
| star | enumeration, simulation only | 18-20: 0.98, 20-22: 1.13, 22-24: 1.13, 24-26: 1.15, 26-28: 1.14, 28-30: 1.02, 30-32: 1.10 |
| star | CaDiCaL | 10-12: 0.09, 12-14: 0.38, 14-16: 0.60, 16-18: 0.99, 18-20: 1.17, 20-22: 1.46 |
| star | cake_lpr | 10-12: 0.20, 12-14: 0.39, 14-16: 0.42, 16-18: 0.78, 18-20: 0.98, 20-22: 1.12 |
| wallace | enumeration, simulation only | 18-20: 0.98, 20-22: 1.13, 22-24: 1.13, 24-26: 1.18, 26-28: 1.10 |
| wallace | CaDiCaL | 10-12: 0.24, 12-14: 0.15, 14-16: 0.67, 16-18: 0.99, 18-20: 0.73, 20-22: 1.47 |
| wallace | cake_lpr | 10-12: 0.30, 12-14: 0.13, 14-16: 0.51, 16-18: 0.68, 18-20: 0.60, 20-22: 1.18 |
| array | enumeration, simulation only | 18-20: 0.98, 20-22: 1.12, 22-24: 1.13, 24-26: 1.20, 26-28: 1.08 |
| array | CaDiCaL | 10-12: 0.24, 12-14: 0.15, 14-16: 0.27, 16-18: 0.01, 18-20: 0.30, 20-22: 0.22, 22-24: 0.08, 24-26: 0.06, 26-28: 0.52, 28-30: -0.34, 30-32: 0.15 |
| array | cake_lpr | 10-12: 0.17, 12-14: 0.22, 14-16: 0.18, 16-18: 0.07, 18-20: 0.20, 20-22: 0.17, 22-24: -0.00, 24-26: 0.07, 26-28: 0.40, 28-30: -0.22, 30-32: 0.18 |

Checker time against proof size (log-log over every finished check; slope 1 = linear):

| checker | points | log-log slope | R^2 | s per GB, median [min-max] | s per GB, proofs > 1 GB | proof GB range |
|---|--:|--:|--:|--:|--:|--:|
| rup_check | 72 | 1.00 +-0.02 | 0.99 | 161 [135-210] | 178 | 0.04-3.93 |
| lrat-check | 78 | 0.95 +-0.01 | 1.00 | 15 [12-23] | 13 | 0.04-16.03 |
| cake_lpr | 78 | 0.86 +-0.02 | 0.99 | 63 [35-83] | 41 | 0.04-16.03 |

Noise on the shared machine (steps over 5 s of CPU):

| step | min / median cpu-over-wall | steps |
|---|--:|--:|
| cadical | 0.99 / 0.999 | 74 |
| rup_check | 0.989 / 1.0 | 76 |
| lrat-check | 0.996 / 1.0 | 25 |
| cake_lpr | 0.999 / 1.0 | 62 |
| enumeration | 0.877 / 1.0 | 32 |

1-minute load average during CaDiCaL runs: mean over a run min / median / max = [0.4, 9.4, 18.1], highest sample 19.79; most runnable threads besides the run itself in any sample: 40 (includes the other runs of this experiment and other users' jobs).

Identical-seed repeats (seed 0, same CNF, same core; CaDiCaL CPU s):

| miter | runs | (max-min)/median |
|---|---|--:|
| mul8 | 12.315, 12.278, 11.752 | 0.046 |
| mul9 | 47.376, 46.659, 45.512 | 0.04 |
| mul8_wallace | 12.026, 12.069, 13.374 | 0.112 |
| mul9_wallace | 44.129, 42.354, 42.112 | 0.048 |

Concurrency calibration: CaDiCaL CPU s, seed 0, same CNF, same pinned core. `main plan` = 3 lanes plus other jobs on the box, `solo` = the only heavy process on the box, `parallel` = other pinned runs of this experiment (up to 13 driver processes, not all 32 logical CPUs). `conc` = driver processes of this experiment running during the step (mean / max).

| miter | setting | CaDiCaL CPU s | conc | load1 mean | verdict |
|---|---|--:|--:|--:|---|
| mul11_array | main plan, seed 0 | 10.6 | - / - | 9.7 | unsat |
| mul11_array | solo | 9.1 | 1.0 / 1 | 1.0 | unsat |
| mul11_array | parallel | 10.6 | 7.0 / 7 | 7.5 | unsat |
| mul9 | main plan, seed 0 | 45.5 | - / - | 15.0 | unsat |
| mul9 | solo | 41.7 | 1.0 / 1 | 0.4 | unsat |
| mul9 | parallel | 45.3 | 13.0 / 13 | 4.0 | unsat |
| mul9_wallace | main plan, seed 0 | 42.1 | - / - | 14.2 | unsat |
| mul9_wallace | solo | 39.4 | 1.0 / 1 | 1.0 | unsat |
| mul9_wallace | parallel | 41.6 | 7.0 / 7 | 7.7 | unsat |

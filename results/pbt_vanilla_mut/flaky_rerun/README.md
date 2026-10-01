The only disagreement of the mutant run (`pbtm_11000233_0_1_4`, lever off, lamp `o0`; model and MCHPRS: lit): the lamp was dark in the batch run and in the first
rerun of the single-layout script (`probe_run0.txt`), lit in three further identical reruns (`probe_run1..3.txt`) and in a run with extra debug probes
(`probe_debug_run.txt`: comparator `powered=true`, torch lit). `../flaky_x20/` places 20 copies of the mutant in one world and shows that the outcome depends on how long
the harness waits after each lever change: with the engine-derived wait (`probe_wait60.txt`) the lamp was dark at lever off in 19 of 20 copies; with a wait of 400 game ticks
(`probe_wait400.txt`) it was lit in 20 of 20; with the short wait but 4 extra debug probes per vector (`probe_wait60_debugprobes.txt`, which add client time) it was lit in 20 of 20.
So the game reaches the model's state for this layout, but later than the wait derived from the engine's settle time. The mechanism is not established (a stale comparator
output after `/setblock` is a candidate, not a result). The disagreement is counted in the paper.

# Torch burnout controls (vanilla 1.21.1, raw blocks)

- `isolated_torch_*`: one torch on a stone block, base toggled to a redstone block and back eight times with
  `/tick step`, then the server runs in real time. The torch burns out at the eighth toggle and relights
  between 125 and 150 real ticks later (about 160 ticks after burnout), as the game code says.
- `ring_poke_*`: Redstone-Compiler and2 "final", placed raw, server in real time. The torch (7,2,5) stays
  unlit for 400 ticks after burnout. Placing and removing a glass block next to it (one block update)
  restarts the ring; it burns out again after eight pulses.

Run with `tools/mcshots` (`./gradlew runClient -PrsScript=... -PrsOut=... --offline`, JDK 21).
Not root-caused: why the ring torch's 160-tick relight does not fire.

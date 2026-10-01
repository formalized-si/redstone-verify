package rs.shots;

import net.fabricmc.api.ClientModInitializer;
import net.fabricmc.fabric.api.client.event.lifecycle.v1.ClientTickEvents;
import net.minecraft.block.BlockState;
import net.minecraft.client.MinecraftClient;
import net.minecraft.client.util.ScreenshotRecorder;
import net.minecraft.server.integrated.IntegratedServer;
import net.minecraft.server.network.ServerPlayerEntity;
import net.minecraft.server.world.ServerWorld;
import net.minecraft.util.hit.BlockHitResult;
import net.minecraft.util.math.BlockPos;
import net.minecraft.util.math.Direction;
import net.minecraft.util.math.Vec3d;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.util.List;
import java.util.UUID;

/**
 * Runs a line-oriented script once a singleplayer world is loaded (-Drsshots.script=FILE):
 *   cmd COMMAND          run a command on the integrated server as the player, permission level 4
 *   use X Y Z            use the block at X Y Z (flips a lever through vanilla code)
 *   probe LABEL X Y Z    append "LABEL<TAB>block state" to -Drsshots.out=FILE
 *   mark TEXT            append "#TEXT" to the output file
 *   wait N               wait N client ticks
 *   shot NAME            save a screenshot to run/screenshots/NAME.png
 *   hud on|off, fov DEG  client options
 *   quit                 stop the client
 * Server-side steps are queued on the server thread in script order.
 */
public class RsShots implements ClientModInitializer {
    private List<String> script;
    private Path out;
    private int pc = 0, wait = 0, settle = 0;

    @Override
    public void onInitializeClient() {
        String path = System.getProperty("rsshots.script", "");
        if (path.isEmpty()) return;
        try {
            script = Files.readAllLines(Path.of(path));
            String o = System.getProperty("rsshots.out", "");
            out = Path.of(o.isEmpty() ? path + ".out" : o);
            Files.writeString(out, "", StandardCharsets.UTF_8);
        } catch (IOException e) {
            throw new RuntimeException(e);
        }
        ClientTickEvents.END_CLIENT_TICK.register(this::tick);
    }

    private void append(String line) {
        try {
            Files.writeString(out, line + "\n", StandardCharsets.UTF_8, StandardOpenOption.APPEND);
        } catch (IOException e) {
            throw new RuntimeException(e);
        }
    }

    private static BlockPos pos(String[] p, int i) {
        return new BlockPos(Integer.parseInt(p[i]), Integer.parseInt(p[i + 1]), Integer.parseInt(p[i + 2]));
    }

    private void tick(MinecraftClient mc) {
        if (mc.player == null || mc.world == null || mc.getServer() == null) return;
        if (settle++ < 60) return;  // let the world and chunks come up
        if (wait > 0) { wait--; return; }
        IntegratedServer server = mc.getServer();
        UUID id = mc.player.getUuid();
        while (pc < script.size()) {
            String line = script.get(pc++).trim();
            if (line.isEmpty() || line.startsWith("#")) continue;
            String[] p = line.split("\\s+");
            switch (p[0]) {
                case "cmd" -> {
                    String command = line.substring(4).trim();
                    server.execute(() -> {
                        ServerPlayerEntity sp = server.getPlayerManager().getPlayer(id);
                        var src = (sp != null ? sp.getCommandSource() : server.getCommandSource()).withLevel(4);
                        server.getCommandManager().executeWithPrefix(src, command);
                    });
                }
                case "use" -> {
                    BlockPos bp = pos(p, 1);
                    server.execute(() -> {
                        ServerPlayerEntity sp = server.getPlayerManager().getPlayer(id);
                        ServerWorld w = server.getOverworld();
                        BlockState st = w.getBlockState(bp);
                        st.onUse(w, sp, new BlockHitResult(Vec3d.ofCenter(bp), Direction.UP, bp, false));
                    });
                }
                case "probe" -> {
                    String label = p[1];
                    BlockPos bp = pos(p, 2);
                    server.execute(() -> append(label + "\t" + server.getOverworld().getBlockState(bp)));
                }
                case "mark" -> {
                    String text = line.substring(5).trim();
                    server.execute(() -> append("#" + text));
                }
                case "wait" -> { wait = Integer.parseInt(p[1]); return; }
                case "shot" -> {
                    ScreenshotRecorder.saveScreenshot(mc.runDirectory, p[1] + ".png", mc.getFramebuffer(), t -> {});
                    return;
                }
                case "hud" -> mc.options.hudHidden = p[1].equals("off");
                case "fov" -> mc.options.getFov().setValue(Integer.parseInt(p[1]));
                case "quit" -> { server.execute(() -> append("#done")); mc.scheduleStop(); return; }
                default -> append("#unknown step: " + line);
            }
        }
    }
}

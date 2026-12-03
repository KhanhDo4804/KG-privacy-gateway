package mach.storage;

import java.lang.instrument.Instrumentation;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.util.Base64;
import java.util.Locale;
import java.util.regex.Pattern;

/** A dev-only stop request that executes the normal JVM shutdown hooks. */
public final class MachNeo4jShutdownAgent {
    private static String normalized(String value) {
        return value.replace('\\', '/').toLowerCase(Locale.ROOT);
    }

    private static boolean hasArgument(String command, String name, String value) {
        String expected = Pattern.quote(normalized(value));
        return Pattern.compile("(?:^|\\s)" + Pattern.quote(name + "=")
                + "(?:\"" + expected + "\"|" + expected + ")(?=\\s--|$)")
                .matcher(command).find();
    }

    public static void agentmain(String options, Instrumentation instrumentation) throws Exception {
        String[] tokens = options.split("\\.", -1);
        if (tokens.length != 2) {
            throw new IllegalArgumentException("Missing project ownership token");
        }
        String home = Path.of(new String(Base64.getUrlDecoder().decode(tokens[0]),
                StandardCharsets.UTF_8)).toRealPath().toString();
        String config = Path.of(new String(Base64.getUrlDecoder().decode(tokens[1]),
                StandardCharsets.UTF_8)).toRealPath().toString();
        String command = normalized(System.getProperty("sun.java.command", ""));
        if (!command.startsWith("org.neo4j.server.communityentrypoint ")
                || !hasArgument(command, "--home-dir", home)
                || !hasArgument(command, "--config-dir", config)) {
            throw new IllegalStateException("Refusing to stop a JVM outside the project Neo4j instance");
        }
        // The attach client must be allowed to return and detach before exit.
        Thread shutdown = new Thread(() -> {
            try {
                Thread.sleep(500);
            } catch (InterruptedException exception) {
                Thread.currentThread().interrupt();
            }
            System.exit(0);
        }, "mach-neo4j-graceful-stop");
        shutdown.setDaemon(false);
        shutdown.start();
    }
}

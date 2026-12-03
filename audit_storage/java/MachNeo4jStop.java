package mach.storage;

import com.sun.tools.attach.VirtualMachine;

/** Attach only after Python has identified the project-owned Neo4j JVM. */
public final class MachNeo4jStop {
    public static void main(String[] args) throws Exception {
        if (args.length != 3 || !args[0].matches("[0-9]+")) {
            throw new IllegalArgumentException("Expected process ID, agent JAR, and ownership token");
        }
        VirtualMachine machine = VirtualMachine.attach(args[0]);
        try {
            machine.loadAgent(args[1], args[2]);
        } finally {
            machine.detach();
        }
    }
}

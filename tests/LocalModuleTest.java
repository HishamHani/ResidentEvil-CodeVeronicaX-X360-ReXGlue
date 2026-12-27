package com.recvx.android;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.IOException;
import java.lang.reflect.Method;
import java.nio.file.Files;
import java.util.Arrays;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;

/** Host tests use synthetic, non-executable bytes only. */
public final class LocalModuleTest {
    private static byte[] archive(String path, byte[] data) throws IOException {
        ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        try (ZipOutputStream zip = new ZipOutputStream(bytes)) {
            zip.putNextEntry(new ZipEntry(path));
            zip.write(data);
            zip.closeEntry();
        }
        return bytes.toByteArray();
    }

    private interface Attempt { void run() throws IOException; }
    private static void rejected(Attempt attempt) throws IOException {
        try { attempt.run(); }
        catch (IOException expected) { return; }
        throw new AssertionError("Accepted invalid module");
    }

    public static void main(String[] args) throws Exception {
        File dir = Files.createTempDirectory("recvx-test-").toFile();
        byte[] data = new byte[4096];
        Arrays.fill(data, (byte) 0x5a);
        byte[] synthetic = archive("lib/arm64-v8a/librecvx.so", data);
        byte[] wrapped = archive("app-debug.apk", synthetic);
        try {
            rejected(() -> LocalModule.verify(dir));
            rejected(() -> LocalModule.install(null, dir));
            rejected(() -> LocalModule.install(new ByteArrayInputStream(data), dir));
            rejected(() -> LocalModule.install(new ByteArrayInputStream(synthetic), dir));
            rejected(() -> LocalModule.install(new ByteArrayInputStream(wrapped), dir));
            rejected(() -> LocalModule.install(new ByteArrayInputStream(
                archive("../app-debug.apk", synthetic)), dir));
            assert dir.list().length == 0;
            // Exercise the post-authentication storage path separately. The
            // production hash allowlist never accepts synthetic content.
            File apk = new File(dir, "stub");
            Files.write(apk.toPath(), synthetic);
            Method extract = LocalModule.class.getDeclaredMethod("extract", File.class, File.class);
            extract.setAccessible(true);
            extract.invoke(null, apk, dir);
            extract.invoke(null, apk, dir);
            Files.delete(apk.toPath());
            assert LocalModule.ready(dir);
            assert Arrays.equals(Files.readAllBytes(LocalModule.verify(dir).toPath()), data);
            rejected(() -> LocalModule.install(new ByteArrayInputStream(wrapped), dir));
            assert Arrays.equals(Files.readAllBytes(LocalModule.verify(dir).toPath()), data);
            assert dir.list().length == 2;
            Files.delete(LocalModule.library(dir).toPath());
            data[2] ^= 1;
            Files.write(LocalModule.library(dir).toPath(), data);
            rejected(() -> LocalModule.verify(dir));
            System.out.println("Local module checks passed");
        } finally {
            for (File child : dir.listFiles()) Files.delete(child.toPath());
            Files.delete(dir.toPath());
        }
    }
}

package com.recvx.android;

import java.io.*;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;

/** Local bridge for the project's ARM64 0.3.4 builds. No network access. */
final class LocalModule {
    private LocalModule() {}
    static final String PREVIOUS_PACKAGE = "com.recvx.android.unified0340";
    private static final String ENTRY = "lib/arm64-v8a/librecvx.so";
    private static final int MAX_APK = 192 * 1024 * 1024;
    private static final int MAX_LIBRARY = 96 * 1024 * 1024;

    // The four complete signed APK digests from the original build logs.
    // Match the entire container before extracting anything executable.
    private static boolean supported(String hash) {
        switch (hash) {
            case "1881201c7e042d67f0c40505534a84325a12a5cda5dc58ab70a6c764718d1a7d": // #91
            case "138c25e79d6fca0ab9e736996881f773b4017d2d58b8c16c825371c5118102a5":
            case "bdc1b5e117ba19ebc0f1148e32d2b339c2eb8ce84f04b2ab0df2acfbc9f06b06":
            case "f83ff40dd3a79bd9fe7aed4d3fa2cadee7a2c3a9812c76b2e02c45c35fb8b659":
                return true;
            default:
                return false;
        }
    }

    static File library(File dir) { return new File(dir, "librecvx.so"); }
    private static File receipt(File dir) { return new File(dir, "module.sha256"); }
    static boolean ready(File dir) {
        return library(dir).isFile() && receipt(dir).isFile() && receipt(dir).length() == 64;
    }

    private static String transfer(InputStream in, OutputStream out, int limit) throws IOException {
        MessageDigest md;
        try { md = MessageDigest.getInstance("SHA-256"); }
        catch (NoSuchAlgorithmException e) { throw new IOException(e); }
        byte[] buffer = new byte[65536];
        int n;
        while ((n = in.read(buffer)) != -1) {
            if (n == 0) continue;
            if (n > limit) throw new IOException("File exceeds the supported size.");
            limit -= n;
            md.update(buffer, 0, n);
            if (out != null) out.write(buffer, 0, n);
        }
        StringBuilder hex = new StringBuilder(64);
        for (byte b : md.digest()) hex.append(Integer.toHexString((b & 255) | 256).substring(1));
        return hex.toString();
    }

    private static String snapshot(InputStream in, File file) throws IOException {
        try (FileOutputStream out = new FileOutputStream(file)) {
            return transfer(in, out, MAX_APK);
        }
    }

    static synchronized void install(InputStream in, File dir) throws IOException {
        if (in == null) throw new IOException("Cannot open the selected file.");
        File source = File.createTempFile("source-", ".tmp", dir);
        try {
            String hash = snapshot(in, source);
            if (supported(hash)) {
                extract(source, dir);
                return;
            }
            // Also accept the unchanged GitHub Actions ZIP. Open one named
            // entry only. Paths from the ZIP are never used as file names.
            try (ZipFile archive = new ZipFile(source)) {
                ZipEntry apk = archive.getEntry("app-debug.apk");
                if (apk == null || apk.isDirectory() || apk.getSize() > MAX_APK)
                    throw unsupported();
                File nested = File.createTempFile("nested-", ".tmp", dir);
                try {
                    try (InputStream stream = archive.getInputStream(apk)) {
                        if (!supported(snapshot(stream, nested))) throw unsupported();
                    }
                    extract(nested, dir);
                } finally { nested.delete(); }
            } catch (java.util.zip.ZipException badZip) { throw unsupported(); }
        } finally { source.delete(); }
    }

    private static IOException unsupported() {
        return new IOException("Select an original 0.3.4 – 0.3.4.3 test APK or its build ZIP.");
    }

    private static void extract(File source, File dir) throws IOException {
        try (ZipFile apk = new ZipFile(source)) {
            ZipEntry so = apk.getEntry(ENTRY);
            if (so == null || so.getSize() < 64 || so.getSize() > MAX_LIBRARY)
                throw unsupported();
            File part = File.createTempFile("guest-", ".tmp", dir);
            try {
                String hash;
                try (InputStream input = apk.getInputStream(so);
                     FileOutputStream out = new FileOutputStream(part)) {
                    if (!part.setReadOnly()) throw new IOException("Cannot protect the local module.");
                    hash = transfer(input, out, MAX_LIBRARY);
                    out.getFD().sync();
                }
                if (part.length() != so.getSize()) throw new IOException("Incomplete module.");
                File marker = File.createTempFile("receipt-", ".tmp", dir);
                try {
                    Files.write(marker.toPath(), hash.getBytes(java.nio.charset.StandardCharsets.US_ASCII));
                    Files.move(part.toPath(), library(dir).toPath(), StandardCopyOption.ATOMIC_MOVE,
                               StandardCopyOption.REPLACE_EXISTING);
                    Files.move(marker.toPath(), receipt(dir).toPath(), StandardCopyOption.ATOMIC_MOVE,
                               StandardCopyOption.REPLACE_EXISTING);
                } finally { marker.delete(); }
            } finally { part.delete(); }
        }
    }

    static File verify(File dir) throws IOException {
        if (!ready(dir)) throw new IOException("Link your previous test build on the Home tab.");
        File file = library(dir);
        String expected = new String(Files.readAllBytes(receipt(dir).toPath()),
                                     java.nio.charset.StandardCharsets.US_ASCII);
        try (InputStream in = new FileInputStream(file)) {
            if (!transfer(in, null, MAX_LIBRARY).equals(expected))
                throw new IOException("Module changed. Link your previous build again.");
        }
        return file;
    }
}

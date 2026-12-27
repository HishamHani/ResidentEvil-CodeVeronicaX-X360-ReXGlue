package com.recvx.android;

import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

/** Elapsed-time test driven by the same native counters as the live overlay. */
final class FrameTrial {
    private static final long DURATION_MS = 60_000;
    private static final long WINDOW_MS = 5_000;
    private long start = -1, firstGuest, firstHost;
    private long lastTime, lastGuest, lastHost, windowTime, windowGuest;
    private double low = Double.POSITIVE_INFINITY;
    private long lowDuration;
    enum State { ACTIVE, COMPLETE, INVALID }

    State update(long now, long guest, long host) {
        if (now < 0 || guest < 0 || host < 0) return State.INVALID;
        if (start < 0) {
            start = windowTime = now;
            firstGuest = windowGuest = guest;
            firstHost = host;
        } else if (now <= lastTime || guest < lastGuest || host < lastHost) {
            return State.INVALID;
        }
        lastTime = now;
        lastGuest = guest;
        lastHost = host;
        // Include stalls, even a window with zero successful refreshes.
        // Use actual lengths since Android can deliver a timer tick late.
        if (now - windowTime >= WINDOW_MS) {
            double rate = (guest - windowGuest) * 1000.0 / (now - windowTime);
            if (rate < low) {
                low = rate;
                lowDuration = now - windowTime;
            }
            windowTime = now;
            windowGuest = guest;
        }
        return now - start >= DURATION_MS ? State.COMPLETE : State.ACTIVE;
    }

    int secondsLeft() {
        return start < 0 ? 60 : (int)Math.max(0, (DURATION_MS - (lastTime - start) + 999) / 1000);
    }

    String report(int mode) {
        if (start < 0 || lastTime - start < DURATION_MS) throw new IllegalStateException();
        double seconds = (lastTime - start) / 1000.0;
        String profile = mode == 26 ? "Target 30" : mode == 25 ? "Balanced" : "Mode " + mode;
        return String.format(Locale.US,
            "%s  ·  %.1f s\nGAME %.2f FPS  ·  HOST %.2f FPS\nLowest complete block %.2f GAME FPS (%.1f s)",
            profile, seconds, (lastGuest - firstGuest) / seconds, (lastHost - firstHost) / seconds,
            low, lowDuration / 1000.0);
    }

    // The launcher and game run in separate processes. Publish each short
    // result atomically so the launcher never sees a partial update.
    static String name(int mode) {
        return mode == 26 ? "fps-target30.txt" : mode == 25 ? "fps-balanced.txt" : "fps-other.txt";
    }
    static void save(File logs, int mode, String report) throws IOException {
        Files.createDirectories(logs.toPath());
        File tmp = File.createTempFile("fps-", ".tmp", logs);
        try {
            String stamp = new SimpleDateFormat("yyyy-MM-dd HH:mm:ss Z", Locale.US).format(new Date());
            Files.write(tmp.toPath(), (report + "\n" + stamp + "\n").getBytes(StandardCharsets.UTF_8));
            Files.move(tmp.toPath(), new File(logs, name(mode)).toPath(),
                StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
        } finally { tmp.delete(); }
    }

    static String recent(File logs) {
        StringBuilder result = new StringBuilder();
        for (int mode : new int[]{26, 25, -1}) {
            File file = new File(logs, name(mode));
            if (file.isFile() && file.length() <= 4096) {
                try {
                    if (result.length() > 0) result.append('\n');
                    result.append(new String(Files.readAllBytes(file.toPath()), StandardCharsets.UTF_8));
                } catch (IOException ignored) {}
            }
        }
        return result.toString();
    }
}

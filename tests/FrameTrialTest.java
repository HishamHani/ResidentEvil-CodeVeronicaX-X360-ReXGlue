package com.recvx.android;

import java.io.File;
import java.nio.file.Files;

public final class FrameTrialTest {
    public static void main(String[] args) throws Exception {
        FrameTrial steady = new FrameTrial();
        for (int i = 0; i <= 60; ++i) {
            FrameTrial.State state = steady.update(7000 + 1000L * i, 14 + 30L * i, 85 + 60L * i);
            assert state == (i == 60 ? FrameTrial.State.COMPLETE : FrameTrial.State.ACTIVE);
            assert steady.secondsLeft() == 60 - i;
        }
        String target = steady.report(26);
        assert target.contains("GAME 30.00 FPS") && target.contains("HOST 60.00 FPS");
        assert target.contains("block 30.00 GAME FPS (5.0 s)");
        FrameTrial stalled = new FrameTrial();
        assert stalled.update(100, 150, 300) == FrameTrial.State.ACTIVE;
        assert stalled.update(5100, 150, 600) == FrameTrial.State.ACTIVE;
        assert stalled.update(61100, 1370, 3960) == FrameTrial.State.COMPLETE;
        String balanced = stalled.report(25);
        assert balanced.contains("GAME 20.00 FPS") && balanced.contains("block 0.00 GAME FPS");
        assert stalled.update(62100, 0, 0) == FrameTrial.State.INVALID;
        FrameTrial reset = new FrameTrial();
        assert reset.update(0, 9, 9) == FrameTrial.State.ACTIVE;
        assert reset.update(0, 9, 9) == FrameTrial.State.INVALID;
        File logs = Files.createTempDirectory("recvx-trial-").toFile();
        try {
            assert FrameTrial.recent(logs).isEmpty();
            FrameTrial.save(logs, 26, "obsolete");
            FrameTrial.save(logs, 26, target);
            FrameTrial.save(logs, 25, balanced);
            String history = FrameTrial.recent(logs);
            assert history.contains(target) && history.contains(balanced) && !history.contains("obsolete");
            assert logs.list().length == 2;
        } finally {
            for (File child : logs.listFiles()) Files.delete(child.toPath());
            Files.delete(logs.toPath());
        }
        System.out.println("Timed GAME FPS checks passed");
    }
}

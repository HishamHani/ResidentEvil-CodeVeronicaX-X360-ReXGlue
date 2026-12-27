"""Exercise first launch in an empty, disposable Android emulator."""
import re
import subprocess
import time
import xml.etree.ElementTree as ET

APP = "com.recvx.android.perf040"


def adb(*args):
    return subprocess.check_output(["adb", *args], text=True, timeout=30).strip()


def ui():
    adb("shell", "uiautomator", "dump", "/sdcard/launcher.xml")
    root = ET.fromstring(adb("shell", "cat", "/sdcard/launcher.xml"))
    return [node for node in root.iter("node") if node.get("package") == APP]


def find(label):
    for attempt in range(4):
        nodes = ui()
        for node in nodes:
            if label.lower() in node.get("text", "").lower():
                return node
        time.sleep(0.5)
    raise AssertionError((label, [node.get("text") for node in nodes]))


def tap(label):
    node = find(label)
    assert node.get("enabled") == "true", label
    x1, y1, x2, y2 = map(int, re.findall(r"\d+", node.get("bounds")))
    adb("shell", "input", "tap", str((x1 + x2) // 2), str((y1 + y2) // 2))
    time.sleep(0.5)


def check_profile(expected):
    for attempt in range(10):
        xml = adb("shell", "run-as", APP, "cat", "shared_prefs/perf.xml")
        mode = ET.fromstring(xml).find("int[@name='mode']")
        if mode is not None and int(mode.get("value")) == expected:
            print("Profile saved", expected)
            return
        time.sleep(0.3)
    raise AssertionError("Profile save failed")


def start():
    output = adb("shell", "am", "start", "-W", "-n", APP + "/com.recvx.android.LauncherActivity")
    assert "Status: ok" in output, output
    find("Use installed 0.3.4.x")


if __name__ == "__main__":
    start()
    check_profile(26)
    tap("Use installed 0.3.4.x")
    find("Previous app not found")
    find("Choose previous APK")
    tap("Speed")
    tap("Balanced")
    check_profile(25)
    adb("shell", "am", "force-stop", APP)
    start()
    check_profile(25)
    tap("Speed")
    tap("Target 30 FPS")
    check_profile(26)
    tap("Logs")
    find("Last 60s tests")
    find("Copy performance log")
    print("First launch, missing module, profile switching, persistence and Logs passed")

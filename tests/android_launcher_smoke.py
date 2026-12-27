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
    nodes = [node for node in root.iter("node") if node.get("package") == APP]
    if not nodes:
        print("Foreground window", [(node.get("package"), node.get("text"))
                                     for node in root.iter("node") if node.get("text")][:20])
        for node in root.iter("node"):
            if node.get("package") == "android" and node.get("text", "").lower() == "wait":
                click_node(node)
                break
    return nodes


def find(label, button=False):
    for attempt in range(6):
        nodes = ui()
        for node in nodes:
            if button and (node.get("class") != "android.widget.Button" or
                           node.get("clickable") != "true"):
                continue
            if label.lower() in node.get("text", "").lower():
                return node
        if not nodes and attempt == 2:
            adb("shell", "wm", "dismiss-keyguard")
            launch()
        time.sleep(0.8)
    raise AssertionError((label, [node.get("text") for node in nodes]))


def tap(label):
    node = find(label, button=True)
    print("Tapping", node.get("text"), node.get("bounds"))
    assert node.get("enabled") == "true", label
    click_node(node)


def click_node(node):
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


def launch():
    output = adb("shell", "am", "start", "-W", "-n", APP + "/com.recvx.android.LauncherActivity")
    print(output)
    assert "Status: ok" in output, output


def start():
    adb("shell", "input", "keyevent", "KEYCODE_WAKEUP")
    adb("shell", "wm", "dismiss-keyguard")
    launch()
    time.sleep(2)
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

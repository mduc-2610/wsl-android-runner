#!/usr/bin/env python3
"""Cycle the emulator date and attempt to tap the game's configured reward button."""

import argparse
import datetime as dt
import re
import subprocess
import sys
import time
import unicodedata
from collections import Counter
import xml.etree.ElementTree as ET


# Configuration: edit these values to match your emulator and desired run.
ADB_BIN = "/mnt/c/scrcpy/adb.exe"  # Windows ADB client; set this to your adb.exe path.
ADB_SERIAL = "127.0.0.1:5555"  # Device serial; use the port from .env's ADB_PORT.
GAME_PACKAGE = "com.kaiqigu.cjyxyn.kvsdk.offline"  # Installed game package to return to.
GAME_ACTIVITY = "www.kaiqigu.com.JinQu"  # Resolved launcher activity for GAME_PACKAGE.
DATE_SETTINGS_ACTION = "android.settings.DATE_SETTINGS"  # Android Date & time settings screen.
APP_SWITCH_KEYCODE = "KEYCODE_APP_SWITCH"  # Android Overview / app-switch control key.
APP_SWITCH_TAPS_TO_SETTINGS = 2  # Number of app-switch presses before opening Date & time.
APP_SWITCH_TAPS_TO_GAME = 1  # Press once before explicitly bringing the game to foreground.
APP_SWITCH_TAP_INTERVAL_SECONDS = 0.3  # Pause between app-switch presses so Android can react.
APP_SWITCH_SETTLE_SECONDS = 0.3  # Pause after switching apps.
SETTINGS_OPEN_DELAY_SECONDS = 0.2  # Short wait after opening Android Date & time settings.
DATE_SETTINGS_ROW_TIMEOUT_SECONDS = 5  # Maximum time to wait for the Date row to appear.
DATE_SETTINGS_ROW_POLL_INTERVAL_SECONDS = 0.2  # Interval between checks while waiting for the Date row.
UI_ACTION_DELAY_SECONDS = 0.05  # Short wait after date-picker taps so the dialog can update.
DATE_UPDATE_TIMEOUT_SECONDS = 5  # Maximum time to wait for Android to apply a confirmed date.
DATE_UPDATE_POLL_INTERVAL_SECONDS = 0.2  # Interval between checks while waiting for the date.
GAME_OPEN_DELAY_SECONDS = 2  # Pause after returning to the game before tapping.
REWARD_CLICK_SETTLE_SECONDS = 1.5  # Allow the game to react to a reward-button tap.
DATE_DAY_OFFSET = 1  # Alternate around the run's starting date: +1 then -1; set -1 to reverse order.
UI_DUMP_PATH = "/sdcard/automation_scripts_ui.xml"  # Temporary accessibility hierarchy on Android.
REWARD_BUTTON_TEXT = "Đã nhận"  # Exact accessible label to find before clicking.
REWARD_BUTTON_COORDINATE_FALLBACK = True  # Tap the configured location if game text is inaccessible.
REWARD_BUTTON_X = 1350  # Screenshot-estimated lower-row "Đã nhận" X beside "Ưu đãi ngày vip".
REWARD_BUTTON_Y = 855  # Screenshot-estimated lower-row "Đã nhận" Y in landscape device pixels.
DRY_RUN = False  # Set True to print the planned date/tap without changing the emulator.


class AutomationError(RuntimeError):
    """Raised when an expected emulator or settings control is unavailable."""


def adb(*args):
    try:
        result = subprocess.run(
            [ADB_BIN, "-s", ADB_SERIAL, *args],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as error:
        raise AutomationError(f"Could not run Windows ADB at {ADB_BIN}: {error}") from error
    if result.returncode:
        detail = result.stderr.strip() or result.stdout.strip()
        raise AutomationError(f"ADB command failed ({result.returncode}): {' '.join(args)}\n{detail}")
    return result.stdout.strip()


def connect_device():
    try:
        result = subprocess.run(
            [ADB_BIN, "connect", ADB_SERIAL],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as error:
        raise AutomationError(f"Could not run Windows ADB at {ADB_BIN}: {error}") from error

    output = "\n".join(part.strip() for part in (result.stdout, result.stderr) if part.strip())
    if result.returncode or re.search(
        r"(?:failed|cannot)\s+to\s+connect|connection refused",
        output,
        re.IGNORECASE,
    ):
        raise AutomationError(
            f"Could not connect to BlueStacks at {ADB_SERIAL}.\n{output}\n"
            "Confirm ADB is enabled in BlueStacks, restart the emulator if the setting "
            "was changed, and verify that the displayed port is 5555."
        )
    print(output or f"Connected to BlueStacks at {ADB_SERIAL}.")


def pause(seconds):
    if seconds > 0:
        time.sleep(seconds)


def dump_hierarchy():
    adb("shell", "uiautomator", "dump", UI_DUMP_PATH)
    xml_text = adb("shell", "cat", UI_DUMP_PATH)
    try:
        return ET.fromstring(xml_text)
    except ET.ParseError as error:
        raise AutomationError(f"Could not read Android accessibility hierarchy: {error}") from error


def node_bounds(node):
    match = re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", node.attrib.get("bounds", ""))
    if not match:
        raise AutomationError(f"Android UI control has invalid bounds: {node.attrib.get('bounds', '')}")
    return tuple(map(int, match.groups()))


def bounds_center(node):
    left, top, right, bottom = node_bounds(node)
    return (left + right) // 2, (top + bottom) // 2


def tap_node(node):
    x, y = bounds_center(node)
    adb("shell", "input", "tap", str(x), str(y))


def find_clickable(root, predicate):
    def visit(node, ancestors):
        if predicate(node):
            for candidate in (node, *reversed(ancestors)):
                if candidate.attrib.get("clickable") == "true" and candidate.attrib.get("enabled") == "true":
                    return candidate
            return None
        for child in node:
            found = visit(child, (*ancestors, node))
            if found is not None:
                return found
        return None

    return visit(root, ())


def wait_for_date_settings_row():
    deadline = time.monotonic() + DATE_SETTINGS_ROW_TIMEOUT_SECONDS
    while True:
        root = dump_hierarchy()
        date_row = find_clickable(
            root,
            lambda node: node.attrib.get("text", "").strip() == "Date"
            and node.attrib.get("resource-id") == "android:id/title",
        )
        if date_row is not None:
            return date_row

        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise AutomationError(
                "Could not find an enabled Date row in Android Date & time settings "
                f"after {DATE_SETTINGS_ROW_TIMEOUT_SECONDS:g} seconds."
            )
        pause(min(DATE_SETTINGS_ROW_POLL_INTERVAL_SECONDS, remaining))


def normalized_label(value):
    normalized = unicodedata.normalize("NFC", value)
    return " ".join(normalized.split()).casefold()


def first_app_window(root):
    return next(
        (
            node
            for node in root.iter()
            if node.attrib.get("package") and node.attrib.get("bounds")
        ),
        None,
    )


def device_date():
    value = adb("shell", "date", "+%F")
    try:
        return dt.date.fromisoformat(value)
    except ValueError as error:
        raise AutomationError(f"Android returned an unexpected date: {value!r}") from error


def wait_for_device_date(target_date):
    deadline = time.monotonic() + DATE_UPDATE_TIMEOUT_SECONDS
    actual_date = device_date()
    while actual_date != target_date and time.monotonic() < deadline:
        pause(min(DATE_UPDATE_POLL_INTERVAL_SECONDS, deadline - time.monotonic()))
        actual_date = device_date()
    return actual_date


def parse_accessibility_date(description):
    formats = (
        "%d %B %Y",
        "%A, %d %B %Y",
        "%B %d, %Y",
        "%A, %B %d, %Y",
        "%d %b %Y",
    )
    for date_format in formats:
        try:
            return dt.datetime.strptime(description, date_format).date()
        except ValueError:
            continue
    return None


def calendar_cells(root):
    cells = []
    for node in root.iter():
        if node.attrib.get("clickable") != "true" or node.attrib.get("enabled") != "true":
            continue
        accessible_date = parse_accessibility_date(node.attrib.get("content-desc", ""))
        if accessible_date is not None:
            cells.append((accessible_date, node))
    return cells


def select_date_in_picker(target_date):
    root = dump_hierarchy()
    if not any(node.attrib.get("resource-id") == "android:id/button1" for node in root.iter()):
        raise AutomationError("The Android date picker did not open.")

    for _ in range(24):
        cells = calendar_cells(root)
        if not cells:
            raise AutomationError(
                "Could not read calendar dates from Android. Check that the Settings language "
                "uses an English calendar, or update parse_accessibility_date()."
            )
        month_counts = Counter((date.year, date.month) for date, _ in cells)
        shown_year, shown_number = month_counts.most_common(1)[0][0]
        shown_month = dt.date(shown_year, shown_number, 1)
        target_month = target_date.replace(day=1)
        if shown_month == target_month:
            break
        direction = "next" if shown_month < target_month else "prev"
        month_button = next(
            (
                node
                for node in root.iter()
                if node.attrib.get("resource-id") == f"android:id/{direction}"
                and node.attrib.get("clickable") == "true"
                and node.attrib.get("enabled") == "true"
            ),
            None,
        )
        if month_button is None:
            raise AutomationError(f"Could not navigate to {target_date:%B %Y} in the date picker.")
        tap_node(month_button)
        pause(UI_ACTION_DELAY_SECONDS)
        root = dump_hierarchy()
    else:
        raise AutomationError("Date picker month navigation exceeded 24 months.")

    target_cell = next((node for date, node in calendar_cells(root) if date == target_date), None)
    if target_cell is None:
        raise AutomationError(f"Date picker does not expose the requested date: {target_date.isoformat()}")
    tap_node(target_cell)
    pause(UI_ACTION_DELAY_SECONDS)

    root = dump_hierarchy()
    ok_button = next(
        (
            node
            for node in root.iter()
            if node.attrib.get("resource-id") == "android:id/button1"
            and node.attrib.get("clickable") == "true"
            and node.attrib.get("enabled") == "true"
        ),
        None,
    )
    if ok_button is None:
        raise AutomationError("Could not find the date picker's enabled OK button.")
    tap_node(ok_button)
    pause(UI_ACTION_DELAY_SECONDS)


def set_date(target_date):
    old_date = device_date()
    if old_date == target_date:
        return old_date, target_date

    for _ in range(APP_SWITCH_TAPS_TO_SETTINGS):
        adb("shell", "input", "keyevent", APP_SWITCH_KEYCODE)
        pause(APP_SWITCH_TAP_INTERVAL_SECONDS)
    pause(APP_SWITCH_SETTLE_SECONDS)

    adb("shell", "am", "start", "-a", DATE_SETTINGS_ACTION)
    pause(SETTINGS_OPEN_DELAY_SECONDS)
    if adb("shell", "settings", "get", "global", "auto_time") == "1":
        raise AutomationError(
            "Automatic date and time is enabled. Turn it off in Android Date & time settings, "
            "then run this script again."
        )

    date_row = wait_for_date_settings_row()
    tap_node(date_row)
    pause(UI_ACTION_DELAY_SECONDS)
    select_date_in_picker(target_date)

    actual_date = wait_for_device_date(target_date)
    if actual_date != target_date:
        raise AutomationError(
            f"Android date did not update as expected (wanted {target_date}, got {actual_date})."
        )
    return old_date, actual_date


def return_to_game():
    for _ in range(APP_SWITCH_TAPS_TO_GAME):
        adb("shell", "input", "keyevent", APP_SWITCH_KEYCODE)
        pause(APP_SWITCH_TAP_INTERVAL_SECONDS)
    pause(APP_SWITCH_SETTLE_SECONDS)
    component = f"{GAME_PACKAGE}/{GAME_ACTIVITY}"
    adb("shell", "am", "start", "-W", "-n", component)
    for attempt in range(3):
        pause(GAME_OPEN_DELAY_SECONDS)
        activity_dump = adb("shell", "dumpsys", "activity", "activities")
        match = re.search(
            r"(?:topResumedActivity|mResumedActivity)=ActivityRecord\{.*?\s([^\s/]+)/",
            activity_dump,
        )
        if match is not None and match.group(1) == GAME_PACKAGE:
            return
        if attempt < 2:
            adb("shell", "am", "start", "-W", "-n", component)
    foreground = match.group(1) if match is not None else "unknown"
    raise AutomationError(
        f"Could not bring {GAME_PACKAGE} to the foreground; current app is {foreground}."
    )


def click_reward_button():
    root = dump_hierarchy()
    app_window = first_app_window(root)
    if app_window is None:
        raise AutomationError("Android accessibility hierarchy did not contain an app window.")
    foreground_package = app_window.attrib["package"]
    if foreground_package != GAME_PACKAGE:
        raise AutomationError(
            f"Expected game {GAME_PACKAGE} in the foreground, got "
            f"{foreground_package}."
        )

    expected_label = normalized_label(REWARD_BUTTON_TEXT)
    button = find_clickable(
        root,
        lambda node: expected_label
        in {
            normalized_label(node.attrib.get("text", "")),
            normalized_label(node.attrib.get("content-desc", "")),
        },
    )
    if button is not None:
        tap_node(button)
        pause(REWARD_CLICK_SETTLE_SECONDS)
        return "accessibility label"

    if not REWARD_BUTTON_COORDINATE_FALLBACK:
        return None

    left, top, right, bottom = node_bounds(app_window)
    if not (left <= REWARD_BUTTON_X < right and top <= REWARD_BUTTON_Y < bottom):
        raise AutomationError(
            f"Configured reward coordinate ({REWARD_BUTTON_X}, {REWARD_BUTTON_Y}) "
            "is outside the foreground game window."
        )
    adb("shell", "input", "tap", str(REWARD_BUTTON_X), str(REWARD_BUTTON_Y))
    pause(REWARD_CLICK_SETTLE_SECONDS)
    return "configured coordinate fallback"


def run_automation(loop_count, dry_run=False):
    if DATE_DAY_OFFSET == 0:
        raise AutomationError("DATE_DAY_OFFSET must be non-zero.")
    if not ADB_SERIAL:
        raise AutomationError("Set ADB_SERIAL to the emulator's device serial.")

    if dry_run:
        date_plan = (
            f"alternating start date +{DATE_DAY_OFFSET} days and "
            f"start date -{DATE_DAY_OFFSET} days"
            if loop_count > 1
            else f"start date +{DATE_DAY_OFFSET} days"
        )
        print(f"Dry run: {loop_count} cycles, {date_plan}")
        print(
            f"Dry run: find {REWARD_BUTTON_TEXT!r}, with coordinate fallback "
            f"({REWARD_BUTTON_X}, {REWARD_BUTTON_Y}) "
            f"{'enabled' if REWARD_BUTTON_COORDINATE_FALLBACK else 'disabled'}."
        )
        return 0

    connect_device()
    state = adb("get-state")
    if state != "device":
        raise AutomationError(f"ADB device {ADB_SERIAL} is not ready (state: {state}).")

    completed = 0
    base_date = device_date()
    for iteration in range(1, loop_count + 1):
        direction = 1 if iteration % 2 else -1
        target_date = base_date + dt.timedelta(days=DATE_DAY_OFFSET * direction)
        old_date, actual_date = set_date(target_date)
        print(f"Cycle {iteration}/{loop_count}: updated Android date {old_date} -> {actual_date}")
        return_to_game()
        click_method = click_reward_button()
        if click_method is None:
            print(
                f"Stopped after cycle {iteration}: could not find an enabled "
                f"{REWARD_BUTTON_TEXT!r} button; coordinate fallback is disabled."
            )
            break
        completed += 1
        print(f"Cycle {iteration}/{loop_count}: tapped via {click_method}.")

    print(f"Completed {completed}/{loop_count} reward cycles.")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--loops",
        type=int,
        default=100,
        help="maximum number of date-and-reward cycles (default: 100)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="show the planned date range without changing the emulator",
    )
    args = parser.parse_args(argv)
    if args.loops < 1:
        parser.error("--loops must be at least 1")

    try:
        return run_automation(args.loops, args.dry_run or DRY_RUN)
    except AutomationError as error:
        print(f"Automation failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

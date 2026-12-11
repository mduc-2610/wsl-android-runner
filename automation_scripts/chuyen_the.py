#!/usr/bin/env python3
"""Run the Chuyển thế stage workflow."""

import argparse
import re
import subprocess
import sys
import time
import unicodedata
import xml.etree.ElementTree as ET


# Configuration: edit these values to match the emulator and reference layout.
ADB_BIN = "/mnt/c/scrcpy/adb.exe"  # Windows ADB client; set this to your adb.exe path.
ADB_SERIAL = "127.0.0.1:5555"  # BlueStacks ADB endpoint on the Windows host.
GAME_PACKAGE = "com.kaiqigu.cjyxyn.kvsdk.offline"  # Package that must remain foreground.
STAGE_1_BATTLES = 7  # Number of stage-1 battles to skip and continue.
STAGE_3_RUNS = 3  # Number of stage-3 "Đi" battle runs.
STAGE_SELECT_WAIT_SECONDS = 3.0  # Wait after selecting a stage, in seconds.
STAGE2_FORMATION_SLOT_WAIT_SECONDS = 0.5  # Wait after selecting a formation slot, in seconds.
STAGE2_FORMATION_RETURN_WAIT_SECONDS = 8.0  # Wait after leaving stage-2 formation, in seconds.
BATTLE_START_WAIT_SECONDS = 30.0  # Wait for a fight to start after an entry tap, in seconds.
SKIP_WAIT_SECONDS = 3.0  # Wait for the result panel after "Nhảy qua", in seconds.
CONTINUE_WAIT_SECONDS = 8.0  # Wait for the next screen after "Tiếp tục", in seconds.
RETURN_WAIT_SECONDS = 2.0  # Wait after "Trở lại", in seconds.
STAGE4_SLOT_COUNT = 5  # Number of preselected Stage 4 slots to clear.
STAGE4_ITEM_SELECTION_COUNT = 4  # Number of Stage 4 placeholders to fill.
STAGE4_DEFAULT_LOC = (1, 8)  # Default left swipes and item location for Stage 4.
STAGE4_DESELECT_INTERVAL_SECONDS = 0.3  # Interval between clearing taps, in seconds.
STAGE4_PAGE_SWIPE_START_X = 0.75  # Swipe start as an active-display width fraction.
STAGE4_PAGE_SWIPE_END_X = 0.25  # Swipe end as an active-display width fraction.
STAGE4_PAGE_SWIPE_Y = 0.53  # Swipe height as an active-display height fraction.
STAGE4_PAGE_SWIPE_DURATION_MS = 350  # Item-page swipe duration, in milliseconds.
STAGE4_PAGE_SETTLE_SECONDS = 1.0  # Wait after changing item-list pages, in seconds.
STAGE4_SPLIT_WAIT_SECONDS = 20.0  # Wait after "Tách trang bị", in seconds.
REFERENCE_ASPECT_RATIO = 1515 / 858  # Landscape app viewport ratio in the supplied screenshots.
ASPECT_TOLERANCE = 0.05  # Maximum relative viewport-ratio difference accepted.
UI_DUMP_PATH = "/sdcard/chuyen_the_ui.xml"  # Temporary path for accessibility inspection.
COORDINATE_FALLBACK_ENABLED = True  # Use screenshot estimates when the game exposes no accessible label.

# Estimated x/y fractions of the active Android logical display, origin at top left.
BUTTON_COORDINATES = {
    "Stage 1 Map NV 1": (0.14, 0.91),
    "Stage 1 Map NV 2": (0.25, 0.74),
    "Stage 1 Map NV 3": (0.42, 0.62),
    "Stage 1 Map NV 4": (0.54, 0.48),
    "Stage 1 Map NV 5": (0.74, 0.56),
    "Stage 1 Map NV 6": (0.80, 0.37),
    "Stage 1 Map NV 7": (0.71, 0.18),
    "Stage 1 Map Trở lại": (0.065, 0.08),
    "NV 1": (0.61, 0.62),
    "NV 2": (0.75, 0.62),
    "NV 3": (0.90, 0.62),
    "NV thức tỉnh": (0.735, 0.875),
    "Trận hình": (0.91, 0.90),
    "Formation slot 1": (0.12, 0.29),
    "Thay đổi": (0.12, 0.335),
    "Formation card right of Bỏ trống": (0.39, 0.30),
    "Formation Back": (0.04, 0.04),
    "Auto thêm": (0.85, 0.88),
    "Stage 4 slot 1": (0.59, 0.72),
    "Stage 4 slot 2": (0.66, 0.72),
    "Stage 4 slot 3": (0.73, 0.72),
    "Stage 4 slot 4": (0.81, 0.72),
    "Stage 4 slot 5": (0.90, 0.72),
    "Stage 4 item 1": (0.195, 0.31),
    "Stage 4 item 2": (0.40, 0.31),
    "Stage 4 item 3": (0.60, 0.31),
    "Stage 4 item 4": (0.80, 0.31),
    "Stage 4 item 5": (0.195, 0.75),
    "Stage 4 item 6": (0.40, 0.75),
    "Stage 4 item 7": (0.60, 0.75),
    "Stage 4 item 8": (0.80, 0.75),
    "Tách trang bị": (0.64, 0.88),
    "Xác nhận": (0.60, 0.64),
    "Fight": (0.50, 0.49),
    "Đi": (0.735, 0.775),
    "Nhảy qua": (0.92, 0.915),
    "Tiếp tục": (0.85, 0.775),
    "Trở lại": (0.85, 0.10),
}


class AutomationError(RuntimeError):
    """Raised when the emulator or an expected UI control is unavailable."""


def parse_stage4_loc(value):
    swipe_text, separator, item_text = value.partition("=")
    if not separator or "=" in item_text:
        raise AutomationError("Stage 4 location must use SWIPES=ITEM syntax, e.g. '2=3'.")
    try:
        swipes = int(swipe_text.strip())
        item = int(item_text.strip())
    except ValueError as error:
        raise AutomationError(
            "Stage 4 swipe count and item location must be whole numbers."
        ) from error
    if swipes < 0:
        raise AutomationError("Stage 4 swipe count cannot be negative.")
    if item not in range(1, 9):
        raise AutomationError("Stage 4 item location must be from 1 through 8.")
    return swipes, item


def prompt_stage2_formation():
    while True:
        try:
            answer = input("Configure Stage 2 formation? [t/f]: ").strip().lower()
        except EOFError as error:
            raise AutomationError(
                "Could not read the Stage 2 formation answer. Use --default or "
                "provide --stage2-formation."
            ) from error
        if answer in ("t", "true"):
            return True
        if answer in ("f", "false"):
            return False
        print("Enter t or f.")


def prompt_stage4_loc():
    while True:
        try:
            value = input(
                "Stage 4 location (SWIPES=ITEM; blank uses 1=8): "
            ).strip()
        except EOFError as error:
            raise AutomationError(
                "Could not read the Stage 4 location. Use --default or provide "
                "--stage4-loc."
            ) from error
        if not value:
            return STAGE4_DEFAULT_LOC
        try:
            return parse_stage4_loc(value)
        except AutomationError as error:
            print(f"Invalid Stage 4 location: {error}", file=sys.stderr)


def adb(*args):
    try:
        result = subprocess.run(
            [ADB_BIN, "-s", ADB_SERIAL, *args],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as error:
        raise AutomationError(f"Could not run ADB: {error}") from error
    if result.returncode:
        detail = result.stderr.strip() or result.stdout.strip()
        raise AutomationError(
            f"ADB command failed ({result.returncode}): {' '.join(args)}\n{detail}"
        )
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


def pause(seconds, dry_run=False):
    if seconds > 0 and not dry_run:
        time.sleep(seconds)


def display_size():
    output = adb("shell", "dumpsys", "display")
    viewport = None
    for candidate in re.finditer(r"DisplayViewport\{([^}]*)\}", output):
        properties = candidate.group(1)
        if "isActive=true" not in properties and "valid=true" not in properties:
            continue
        match = re.search(
            r"logicalFrame=Rect\(0,\s*0\s*-\s*(\d+),\s*(\d+)\)",
            properties,
        )
        if match is not None:
            width, height = map(int, match.groups())
            if width > 0 and height > 0:
                viewport = width, height
                break
    if viewport is None:
        raise AutomationError("Could not read the active Android display's logical viewport.")
    width, height = viewport
    if width <= height:
        raise AutomationError(
            f"The reference screens are landscape, but the active display is {width}x{height}."
        )
    ratio = width / height
    if abs(ratio - REFERENCE_ASPECT_RATIO) / REFERENCE_ASPECT_RATIO > ASPECT_TOLERANCE:
        raise AutomationError(
            f"The active display is {width}x{height} (ratio {ratio:.3f}), which differs "
            "from the supplied screenshot viewport. Update the coordinate estimates first."
        )
    return width, height


def foreground_package():
    output = adb("shell", "dumpsys", "activity", "activities")
    match = re.search(
        r"(?:topResumedActivity|mResumedActivity)\s*[:=]\s*ActivityRecord\{.*?\s([^\s/]+)/",
        output,
    )
    return match.group(1) if match is not None else None


def accessible_button(label):
    adb("shell", "uiautomator", "dump", UI_DUMP_PATH)
    xml_text = adb("shell", "cat", UI_DUMP_PATH)
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as error:
        raise AutomationError(f"Could not read Android accessibility hierarchy: {error}") from error

    def normalized(value):
        return " ".join(unicodedata.normalize("NFC", value).split()).casefold()

    target = normalized(label)

    def visit(node, ancestors):
        values = (
            normalized(node.attrib.get("text", "")),
            normalized(node.attrib.get("content-desc", "")),
        )
        matches_label = target in values or any(
            value.startswith(f"{target}:") for value in values if target.startswith("nv ")
        )
        if matches_label:
            for candidate in (node, *reversed(ancestors)):
                if (
                    candidate.attrib.get("clickable") == "true"
                    and candidate.attrib.get("enabled") == "true"
                ):
                    bounds = re.fullmatch(
                        r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]",
                        candidate.attrib.get("bounds", ""),
                    )
                    if bounds is None:
                        raise AutomationError(
                            f"Accessible {label!r} control has invalid bounds."
                        )
                    left, top, right, bottom = map(int, bounds.groups())
                    return (left + right) // 2, (top + bottom) // 2
        for child in node:
            point = visit(child, (*ancestors, node))
            if point is not None:
                return point
        return None

    return visit(root, ())


def tap(label, display, dry_run):
    if label not in BUTTON_COORDINATES:
        raise AutomationError(f"No coordinate is configured for {label!r}.")

    if dry_run:
        print(
            f"Would tap {label!r} at active-display fractions "
            f"{BUTTON_COORDINATES[label]}."
        )
        return

    width, height = display
    estimated = (
        round(BUTTON_COORDINATES[label][0] * width),
        round(BUTTON_COORDINATES[label][1] * height),
    )
    package = foreground_package()
    if package != GAME_PACKAGE:
        current = package or "unknown"
        raise AutomationError(
            f"Will not tap {label!r}: expected {GAME_PACKAGE} in the foreground, got {current}."
        )

    point = accessible_button(label)
    if point is None:
        if not COORDINATE_FALLBACK_ENABLED:
            raise AutomationError(
                f"Could not find an accessible {label!r} control and coordinate fallback is disabled."
            )
        point = estimated
        method = "estimated coordinate"
    else:
        method = "accessibility bounds"

    if not (0 <= point[0] < width and 0 <= point[1] < height):
        raise AutomationError(
            f"Refusing to tap {label!r} outside the active display bounds {width}x{height}: "
            f"{point}."
        )

    adb("shell", "input", "tap", str(point[0]), str(point[1]))
    print(f"Sent tap for {label!r} at {point} using {method}.")


def swipe_stage4_page(display, dry_run, page):
    if dry_run:
        print(f"Would swipe left to Stage 4 item page {page}.")
    else:
        package = foreground_package()
        if package != GAME_PACKAGE:
            current = package or "unknown"
            raise AutomationError(
                f"Will not swipe to Stage 4 item page {page}: expected "
                f"{GAME_PACKAGE} in the foreground, got {current}."
            )
        width, height = display
        start_x = round(STAGE4_PAGE_SWIPE_START_X * width)
        end_x = round(STAGE4_PAGE_SWIPE_END_X * width)
        y = round(STAGE4_PAGE_SWIPE_Y * height)
        adb(
            "shell",
            "input",
            "swipe",
            str(start_x),
            str(y),
            str(end_x),
            str(y),
            str(STAGE4_PAGE_SWIPE_DURATION_MS),
        )
        print(f"Sent left swipe to Stage 4 item page {page}.")
    pause(STAGE4_PAGE_SETTLE_SECONDS, dry_run)


def run_stage4(display, dry_run, stage4_loc):
    swipe_count, item = stage4_loc
    print(
        f"Stage 4 selection repeated {STAGE4_ITEM_SELECTION_COUNT} times: "
        f"{swipe_count} left swipe(s), item {item} "
        "(item locations 1-8, left to right then top to bottom)."
    )
    tap("Auto thêm", display, dry_run)
    pause(STAGE_SELECT_WAIT_SECONDS, dry_run)

    for tap_number in range(STAGE4_SLOT_COUNT):
        tap("Stage 4 slot 1", display, dry_run)
        if tap_number < STAGE4_SLOT_COUNT - 1:
            pause(STAGE4_DESELECT_INTERVAL_SECONDS, dry_run)
    pause(STAGE_SELECT_WAIT_SECONDS, dry_run)
    tap("Stage 4 slot 1", display, dry_run)
    pause(STAGE_SELECT_WAIT_SECONDS, dry_run)

    for selection_index in range(STAGE4_ITEM_SELECTION_COUNT):
        for page in range(2, swipe_count + 2):
            swipe_stage4_page(display, dry_run, page)
        tap(f"Stage 4 item {item}", display, dry_run)
        pause(STAGE_SELECT_WAIT_SECONDS, dry_run)
        if selection_index < STAGE4_ITEM_SELECTION_COUNT - 1:
            tap(f"Stage 4 slot {selection_index + 2}", display, dry_run)
            pause(STAGE_SELECT_WAIT_SECONDS, dry_run)

    tap("Tách trang bị", display, dry_run)
    pause(STAGE4_SPLIT_WAIT_SECONDS, dry_run)
    tap("Xác nhận", display, dry_run)


def battle(display, dry_run, stage, number, total):
    print(f"{stage} battle {number}/{total}.")
    tap("Nhảy qua", display, dry_run)
    pause(SKIP_WAIT_SECONDS, dry_run)
    tap("Tiếp tục", display, dry_run)
    pause(CONTINUE_WAIT_SECONDS, dry_run)


def run_automation(
    dry_run=False,
    breakpoint="1",
    stage2_formation=True,
    stage4_loc=STAGE4_DEFAULT_LOC,
):
    if stage4_loc is None:
        stage4_loc = STAGE4_DEFAULT_LOC

    stage_1_start = int(breakpoint) if breakpoint.isdigit() else None
    display = None
    if dry_run:
        print("Dry run: no ADB commands or emulator input will be sent.")
        if stage_1_start is not None:
            print(f"Resume mode: start at stage-1 battle {stage_1_start}.")
        else:
            print(f"Resume mode: start at {breakpoint}.")
        print(
            f"Configured waits: stage select {STAGE_SELECT_WAIT_SECONDS:g}s, "
            f"battle start {BATTLE_START_WAIT_SECONDS:g}s, "
            f"stage-2 formation return {STAGE2_FORMATION_RETURN_WAIT_SECONDS:g}s, "
            f"skip {SKIP_WAIT_SECONDS:g}s, continue {CONTINUE_WAIT_SECONDS:g}s, "
            f"return {RETURN_WAIT_SECONDS:g}s, "
            f"Stage 4 deselect interval {STAGE4_DESELECT_INTERVAL_SECONDS:g}s, "
            f"Stage 4 split wait {STAGE4_SPLIT_WAIT_SECONDS:g}s."
        )
    else:
        connect_device()
        state = adb("get-state")
        if state != "device":
            raise AutomationError(f"ADB device {ADB_SERIAL} is not ready (state: {state}).")
        display = display_size()

    attempted_stages = []
    if stage_1_start is not None:
        attempted_stages.append(
            f"stage-1 battles {stage_1_start}-{STAGE_1_BATTLES}"
        )
        if stage_1_start == 1:
            tap("NV 1", display, dry_run)
            pause(STAGE_SELECT_WAIT_SECONDS, dry_run)
            tap("Stage 1 Map NV 1", display, dry_run)
        else:
            tap(f"Stage 1 Map NV {stage_1_start}", display, dry_run)
        pause(BATTLE_START_WAIT_SECONDS, dry_run)
        for battle_number in range(stage_1_start, STAGE_1_BATTLES + 1):
            battle(display, dry_run, "Stage 1", battle_number, STAGE_1_BATTLES)
            if battle_number < STAGE_1_BATTLES:
                next_level = battle_number + 1
                tap(f"Stage 1 Map NV {next_level}", display, dry_run)
                pause(BATTLE_START_WAIT_SECONDS, dry_run)
            else:
                tap("Stage 1 Map Trở lại", display, dry_run)
                pause(RETURN_WAIT_SECONDS, dry_run)

    if stage_1_start is not None or breakpoint == "stage2":
        attempted_stages.append("1 stage-2 battle")
        tap("NV 2", display, dry_run)
        pause(STAGE_SELECT_WAIT_SECONDS, dry_run)
        if stage2_formation:
            tap("Trận hình", display, dry_run)
            pause(STAGE_SELECT_WAIT_SECONDS, dry_run)
            tap("Formation slot 1", display, dry_run)
            pause(STAGE2_FORMATION_SLOT_WAIT_SECONDS, dry_run)
            tap("Thay đổi", display, dry_run)
            pause(STAGE_SELECT_WAIT_SECONDS, dry_run)
            tap("Formation card right of Bỏ trống", display, dry_run)
            pause(STAGE_SELECT_WAIT_SECONDS, dry_run)
            tap("Formation Back", display, dry_run)
            pause(STAGE2_FORMATION_RETURN_WAIT_SECONDS, dry_run)
        tap("Fight", display, dry_run)
        pause(BATTLE_START_WAIT_SECONDS, dry_run)
        battle(display, dry_run, "Stage 2", 1, 1)
        tap("Trở lại", display, dry_run)
        pause(RETURN_WAIT_SECONDS, dry_run)

    if stage_1_start is not None or breakpoint in ("stage2", "stage3"):
        attempted_stages.append(f"{STAGE_3_RUNS} stage-3 runs")
        for run_number in range(1, STAGE_3_RUNS + 1):
            print(f"Stage 3 run {run_number}/{STAGE_3_RUNS}.")
            tap("NV 3", display, dry_run)
            pause(STAGE_SELECT_WAIT_SECONDS, dry_run)
            tap("NV thức tỉnh", display, dry_run)
            pause(STAGE_SELECT_WAIT_SECONDS, dry_run)
            tap("Đi", display, dry_run)
            pause(BATTLE_START_WAIT_SECONDS, dry_run)
            battle(display, dry_run, "Stage 3", run_number, STAGE_3_RUNS)

    attempted_stages.append("Stage 4 item selection")
    run_stage4(display, dry_run, stage4_loc)

    print(f"Sequence attempted: {', '.join(attempted_stages)}.")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print the planned taps without connecting to ADB",
    )
    parser.add_argument(
        "--breakpoint",
        choices=tuple(str(value) for value in range(1, STAGE_1_BATTLES + 1))
        + ("stage2", "stage3", "stage4"),
        default="1",
        help=(
            "start at stage-1 battle 1-7 (default: 1), stage2/stage3 to skip "
            "earlier stages, or stage4 to run only Stage 4"
        ),
    )
    parser.add_argument(
        "--default",
        action="store_true",
        help=(
            "skip prompts and use Stage 2 formation=true and Stage 4 location "
            f"{STAGE4_DEFAULT_LOC[0]}={STAGE4_DEFAULT_LOC[1]}"
        ),
    )
    parser.add_argument(
        "--stage2-formation",
        action="store_true",
        default=None,
        help="change the Stage 2 formation before tapping Fight",
    )
    parser.add_argument(
        "--stage4-loc",
        "--loc",
        dest="stage4_loc",
        help=(
            "override the Stage 4 selection repeated on four placeholders using SWIPES=ITEM"
        ),
    )
    args = parser.parse_args(argv)
    try:
        if args.default:
            stage2_formation = True
            stage4_loc = (
                parse_stage4_loc(args.stage4_loc)
                if args.stage4_loc is not None
                else STAGE4_DEFAULT_LOC
            )
        else:
            stage2_formation = (
                args.stage2_formation
                if args.stage2_formation is not None
                else prompt_stage2_formation()
            )
            stage4_loc = (
                parse_stage4_loc(args.stage4_loc)
                if args.stage4_loc is not None
                else prompt_stage4_loc()
            )
        return run_automation(
            args.dry_run,
            args.breakpoint,
            stage2_formation,
            stage4_loc,
        )
    except AutomationError as error:
        print(f"Automation failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

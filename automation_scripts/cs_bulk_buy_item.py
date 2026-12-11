#!/usr/bin/env python3
"""Repeat the game's bulk-buy flow for a selected CS shop item."""

import argparse
import re
import subprocess
import sys
import time


# Configuration: edit these values to match the emulator and game screen.
ADB_BIN = "/mnt/c/scrcpy/adb.exe"  # Windows ADB client; set this to your adb.exe path.
ADB_SERIAL = "127.0.0.1:5555"  # Emulator serial; use the port from .env's ADB_PORT.
GAME_PACKAGE = "com.kaiqigu.cjyxyn.kvsdk.offline"  # Package that must remain foreground.
ITEM_COORDINATES = (  # CS item 1-8 centers, row-major; normalized x/y fractions of the active display.
    (0.187, 0.288),
    (0.378, 0.288),
    (0.569, 0.288),
    (0.758, 0.288),
    (0.187, 0.692),
    (0.378, 0.692),
    (0.569, 0.692),
    (0.758, 0.692),
)
WHOLESALE_COORDINATE = (0.475, 0.709)  # Center of "Mua sỉ", normalized x/y active-display fractions.
PLUS_10_COORDINATE = (0.680, 0.565)  # Center of "+10" in the purchase dialog, normalized active-display fractions.
PLUS_99_COORDINATE = (0.634, 0.733)  # Center of "+99", normalized x/y active-display fractions.
BUY_COORDINATE = (0.475, 0.734)  # Center of "mua", normalized x/y active-display fractions.
PAGE_SWIPE_START_X = 0.75  # Horizontal start position for a page swipe, as a display-width fraction.
PAGE_SWIPE_END_X = 0.25  # Horizontal end position for a page swipe, as a display-width fraction.
PAGE_SWIPE_Y = 0.528  # Swipe height through the gap between item rows, as a display-height fraction.
PAGE_SWIPE_DURATION_MS = 350  # Page swipe duration, in milliseconds.
ACTION_WAIT_SECONDS = 0.8  # Short pause after opening each dialog, in seconds.
PLUS_10_INTERVAL_SECONDS = 0.002  # Delay between consecutive "+10" taps, in seconds.
PAGE_SETTLE_SECONDS = 1.0  # Pause after changing pages, in seconds.
BUY_SETTLE_SECONDS = 10.0  # Estimated time for a purchase to finish, in seconds.
DEFAULT_LOOPS = 100  # Maximum bulk-buy cycles when --loops is omitted.


class AutomationError(RuntimeError):
    """Raised when an expected emulator or foreground app is unavailable."""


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


def display_size():
    output = adb("shell", "dumpsys", "display")
    match = re.search(
        r"DisplayViewport\{[^}]*isActive=true[^}]*logicalFrame=Rect\(0,\s*0\s*-\s*(\d+),\s*(\d+)\)",
        output,
    )
    if match is None:
        raise AutomationError("Could not read the active Android display's logical viewport.")
    width, height = map(int, match.groups())
    if width <= height:
        raise AutomationError(
            f"The game screenshots are landscape, but the active Android display is {width}x{height}."
        )
    return width, height


def foreground_package():
    output = adb("shell", "dumpsys", "activity", "activities")
    match = re.search(
        r"(?:topResumedActivity|mResumedActivity)=ActivityRecord\{.*?\s([^\s/]+)/",
        output,
    )
    return match.group(1) if match is not None else None


def tap(point, display, label):
    package = foreground_package()
    if package != GAME_PACKAGE:
        current = package or "unknown"
        raise AutomationError(
            f"Will not tap {label}: expected {GAME_PACKAGE} in the foreground, got {current}."
        )
    width, height = display
    x = round(point[0] * width)
    y = round(point[1] * height)
    adb("shell", "input", "tap", str(x), str(y))
    print(f"Sent tap for {label} at ({x}, {y}).")


def parse_items(item, items_argument):
    if items_argument is None:
        return [item if item is not None else 1]

    if ":" in items_argument:
        fields = items_argument.split(":")
        if len(fields) not in (2, 3):
            raise AutomationError("Item range must use start:stop[:step] syntax.")
        try:
            parts = [int(field) if field else None for field in fields]
        except ValueError as error:
            raise AutomationError(f"Invalid item range {items_argument!r}: {error}") from error
        start = parts[0]
        stop = parts[1]
        step = parts[2] if len(parts) == 3 and parts[2] is not None else 1
        if step == 0:
            raise AutomationError("Item range step cannot be zero.")
        if start is None:
            start = 8 if step < 0 else 1
        if stop is None:
            stop = 1 if step < 0 else 8
        if not 1 <= start <= 8 or not 1 <= stop <= 8:
            raise AutomationError("Item range endpoints must be from 1 through 8.")
        selection = list(range(start, stop + (1 if step > 0 else -1), step))
        if not selection:
            raise AutomationError(
                f"Item range {items_argument!r} selects no items; check its direction and step."
            )
        return selection

    try:
        selection = [int(value.strip()) for value in items_argument.split(",")]
    except ValueError as error:
        raise AutomationError(
            "Items must be comma-separated item numbers or an inclusive range such as 1:8."
        ) from error
    if not selection or any(not 1 <= value <= 8 for value in selection):
        raise AutomationError("Every selected item number must be from 1 through 8.")
    if len(set(selection)) != len(selection):
        raise AutomationError("Explicit item lists must not contain duplicates.")
    return selection


def parse_page_selections(value):
    selections = {}
    for entry in value.split(";"):
        page_text, separator, items_text = entry.strip().partition("=")
        if not separator:
            raise AutomationError(
                "Each page entry must use PAGE=ITEMS syntax, e.g. 1=1,3;2=2:4;3=1:8;4=8."
            )
        try:
            page = int(page_text.strip())
        except ValueError as error:
            raise AutomationError(f"Invalid page number in {entry!r}.") from error
        if page not in range(1, 5):
            raise AutomationError(f"Page number must be from 1 through 4, got {page}.")
        if page in selections:
            raise AutomationError(f"Page {page} is specified more than once.")
        selections[page] = parse_items(None, items_text.strip()) if items_text.strip() else []

    missing_pages = sorted(set(range(1, 5)) - selections.keys())
    if missing_pages:
        raise AutomationError(
            "Specify all four pages with --pages; missing: "
            + ", ".join(map(str, missing_pages))
            + ". Use an empty value (e.g. 2=) for a page with no selected items."
        )
    return [selections[page] for page in range(1, 5)]


def buy_items(
    items,
    display,
    iteration,
    loops,
    page,
    reverse=False,
    plus10=None,
):
    selected_items = reversed(items) if reverse else items
    for item in selected_items:
        print(f"Cycle {iteration}/{loops}: page {page}, buying item {item}/8.")
        tap(ITEM_COORDINATES[item - 1], display, f"page {page} item {item}")
        pause(ACTION_WAIT_SECONDS)
        tap(WHOLESALE_COORDINATE, display, '"Mua sỉ"')
        pause(ACTION_WAIT_SECONDS)
        if plus10 is not None:
            for click_number in range(1, plus10 + 1):
                tap(
                    PLUS_10_COORDINATE,
                    display,
                    f'page {page} "+10" ({click_number}/{plus10})',
                )
                if click_number < plus10:
                    pause(PLUS_10_INTERVAL_SECONDS)
            pause(ACTION_WAIT_SECONDS)
        else:
            tap(PLUS_99_COORDINATE, display, '"+99"')
            pause(ACTION_WAIT_SECONDS)
        tap(BUY_COORDINATE, display, '"mua"')
        pause(BUY_SETTLE_SECONDS)
        print(
            f"Cycle {iteration}/{loops}: page {page} item {item} taps sent; "
            "the game does not expose purchase success for verification."
        )


def change_page(direction, display, page):
    package = foreground_package()
    if package != GAME_PACKAGE:
        current = package or "unknown"
        raise AutomationError(
            f"Will not swipe {direction} to page {page}: expected "
            f"{GAME_PACKAGE} in the foreground, got {current}."
        )
    width, height = display
    if direction == "forward":
        start_x, end_x = PAGE_SWIPE_START_X, PAGE_SWIPE_END_X
    elif direction == "backward":
        start_x, end_x = PAGE_SWIPE_END_X, PAGE_SWIPE_START_X
    else:
        raise AutomationError(f"Unknown page direction: {direction}.")
    start_y = end_y = round(PAGE_SWIPE_Y * height)
    start_x = round(start_x * width)
    end_x = round(end_x * width)
    adb(
        "shell",
        "input",
        "swipe",
        str(start_x),
        str(start_y),
        str(end_x),
        str(end_y),
        str(PAGE_SWIPE_DURATION_MS),
    )
    print(f"Sent {direction} page swipe to page {page}.")
    pause(PAGE_SETTLE_SECONDS)


def run_automation(
    items, loops, dry_run=False, page_selections=None, plus10=None
):
    quantity_step = (
        f"{plus10} tap(s) on +10"
        if plus10 is not None
        else "one tap on +99"
    )
    if dry_run:
        if page_selections is not None:
            page_plan = "; ".join(
                f"page {page}: {', '.join(map(str, selected)) or 'no items'}"
                for page, selected in enumerate(page_selections, start=1)
            )
            print(
                f"Dry run: up to {loops} cycle(s), starting on page 1. "
                "Each cycle buys forward on pages 1→2→3→4 in item order, then "
                "backward on pages 4→3→2→1 in reverse item order."
            )
            print(f"Page selections: {page_plan}")
            print(
                "Each page's selected items are bought twice per cycle "
                "(once in each direction)."
            )
            print(f"Quantity selection: {quantity_step} per item, then tap mua.")
            print(
                f"Estimated waits: {ACTION_WAIT_SECONDS:g}s between dialog steps, "
                f"{PAGE_SETTLE_SECONDS:g}s after page changes, "
                f"{BUY_SETTLE_SECONDS:g}s after each mua tap."
            )
            if plus10 is not None and plus10 > 1:
                print(f"Interval between +10 taps: {PLUS_10_INTERVAL_SECONDS:g}s.")
            return 0
        print(
            f"Dry run: item(s) {', '.join(map(str, items))}/8, up to {loops} "
            "bulk-buy cycle(s); each cycle processes every selected item in order "
            f"with taps for item, Mua sỉ, {quantity_step}, and mua."
        )
        print(
            f"Estimated waits: {ACTION_WAIT_SECONDS:g}s between dialog steps, "
            f"{BUY_SETTLE_SECONDS:g}s after each mua tap."
        )
        if plus10 is not None and plus10 > 1:
            print(f"Interval between +10 taps: {PLUS_10_INTERVAL_SECONDS:g}s.")
        return 0

    connect_device()
    state = adb("get-state")
    if state != "device":
        raise AutomationError(f"ADB device {ADB_SERIAL} is not ready (state: {state}).")
    display = display_size()

    for iteration in range(1, loops + 1):
        if page_selections is not None:
            print(
                f"Cycle {iteration}/{loops}: starting page round trip; "
                "the emulator must be on page 1."
            )
            for page, selected_items in enumerate(page_selections, start=1):
                if page > 1:
                    change_page("forward", display, page)
                buy_items(
                    selected_items,
                    display,
                    iteration,
                    loops,
                    page,
                    plus10=plus10,
                )

            for page in range(4, 0, -1):
                buy_items(
                    page_selections[page - 1],
                    display,
                    iteration,
                    loops,
                    page,
                    reverse=True,
                    plus10=plus10,
                )
                if page > 1:
                    change_page("backward", display, page - 1)
            continue

        for item in items:
            print(f"Cycle {iteration}/{loops}: buying item {item}/8.")
            tap(ITEM_COORDINATES[item - 1], display, f"item {item}")
            pause(ACTION_WAIT_SECONDS)
            tap(WHOLESALE_COORDINATE, display, '"Mua sỉ"')
            pause(ACTION_WAIT_SECONDS)
            if plus10 is not None:
                for click_number in range(1, plus10 + 1):
                    tap(
                        PLUS_10_COORDINATE,
                        display,
                        f'"+10" ({click_number}/{plus10})',
                    )
                    if click_number < plus10:
                        pause(PLUS_10_INTERVAL_SECONDS)
                pause(ACTION_WAIT_SECONDS)
            else:
                tap(PLUS_99_COORDINATE, display, '"+99"')
                pause(ACTION_WAIT_SECONDS)
            tap(BUY_COORDINATE, display, '"mua"')
            pause(BUY_SETTLE_SECONDS)
            print(
                f"Cycle {iteration}/{loops}: item {item} taps sent; the game "
                "does not expose purchase success for verification."
            )

    print(f"Completed {loops} bulk-buy cycle(s).")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    item_group = parser.add_mutually_exclusive_group()
    item_group.add_argument(
        "--item",
        type=int,
        choices=range(1, 9),
        metavar="1-8",
        help="one shop item number, left-to-right then top-to-bottom (default: 1)",
    )
    item_group.add_argument(
        "--items",
        help=(
            "multiple shop items: comma-separated IDs (e.g. 1,4,8) or an inclusive "
            "item range (e.g. 1:8; reverse with ::-1 or 8:1:-1)"
        ),
    )
    item_group.add_argument(
        "--pages",
        help=(
            "item selections for all four pages as PAGE=ITEMS entries separated by semicolons "
            "(e.g. '1=1,3;2=2:4;3=1:8;4=8:1:-1'); use PAGE= for no items"
        ),
    )
    parser.add_argument(
        "--loops",
        type=int,
        default=DEFAULT_LOOPS,
        help=f"maximum bulk-buy cycles (default: {DEFAULT_LOOPS})",
    )
    parser.add_argument(
        "--plus10",
        type=int,
        default=None,
        metavar="COUNT",
        help="tap +10 COUNT times instead of tapping +99 once; COUNT must be positive",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print the selected item(s) and planned cycle without connecting to ADB",
    )
    args = parser.parse_args(argv)
    if args.loops < 1:
        parser.error("--loops must be at least 1")
    if args.plus10 is not None and args.plus10 < 1:
        parser.error("--plus10 must be at least 1")

    try:
        page_selections = (
            parse_page_selections(args.pages) if args.pages is not None else None
        )
        items = parse_items(args.item, args.items)
        return run_automation(
            items,
            args.loops,
            args.dry_run,
            page_selections,
            args.plus10,
        )
    except AutomationError as error:
        print(f"Automation failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

# Emulator automation scripts

## Generate scripts with GitHub Copilot

Use the repository Copilot skill as `/cas <instructions provided>` to create an automation script from a task description. For example:

```text
/cas Open the emulator settings, toggle Wi-Fi off, and return to the game.
```

The skill creates scripts under `automation_scripts/`, follows the configuration and documentation conventions below, and validates with dry-run or mocked checks where possible.

## Daily reward date cycle

`daily_reward.py` advances (or reverses) the Android emulator date, returns to the game, and attempts to tap the configured reward button. One loop is **one date change followed by one reward-button tap**. It repeats up to 100 loops by default.

The script uses ADB and Android's Date & time screen. It selects the exact target date in the calendar and confirms with **OK**. On the game screen, it first searches the accessibility hierarchy for the configured button label. If the game does not expose its label and coordinate fallback is enabled, it taps the configured landscape coordinates. The date change affects the entire emulator, not just the game.

### Configure

Open [`daily_reward.py`](./daily_reward.py) and review the configuration block at the top:

- `ADB_BIN` and `ADB_SERIAL`: Windows ADB executable and emulator serial. Scripts default to `/mnt/c/scrcpy/adb.exe` and `127.0.0.1:5555`, matching `chuyen_the.py`; live runs call `adb connect` before checking device state.
- `GAME_PACKAGE` and `GAME_ACTIVITY`: installed game's package and launcher activity. The script starts this activity explicitly and verifies the game is foreground before tapping.
- `DATE_DAY_OFFSET`: non-zero offset from the date at script start. With `1`, loop targets alternate between start date +1 day and start date -1 day; with `-1`, the order is reversed. Targets do not accumulate.
- `APP_SWITCH_TAPS_TO_SETTINGS`, `APP_SWITCH_TAPS_TO_GAME`, `APP_SWITCH_TAP_INTERVAL_SECONDS`, and `APP_SWITCH_SETTLE_SECONDS`: configure app-switch presses and waits. The interval between presses and settle wait are both `0.3` seconds by default to speed up switching.
- `DATE_SETTINGS_ROW_TIMEOUT_SECONDS` and `DATE_SETTINGS_ROW_POLL_INTERVAL_SECONDS`: maximum time to wait for the Date row to appear after opening settings, and how often to check. The script proceeds as soon as the row is available.
- `DATE_UPDATE_TIMEOUT_SECONDS` and `DATE_UPDATE_POLL_INTERVAL_SECONDS`: maximum time to wait for Android to apply the confirmed calendar date and how often to check it. If the date still differs after the timeout, the script stops with the expected and observed dates.
- `REWARD_BUTTON_TEXT`: exact button label to find in the Android accessibility hierarchy.
- `REWARD_BUTTON_COORDINATE_FALLBACK`: whether to use the configured coordinate when the game does not expose its label to accessibility.
- `REWARD_BUTTON_X` and `REWARD_BUTTON_Y`: estimated coordinates of the lower-row **"Đã nhận"** status beside **"Ưu đãi ngày vip"**, in Android landscape display pixels. Adjust these if the display size/orientation or game layout differs.
- `REWARD_CLICK_SETTLE_SECONDS`: pause after a tap so the game can react before the next date cycle.
- `DRY_RUN`: set `True` to preview without changing the emulator or tapping the game.

Automatic date and time must be turned off in Android Settings. The script checks this and stops with an explanation if it is enabled.

**Button wording:** in the supplied screenshot, **"Nhận"** is the claim action and **"Đã nhận"** means the reward was already collected. `REWARD_BUTTON_TEXT` defaults to the exact label requested, **"Đã nhận"**; change it to **"Nhận"** if you intend to target an unclaimed reward. The game did not expose its in-game labels in the accessibility hierarchy during inspection, so the default coordinate fallback may be used. A coordinate tap cannot verify that the reward button is currently visible or that the game accepted the tap.

### Run

From the project root in WSL:

```bash
python3 automation_scripts/daily_reward.py --dry-run --loops 100
python3 automation_scripts/daily_reward.py
python3 automation_scripts/daily_reward.py --loops 5
```

`--loops` sets the maximum number of date-and-reward cycles; it defaults to `100` and must be at least `1`. Each cycle updates the date once, returns to the game, and attempts one button tap before beginning the next cycle. Dates alternate around the device date captured at startup (for example, starting at June 10: June 11, June 9, June 11, June 9). When accessibility text is available, the script clicks the matching enabled button. If it is unavailable and coordinate fallback is disabled, the script stops before starting another cycle. The emulator must be running and connected to ADB.

The script does not use a fixed date-picker coordinate: it reads the calendar accessibility labels, navigates month-by-month if necessary, selects the requested date, and presses **OK**. It polls the device date until the change is applied or `DATE_UPDATE_TIMEOUT_SECONDS` elapses, avoiding a false failure from an immediate stale date read. The game reward tap is a fixed screenshot-based estimate; verify and tune its coordinates before relying on it.

## Bulk-buy a shop item

`bulk_buy_item.py` repeats one shop purchase flow for a selected item. Item numbers follow the first screenshot, left-to-right then top-to-bottom: `1`–`4` are the top row and `5`–`8` are the bottom row. One loop taps the selected item, taps **Mua sỉ**, selects a quantity, taps **mua**, and waits for the purchase screen to settle before the next loop. The script does not switch apps or change Android settings.

### Configure

Review the configuration block at the top of [`bulk_buy_item.py`](./bulk_buy_item.py):

- `ADB_BIN`, `ADB_SERIAL`, and `GAME_PACKAGE`: Windows ADB executable, emulator serial, and package that must be foreground before each tap. Live runs call `adb connect` at startup, matching `chuyen_the.py`.
- `ITEM_COORDINATES`, `WHOLESALE_COORDINATE`, `PLUS_10_COORDINATE`, `PLUS_99_COORDINATE`, and `BUY_COORDINATE`: tap locations as fractions of the active logical display, from `0.0` to `1.0`, including the Android navigation area. `PLUS_10_COORDINATE` targets the right-hand **+10** control in the purchase dialog; tune it if the game layout or display dimensions differ.
- `ACTION_WAIT_SECONDS`: pause after opening each dialog, in seconds.
- `PLUS_10_INTERVAL_SECONDS`: delay between consecutive **+10** taps; defaults to `0.1` seconds. The regular action wait still applies after the final quantity tap before **mua**.
- `BUY_SETTLE_SECONDS`: estimated wait after **mua**, in seconds; increase it if the game has not finished before the next cycle.
- `DEFAULT_LOOPS`: maximum cycles when `--loops` is omitted.

### Run

From the project root in WSL:

```bash
python3 automation_scripts/bulk_buy_item.py --dry-run --item 1 --loops 1
python3 automation_scripts/bulk_buy_item.py --dry-run --item 1 --plus10 5 --loops 1
python3 automation_scripts/bulk_buy_item.py --item 1 --loops 1
python3 automation_scripts/bulk_buy_item.py --item 8 --loops 5
python3 automation_scripts/bulk_buy_item.py --item 1 --plus10 5 --loops 1
```

`--item` accepts `1` through `8` and defaults to `1`. Alternatively, `--items` accepts a comma-separated list of item numbers or an inclusive item-number range. Range endpoints use the visible item numbers (`1`–`8`), not zero-based array positions: `--items 1:8` selects all items, `--items 1:8:2` selects 1, 3, 5, and 7, and `--items 8:1:-1` selects items in reverse order. Omitted endpoints use the appropriate first or last item, so `--items ::-1` also selects all eight in reverse. `--item` and `--items` cannot be used together. By default, each item uses one **+99** tap. Supplying `--plus10 N` replaces that tap with exactly `N` **+10** taps before **mua**, with `0.1` seconds between consecutive **+10** taps; `N` must be positive. The normal action wait remains after the final quantity tap before **mua**. Each loop processes all selected items in order, one purchase attempt per item. `--loops` must be positive and defaults to `100`. Set a small loop count first and confirm the estimated coordinates and in-game result before increasing it. The script checks that the configured game package is foreground before each tap and aborts if it is not. It reports taps sent, not whether the game accepted or completed a purchase; verify the UI and available in-game currency yourself. The emulator must be running, connected to ADB, and in landscape orientation on the shop screen.

## Bulk-buy a CS shop item

`cs_bulk_buy_item.py` uses the same purchase flow and ADB/foreground checks as `bulk_buy_item.py`; it has CS-specific item tap locations plus optional navigation across the four CS pages. Item numbers follow [`assets/cs-item-buy/01_8_items.png`](../assets/cs-item-buy/01_8_items.png), left-to-right then top-to-bottom. Page navigation uses horizontal swipes through the gap between item rows. The direction was checked on the current game: swipe left to advance and swipe right to go back.
Live runs use the same Windows ADB executable, BlueStacks endpoint, and startup `adb connect` sequence as `chuyen_the.py`.

Run it the same way for one page, or use `--pages` to define a selection per page:

```bash
python3 automation_scripts/cs_bulk_buy_item.py --dry-run --item 1 --plus10 5 --loops 1
python3 automation_scripts/cs_bulk_buy_item.py --item 1 --loops 1
python3 automation_scripts/cs_bulk_buy_item.py --item 8 --loops 5
python3 automation_scripts/cs_bulk_buy_item.py --items 1:8 --loops 1
python3 automation_scripts/cs_bulk_buy_item.py --items 1,4,8 --loops 2
python3 automation_scripts/cs_bulk_buy_item.py --items ::-1 --loops 1
python3 automation_scripts/cs_bulk_buy_item.py --dry-run --pages '1=1,3;2=2:4;3=1:8;4=8:1:-1' --loops 1
python3 automation_scripts/cs_bulk_buy_item.py --dry-run --pages '1=1;2=;3=;4=' --plus10 5 --loops 1
```

`--pages` takes all four page entries, separated by semicolons. Each entry is `PAGE=ITEMS`; the page number is `1`–`4`, and `ITEMS` uses the same comma-separated IDs or inclusive item-number ranges described above. For example, `1=1,3;2=2:4;3=1:8;4=8:1:-1` selects items 1 and 3 on page 1, items 2–4 on page 2, all items on page 3, and items 8 down to 1 on page 4. Use `PAGE=` for a page with no selected items. `--pages` cannot be combined with `--item` or `--items`.

The emulator must start on page 1. One `--pages` loop buys each page's selection while moving forward through pages 1→2→3→4 in item order, then buys each selection again while moving backward through pages 4→3→2→1 in reverse item order. Thus every selected page item is attempted twice per loop; page 2 and 3 selections are revisited, and page 4 and 1 selections are bought in both directions. Each attempt follows the same item → **Mua sỉ** → quantity selection → **mua** flow. Quantity selection defaults to one **+99** tap; supplying `--plus10 N` replaces it with **+10** tapped `N` times, with `0.1` seconds between consecutive taps and the regular action wait after the final tap. After a round trip, the emulator is back on page 1. `--loops` defaults to `100`, so use a small count and review the dry run carefully before executing. The game does not expose a page index or purchase-success signal to accessibility; page swipes and purchase taps are sent but the resulting page and purchase are not independently verified. The **+10** coordinate is estimated from the supplied screenshot and has not been verified with a live tap. Tune `ITEM_COORDINATES`, `PLUS_10_COORDINATE`, `PAGE_SWIPE_START_X`, `PAGE_SWIPE_END_X`, `PAGE_SWIPE_Y`, and `PAGE_SWIPE_DURATION_MS` if the display or game layout differs.

## Run the Chuyển thế stages

`chuyen_the.py` starts from the three-stage Chuyển thế screen: tap the NV 1 stage card to open the seven-level Stage 1 map, then tap the map's NV 1 node to enter the first battle. The script then skips/continues through seven battles. After each of the first six battles it returns to the map and taps the next unlocked node (NV 2 through NV 7). After battle seven it taps **Trở lại** to return to the three-stage Chuyển thế screen; it selects NV 2 and taps **Fight** for one battle, returns again, then for each of three Stage 3 runs selects NV 3, opens **NV thức tỉnh**, and taps **Đi** before skipping/continuing. Stage 4 runs automatically after Stage 3 and defaults to `--stage4-loc '1=8'`.

### Configure and run

Review the configuration block at the top of [`chuyen_the.py`](./chuyen_the.py):

- `ADB_BIN`, `ADB_SERIAL`, and `GAME_PACKAGE`: Windows ADB executable, BlueStacks endpoint, and the package that must be foreground before every live tap. The default executable is `/mnt/c/scrcpy/adb.exe` and endpoint is `127.0.0.1:5555`; update `ADB_BIN` if `adb.exe` is elsewhere. The script connects to BlueStacks at startup.
- `STAGE_1_BATTLES` and `STAGE_3_RUNS`: the number of stage-1 battles and stage-3 runs.
- `--breakpoint`: `1`–`7` starts at that stage-1 battle (`1` is the default); `stage2` skips stage 1 and runs stages 2–4; `stage3` skips stages 1–2 and runs stages 3–4; `stage4` runs only Stage 4. For numeric breakpoints `2`–`7`, start on the map with that NV node unlocked. For `stage2` and `stage3`, start on the three-stage Chuyển thế screen. For `stage4`, start on the screen with **Auto thêm**.
- `--default`: skip interactive prompts, enable the Stage 2 formation option, and use Stage 4 location `1=8`. Explicit `--stage4-loc` overrides that location.
- `--stage2-formation`: explicitly enables the Stage 2 formation change. Without `--default`, this answers the formation prompt; if omitted, the script prompts for `t` or `f`. The flow selects the top-left slot in the 3×3 formation grid, waits 500 ms, taps **Thay đổi**, selects the card beside **Bỏ trống**, returns with the green button, waits 8 seconds, then continues with **Fight**. The slot and **Thay đổi** fallback coordinates are screenshot estimates and have not been verified live.
- `--stage4-loc` (`--loc` alias): overrides the default Stage 4 location, selecting the same item on each of the first four placeholders. Supply one `SWIPES=ITEM` value; for example, `'2=3'` means swipe left twice, then select item 3 each time. The default is `'1=8'` (swipe left once, then select item 8). Without `--default` or an explicit location, the script prompts; an empty response uses `1=8`. Use swipe count `0` for the first page. Item locations `1`–`8` are left-to-right, top-to-bottom.
- `STAGE_SELECT_WAIT_SECONDS`: pause after selecting a stage card, in seconds.
- `STAGE2_FORMATION_SLOT_WAIT_SECONDS`: pause after selecting the top-left formation slot; defaults to `0.5` seconds.
- `STAGE2_FORMATION_RETURN_WAIT_SECONDS`: pause after returning from the Stage 2 formation screen; defaults to `8` seconds.
- `STAGE4_DEFAULT_LOC`: default swipe count and item location used after Stage 3; defaults to one swipe and item 8.
- `STAGE4_SLOT_COUNT`, `STAGE4_ITEM_SELECTION_COUNT`, `STAGE4_DESELECT_INTERVAL_SECONDS`, `STAGE4_PAGE_*`, and `STAGE4_SPLIT_WAIT_SECONDS`: configure the five initial slot-clearing taps, four item selections, page swipes and settle time, and the 15-second wait after **Tách trang bị**.
- `BATTLE_START_WAIT_SECONDS`: pause after tapping a stage-1 map node, **Fight**, or **Đi**; currently set to `20` seconds.
- `SKIP_WAIT_SECONDS`, `CONTINUE_WAIT_SECONDS`, and `RETURN_WAIT_SECONDS`: pauses after **Nhảy qua**, **Tiếp tục**, and **Trở lại**.
- `BUTTON_COORDINATES`: screenshot-estimated button centers as fractions of the active Android logical display, origin at its top-left. **NV 1**, **NV 2**, and **NV 3** are stage cards; **Stage 1 Map NV 1–NV 7** are the map nodes that enter battles. The script selects the next unlocked map node after each continue. **NV thức tỉnh** opens the Stage 3 dialog. The Stage 2 formation top-left slot and **Thay đổi** button use estimates from `02_tran_hinh.png`; Stage 4 item slots, the eight list items, **Auto thêm**, **Tách trang bị**, and **Xác nhận** also use estimated coordinates from the supplied references. The script reads the logical viewport from either legacy `isActive` or current `valid` Android `DisplayViewport` output and fails if it is portrait or differs significantly from the reference landscape aspect ratio.
- `COORDINATE_FALLBACK_ENABLED`: whether to use the screenshot estimate if the game does not expose an accessible clickable label.

Run a preview first, then execute from the stage screen:

```bash
python3 automation_scripts/chuyen_the.py --default --dry-run
python3 automation_scripts/chuyen_the.py --default
python3 automation_scripts/chuyen_the.py --dry-run
python3 automation_scripts/chuyen_the.py
python3 automation_scripts/chuyen_the.py --breakpoint 4 --dry-run
python3 automation_scripts/chuyen_the.py --breakpoint 4
python3 automation_scripts/chuyen_the.py --breakpoint stage2 --dry-run
python3 automation_scripts/chuyen_the.py --breakpoint stage2
python3 automation_scripts/chuyen_the.py --breakpoint stage2 --default --dry-run
python3 automation_scripts/chuyen_the.py --breakpoint stage2 --default
python3 automation_scripts/chuyen_the.py --breakpoint stage3 --dry-run
python3 automation_scripts/chuyen_the.py --breakpoint stage3
python3 automation_scripts/chuyen_the.py --breakpoint stage4 --default --dry-run
python3 automation_scripts/chuyen_the.py --stage4-loc '2=3' --default --dry-run
python3 automation_scripts/chuyen_the.py --stage4-loc '2=3' --default
python3 automation_scripts/chuyen_the.py --breakpoint stage4 --stage4-loc '2=3' --default
```

The script sends one finite sequence; it has no campaign-repeat option. Without `--default`, it prompts for the Stage 2 formation choice (`t`/`f`) and Stage 4 location when those values are not provided explicitly; a blank location uses `1=8`. With `--default`, it skips prompts, enables Stage 2 formation, and uses `1=8`. With the default `--breakpoint 1`, start at the three-stage screen with NV 1 unlocked; the script taps the NV 1 card to open the Stage 1 map, then taps the map's NV 1 node to start the first battle. Breakpoints `2`–`7` resume at the corresponding unlocked NV map node and run the remaining stage-1 battles before stages 2–4; start on the map for these breakpoints. Use `--breakpoint stage2` from the three-stage screen when stage 1 is complete, or `--breakpoint stage3` from that screen when stages 1 and 2 are complete. Stage 4 always follows Stage 3 and defaults to `1=8`; `--stage4-loc SWIPES=ITEM` overrides this selection, and `--breakpoint stage4` starts directly at the Stage 4 screen using the same default unless overridden. After battle seven, the script taps the map's top-left **Trở lại**. Stage 2 taps **Fight** for one battle by default. The `--default` option enables the formation change; otherwise, answer `t` or `f` when prompted. The flow selects the top-left slot in the 3×3 grid, waits 500 ms, and taps **Thay đổi**. It then chooses the card immediately right of **Bỏ trống**, returns with the green back button, waits 8 seconds, and taps **Fight**. For every Stage 3 run, the script selects NV 3, taps **NV thức tỉnh** to open the dialog, then taps **Đi**. Stage 4 opens **Auto thêm**, taps the first slot five times at 1-second intervals to clear the preselected items, then opens the first placeholder. It assumes the picker opens on page 1, swipes left the configured number of times, taps the item numbered 1–8 in row-major order, and waits for the picker to return to the **04_after_select** screen. It repeats the same selection for placeholders 2–4, then taps **Tách trang bị**, waits 15 seconds, and taps **Xác nhận**. These Stage 4 interactions and coordinates are estimated from the supplied references and have not been verified live; review the dry run carefully because **Xác nhận** changes game state. The live script checks that the game package is foreground before each tap or swipe and tries Android accessibility bounds before falling back to screenshot coordinates. ADB input being sent does not prove that the game accepted the action or completed a stage; verify the result on screen.

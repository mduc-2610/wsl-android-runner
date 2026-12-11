---
name: cas
description: Create or update reusable emulator automation scripts from the user's instructions, following this repository's conventions.
---

# Create an automation script

Invoke this skill with `/cas <instructions provided>`. Treat the text after `/cas` as the task specification and implement the requested automation in the repository; do not return only a plan.

## Workflow

1. Inspect `automation_scripts/`, its README, and relevant project tools/configuration before choosing an approach. Reuse existing helpers and conventions where practical.
2. Resolve important behavioral ambiguity before implementing, especially loop boundaries, date direction, target button text, coordinate fallback, or whether the automation should repeat indefinitely.
3. Create a descriptively named script inside `automation_scripts/`. Do not overwrite or repurpose an existing script unless the user asks.
4. Update `automation_scripts/README.md` with setup, configuration, run commands, loop semantics, and any actions that change emulator or application state.
5. Validate syntax and the requested behavior with the smallest safe checks. Prefer dry runs and mocked device input; do not run a full live automation loop merely to test it.
6. Summarize the created or changed files, how to run the script, and any important assumptions or unverified live behavior.

## Repository conventions

- Put user-editable settings together near the top of each script, after imports. Add a short inline comment to every setting describing its purpose and expected units.
- Use the project's existing language and dependencies when practical. If the prompt does not specify a language and the repository has no contrary pattern, use Python 3 and the standard library.
- Make operational choices explicit and configurable: device/connection identifier, target app or activity, action text or coordinates, delays, and date offsets as applicable.
- For repeated work, expose a positive `--loops` argument with a default of `100`. Define one loop clearly in documentation. Use a finite loop unless the user explicitly requests continuous execution.
- Capture a baseline date/time once when the requested behavior is relative to the starting date. Avoid cumulative date drift when the prompt calls for alternating around that baseline.
- Prefer accessibility text or stable selectors over guessed screen coordinates. If a coordinate fallback is needed, make it configurable, explain the coordinate system and estimate, and check that the expected app is foreground before tapping. Derive coordinates from the Android screen content, not an emulator window screenshot as a whole: exclude desktop window chrome, borders, and any system bars that are outside the app's touch area. Define the origin, active viewport dimensions, orientation, and whether system insets are included; use the same coordinate space for estimates, bounds checks, and ADB taps.
- Determine the active logical display dimensions and orientation at runtime rather than assuming `wm size` is the current rotated input space. Map against the app's visible viewport consistently; do not blindly swap dimensions or scale a cropped game viewport against the full display. If resolution, orientation, display insets, or responsive layout can differ, calculate or validate the mapping for the current display and fail clearly when it cannot be determined.
- Add short configurable waits where the UI needs time to respond. Prefer condition checks or short waits over long fixed sleeps when they are reliable.
- Report actionable errors instead of silently continuing when a device, selector, activity, or required setting is unavailable. Distinguish an input event being sent from the application actually accepting an action.
- Keep code changes scoped to the requested automation. Avoid adding dependencies unless existing tools cannot satisfy the requirement.

## Validation and side effects

- Exercise argument parsing, syntax, dry-run output, and core logic with mocks where feasible. For coordinate-based actions, compare the estimate with a current emulator screenshot at the active display size and validate the computed tap coordinates against the intended app viewport. A tap being sent is not proof that the intended control was hit; verify the resulting UI state when safe.
- Do not change emulator dates, install apps, or send potentially consequential live taps during validation unless the user explicitly asks for a live run. For a coordinate that cannot be confirmed safely with mocks, a single live test may be used only when it is non-consequential (for example, opening or dismissing a dialog); do not trigger purchase, submit, delete, or other consequential confirmation actions. If safe verification is not possible, explain the uncertainty instead of claiming the coordinate works.
- Document when a coordinate is only an estimate or when the UI does not expose enough information to verify that an action succeeded.

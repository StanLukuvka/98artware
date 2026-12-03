# Tasks: big text window

Design approved by the owner: `.kiro/specs/big-text/design.md` and `requirements.md` (revision 2
with decisions 1 and 2 and the 2026-12-03 measurements). No task changes those two files. The
tasks checkpoint comes before any implementation. Nothing here runs `art98 up`, `art98 setup`,
`art98 vm start`, or touches `work/`.

Scope for v1: BigText draws whole lines, one stage 1 call per line. There is no per-letter drawing,
no glyph atlas and no disk cache. No task adds anything the design does not ask for.

Owner change (2026-12-04): `font_scale` defaults to 1, not 6. Tests that rely on the old default pass
`font_scale=6` explicitly.

## How to read this list

- `UNIT` is the check command for every task unless it names a narrower one:

  ```bash
  uv run python -m pytest core/tests setup/tests -q --ignore=core/tests/test_stage.py --ignore=core/tests/test_stage_scenes.py --ignore=core/tests/test_qemu.py
  ```

  A narrower form is `uv run python -m pytest core/tests/<file> -q`. Only the VM tests in task 7
  need a VM, and they skip themselves without `work/image.json`.
- `Requires` names the tasks that must be finished first. Tasks in one wave touch different files,
  so they can run in parallel. A wave starts when every task it requires is done.
- Every task that changes Python also ends with `uv run ruff check . && uv run ruff format --check core setup tools`
  passing.
- Test names are sentences (CONTRIBUTING, "Writing tests"). Reuse the stand-in guests that exist.
  No new fakes: `FakeGuest`, `FakeSession`, `FakeVM`, `FakeVideo` in `core/tests/test_anim.py`;
  `GuestWithFiles` in `core/tests/test_picture.py`; `NotepadGuest` in `core/tests/test_notepad.py`;
  `bmp(...)` in `core/tests/test_state.py`; `Guest` (user32 call recorder) in `core/tests/test_win32.py`.
- Teach a stand-in only what Windows was measured to do. Where a task needs GDI replies that
  `GuestWithFiles` lacks, the task adds `do_<Function>` hooks in a subclass inside its own test file,
  using the measured values from design section 12. It does not write a new fake class.
- A VM test is marked `stage` and releases the VM when it ends (`with attach()` or the `booted`
  fixture), as in `core/tests/test_stage.py`.
- Do not commit, push or switch branches (AGENTS.md "Git safety") unless the owner asks.
- Docs tasks are not Python, so they skip the ruff line. They still must pass
  `uv run python -m pytest core/tests/test_anim_docs.py -q`.

## Tasks

### Wave 1: pure pieces

- [x] 1. Win32 constants and `frame_size` in `win32.py`
  - Files: `core/art98/guest/win32.py`, `core/tests/test_win32.py`.
  - Add these names to `win32.py`, with the values from design "Win32 additions":
    `SPI_GETNONCLIENTMETRICS = 0x0029`, `NCM_SIZE = 340`, `NCM_MESSAGE_FONT = 280`,
    `LOGFONT_SIZE = 60`, `LF_HEIGHT = 0`, `LF_WIDTH = 4`, `LF_WEIGHT = 16`,
    `WS_OVERLAPPEDWINDOW = 0x00CF0000`, `WHITENESS = 0x00FF0062`, `DIB_RGB_COLORS = 0`.
    Do not add the caption offset. Do not redefine `BI_RGB`, `BITSPIXEL` or `screen_dc`; they exist.
  - Add `frame_size(guest, width: int, height: int) -> tuple[int, int]`. It calls
    `guest.user32.AdjustWindowRectEx(struct.pack("<iiii", 0, 0, width, height), WS_OVERLAPPEDWINDOW, 0, 0)`.
    The reply rect is `buffers[0]`, unpacked as `<iiii`, and the result is `(right - left, bottom - top)`.
    A `0` return raises `GuestError` with the text `BigText: AdjustWindowRectEx returned 0`.
    Passing the rect as bytes and reading `buffers[0]` follows `normal_rect` in the same file, which
    does the same with `GetWindowPlacement`.
  - Tests (in `test_win32.py`, using its existing `Guest` and `Result` classes):
    - `test_the_frame_size_is_the_outer_size_from_adjust_window_rect`: the reply rect (0, 0, 205, 166)
      gives (205, 166), and the call sent `0x00CF0000` as the style.
    - `test_a_frame_size_call_that_fails_raises_guest_error`: a reply value of 0 raises `GuestError`.
    - `test_the_bigtext_win32_constants_have_the_measured_values`: each constant in the list above has
      the value listed.
    - The existing `test_win32_constants_live_only_in_win32_py` must still pass, so no constant may be
      defined in another module.
  - Check: `uv run python -m pytest core/tests/test_win32.py -q`, then the ruff line.
  - Requires: none.
  - Covers: 2.5, 6.1 (frame source).

- [x] 2. `MAX_BLOB` in `protocol.py`
  - Files: `core/art98/guest/protocol.py`, and the protocol test file. Use `core/tests/test_protocol.py`
    if it exists; otherwise create it. The owner's list did not confirm whether that file exists, so
    check first.
  - Add `MAX_BLOB = 8192` next to `ENCODING` and `PROTOCOL_VERSION`, with a one-line comment that it
    mirrors `guest/call_proxy/agent.c`. Nothing else in `protocol.py` changes.
  - Tests:
    - `test_the_blob_limit_is_the_agent_header_value`: `MAX_BLOB == 8192`, and the file
      `guest/call_proxy/agent.c` (read from the repo root, as `test_win32.py` reads its files) contains
      `#define MAX_BLOB 8192`. Skip the test if the file is missing.
  - Check: the narrower protocol test file, then the ruff line.
  - Requires: none.
  - Covers: 3.1 (limit), 8.1 (refusal of a line too wide, through task 4).

- [x] 3. Stage 2: `LineMask` and `make_bmp`, pure Python
  - Files: `core/art98/base/bigtext_image.py` (new), `core/tests/test_bigtext_image.py` (new).
  - Build what design "Data passed between stages" and "Stage 2" describe:
    - `@dataclass(frozen=True) class LineMask` with `height: int`, `rows: tuple[bytes, ...]`, and the
      properties `width` (`len(rows[0])`, or 0 with no rows), `ink_start` (leftmost ink column, or 0),
      `ink_width` (rightmost minus leftmost plus 1, or 0).
    - Constants `PADDING = 12`, `GREY = (192, 192, 192)`, `INK = (0, 0, 0)`.
    - `make_bmp(masks: Sequence[LineMask], scale: int) -> tuple[bytes, tuple[int, int]]`. It returns
      the BMP bytes and `(out_w, out_h)`. Steps 1 to 7 of design "Steps" apply exactly:
      `W = max(ink_width) * scale`, `out_w = W + 2*PADDING`, `out_h = n*H*scale + 2*PADDING`,
      `left_k = PADDING + (W - ink_k*scale) // 2`, `top_k = PADDING + k*H*scale`, and each set mask
      pixel (`rows[r][ink_start + j] == 1`) becomes a `scale` by `scale` block of ink bits.
      Empty lines advance `top_k` and draw nothing.
    - The BMP is the 1-bit layout of design "BMP layout": `BM`, file size `62 + stride*out_h`, pixel
      data at 62, a 40-byte header, palette entry 0 grey and entry 1 black, bottom-up rows,
      `stride = ((out_w + 31) // 32) * 4`. Column `x` is bit `7 - (x % 8)` of byte `x // 8`. Set bit
      is ink.
    - Every line must have the same `height`. A mismatch raises plain `ValueError`, because it is an
      art98 bug, not a user error.
    - Import only the standard library. `base/` holds no guest I/O.
  - Tests (in `test_bigtext_image.py`, from hand-made `LineMask`s, no guest):
    - `test_each_mask_pixel_becomes_a_scale_by_scale_block_of_ink`
    - `test_lines_are_spaced_by_the_line_height_times_the_scale_and_the_first_starts_at_the_padding`
    - `test_each_line_is_centred_by_its_ink_and_an_odd_pixel_goes_right_at_scale_seven`
    - `test_the_picture_is_twelve_pixels_of_padding_on_each_side`
    - `test_the_palette_is_grey_then_black_and_a_set_bit_is_ink`
    - `test_a_width_that_is_not_a_multiple_of_32_pads_each_row_to_four_bytes`
    - `test_a_sixty_one_by_forty_one_picture_is_390_bytes`
    - `test_the_bmp_passes_check_bmp_and_its_size_is_the_returned_size`: `check_bmp` (from
      `art98.guest.guestfiles`) returns the same `(width, height)` that `make_bmp` returned.
    - `test_the_same_masks_and_scale_give_the_same_bytes`
    - `test_a_line_with_no_ink_draws_nothing_and_still_takes_its_height`
    - `test_a_trailing_empty_line_takes_its_height`
    - `test_the_ink_is_cut_to_its_columns_before_placing`
    - `test_masks_of_different_heights_raise_value_error`
    - `test_make_bmp_makes_no_guest_call_and_no_file_access`: pass an object whose attribute access
      raises, and patch `builtins.open` to raise.
  - Check: `uv run python -m pytest core/tests/test_bigtext_image.py -q`, then the ruff line.
  - Requires: none.
  - Covers: 2.4, 4.1, 4.2, 4.3, 4.4, 4.5, 4.7, 5.2, 5.3, 5.4, 9 (stage 2 unit list), 2.6 (image_size
    value, checked again in task 6).

### Wave 2: stage 1 and the render cache

- [x] 4. Stage 1: `text_mask.py`, one line read through GDI
  - Files: `core/art98/guest/text_mask.py` (new), `core/tests/test_text_mask.py` (new).
  - Depends on the names from tasks 1, 2 and 3. Import them, do not redefine them.
  - Build what design "Stage 1" describes, with these names:
    - `FONT_HEIGHTS = {8: -11, 10: -13, 12: -16, 14: -19, 18: -24, 24: -32}`.
    - `def line_mask(guest, cache: dict, text: str, font_size: int, bold: bool) -> LineMask`.
      It checks the cache first, keyed `("logfont",)` for the 60-byte LOGFONT and
      `(text, font_size, bold)` for the mask.
    - Internal `_logfont`, `_read_line`, and `_check(result, call)`. `_check` raises `GuestError`
      with the text `BigText: <call> returned 0 (error <n>)`, where `<n>` is the failed call's own
      `result.last_error`. The agent returns the last error with every call (`CallResult.last_error`,
      `bridge.py`), so no separate `GetLastError` call is made; a second call would read a different
      error.
    - The GDI sequence, call by call, as design "The GDI sequence" lists it (steps 1 to 12), with the
      cleanup in `finally` as design "Cleanup on failure" says.
    - Bits to pixels: a 0 bit is ink, `row_bytes = (cx + 31) // 32 * 4`.
    - Refuse a line whose `cy * row_bytes` is over `MAX_BLOB` with `UsageError`. Its message is the
      one in design "Every UsageError", the line-too-wide row.
    - A short `GetDIBits` (fewer lines than `cy`) raises `GuestError` naming the line.
    - An agent `ERR` (a `BridgeError`) becomes `GuestError` naming the call, except `GuestCrashed` and
      `BridgeTimeout`, which pass through.
    - `FONT_HEIGHTS` is the only font size table. A `font_size` outside it is handled by the caller
      (task 6); `line_mask` may assume a valid size.
  - Tests (in `test_text_mask.py`). The stand-in is a subclass of `GuestWithFiles` from `test_picture.py`,
    with `do_` hooks for the GDI and metrics calls, taught only from design section 12:
    - `test_the_gdi_calls_run_in_the_order_of_the_design`
    - `test_a_failing_create_bitmap_raises_guest_error_and_still_runs_the_cleanup_calls`
    - `test_a_line_drawn_twice_in_one_render_costs_one_round_trip`
    - `test_a_different_font_size_or_weight_costs_another_round_trip`
    - `test_the_metrics_are_read_once_per_render_not_once_per_line`
    - `test_the_logfont_copy_sets_height_width_and_weight_at_the_design_offsets`
    - `test_one_get_dibits_per_line_with_a_buffer_of_cy_times_row_bytes`
    - `test_a_line_wider_than_one_read_raises_usage_error_before_get_dibits`
    - `test_a_zero_bit_is_ink_in_the_mask`
    - `test_a_short_get_dibits_reply_raises_guest_error_naming_the_line`
    - `test_stage_one_opens_no_window`: no `CreateWindow`-style call is recorded (R7.9).
  - Check: `uv run python -m pytest core/tests/test_text_mask.py -q`, then the ruff line. Also confirm
    `test_win32.py` still passes, so no GDI constant is defined in `text_mask.py`.
  - Requires: 1, 2, 3.
  - Covers: 3.1, 3.2, 3.3, 3.4, 3.5, 7.9, 8.1 (width refusal), 8.3, 9 (stage 1 unit list).

- [x] 5. The line mask cache on `Scene`
  - Files: `core/art98/anim/scene.py`, `core/tests/test_anim.py`.
  - Set `self._line_masks: dict = {}` in `Scene.__init__`, next to `self._wallpaper`. In `Scene.run`, set it to
    `{}` at the start, and clear it in a `finally` that wraps the whole run after the session is set, so it
    is empty when a render ends or fails. `run` currently has no `try`/`finally`, so add one.
    Add no public name. The cache is read through `scene._line_masks`, as `setstate` reads `scene._wallpaper`.
  - Tests (in `test_anim.py`, using the `FakeSession` and `FakeVideo` pattern of `test_picture.py`'s
    `run` helper):
    - `test_the_line_mask_cache_is_empty_at_the_start_of_a_render`
    - `test_the_line_mask_cache_is_empty_after_a_render_that_finished`
    - `test_the_line_mask_cache_is_empty_after_a_render_that_failed`
  - Check: `uv run python -m pytest core/tests/test_anim.py -q`, then the ruff line.
  - Requires: none.
  - Covers: 3.5 (cache lifetime).

### Wave 3: the class and its export

- [x] 6. `BigText` class, its checks, its attach, and its export
  - Files: `core/art98/actions/programs/bigtext.py` (new), `core/art98/actions/programs/__init__.py`,
    `core/art98/anim/__init__.py`, `core/tests/test_bigtext.py` (new), `docs/scenes/scene-api.md` (one
    name line only; see the note below).
  - Requires 1, 3, 4, 5.
  - Build what design "The BigText class" describes:
    - `BMP_NAME = "bigtext.bmp"`, `class BigText(Picture)` with the signature of R1.2, and
      `split_lines(text) -> tuple[str, ...]` as a module-level function.
    - `__init__` runs the checks in design order, before `Picture.__init__`, and stores `self._lines`,
      `self._font_size`, `self._font_scale`, `self._bold`. Then it calls
      `super().__init__(title, at=at, size=None)`. The title is the given `title`, or else the first line.
    - `split_lines` runs its five steps in design "Line breaks and characters". The refusal messages are
      the exact texts of design "Every UsageError". Use the same texts for every case in that table.
    - The `font_size` refusal names the table. The `font_scale` check uses `type(font_scale) is int`
      and `font_scale >= 1`, so a `bool` and a `float` (even `6.0`) are refused. The `bold` check uses
      `type(bold) is bool`.
    - `attach(scene)` runs design "`attach(scene)`" in order: stage 1 per line through
      `text_mask.line_mask(scene.guest, scene._line_masks, line, self._font_size, self._bold)`, then
      `bigtext_image.make_bmp(masks, self._font_scale)`, then `win32.frame_size(scene.guest, *image_size)`,
      then raises each side to `scene.space.metrics.min_track` (R6.8), then the work-area check, then sets `self._size`, `self.image`, `self._image_data`, `self.image_size`
      together, then `super().attach(scene)`. Nothing opens a window before `super().attach`.
    - The work-area check uses `scene.work_area`, and its message is the one in the design table.
    - Export `BigText` from `core/art98/actions/programs/__init__.py` and add it to `__all__` in
      `core/art98/anim/__init__.py`. Use `from .bigtext import BigText  # noqa: F401` in the programs
      file, as the other programs do.
  - Note on `docs/scenes/scene-api.md`: `test_anim_docs.py` fails when a name in `art98.anim.__all__` is
    missing from `scene-api.md`. This task therefore adds the name `BigText` in the existing signature
    list, as a `text` block, not a `python` block. The full section waits for task 8.
  - Tests (in `test_bigtext.py`). Use `GuestWithFiles` from `test_picture.py`. Patch
    `guestfiles.viewer` in an autouse fixture, as `test_picture.py` does. Patch `text_mask.line_mask` to
    return a `LineMask` made by hand, so stage 1 is not needed:
    - `test_every_refusal_in_the_table_raises_usage_error_with_its_message`: one case per row of the table.
    - `test_a_refused_argument_leaves_no_window_on_the_guest`: the stand-in records no spawn.
    - `test_a_bold_that_is_not_a_bool_is_refused`
    - `test_a_font_scale_that_is_a_float_is_refused_even_at_six_point_zero`
    - `test_a_bare_carriage_return_is_refused_by_name`
    - `test_a_text_of_only_line_breaks_is_refused`
    - `test_lf_and_crlf_split_the_same_way`
    - `test_a_trailing_line_break_gives_an_empty_last_line`
    - `test_the_default_title_is_the_first_line_of_text`
    - `test_an_empty_first_line_needs_a_title_and_says_so`
    - `test_an_empty_given_title_is_refused`
    - `test_a_long_title_is_allowed`
    - `test_the_default_position_is_one_hundred_by_one_hundred`
    - `test_attach_sets_the_image_name_and_bytes_together`: `image` is `Path("bigtext.bmp")`,
      `_image_data` is the BMP, `image_size` is the returned size.
    - `test_source_stays_none_so_the_scene_records_no_dependency`
    - `test_the_window_is_sized_to_the_bmp_plus_the_frame`
    - `test_a_narrow_window_is_raised_to_the_minimum_track_size`: patch `win32.frame_size` to return
      (56, 199) with `min_track` (112, 27); the size sent is (112, 199), and no `PlacementWarning` is
      raised (R6.8).
    - `test_a_window_bigger_than_the_work_area_is_refused_and_no_window_opens`: patch
      `win32.frame_size` to return a size too large for the stand-in work area.
    - `test_the_apps_table_has_no_bigtext_entry`: `APPS` keys are `picture` and `notepad`.
    - `test_get_state_writes_a_picture_entry_with_bigtext_bmp`: `app` is `picture`, `open` is named
      `bigtext.bmp`, and its bytes pass `check_bmp`.
    - `test_load_state_reads_a_saved_bigtext_as_a_picture`: `isinstance(..., Picture)` holds.
    - `test_scene_add_records_no_dependency_for_a_bigtext`
    - `test_scene_run_leaves_the_line_mask_cache_empty_after_an_error`
    - `test_the_default_font_scale_is_one`: `BigText("x")` has `font_scale` 1 (owner change, 2026-12-04).
    - `test_the_bigtext_name_is_in_the_scene_api_docs`: this is covered by `test_anim_docs.py` after
      the name line lands. Do not add a duplicate test.
  - Check: `uv run python -m pytest core/tests/test_bigtext.py core/tests/test_anim_docs.py core/tests/test_win32.py -q`,
    then the ruff line.
  - Covers: 1.1 to 1.9, 2.1, 2.2, 2.3, 2.6, 4.6, 4.7 (through stage 2), 5.4, 6.2, 6.3, 6.6, 6.7,
    7.1 to 7.6, 8.1, 8.2, 8.4, 9 (class unit list).

### Wave 4: the VM tests

- [x] 7. VM tests for the real image
  - Files: `core/tests/test_stage_bigtext.py` (new).
  - Requires 6.
  - Needs: `art98 vm start` running, and a prepared image in `work/`. Run by the owner or by Claude Code,
    not by this task. The file is marked `stage` and skips itself without `work/image.json`, as
    `test_stage_scenes.py` does. So the unit command above runs it without an error, and it is skipped there.
  - Each test releases the VM when it ends (`with attach()` or the `booted` fixture).
  - Tests, with the screendump or the guest read each one uses:
    - `test_each_font_size_gives_the_line_height_in_the_table`: heights 13, 16, 20, 24, 29, 37.
    - `test_a_stage_one_mask_matches_the_same_text_drawn_on_a_dialog_exactly`: at `font_scale=1`, the
      mask of the test string equals the screendump of the same text in a dialog's message area. This
      also confirms the ink polarity and the row placement (P3).
    - `test_bold_matches_the_dialog_title_bar_and_regular_matches_its_message_area`
    - `test_scale_six_is_the_one_to_one_output_with_each_pixel_a_six_by_six_block`
    - `test_the_ink_extent_at_one_to_one_equals_ink_width_not_the_advance_width`
    - `test_the_window_opens_at_the_derived_outer_size_read_with_get_window_rect`
    - `test_the_window_keeps_its_resizable_frame`: the window's style has `WS_THICKFRAME` (R6.5).
    - `test_the_grey_and_black_blend_at_eight_sixteen_and_twenty_four_bits`: read from a screendump,
      not `GetPixel` (section 12).
    - `test_a_window_too_big_for_the_work_area_is_refused_and_leaves_no_window`
    - `test_a_saved_bigtext_loads_as_a_picture_with_the_same_title_place_and_size_and_check_state_passes`
    - `test_a_long_title_is_clipped_in_the_screendump_and_the_stored_title_is_whole`
    - `test_a_bigtext_in_a_section_runs_as_a_solo_section_without_a_stale_error`
    - `test_the_cost_of_one_stage_one_line_and_of_add_is_measured` (timing; record the host load and
      `/proc/pressure/cpu` beside the numbers, as decision 18 asks)
  - Check: `uv run python -m pytest core/tests/test_stage_bigtext.py -q`, run by the owner. Kiro does not
    run it. The result is reported, and a failing blend or polarity result is a stop for tasks 8 to 11.
  - Covers: 1.7 (long title look), 3.1, 3.2, 3.4, 4.2, 5.1, 5.4, 6.1, 6.3, 6.4, 6.5, 7.1, 7.6, 7.8,
    9 (VM list), 3.6 (no output on the host, through the test not writing files).

### Wave 5: docs, after the VM result

The docs claim the look and the measurements. Start them once task 7 has a result. Each task here
touches a different file, so they can run in parallel.

- [x] 8. `scene-api.md`: the BigText section and the capture note
  - Files: `docs/scenes/scene-api.md`.
  - Requires 7.
  - Write the section next to `Picture`: the signature, each argument including `bold`, the font sizes,
    the refusals, the grey and black note, the work-area rule, the title clipping, the `picture` state,
    and `image_size` (R10.1). Say that image effects belong in an image window. Keep every code sample
    as a `text` or `bash` block, or a whole scene, because `test_anim_docs.py` runs each `python` block.
    Add one line to "What makes a capture stale": BigText's own library code is not tracked (R10.3).
    Do not add a state app: the States table stays the same (R10.2).
  - Check: `uv run python -m pytest core/tests/test_anim_docs.py -q`.
  - Covers: 2.1, 7.7, 10.1, 10.2, 10.3.

- [x] 9. `decisions.md`: the pixel rule, the picture note, and Decision 2
  - Files: `docs/design/decisions.md`.
  - Requires 7.
  - Section 1, "For new work": add the pixel rule (Q1): Windows draws every pixel of text, and Python may
    scale Windows' own 1x pixels and place them, but never draws a letter.
  - Section 11 ("A picture viewer of art98's own"): one paragraph on BigText as a `Picture` built from
    Windows' line masks, with the two stages as a note (R10.5).
  - A new section after the last existing one: "BigText is a thin layer over `Picture`" (Decision 2).
    It records the reason for no `bigtext` state app, and that the BMP is one 1-bit palette image that
    blends at every depth (P1). The section number is not confirmed: the design said 20, but the file was
    not read to the end. Use the next free number.
  - Check: `uv run python -m pytest core/tests/test_anim_docs.py -q` (it checks the links).
  - Covers: 5.2 (pixel rule), 10.5.

- [x] 10. `glossary.md`: three terms
  - Files: `docs/glossary.md`.
  - Requires 7.
  - Add "big text", "stage 1" and "stage 2", in the file's existing format. Do not add "glyph atlas".
  - Check: `uv run python -m pytest core/tests/test_anim_docs.py -q`.
  - Covers: 10.4.

- [x] 11. `CHANGELOG.md`: one bullet under Unreleased
  - Files: `CHANGELOG.md`.
  - Requires 7.
  - Under `## [Unreleased]`, add one bullet under `### Added`: `BigText`, a scene object that draws Windows'
    own text at a whole-number scale in a `Picture` window, with a link to `docs/scenes/scene-api.md`.
    Do not edit `docs/status.md`. The `## [Unreleased]` heading was not read in this session; confirm it
    exists before the edit.
  - Check: `uv run python -m pytest core/tests/test_anim_docs.py -q` (links).
  - Covers: release note, no requirement number.

### Wave 6: final check

- [x] 12. Final check
  - Files: none changed. Fix only what a failing check shows, and name that file in the report.
  - Run `UNIT` and `uv run ruff check . && uv run ruff format --check core setup tools`.
  - Run `git status`. Only the files named in tasks 1 to 11 may appear, `work/` must be untouched,
    and no temporary file may remain. R3.6 and R7.10 (no stage output in git or on the host) are checked
    here by `git status` and by the absence of new host files; no automated test covers them.
  - Put this line in the pull request body, since the VM tests were not run here unless the owner ran
    them:

    ```text
    VM tests: not run (no prepared image on this machine)
    ```

    If the owner ran task 7, replace the line with the result.
  - Requires: 8, 9, 10, 11.
  - Covers: all, through the traceability table.

## Traceability

| Requirement | Task(s) |
| --- | --- |
| 1.1 | 6 |
| 1.2 | 6 |
| 1.3, 1.4, 1.5 | 6 |
| 1.6 | 6 |
| 1.7 | 6, 7 (long title look) |
| 1.8 | 6 |
| 1.9 | 6 |
| 2.1 | 6, 8 |
| 2.2 | 6 |
| 2.3 | 6 |
| 2.4 | 3 |
| 2.5 | 1 |
| 2.6 | 3, 6 |
| 3.1 | 2, 4, 7 |
| 3.2 | 4, 7 |
| 3.3 | 4 |
| 3.4 | 4, 7 |
| 3.5 | 4, 5 |
| 3.6 | 12 (no automated test) |
| 4.1 | 3 |
| 4.2 | 3, 7 |
| 4.3 | 3 |
| 4.4 | 3 |
| 4.5 | 3 |
| 4.6 | 6 |
| 4.7 | 3, 6 |
| 5.1 | 7 |
| 5.2 | 3, 9 |
| 5.3 | 3 |
| 5.4 | 3, 6, 7 |
| 6.1 | 1, 7 |
| 6.2 | 6 |
| 6.3 | 6, 7 |
| 6.4 | 6, 7 |
| 6.5 | 7 |
| 6.6 | 6 |
| 6.7 | 6 |
| 6.8 | 6 |
| 7.1 | 6, 7 |
| 7.2 | 6 |
| 7.3 | 6 |
| 7.4 | 6 |
| 7.5 | 6 |
| 7.6 | 6, 7 |
| 7.7 | 8 (docs only; no test) |
| 7.8 | 7 |
| 7.9 | 4 |
| 7.10 | 12 (no automated test) |
| 8.1 | 2, 4, 6 |
| 8.2 | 6 |
| 8.3 | 4 |
| 8.4 | 6 |
| 9 (unit lists) | 3, 4, 5, 6 |
| 9 (VM list) | 7 |
| 10.1 | 8 |
| 10.2 | 8 |
| 10.3 | 8 |
| 10.4 | 10 |
| 10.5 | 9 |
| 10.6 | none: an example scene is optional, and the design does not add one |
| 10.7 | note below, not a task |

Requirements with no task: 10.6 (optional, not in the design). Every other requirement has at least
one task. R3.6, R7.7 and R7.10 are covered by documentation or a git check, not by a test.

## What the scene-author skill should say (R10.7)

This is a note for the owner. The skill lives outside this repository, so no task edits it.

- The signature: `BigText(text, *, font_size=8, font_scale=1, bold=False, title=None, at=None)`.
- `font_size` is one of 8, 10, 12, 14, 18 or 24 (points). `font_scale` is a whole number from 1.
  These are two arguments: the size is Windows' and the scale is Python's.
- `bold` is `True` or `False`. Windows draws the bold, and Python never adds one.
- `text` may contain line breaks (`\n` or `\r\n`). Every other character must be printable
  Windows-1252.
- The title defaults to the first line of `text`. Pass `title=` to change it. A long title is clipped
  by Windows.
- There is no `size=` or `padding=`. The window size comes from the guest's window frame and the picture.
- A picture bigger than the work area is refused, and the error gives both sizes.
- The text is black on the window's grey. The grey is the same at every depth.
- A saved BigText is a `picture` entry with the finished BMP. Loading it gives a `Picture`, not a
  rebuilt BigText.
- BigText is for windows with big text. For a navy band, a tagline or mixed sizes, use an image window.

## Problems found while writing these tasks

These do not block the work. Each one needs a decision or a check at the point named.

1. **Docs gate on the VM result.** Task 7 needs `art98 vm start` and a prepared image, which Kiro cannot
   run. Tasks 8 to 11 wait for the owner's result. A failing blend or polarity check sends the spec back to
   the design.
2. **`test_anim_docs.py` fails between tasks 6 and 8.** Adding `BigText` to `art98.anim.__all__` needs the
   name in `scene-api.md`. Task 6 adds a one-line name, so the docs test passes. The full section waits
   for task 8.
3. **R4.7 and the picture width.** R4.7 says "the widest line's output width". The design uses the widest
   ink extent (`W = max(ink_width) * scale`), so the padding wraps the ink, not the advance. This plan
   follows the design. **Resolved:** R4.7 now says ink width (Claude Code, 2026-12-03).
4. **The error call for `_check`. Resolved** (Claude Code, 2026-12-03): every `CallResult` carries the
   call's own `last_error` (`bridge.py`), so `_check` uses that, and task 4 says so.
5. **Input rect for `AdjustWindowRectEx`. Resolved:** the 2026-12-02 probe called
   `guest.user32.AdjustWindowRectEx(rect_bytes, WS_OVERLAPPEDWINDOW, 0, 0)` and read the result from
   `buffers[0]`, giving the measured (8, 27) frame (requirements section 12).
6. **Paths. Resolved** (Claude Code checked them): `core/tests/test_protocol.py` exists (task 2 adds to
   it), `MAX_BLOB` is 8192 at `guest/call_proxy/agent.c:32`, `docs/glossary.md` exists, the
   `scene-api.md` heading "What makes a capture stale" is at line 369, `CHANGELOG.md` has
   `## [Unreleased]`, and the pixel rule belongs under `decisions.md` section 1, "Windows draws
   everything".
7. **R6.5 has a check only in the VM list.** The resizable frame is checked by the window-style read in
   task 7. No unit test covers it.
8. **Test stand-ins need GDI hooks.** `GuestWithFiles` has none for `CreateCompatibleDC`, `TextOutA` and the
   other GDI calls. Task 4 adds `do_` hooks in a subclass inside `test_text_mask.py`, taught only from design
   section 12. This is a subclass, not a new fake class, but the owner should confirm it.

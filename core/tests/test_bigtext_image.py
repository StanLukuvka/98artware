"""Stage 2 of BigText: masks in, one 1-bit BMP out, with no guest."""

import builtins
import struct

import pytest
from art98.base.bigtext_image import GREY, INK, PADDING, LineMask, make_bmp
from art98.guest.guestfiles import check_bmp


def mask(*rows: str) -> LineMask:
    """A mask from text rows: '#' is ink, anything else is not."""
    return LineMask(
        height=len(rows),
        rows=tuple(bytes(1 if c == "#" else 0 for c in row) for row in rows),
    )


def pixels(bmp: bytes, size: tuple[int, int]) -> list[list[int]]:
    """The bits of the picture, top row first. 1 is ink."""
    width, height = size
    stride = ((width + 31) // 32) * 4
    grid = []
    for y in range(height):
        row_at = 62 + (height - 1 - y) * stride
        grid.append([bmp[row_at + x // 8] >> (7 - x % 8) & 1 for x in range(width)])
    return grid


def test_each_mask_pixel_becomes_a_scale_by_scale_block_of_ink():
    bmp, size = make_bmp([mask("#.", ".#")], scale=3)
    grid = pixels(bmp, size)
    # 2 ink columns at scale 3 gives W=6, so the picture is 30 wide and 30 high.
    assert size == (30, 30)
    ink = {(PADDING + x, PADDING + y) for x in range(3) for y in range(3)}
    ink |= {(PADDING + 3 + x, PADDING + 3 + y) for x in range(3) for y in range(3)}
    expected = [[1 if (x, y) in ink else 0 for x in range(30)] for y in range(30)]
    assert grid == expected


def test_lines_are_spaced_by_the_line_height_times_the_scale_and_the_first_starts_at_the_padding():
    bmp, size = make_bmp([mask("#", "."), mask("#", ".")], scale=3)
    grid = pixels(bmp, size)
    line_height = 2 * 3
    assert grid[PADDING][PADDING] == 1  # the first line's first block
    assert grid[PADDING + line_height][PADDING] == 1  # the second line, one height down
    assert grid[PADDING + 3][PADDING] == 0  # the first line's second mask row is empty


def test_each_line_is_centred_by_its_ink_and_an_odd_pixel_goes_right_at_scale_seven():
    # Widest ink is 2 (so W = 14 at scale 7). A line of ink 1 is 7 wide, and its
    # 7-pixel difference is odd, so the extra pixel goes on the right.
    bmp, size = make_bmp([mask("##"), mask("#.")], scale=7)
    grid = pixels(bmp, size)
    second_top = PADDING + 1 * 1 * 7
    # Left edge of the 7-wide ink is 12 + (14 - 7) // 2 = 15.
    assert grid[second_top][14] == 0
    assert grid[second_top][15] == 1
    assert grid[second_top][21] == 1
    assert grid[second_top][22] == 0


def test_the_picture_is_twelve_pixels_of_padding_on_each_side():
    bmp, size = make_bmp([mask("###", "###")], scale=2)
    grid = pixels(bmp, size)
    width, height = size
    assert (width, height) == (3 * 2 + 2 * PADDING, 2 * 2 + 2 * PADDING)
    for y, row in enumerate(grid):
        for x, bit in enumerate(row):
            if (
                x < PADDING
                or x >= width - PADDING
                or y < PADDING
                or y >= height - PADDING
            ):
                assert bit == 0, (x, y)


def test_the_palette_is_grey_then_black_and_a_set_bit_is_ink():
    bmp, size = make_bmp([mask("#")], scale=1)
    palette = bmp[54:62]
    assert palette == bytes((GREY[2], GREY[1], GREY[0], 0, INK[2], INK[1], INK[0], 0))
    assert pixels(bmp, size)[PADDING][PADDING] == 1


def test_a_width_that_is_not_a_multiple_of_32_pads_each_row_to_four_bytes():
    # Nine ink columns at scale 1 make a 33-pixel picture: 5 bytes, padded to 8.
    bmp, size = make_bmp([mask("#########")], scale=1)
    assert size[0] == 33
    assert len(bmp) == 62 + 8 * size[1]
    assert check_bmp(bmp) == size


def test_a_sixty_one_by_forty_one_picture_is_390_bytes():
    bmp, size = make_bmp([mask(*["#" * 37] * 17)], scale=1)
    assert size == (61, 41)
    assert len(bmp) == 390


def test_the_bmp_passes_check_bmp_and_its_size_is_the_returned_size():
    bmp, size = make_bmp([mask("#.#", ".#.")], scale=4)
    assert check_bmp(bmp) == size


def test_the_same_masks_and_scale_give_the_same_bytes():
    lines = [mask("#.#", ".#."), mask("##", "..")]
    assert make_bmp(lines, scale=6) == make_bmp(lines, scale=6)


def test_a_line_with_no_ink_draws_nothing_and_still_takes_its_height():
    bmp, size = make_bmp([mask("#", "."), mask(".", "."), mask("#", ".")], scale=2)
    grid = pixels(bmp, size)
    assert size[1] == 3 * 2 * 2 + 2 * PADDING
    third_top = PADDING + 2 * 2 * 2
    assert grid[third_top][PADDING] == 1
    empty_band = [row[PADDING : PADDING + 2] for row in grid[PADDING + 4 : PADDING + 8]]
    assert all(not any(row) for row in empty_band)


def test_a_trailing_empty_line_takes_its_height():
    _bmp, size = make_bmp([mask("#", "."), mask(".", ".")], scale=2)
    assert size[1] == 2 * 2 * 2 + 2 * PADDING


def test_the_ink_is_cut_to_its_columns_before_placing():
    # Two empty columns before the ink: the ink sits at the padding, not at 2.
    bmp, size = make_bmp([mask("..##")], scale=1)
    assert size[0] == 2 + 2 * PADDING
    grid = pixels(bmp, size)
    assert grid[PADDING][PADDING] == 1
    assert grid[PADDING][PADDING + 1] == 1


def test_masks_of_different_heights_raise_value_error():
    with pytest.raises(ValueError):
        make_bmp([mask("#"), mask("#", ".")], scale=1)


def test_make_bmp_makes_no_guest_call_and_no_file_access(monkeypatch):
    def no_file(*args, **kwargs):
        raise AssertionError("make_bmp must not open a file")

    monkeypatch.setattr(builtins, "open", no_file)
    bmp, size = make_bmp([mask("#.#", ".#.")], scale=2)
    assert bmp[:2] == b"BM"
    assert struct.unpack_from("<I", bmp, 2)[0] == len(bmp)
    assert check_bmp(bmp) == size

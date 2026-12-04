"""guestfiles: where the guest programs are."""

import struct

import pytest
from art98.errors import MissingFile, UsageError
from art98.guest import guestfiles


def test_art98_guest_build_overrides_the_checkout_folder(tmp_path, monkeypatch):
    monkeypatch.delenv("ART98_GUEST_BUILD", raising=False)
    assert guestfiles.guest_build().parts[-2:] == ("guest", "build")
    monkeypatch.setenv("ART98_GUEST_BUILD", str(tmp_path))
    assert guestfiles.guest_build() == tmp_path


def test_guest_build_missing_is_a_missing_file():
    assert issubclass(guestfiles.GuestBuildMissing, MissingFile)


def test_text_limit_counts_the_bytes_after_line_ends_are_fixed():
    lines = b"a\n" * 20_000  # 40 000 bytes, 60 000 once every line ends in CRLF
    with pytest.raises(UsageError, match="after line ends are fixed"):
        guestfiles.check_text(lines)
    assert len(guestfiles.check_text(b"a\n" * 10_000)) == 30_000


def bmp_with(compression):
    header = struct.pack("<IiiHHIIiiII", 40, 1, 1, 1, 24, compression, 4, 0, 0, 0, 0)
    return b"BM" + struct.pack("<IHHI", 58, 0, 0, 54) + header + bytes(4)


@pytest.mark.parametrize("compression", [0, 1, 2, 3])
def test_bmp_compression_windows_can_load_is_accepted(compression):
    assert guestfiles.check_bmp(bmp_with(compression)) == (1, 1)


@pytest.mark.parametrize("compression", [4, 5])
def test_jpeg_and_png_inside_a_bmp_are_refused(compression):
    with pytest.raises(UsageError, match=f"compression {compression}"):
        guestfiles.check_bmp(bmp_with(compression))


@pytest.mark.parametrize(
    "name", ["CON", "con", "NUL.txt", "Aux.tar.gz", "COM1", "lpt9.bmp", "PRN"]
)
def test_dos_device_names_are_refused(name):
    assert "DOS device" in guestfiles.name_problem(name)


@pytest.mark.parametrize(
    "name", ["CONSOLE.txt", "COM0", "COM10", "a.con", "flower.bmp"]
)
def test_names_that_only_look_like_devices_are_fine(name):
    assert guestfiles.name_problem(name) is None


def test_a_name_over_max_name_is_refused():
    assert guestfiles.name_problem("a" * guestfiles.MAX_NAME) is None
    assert "characters" in guestfiles.name_problem("a" * (guestfiles.MAX_NAME + 1))
    path = guestfiles.guest_path(b"x", "a" * guestfiles.MAX_NAME)
    assert len(path) < 260


def test_not_cp1252_names_the_characters_windows_cannot_hold():
    assert guestfiles.not_cp1252("caf\u00e9") == ""
    assert guestfiles.not_cp1252("a\u65e5\u672cb") == "\u65e5\u672c"


@pytest.mark.parametrize(
    "label", ["My Briefcase", "notes.txt", "MY STUFF", "ABCDEFGHI", "a" * 80]
)
def test_a_label_that_Windows_98_shows_as_typed_is_allowed(label):
    assert guestfiles.label_problem(label) is None


def test_an_empty_label_says_it_is_empty():
    assert guestfiles.label_problem("") == "is empty"


def test_a_label_over_80_characters_says_its_length_and_the_limit():
    assert guestfiles.label_problem("a" * 81) == (
        "is 81 characters; a label can be at most 80"
    )


@pytest.mark.parametrize("label", [" Briefcase", ".hidden"])
def test_a_label_that_starts_with_a_space_or_a_dot_is_refused(label):
    assert guestfiles.label_problem(label) == "starts with a space or a dot"


@pytest.mark.parametrize("label", ["PC", "TEMP", "NOTES.TXT"])
def test_an_all_capital_label_that_fits_8_3_says_how_Windows_shows_it(label):
    problem = guestfiles.label_problem(label)
    assert problem is not None
    assert f"shows it as {label.capitalize()!r}" in problem


def test_a_label_with_a_reserved_character_gets_the_name_rule_message():
    assert guestfiles.label_problem("a/b") == guestfiles.name_problem("a/b")


def test_a_dos_device_label_is_refused_by_the_name_rule():
    assert guestfiles.label_problem("CON") == guestfiles.name_problem("CON")


def test_a_directory_given_as_a_host_file_is_a_missing_file_that_says_so(tmp_path):
    with pytest.raises(MissingFile, match="is not a readable file") as error:
        guestfiles.read_host_file(tmp_path)
    assert str(tmp_path) in str(error.value)

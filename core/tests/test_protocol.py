import re
from pathlib import Path

import pytest
from art98.guest.protocol import (
    MAX_BLOB,
    PROTOCOL_VERSION,
    FrameError,
    Out,
    crc16,
    encode_request,
    frame,
    parse_values,
    unframe,
)


def test_the_blob_limit_is_the_agent_header_value():
    agent = Path(__file__).resolve().parents[2] / "guest/call_proxy/agent.c"
    if not agent.exists():
        pytest.skip("guest/call_proxy/agent.c is not in this checkout")
    assert MAX_BLOB == 8192
    assert "#define MAX_BLOB 8192" in agent.read_text()


def test_host_and_agent_speak_the_same_protocol_version():
    agent = Path(__file__).resolve().parents[2] / "guest/call_proxy/agent.c"
    version = re.search(r"#define PROTOCOL_VERSION (\d+)", agent.read_text())
    assert version and int(version[1]) == PROTOCOL_VERSION


def test_crc_matches_ccitt_false_check_value():
    assert crc16(b"123456789") == 0x29B1


def test_frame_round_trip():
    assert unframe(frame(b"7 OK 1")[:-1]) == b"7 OK 1"


@pytest.mark.parametrize("line", [b"", b"7 OK 1", b"7 OK 2 *0000", b"7 OK 1 *zzzz"])
def test_bad_frames_are_rejected(line):
    with pytest.raises(FrameError):
        unframe(line)


def test_encode_request_covers_every_argument_kind():
    line = encode_request(3, "CALL", ("user32", -1, None, True, b"\xab\x01", Out(16)))
    assert unframe(line[:-1]) == b'3 CALL "user32" 4294967295 0 1 #ab01 &16'


@pytest.mark.parametrize("value", [2**32, -(2**31) - 1])
def test_numbers_outside_32_bits_are_refused(value):
    with pytest.raises(ValueError, match="32 bits"):
        encode_request(1, "CALL", ("user32", value))


def test_strings_escape_quotes_backslashes_and_controls():
    line = encode_request(1, "SPAWN", ('say "hi"\\\n',))
    assert unframe(line[:-1]) == b'1 SPAWN "say \\"hi\\"\\\\\\x0a"'


def test_parse_values():
    assert parse_values(b'12 0x10 "a \\"b\\" \\x41" #00ff') == [
        12,
        16,
        'a "b" A',
        b"\x00\xff",
    ]


def test_strings_use_the_windows_code_page():
    assert parse_values('"caf\u00e9"'.encode("cp1252")) == ["caf\u00e9"]

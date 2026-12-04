"""VM start and quit when QEMU never connects. QEMU and its monitor are stand-ins: no QEMU runs."""

import builtins

import pytest
from art98.guest import qemu
from art98.guest.qemu import VM, VMConfig


class FakeProcess:
    """A QEMU that runs until it is killed."""

    def __init__(self):
        self.killed = False

    def poll(self):
        return 1 if self.killed else None

    def kill(self):
        self.killed = True

    def wait(self, timeout=None):
        return 1


@pytest.fixture
def launched(monkeypatch):
    """Every process the VM starts, as FakeProcess objects."""
    made = []

    def launch(*args, **kwargs):
        made.append(FakeProcess())
        return made[-1]

    monkeypatch.setattr(qemu.subprocess, "Popen", launch)
    return made


def test_quit_kills_a_qemu_whose_monitor_never_connected(tmp_path, launched):
    vm = VM(VMConfig(disk=tmp_path / "d.qcow2"))
    vm._process = FakeProcess()
    vm.quit()
    assert vm._process.killed


def test_a_failed_start_kills_qemu_and_removes_its_folder(
    tmp_path, monkeypatch, launched
):
    def monitor_refused(path):
        raise ValueError("no monitor")

    monkeypatch.setattr(qemu, "QMP", monitor_refused)
    vm = VM(VMConfig(disk=tmp_path / "d.qcow2"), log=tmp_path / "qemu.log")
    with pytest.raises(ValueError, match="no monitor"):
        vm.start()
    assert launched[0].killed
    assert not vm._dir.exists()


def test_a_failed_start_closes_the_log_it_gave_qemu(tmp_path, monkeypatch, launched):
    handles = []
    real_open = builtins.open

    def recording_open(*args, **kwargs):
        handles.append(real_open(*args, **kwargs))
        return handles[-1]

    def monitor_refused(path):
        raise ValueError("no monitor")

    monkeypatch.setattr(qemu, "open", recording_open, raising=False)
    monkeypatch.setattr(qemu, "QMP", monitor_refused)
    with pytest.raises(ValueError):
        VM(VMConfig(disk=tmp_path / "d.qcow2"), log=tmp_path / "qemu.log").start()
    assert len(handles) == 1 and handles[0].closed


def test_a_start_that_cannot_launch_qemu_removes_its_folder(tmp_path, monkeypatch):
    def cannot_launch(*args, **kwargs):
        raise FileNotFoundError("qemu-system-i386")

    monkeypatch.setattr(qemu.subprocess, "Popen", cannot_launch)
    vm = VM(VMConfig(disk=tmp_path / "d.qcow2"))
    with pytest.raises(FileNotFoundError, match="qemu-system-i386"):
        vm.start()
    assert not vm._dir.exists()

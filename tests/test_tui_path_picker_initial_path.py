from pathlib import Path

from circuitgen.tui.widgets.path_picker import PathPickerModal


def test_nonexistent_file_path_opens_its_existing_parent():
    parent = Path(__file__).resolve().parent
    target = parent / "not-yet-created-circuit.svg"

    picker = PathPickerModal(initial_path=target)

    assert picker.current_path == parent


def test_nonexistent_parent_falls_back_to_current_directory():
    target = Path(__file__).resolve().parent / "missing-folder" / "new.svg"

    picker = PathPickerModal(initial_path=target)

    assert picker.current_path == Path.cwd().resolve()


def test_directory_picker_keeps_existing_fallback_for_missing_path():
    target = Path(__file__).resolve().parent / "missing-folder"

    picker = PathPickerModal(initial_path=target, mode="directory")

    assert picker.current_path == Path.cwd().resolve()

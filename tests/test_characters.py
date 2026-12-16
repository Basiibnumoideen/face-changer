"""Character folders. Needs no camera, graphics card or models."""
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import cv2  # noqa: E402

import swap  # noqa: E402

# a stand-in for the face finder: a bright picture "has a face", a black one does not
FACE = SimpleNamespace(bbox=np.array([0, 0, 8, 8]), normed_embedding=np.ones(4) / 2)
analyser = SimpleNamespace(get=lambda image: [FACE] if image.any() else [])

with tempfile.TemporaryDirectory() as temp:
    temp = Path(temp)
    swap.CHARACTERS = temp / "characters"
    good, blank = temp / "me.png", temp / "blank.png"
    cv2.imwrite(str(good), np.full((8, 8, 3), 255, np.uint8))
    cv2.imwrite(str(blank), np.zeros((8, 8, 3), np.uint8))
    assert swap.characters() == {}

    assert swap.add_character(analyser, " One ", [good, blank]) == "One"
    swap.add_character(analyser, "One", [good])  # more photos, nothing overwritten
    swap.add_character(analyser, "Two", [good])
    (swap.CHARACTERS / "loose.png").write_bytes(good.read_bytes())  # not in a folder: ignored
    found = swap.characters()
    assert [(name, len(photos)) for name, photos in found.items()] == [("One", 2), ("Two", 1)], found

    for bad in ["", "..", "a/b", "a\\b", "x.", "CON"]:
        try:
            swap.add_character(analyser, bad, [good])
        except ValueError:
            continue
        raise AssertionError(f"accepted bad name {bad!r}")

    try:
        swap.add_character(analyser, "Empty", [blank])
    except ValueError:
        assert not (swap.CHARACTERS / "Empty").exists()
    else:
        raise AssertionError("accepted a photo without a face")

    with tempfile.TemporaryDirectory() as other:
        swap.CHARACTERS = Path(other)
        swap.add_character(analyser, "One", [good])
        assert swap.add_character(analyser, "one", [good]) == "One"  # same folder on Windows
        swap.add_character(analyser, "Two", [good])
        assert swap.rename_character("One", "ONE") == "ONE"  # a change of capitals is allowed
        assert swap.rename_character("ONE", "Three") == "Three"
        assert sorted(swap.characters()) == ["Three", "Two"]
        for bad in ["two", "a/b", ""]:
            try:
                swap.rename_character("Three", bad)
            except ValueError:
                continue
            raise AssertionError(f"renamed to {bad!r}")

# a face that fills the picture is only found with space round it; the box comes back unpadded
close_up = SimpleNamespace(get=lambda image: [SimpleNamespace(bbox=np.array([4, 4, 12, 12]))] if len(image) > 8 else [])
assert list(swap.faces(close_up, np.full((8, 8, 3), 255, np.uint8))[0].bbox) == [0, 0, 8, 8]

print("character folder tests passed")

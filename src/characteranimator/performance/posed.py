"""One pose of the skeleton while it is being worked out."""

from collections.abc import Iterable

import numpy as np

from characteranimator.figure.skeleton import Skeleton


class Hanging:
    """What every bone hangs from and where on it: the same for each frame."""

    def __init__(self, skeleton: Skeleton):
        self.bones = skeleton
        self.up = skeleton.hangs_from()
        self.offset = skeleton.rest - skeleton.rest[self.up]


class Posed:
    """Every bone's turn away from the rest pose, and where it is.

    Bones nobody poses (helpers, extra spine or finger bones) follow the bone they hang from.
    """

    def __init__(self, hanging: Hanging):
        self._hanging, self._bones = hanging, hanging.bones
        skeleton = hanging.bones
        self._known = np.zeros(len(skeleton), bool)
        self.turn = np.repeat(np.eye(3)[None], len(skeleton), 0)
        self.place = np.zeros((len(skeleton), 3))

    def set_bone(self, bone: int, place: np.ndarray, turn: np.ndarray) -> None:
        self.place[bone], self.turn[bone] = place, turn
        self._known[bone] = True

    def set_bones(self, bones: np.ndarray, places: np.ndarray, turns: np.ndarray) -> None:
        """`set_bone` for several bones at once."""
        self.place[bones], self.turn[bones] = places, turns
        self._known[bones] = True

    def set(self, name: str, place: np.ndarray, turn: np.ndarray) -> None:
        """Put a bone somewhere, if the rig has it."""
        if self._bones.has(name):
            self.set_bone(self._bones.index[name], place, turn)

    def hang(self, name: str, local: np.ndarray | None = None) -> None:
        """Hang a bone on its parent, turned by `local` relative to it."""
        if self._bones.has(name):
            self._hang(self._bones.index[name], local)

    def _hang(self, bone: int, local: np.ndarray | None = None) -> None:
        up = self._hanging.up[bone]
        if not self._known[up]:
            self._hang(up)
        above = self.turn[up]
        turn = above if local is None else above @ local
        self.set_bone(bone, self.place[up] + above @ self._hanging.offset[bone], turn)

    def hang_bones(self, bones: np.ndarray, local: np.ndarray) -> None:
        """Hang several bones on their parents, each turned by its own `local`."""
        up = self._hanging.up[bones]
        for parent in up[~self._known[up]]:
            self._hang(parent)
        above = self.turn[up]
        offset = np.einsum("bij,bj->bi", above, self._hanging.offset[bones])
        self.set_bones(bones, self.place[up] + offset, above @ local)

    def spot(self, name: str) -> np.ndarray:
        """Where a posed bone is."""
        return self.place[self._bones.index[name]]

    def way(self, name: str) -> np.ndarray:
        """How far a posed bone is turned from its rest pose."""
        return self.turn[self._bones.index[name]]

    def follow(self, bones: Iterable[int]) -> None:
        """Hang those of these bones that nobody posed. Parents come before children."""
        for bone in bones:
            if not self._known[bone]:
                self._hang(bone)

    def follow_the_rest(self) -> None:
        self.follow(self._bones.order)

    def matrices(self) -> np.ndarray:
        """3 x 4 matrices that carry the rest pose to this one."""
        shift = self.place - np.einsum("bij,bj->bi", self.turn, self._bones.rest)
        return np.concatenate([self.turn, shift[:, :, None]], axis=2)

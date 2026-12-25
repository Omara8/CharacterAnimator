"""Where every node of a GLB scene is."""

import numpy as np

from characteranimator.figure.quaternions import to_turns


def local_matrices(node: dict, changes: dict[str, np.ndarray] | None = None) -> np.ndarray:
    """Where a node is in the one above it: a matrix for each moment of its `changes`, or one."""
    if "matrix" in node:
        return np.array(node["matrix"], float).reshape(1, 4, 4).swapaxes(1, 2)
    now = {
        "translation": np.array([node.get("translation", [0, 0, 0])], float),
        "rotation": np.array([node.get("rotation", [0, 0, 0, 1])], float),
        "scale": np.array([node.get("scale", [1, 1, 1])], float),
        **(changes or {}),
    }
    matrices = np.tile(np.eye(4), (max(map(len, now.values())), 1, 1))
    matrices[:, :3, :3] = to_turns(now["rotation"]) * now["scale"][:, None]
    matrices[:, :3, 3] = now["translation"]
    return matrices


class NodeTree:
    def __init__(self, gltf: dict):
        self._nodes = gltf["nodes"]
        self.parent = {c: i for i, n in enumerate(self._nodes) for c in n.get("children", [])}
        self.world = [np.eye(4)] * len(self._nodes)
        for root in range(len(self._nodes)):
            if root not in self.parent:
                self._place(root)
        scenes = gltf.get("scenes")
        roots = scenes[gltf.get("scene", 0)].get("nodes", []) if scenes else range(len(self._nodes))
        self.shown = self._family(list(roots))

    def _place(self, root: int) -> None:
        waiting = [(root, np.eye(4))]
        while waiting:
            node, above = waiting.pop()
            self.world[node] = above @ local_matrices(self._nodes[node])[0]
            waiting += [(c, self.world[node]) for c in self._nodes[node].get("children", [])]

    def _family(self, waiting: list[int]) -> set[int]:
        """These nodes and everything below them."""
        found: set[int] = set()
        while waiting:
            node = waiting.pop()
            found.add(node)
            waiting += self._nodes[node].get("children", [])
        return found

    def nearest(self, node: int | None, wanted: dict[int, int]) -> int | None:
        """The value in `wanted` for this node or its closest ancestor listed there."""
        while node is not None and node not in wanted:
            node = self.parent.get(node)
        return None if node is None else wanted[node]

    def with_ancestors(self, nodes: list[int]) -> list[int]:
        """These nodes and all above them, parents before children."""
        found: dict[int, None] = {}
        for start in nodes:
            line, node = [], start
            while node is not None and node not in found:
                line.append(node)
                node = self.parent.get(node)
            found.update(dict.fromkeys(reversed(line)))
        return list(found)

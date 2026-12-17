"""Your policy. Replace the body of `Policy` with something that solves the task.

The evaluation creates one `Policy` per parallel environment, calls `reset()`
at the start of every episode, and then calls `infer()` whenever it needs more
actions.
"""

from __future__ import annotations

import numpy as np


class Policy:
    def __init__(self) -> None:
        # Load models or other heavy state here; this runs once per environment.
        pass

    def reset(self) -> None:
        """Called at the start of every episode. Clear per-episode state."""

    def infer(self, observation: dict, instruction: str) -> np.ndarray:
        """Return the next actions.

        observation:
            exterior_image    uint8 (H, W, 3) RGB, over-the-shoulder camera
            wrist_image       uint8 (H, W, 3) RGB, wrist camera
            joint_position    float32 (7,)  arm joint positions, radians
            gripper_position  float32 (1,)  0 = open, 1 = closed
            ee_pos            float32 (3,)  end-effector position
            ee_quat           float32 (4,)  end-effector orientation (w, x, y, z)
        instruction: the language instruction for this task.

        Returns float32 of shape (H, 8): H >= 1 actions executed in order at
        15 Hz before `infer` is called again. Each action is 7 target arm
        joint positions (radians) followed by a gripper command (above 0.5
        closes, otherwise opens).
        """
        # Placeholder: hold the current pose with the gripper open.
        action = np.concatenate([observation["joint_position"], [0.0]]).astype(np.float32)
        return action[None, :]

"""RoboLab inference client that forwards to the agent's policy server.

Runs inside the simulator process. It only relays observations and actions
over a WebSocket to `serve_policy.py`, so the agent's code never gets a handle
on the environment.

Follows the client contract in RoboLab's docs/policy.md and mirrors
policies/pi0_family/client.py for the default DROID joint-position
registration.
"""

from __future__ import annotations

import numpy as np

from robolab.core.task.instruction import InstructionInput, instruction_text
from robolab.eval.base_client import InferenceClient
from robolab.eval.websocket_transport import MsgPackWebSocketTransport

ACTION_DIM = 8  # 7 arm joint positions + 1 gripper command


class AgentPolicyClient(InferenceClient):
    # None = execute every action of a returned chunk before asking again, so
    # the policy decides its own replanning interval through the chunk length.
    open_loop_horizon = None

    def __init__(self, uri: str = "ws://127.0.0.1:8765", request_timeout: float | None = 300.0) -> None:
        super().__init__()
        self._uri = uri
        self._timeout = request_timeout
        self._transport = MsgPackWebSocketTransport(uri)
        print(f"[AgentPolicyClient] connecting to {uri} ...")
        metadata = self._transport.connect()
        print(f"[AgentPolicyClient] connected: {metadata}")

    # ---- transport ----------------------------------------------------

    def _request(self, message: dict) -> dict:
        reply = self._transport.request(message, timeout=self._timeout)
        if not isinstance(reply, dict):
            raise RuntimeError(f"policy server sent a malformed reply: {type(reply)!r}")
        if reply.get("type") == "error":
            raise RuntimeError(f"policy server error: {reply.get('message')}")
        return reply

    # ---- required hooks -----------------------------------------------

    def _extract_observation(self, raw_obs: dict, *, env_id: int = 0) -> dict:
        images = raw_obs["image_obs"]
        proprio = raw_obs["proprio_obs"]

        def one(value) -> np.ndarray:
            return value[env_id].clone().detach().cpu().numpy()

        return {
            "env_id": int(env_id),
            "exterior_image": one(images["over_shoulder_left_camera"]),
            "wrist_image": one(images["wrist_cam"]),
            "joint_position": one(proprio["arm_joint_pos"]).astype(np.float32),
            "gripper_position": one(proprio["gripper_pos"]).astype(np.float32),
            "ee_pos": one(proprio["ee_pos"]).astype(np.float32),
            "ee_quat": one(proprio["ee_quat"]).astype(np.float32),
        }

    def _pack_request(self, extracted_obs: dict, instruction: InstructionInput) -> dict:
        observation = {key: value for key, value in extracted_obs.items() if key != "env_id"}
        return {
            "type": "infer",
            "env_id": extracted_obs["env_id"],
            "observation": observation,
            "instruction": instruction_text(instruction),
        }

    def _query_server(self, request: dict) -> dict:
        return self._request(request)

    def _unpack_response(self, response: dict) -> np.ndarray:
        chunk = np.asarray(response["actions"], dtype=np.float32)
        if chunk.ndim == 1:
            chunk = chunk[None, :]
        if chunk.ndim != 2 or chunk.shape[0] < 1 or chunk.shape[1] != ACTION_DIM:
            raise ValueError(f"expected an action chunk of shape (H, {ACTION_DIM}), got {chunk.shape}")
        if not np.isfinite(chunk).all():
            raise ValueError("action chunk contains non-finite values")
        return chunk

    # ---- optional hooks -----------------------------------------------

    def _postprocess_chunk(self, chunk: np.ndarray) -> np.ndarray:
        # The DROID gripper action is binary: above 0.5 closes, otherwise opens.
        chunk = chunk.copy()
        chunk[..., -1] = (chunk[..., -1] > 0.5).astype(chunk.dtype)
        return chunk

    def _build_visualization(self, extracted_obs: dict) -> np.ndarray | None:
        return None

    # ---- lifecycle ----------------------------------------------------

    def reset(self, *, env_id: int | None = None) -> None:
        # Tell the server which policies to reset before clearing local chunks.
        env_ids = [env_id] if env_id is not None else sorted(self._chunks.keys() | {0})
        for one_env in env_ids:
            self._request({"type": "reset", "env_id": int(one_env)})
        super().reset(env_id=env_id)

    def close(self) -> None:
        self._transport.close()

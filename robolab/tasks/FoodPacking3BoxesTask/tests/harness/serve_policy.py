"""Policy server for the RoboLab Harbor tasks.

Loads the agent's `Policy` class from `<policy-dir>/policy.py` and serves it
over a WebSocket, so the policy runs in its own process and never shares
memory with the simulator.

    python serve_policy.py --policy-dir /workspace/agent_policy --port 8765

Wire protocol (MsgPack with NumPy arrays, same encoding as RoboLab's
`robolab.eval.websocket_transport` and OpenPI):

    server -> client, on connect:  {"type": "metadata", "action_dim": 8, ...}
    client -> server:              {"type": "reset", "env_id": int}
    server -> client:              {"type": "ok"}
    client -> server:              {"type": "infer", "env_id": int,
                                    "observation": {...}, "instruction": str}
    server -> client:              {"type": "actions", "actions": float32 (H, 8)}
    on any failure:                {"type": "error", "message": str}

One `Policy` instance is created per `env_id`, so parallel environments keep
separate state.

This file has no simulator dependencies: it needs only numpy, msgpack and
websockets.
"""

from __future__ import annotations

import argparse
import importlib.util
from pathlib import Path
import sys
import traceback
from typing import Any

import msgpack
import numpy as np
from websockets.sync.server import serve

ACTION_DIM = 8  # 7 arm joint positions + 1 gripper command


# ── MsgPack <-> NumPy (wire-compatible with robolab.eval.websocket_transport) ─
def _encode(obj: Any) -> Any:
    if isinstance(obj, np.ndarray):
        if obj.dtype.kind in ("V", "O", "c"):
            raise ValueError(f"Unsupported dtype: {obj.dtype}")
        obj = np.ascontiguousarray(obj)
        return {b"__ndarray__": True, b"data": obj.tobytes(), b"dtype": obj.dtype.str, b"shape": obj.shape}
    if isinstance(obj, np.generic):
        return {b"__npgeneric__": True, b"data": obj.item(), b"dtype": obj.dtype.str}
    raise TypeError(f"Unsupported type: {type(obj)!r}")


def _decode(obj: dict) -> Any:
    if b"__ndarray__" in obj:
        array = np.frombuffer(obj[b"data"], dtype=np.dtype(obj[b"dtype"])).copy()
        return array.reshape(tuple(obj[b"shape"]))
    if b"__npgeneric__" in obj:
        return np.dtype(obj[b"dtype"]).type(obj[b"data"])
    return obj


def pack(obj: Any) -> bytes:
    return msgpack.packb(obj, default=_encode)


def unpack(data: bytes) -> Any:
    return msgpack.unpackb(data, object_hook=_decode, strict_map_key=False)


# ── Loading and calling the agent's policy ───────────────────────────────────
def load_policy_class(policy_dir: Path):
    policy_file = policy_dir / "policy.py"
    if not policy_file.is_file():
        raise FileNotFoundError(f"{policy_file} not found")
    # Let policy.py import helper modules that sit next to it.
    sys.path.insert(0, str(policy_dir))
    spec = importlib.util.spec_from_file_location("agent_policy_module", policy_file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if not hasattr(module, "Policy"):
        raise AttributeError(f"{policy_file} must define a class named Policy")
    return module.Policy


def as_action_chunk(actions: Any) -> np.ndarray:
    """Coerce a policy's return value to a finite float32 (H, 8) array."""
    chunk = np.asarray(actions, dtype=np.float32)
    if chunk.ndim == 1:
        chunk = chunk[None, :]
    if chunk.ndim != 2 or chunk.shape[0] < 1 or chunk.shape[1] != ACTION_DIM:
        raise ValueError(f"Policy.infer must return shape (H, {ACTION_DIM}) or ({ACTION_DIM},), got {chunk.shape}")
    if not np.isfinite(chunk).all():
        raise ValueError("Policy.infer returned non-finite values")
    return chunk


class PolicyPool:
    """One Policy instance per parallel environment."""

    def __init__(self, policy_cls) -> None:
        self._cls = policy_cls
        self._policies: dict[int, Any] = {}

    def get(self, env_id: int):
        if env_id not in self._policies:
            self._policies[env_id] = self._cls()
        return self._policies[env_id]

    def handle(self, message: dict) -> dict:
        kind = message.get("type")
        env_id = int(message.get("env_id", 0))
        if kind == "reset":
            self.get(env_id).reset()
            return {"type": "ok"}
        if kind == "infer":
            actions = self.get(env_id).infer(message["observation"], str(message.get("instruction", "")))
            return {"type": "actions", "actions": as_action_chunk(actions)}
        raise ValueError(f"unknown message type: {kind!r}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--policy-dir", type=Path, default=Path("/workspace/agent_policy"))
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()

    pool = PolicyPool(load_policy_class(args.policy_dir.resolve()))
    # Build one policy up front so slow model loading happens before the port opens.
    pool.get(0)

    def handler(websocket) -> None:
        websocket.send(pack({"type": "metadata", "action_dim": ACTION_DIM, "protocol": "backdrive-robolab-v1"}))
        for raw in websocket:
            try:
                reply = pool.handle(unpack(raw))
            except Exception as exc:  # noqa: BLE001 - report every policy failure to the client
                traceback.print_exc()
                reply = {"type": "error", "message": f"{type(exc).__name__}: {exc}"}
            websocket.send(pack(reply))

    print(f"[serve_policy] serving {args.policy_dir} on ws://{args.host}:{args.port}", flush=True)
    with serve(handler, args.host, args.port, compression=None, max_size=None) as server:
        server.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())

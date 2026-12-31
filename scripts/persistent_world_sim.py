#!/usr/bin/env python3
from __future__ import annotations

import copy
import hashlib
import json
import math
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ZONE_A = "zone-a"
ZONE_B = "zone-b"
BORDER_X = 100.0
HALO_WIDTH = 10.0
TREASURY_ACCOUNT = "world:treasury"


class StaleFencingTokenError(PermissionError):
    pass


class IdempotencyConflictError(ValueError):
    pass


def owner_zone_for_x(x: float) -> str:
    if not math.isfinite(float(x)):
        raise ValueError("Entity position must be finite")
    return ZONE_A if float(x) < BORDER_X else ZONE_B


def is_in_border_halo(x: float) -> bool:
    return (BORDER_X - HALO_WIDTH) <= float(x) <= (BORDER_X + HALO_WIDTH)


def _payload_sha(payload: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()


def _write_json_atomic(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=".pw-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(data, handle, indent=2, sort_keys=True, ensure_ascii=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except Exception:
        Path(tmp_name).unlink(missing_ok=True)
        raise


@dataclass
class LeaseRecord:
    entity_id: str
    owner_zone: str
    fencing_token: int
    handoff_target: str | None = None


class LeaseTable:
    def __init__(self) -> None:
        self._leases: dict[str, LeaseRecord] = {}

    def acquire(self, entity_id: str, zone_id: str) -> LeaseRecord:
        cur = self._leases.get(entity_id)
        rec = LeaseRecord(entity_id=entity_id, owner_zone=zone_id, fencing_token=(1 if cur is None else cur.fencing_token + 1))
        self._leases[entity_id] = rec
        return rec

    def current(self, entity_id: str) -> LeaseRecord:
        if entity_id not in self._leases:
            raise KeyError(f"Unknown lease for entity: {entity_id}")
        return self._leases[entity_id]

    def validate_write(self, entity_id: str, zone_id: str, fencing_token: int) -> None:
        rec = self.current(entity_id)
        if int(fencing_token) < rec.fencing_token or rec.owner_zone != zone_id:
            raise StaleFencingTokenError(
                f"Rejected stale write for {entity_id} from {zone_id} token={fencing_token}; active owner={rec.owner_zone} token={rec.fencing_token}"
            )

    def to_dict(self) -> dict[str, dict[str, Any]]:
        return {
            eid: {"entity_id": r.entity_id, "owner_zone": r.owner_zone, "fencing_token": r.fencing_token, "handoff_target": r.handoff_target}
            for eid, r in sorted(self._leases.items())
        }

    @classmethod
    def from_dict(cls, raw: dict[str, dict[str, Any]]) -> LeaseTable:
        tbl = cls()
        for eid, it in raw.items():
            tbl._leases[eid] = LeaseRecord(str(it["entity_id"]), str(it["owner_zone"]), int(it["fencing_token"]), it.get("handoff_target"))
        return tbl


class WorldWAL:
    def __init__(self, wal_path: Path, snapshot_path: Path) -> None:
        self.wal_path, self.snapshot_path, self.seq = Path(wal_path), Path(snapshot_path), 0
        self.wal_path.parent.mkdir(parents=True, exist_ok=True)
        if self.wal_path.is_file() and (entries := self.read_entries()):
            self.seq = int(entries[-1]["seq"])

    def append(self, op: str, payload: dict[str, Any]) -> dict[str, Any]:
        self.seq += 1
        body = {"seq": self.seq, "op": op, "payload": payload}
        entry = {**body, "sha256": _payload_sha(body)}
        with self.wal_path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(entry, sort_keys=True, ensure_ascii=False) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        return entry

    def read_entries(self, *, after_seq: int = 0) -> list[dict[str, Any]]:
        if not self.wal_path.is_file():
            return []
        out: list[dict[str, Any]] = []
        for line in self.wal_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            if _payload_sha({"seq": row["seq"], "op": row["op"], "payload": row["payload"]}) != row.get("sha256"):
                raise ValueError(f"Corrupted WAL record at seq={row.get('seq')}")
            if int(row["seq"]) > after_seq:
                out.append(row)
        return out

    def write_snapshot(self, state_dict: dict[str, Any]) -> dict[str, Any]:
        snap = {"last_wal_seq": self.seq, "state": copy.deepcopy(state_dict)}
        snap["sha256"] = _payload_sha(snap)
        _write_json_atomic(self.snapshot_path, snap)
        return snap

    def read_snapshot(self) -> dict[str, Any] | None:
        if not self.snapshot_path.is_file():
            return None
        snap = json.loads(self.snapshot_path.read_text(encoding="utf-8"))
        if _payload_sha({"last_wal_seq": snap["last_wal_seq"], "state": snap["state"]}) != snap.get("sha256"):
            raise ValueError("Corrupted persistent world snapshot checksum")
        return snap


@dataclass
class WorldState:
    entities: dict[str, dict[str, Any]] = field(default_factory=dict)
    balances: dict[str, int] = field(default_factory=lambda: {TREASURY_ACCOUNT: 1_000_000})
    initial_supply: int = 1_000_000
    ledger: list[dict[str, Any]] = field(default_factory=list)
    idempotency: dict[str, dict[str, Any]] = field(default_factory=dict)
    leases: LeaseTable = field(default_factory=LeaseTable)
    pending_handoffs: dict[str, dict[str, Any]] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "entities": copy.deepcopy(self.entities), "balances": dict(self.balances),
            "initial_supply": self.initial_supply, "ledger": copy.deepcopy(self.ledger),
            "idempotency": copy.deepcopy(self.idempotency), "leases": self.leases.to_dict(),
            "pending_handoffs": copy.deepcopy(self.pending_handoffs),
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> WorldState:
        return cls(
            entities=copy.deepcopy(raw["entities"]), balances=dict(raw["balances"]),
            initial_supply=int(raw["initial_supply"]), ledger=copy.deepcopy(raw["ledger"]),
            idempotency=copy.deepcopy(raw["idempotency"]), leases=LeaseTable.from_dict(raw["leases"]),
            pending_handoffs=copy.deepcopy(raw.get("pending_handoffs") or {}),
        )


def _units(value: Any) -> int | None:
    if type(value) is int:
        return value
    if isinstance(value, str):
        try:
            return int(value)
        except ValueError:
            return None
    return None


def verify_ledger_conservation(ledger: list[dict[str, Any]], balances: dict[str, int], initial_supply: int) -> dict[str, Any]:
    errors: list[str] = []
    supply = _units(initial_supply)
    if supply is None or supply < 0:
        errors.append("invalid_initial_supply")
    expected = {TREASURY_ACCOUNT: supply or 0}
    total = 0
    seen_keys: set[str] = set()
    for idx, row in enumerate(ledger):
        if not isinstance(row, dict):
            errors.append(f"invalid_entry:{idx}")
            continue
        ikey = row.get("idempotency_key")
        if not isinstance(ikey, str) or not ikey.strip():
            errors.append(f"missing_idempotency_key:{idx}")
        elif ikey in seen_keys:
            errors.append(f"duplicate_idempotency_key:{ikey}")
        else:
            seen_keys.add(ikey)
        debit, credit = row.get("debit_account"), row.get("credit_account")
        if not all(isinstance(acct, str) and acct.strip() for acct in (debit, credit)):
            errors.append(f"missing_account:{idx}")
            continue
        if debit == credit:
            errors.append(f"self_transfer:{idx}")
        amt = _units(row.get("amount"))
        if amt is None or amt <= 0:
            errors.append(f"non_positive_amount:{idx}" if amt is not None else f"invalid_amount:{idx}")
            continue
        total += amt
        expected[debit] = expected.get(debit, 0) - amt
        if expected[debit] < 0:
            errors.append(f"unfunded_transfer:{idx}")
        expected[credit] = expected.get(credit, 0) + amt
    actual = {acct: _units(value) for acct, value in balances.items()}
    for acct, bal in actual.items():
        if not isinstance(acct, str) or not acct.strip() or bal is None:
            errors.append(f"invalid_balance:{acct}")
        elif bal < 0:
            errors.append(f"negative_balance:{acct}:{bal}")
    balance_sum = sum(v for v in actual.values() if v is not None)
    if balance_sum != supply:
        errors.append(f"supply_drift:{balance_sum}!={initial_supply}")
    for acct in sorted(expected.keys() | actual.keys(), key=str):
        if actual.get(acct, 0) != expected.get(acct, 0):
            errors.append(f"double_entry_imbalance:{acct}:{actual.get(acct, 0)}!={expected.get(acct, 0)}")
    return {
        "valid": not errors, "total_debit": total, "total_credit": total,
        "balance_sum": balance_sum, "initial_supply": supply, "entry_count": len(ledger), "errors": errors,
    }


def evaluate_population_balance(
    zone_loads: dict[str, dict[str, Any]], *, max_ccu_per_zone: int = 100, max_tick_ms: float = 25.0,
) -> dict[str, Any]:
    actions: list[dict[str, Any]] = []
    for zone_id, stats in sorted(zone_loads.items()):
        ccu, tick_ms = int(stats.get("ccu", 0)), float(stats.get("tick_ms", 0.0))
        if ccu > max_ccu_per_zone or tick_ms > max_tick_ms:
            actions.append({
                "zone_id": zone_id, "action": "spawn_overflow_shard", "ccu": ccu, "tick_ms": tick_ms,
                "overflow_shards_requested": max(1, (ccu - 1) // max_ccu_per_zone), "preserve_party_cohesion": True,
            })
    return {"balanced": not actions, "rebalance_triggered": bool(actions), "actions": actions}


class PersistentWorldCluster:
    def __init__(self, work_dir: Path, *, initial_supply: int = 1_000_000) -> None:
        self.work_dir = Path(work_dir)
        self.wal = WorldWAL(self.work_dir / "world.wal.jsonl", self.work_dir / "world.snapshot.json")
        self.state = WorldState(initial_supply=initial_supply, balances={TREASURY_ACCOUNT: initial_supply})

    def _apply_event(self, op: str, payload: dict[str, Any]) -> None:
        if op == "SPAWN":
            eid, zone = str(payload["entity_id"]), str(payload["zone_id"])
            self.state.leases._leases[eid] = LeaseRecord(eid, zone, int(payload["fencing_token"]))
            self.state.entities[eid] = {"entity_id": eid, "x": float(payload["x"]), "zone_id": zone, "inventory": list(payload.get("inventory") or []), "xp": int(payload.get("xp", 0))}
            self.state.balances.setdefault(eid, 0)
        elif op == "MOVE":
            eid, x = payload["entity_id"], float(payload["x"])
            self.state.leases.validate_write(eid, owner_zone_for_x(x), payload["fencing_token"])
            if eid in self.state.pending_handoffs:
                raise StaleFencingTokenError(f"Entity {eid} frozen during 2-phase handoff")
            self.state.entities[eid]["x"] = x
        elif op == "MUTATE":
            eid, ikey, fp = str(payload["entity_id"]), str(payload["idempotency_key"]), str(payload["fingerprint"])
            if ikey in self.state.idempotency:
                return
            ent = self.state.entities[eid]
            if payload.get("x") is not None:
                ent["x"] = float(payload["x"])
            if payload.get("add_item"):
                ent["inventory"].append(str(payload["add_item"]))
            ent["xp"] = int(ent["xp"]) + int(payload.get("xp_delta", 0))
            reward = int(payload.get("gold_reward", 0))
            if reward > 0:
                self.state.balances[TREASURY_ACCOUNT] -= reward
                self.state.balances[eid] = self.state.balances.get(eid, 0) + reward
                self.state.ledger.append({
                    "debit_account": TREASURY_ACCOUNT, "credit_account": eid, "currency": "gold",
                    "amount": reward, "idempotency_key": ikey, "fencing_token": int(payload["fencing_token"]),
                })
            self.state.idempotency[ikey] = {"entity_id": eid, "fingerprint": fp, "result": {"applied": True, "gold_reward": reward, "xp": ent["xp"]}}
        elif op == "HANDOFF_PREPARE":
            eid = str(payload["entity_id"])
            self.state.pending_handoffs[eid] = dict(payload)
            self.state.leases.current(eid).handoff_target = str(payload["to_zone"])
        elif op == "HANDOFF_COMMIT":
            eid, to_zone = str(payload["entity_id"]), str(payload["to_zone"])
            self.state.leases._leases[eid] = LeaseRecord(eid, to_zone, int(payload["fencing_token"]))
            self.state.entities[eid]["zone_id"] = to_zone
            self.state.entities[eid]["x"] = float(payload["new_x"])
            self.state.pending_handoffs.pop(eid, None)

    def spawn_player(self, entity_id: str, x: float = 20.0) -> LeaseRecord:
        zone = owner_zone_for_x(x)
        lease = self.state.leases.acquire(entity_id, zone)
        payload = {"entity_id": entity_id, "x": float(x), "zone_id": zone, "fencing_token": lease.fencing_token}
        if self.wal.seq == 0:
            payload["initial_supply"] = self.state.initial_supply
        self.wal.append("SPAWN", payload)
        self._apply_event("SPAWN", payload)
        return lease

    def mutate_entity(
        self, entity_id: str, zone_id: str, fencing_token: int, idempotency_key: str, *,
        new_x: float | None = None, add_item: str | None = None, xp_delta: int = 0, gold_reward: int = 0,
    ) -> dict[str, Any]:
        self.state.leases.validate_write(entity_id, zone_id, fencing_token)
        if entity_id in self.state.pending_handoffs:
            raise StaleFencingTokenError(f"Entity {entity_id} frozen during 2-phase handoff")
        req = {"entity_id": entity_id, "new_x": new_x, "add_item": add_item, "xp_delta": int(xp_delta), "gold_reward": int(gold_reward)}
        fp = _payload_sha(req)
        if idempotency_key in self.state.idempotency:
            cached = self.state.idempotency[idempotency_key]
            if cached["fingerprint"] != fp or cached["entity_id"] != entity_id:
                raise IdempotencyConflictError(f"Idempotency key payload mismatch: {idempotency_key}")
            return {**cached["result"], "deduplicated": True}
        if new_x is not None and owner_zone_for_x(new_x) != zone_id:
            raise ValueError("Cross-zone movement requires handoff_entity")
        if gold_reward < 0 or self.state.balances[TREASURY_ACCOUNT] < gold_reward:
            raise ValueError("Invalid or unfunded gold_reward")
        payload = {
            "entity_id": entity_id, "zone_id": zone_id, "fencing_token": int(fencing_token),
            "idempotency_key": idempotency_key, "fingerprint": fp, "x": new_x,
            "add_item": add_item, "xp_delta": int(xp_delta), "gold_reward": int(gold_reward),
        }
        self.wal.append("MUTATE", payload)
        self._apply_event("MUTATE", payload)
        return {**self.state.idempotency[idempotency_key]["result"], "deduplicated": False}

    def handoff_entity(self, entity_id: str, new_x: float, *, crash_after_prepare: bool = False) -> LeaseRecord:
        cur = self.state.leases.current(entity_id)
        if entity_id in self.state.pending_handoffs:
            raise StaleFencingTokenError(f"Entity {entity_id} frozen during 2-phase handoff")
        to_zone = owner_zone_for_x(new_x)
        if to_zone == cur.owner_zone:
            payload = {"entity_id": entity_id, "x": float(new_x), "fencing_token": cur.fencing_token}
            self.wal.append("MOVE", payload)
            self._apply_event("MOVE", payload)
            return cur
        prep = {"entity_id": entity_id, "from_zone": cur.owner_zone, "to_zone": to_zone, "from_token": cur.fencing_token, "new_x": float(new_x)}
        self.wal.append("HANDOFF_PREPARE", prep)
        self._apply_event("HANDOFF_PREPARE", prep)
        if crash_after_prepare:
            raise RuntimeError(f"Simulated mid-handoff server crash for {entity_id}")
        commit = {"entity_id": entity_id, "from_zone": cur.owner_zone, "to_zone": to_zone, "fencing_token": cur.fencing_token + 1, "new_x": float(new_x)}
        self.wal.append("HANDOFF_COMMIT", commit)
        self._apply_event("HANDOFF_COMMIT", commit)
        return self.state.leases.current(entity_id)

    def snapshot(self) -> dict[str, Any]:
        return self.wal.write_snapshot(self.state.to_dict())

    def recover_from_crash(self) -> dict[str, Any]:
        snap = self.wal.read_snapshot()
        last_seq = int(snap["last_wal_seq"]) if snap is not None else 0
        tail = self.wal.read_entries(after_seq=last_seq)
        self.wal.seq = max(self.wal.seq, last_seq)
        if snap is not None:
            self.state = WorldState.from_dict(snap["state"])
        else:
            opening = tail[0]["payload"] if tail and tail[0]["op"] == "SPAWN" else {}
            supply = opening.get("initial_supply", self.state.initial_supply)
            self.state = WorldState(initial_supply=supply, balances={TREASURY_ACCOUNT: supply})
        for row in tail:
            self._apply_event(str(row["op"]), dict(row["payload"]))
        completed_handoffs: list[str] = []
        for eid, prep in list(self.state.pending_handoffs.items()):
            commit = {
                "entity_id": eid, "from_zone": prep["from_zone"], "to_zone": prep["to_zone"],
                "fencing_token": int(prep["from_token"]) + 1, "new_x": float(prep["new_x"]),
            }
            self.wal.append("HANDOFF_COMMIT", commit)
            self._apply_event("HANDOFF_COMMIT", commit)
            completed_handoffs.append(eid)
        for eid, entity in self.state.entities.items():
            if owner_zone_for_x(entity["x"]) != self.state.leases.current(eid).owner_zone:
                self.handoff_entity(eid, entity["x"])
        return {
            "snapshot_seq": last_seq, "replayed_wal_entries": len(tail),
            "completed_interrupted_handoffs": completed_handoffs, "active_leases": self.state.leases.to_dict(),
        }

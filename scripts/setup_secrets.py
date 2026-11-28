"""Safely populate .env with MARITIME_API_KEY and OPENROUTER_API_KEY without ever printing secrets."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Dict

import httpx
from maritime import Maritime

ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = ROOT / ".env"


def read_env() -> Dict[str, str]:
    out: Dict[str, str] = {}
    if ENV_PATH.exists():
        for ln in ENV_PATH.read_text(encoding="utf-8").splitlines():
            s = ln.strip()
            if s and not s.startswith("#") and "=" in s:
                k, v = s.split("=", 1)
                out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def write_env(vals: Dict[str, str]) -> None:
    lines = [f"{k}={v}" for k, v in vals.items() if v]
    ENV_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    env = read_env()

    if not env.get("MARITIME_API_KEY"):
        cli = shutil.which("maritime") or shutil.which("maritime.cmd")
        if not cli:
            raise SystemExit("maritime CLI not found")
        p = subprocess.run([cli, "keys", "create", "--name", "signalbefore-sdk", "--json"], capture_output=True, text=True, timeout=20)
        if p.returncode != 0:
            raise SystemExit(f"maritime keys create failed: {p.stderr.strip()}")
        kd = json.loads(p.stdout)
        raw_key = (
            kd.get("raw_key")
            or kd.get("rawKey")
            or kd.get("api_key")
            or kd.get("key")
            or (kd.get("data") or {}).get("raw_key")
            or (kd.get("data") or {}).get("rawKey")
        )
        if not raw_key:
            raise SystemExit(f"Could not locate key field in keys create response: {list(kd.keys())}")
        env["MARITIME_API_KEY"] = str(raw_key).strip()

    if not env.get("OPENROUTER_API_KEY"):
        mcp_cfg = json.loads((Path.home() / ".gemini" / "config" / "mcp_config.json").read_text(encoding="utf-8"))
        ph = mcp_cfg["mcpServers"]["prompthack"]
        headers = {
            **ph.get("headers", {}),
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        r = httpx.post(
            ph["serverUrl"],
            headers=headers,
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "get_my_credits", "arguments": {}}},
            timeout=15.0,
        )
        r.raise_for_status()
        cd = json.loads(r.json()["result"]["content"][0]["text"])
        code = (cd.get("credits") or [{}])[0].get("code")
        if not code:
            raise SystemExit("PromptHack OpenRouter credit not approved/found")
        env["OPENROUTER_API_KEY"] = str(code).strip()

    write_env(env)
    client = Maritime(api_key=env["MARITIME_API_KEY"])
    agents = client.agents.list()
    print(f"MARITIME_API_KEY saved: {bool(env.get('MARITIME_API_KEY'))}, OPENROUTER_API_KEY saved: {bool(env.get('OPENROUTER_API_KEY'))}")
    print(f"Maritime SDK auth verified OK (existing agents: {len(agents)})")


if __name__ == "__main__":
    main()

"""One disposable container per tool call. No mounts, credentials or application network."""
import asyncio
import json
import secrets
import subprocess

from .workflow import Invalid, canonical, decode, require

IMAGE = "node:22-bookworm-slim@sha256:bb1bfa8eeb0ecbb463fc52f1b689d147b73f53cc57ab6cf0d22eb27504e27070"

# Executed by the isolated runtime only. The host checks every frame independently.
_RUNNER = """
const lines = require('node:readline').createInterface({input:process.stdin})[Symbol.asyncIterator]();
const receive = async () => JSON.parse((await lines.next()).value);
const send = value => process.stdout.write(JSON.stringify(value)+'\\n');
(async () => {
  const {code, args} = await receive();
  const read = async (route, body) => {
    send({route,body});
    return receive();
  };
  const entry = new (Object.getPrototypeOf(async()=>{}).constructor)('api', '"use strict";\\n'+code);
  send({result:await entry({...args, read})});
})().catch(() => {process.exitCode=1; process.stdin.destroy()});
"""


async def execute(code, args, reply):
    name = "wollie-read-" + secrets.token_hex(12)
    proc = await asyncio.create_subprocess_exec(
        "docker", "run", "--pull=never", "--rm", "--name", name,
        "--network=none", "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges",
        "--user=65534:65534", "--pids-limit=24", "--memory=128m", "--cpus=0.5",
        "--log-driver=none", "-i", "--entrypoint=node", IMAGE,
        "--permission", "--max-old-space-size=48", "-e", _RUNNER,
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL, limit=32768)

    async def send(value):
        proc.stdin.write(canonical(value) + b"\n")
        await proc.stdin.drain()

    try:
        async with asyncio.timeout(65):
            await send({"code": code, "args": args})
            for index in range(9):
                frame = decode(await proc.stdout.readline())
                require(type(frame) is dict, "Bad frame")
                if set(frame) == {"result"}:
                    proc.stdin.close()
                    require(not await proc.stdout.read(1) and await proc.wait() == 0, "Invalid completion")
                    return frame["result"]
                require(set(frame) == {"route", "body"} and index < 8, "Read budget exceeded")
                response = await asyncio.to_thread(reply, frame["route"], frame["body"])
                require(len(canonical(response)) <= 65536, "Reply too large")
                await send(response)
    except (TimeoutError, ValueError, OSError, RecursionError):
        raise Invalid("Read failed or was refused by the host") from None
    finally:
        if proc.returncode is None:
            proc.stdin.close()
            subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=10)
            if proc.returncode is None:
                try:
                    proc.kill()
                except ProcessLookupError:
                    pass
            await proc.wait()

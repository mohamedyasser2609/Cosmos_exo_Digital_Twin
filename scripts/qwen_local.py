"""Start project-local Ollama and verify both roles before serving the API."""
import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import subprocess
import runpy
import time

import httpx

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / ".cosmos-local"
MODEL = "qwen2.5:7b"
HOST = "127.0.0.1:11434"


def installed():
    with httpx.Client(trust_env=False, timeout=4) as client:
        result = client.get(f"http://{HOST}/api/tags")
        result.raise_for_status()
        return {row["name"] for row in result.json()["models"]}


@contextmanager
def runtime():
    """Reuse a running local service. Stop only a process we started ourselves."""
    process = None
    try:
        try:
            tags = installed()
        except httpx.ConnectError:
            binary = LOCAL / "ollama/bin/ollama"
            if not binary.is_file():
                raise RuntimeError("No local runtime. Install Ollama and pull qwen2.5:7b.")
            # Do not give the model process clinical API settings or credentials.
            env = {key: os.environ[key] for key in ("PATH", "LANG", "LD_LIBRARY_PATH",
                   "CUDA_VISIBLE_DEVICES", "TMPDIR") if key in os.environ}
            env.update(HOME=str(LOCAL), OLLAMA_HOST=HOST, OLLAMA_NO_CLOUD="1",
                       OLLAMA_MODELS=str(LOCAL / "models"), OLLAMA_NUM_PARALLEL="1")
            process = subprocess.Popen([str(binary), "serve"], env=env, cwd=LOCAL)
            for _ in range(60):
                if process.poll() is not None:
                    raise RuntimeError("Ollama failed to start")
                time.sleep(.5)
                try:
                    tags = installed()
                    break
                except httpx.ConnectError:
                    continue
            else:
                raise RuntimeError("Timed out starting local Ollama")
        if MODEL not in tags:
            raise RuntimeError(f"{MODEL} missing from the running Ollama service")
        yield
    finally:
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def check():
    # Exercise the actual routing code on a simulated visit. Do not write a
    # report or create a grant. A deterministic fallback must fail this check.
    from src.context.investigation import investigate, synthesize
    from src.api.copilot import hardware_summary
    from src.ai.history import forecast_speed
    from src.db import PatientIsolatedRepository
    from src.sessions.analysis import historical

    repo = PatientIsolatedRepository()
    pid = "SIM_P016"
    profile = repo.get_patient(pid)
    sessions = repo.get_sessions(pid)
    visit = next(r for r in sessions if r.session_id == "SIM_P016_S08")
    if profile.provenance != "simulated" or visit.provenance != "simulated":
        raise RuntimeError("Expected simulation data")
    analysis = historical(repo, pid, visit.session_id)
    start = time.monotonic()
    plan = investigate(analysis, visit, "auto")
    if plan["investigation_mode"] != "local_model" or plan["evidence_status"] != "retrieved":
        raise RuntimeError(f"Role 1 or RAG unavailable: {plan['investigation_mode']}, {plan['evidence_status']}")
    forecast = forecast_speed(profile, sessions, visit.session_number,
                              contextual=plan["focus"] == "assistance")
    report = synthesize(plan, forecast, hardware_summary(analysis, visit), analysis)
    if report["synthesis_mode"] != "local_model":
        raise RuntimeError(f"Role 2 unavailable: {report['synthesis_mode']}")
    print(f"{MODEL} ran both roles in {time.monotonic()-start:.1f}s with "
          f"{len(plan['evidence']['passages'])} SCI research matches.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve", action="store_true", help="Start the configured API after verification")
    args = parser.parse_args()
    os.environ["COSMOS_LOCAL_MODEL"] = MODEL
    with runtime():
        check()
        if args.serve:
            # Reuse the verified in-memory research index in the API process.
            runpy.run_module("src.api", run_name="__main__")


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, httpx.HTTPError) as exc:
        raise SystemExit(str(exc)) from None

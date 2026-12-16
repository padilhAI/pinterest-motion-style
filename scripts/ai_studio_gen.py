#!/usr/bin/env python3
"""
Economical Google AI Studio Image Generator (models/gemini-2.5-flash-image).
Cost-conscious design:
- Never prints or logs API keys
- Supports --pilot mode (generates 1st item only & prints exact usageMetadata)
- Idempotent resume (skips existing files)
- Bounded retries (max 3 attempts on transient HTTP 503/429)
- Writes clean secret-free consumption log to $API_USAGE_LOG_DIR (default ~/.cache/pinterest-motion-style/usage-logs/)

Usage:
  python3 ai_studio_gen.py --spec prompts.json -o ./assets/raw --task-id my-video --pilot
  python3 ai_studio_gen.py --spec prompts.json -o ./assets/raw --task-id my-video
"""

import argparse
import base64
import datetime
import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_MODEL = "gemini-2.5-flash-image"
CONSUMO_DIR = Path(os.environ.get("API_USAGE_LOG_DIR", str(Path.home() / ".cache" / "pinterest-motion-style" / "usage-logs")))
EST_USD_PER_M_IMG_TOKENS = 30.0


def load_api_key() -> str:
    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if key:
        return key
    for p in [Path.home() / ".gemini" / ".env", Path.cwd() / ".env"]:
        if p.exists():
            m = re.search(
                r'(?:GEMINI_API_KEY|GOOGLE_API_KEY)\s*=\s*["\']?([A-Za-z0-9_\-]+)["\']?',
                p.read_text(errors="ignore"),
            )
            if m:
                return m.group(1)
    raise SystemExit("ERROR: GEMINI_API_KEY / GOOGLE_API_KEY not found in environment or configured files.")


def generate_one(key: str, model: str, prompt: str, max_retries: int = 3):
    # A chave vai no cabeçalho x-goog-api-key, nunca na URL (URL aparece em log, proxy e mensagem de erro).
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    body = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseModalities": ["IMAGE"]},
    }).encode()
    for attempt in range(1, max_retries + 1):
        try:
            req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json", "x-goog-api-key": key}, method="POST")
            with urllib.request.urlopen(req, timeout=90) as resp:
                data = json.loads(resp.read().decode())
            u = data.get("usageMetadata", {})
            raw_bytes = None
            for cand in data.get("candidates", []):
                for part in cand.get("content", {}).get("parts", []):
                    if "inlineData" in part:
                        raw_bytes = base64.b64decode(part["inlineData"]["data"])
                        break
            if raw_bytes is None:
                raise RuntimeError("No inlineData image returned by API")
            return raw_bytes, {
                "promptTokens": int(u.get("promptTokenCount", 0)),
                "imageTokens": int(u.get("candidatesTokenCount", 0)),
                "totalTokens": int(u.get("totalTokenCount", 0)),
            }
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and attempt < max_retries:
                wait = 4 * attempt
                print(f"  Transient HTTP {e.code}, retry {attempt}/{max_retries-1} in {wait}s...")
                time.sleep(wait)
                continue
            raise


def write_consumo_log(task_id: str, model: str, records: list):
    CONSUMO_DIR.mkdir(parents=True, exist_ok=True)
    now = datetime.datetime.now().astimezone()
    tot_prompt = sum(r["promptTokens"] for r in records)
    tot_img = sum(r["imageTokens"] for r in records)
    est_usd = (tot_img / 1_000_000.0) * EST_USD_PER_M_IMG_TOKENS
    log_path = CONSUMO_DIR / f"{now.strftime('%Y-%m-%d')}_{task_id}.md"
    content = (
        f"# Registro de Consumo de API — {task_id}\n\n"
        f"- **Identificador:** `{task_id}`\n"
        f"- **Data/Fuso:** `{now.strftime('%Y-%m-%d %H:%M %z')}`\n"
        f"- **Serviço / Modelo:** Google AI Studio (`models/{model}`)\n"
        f"- **Volume medido (`usageMetadata`):** {len(records)} imagem(ns) | "
        f"`{tot_prompt}` prompt tokens + `{tot_img}` image output tokens\n"
        f"- **Status:** Estimado (não faturado confirmado)\n"
        f"- **Custo estimado:** ~US$ {est_usd:.3f} USD (ref. $30/1M image output tokens; saldo indisponível via API)\n"
        f"- **Fonte:** `usageMetadata` oficial da Gemini API\n"
    )
    log_path.write_text(content)
    return log_path, est_usd


def main():
    p = argparse.ArgumentParser(description="Economical Google AI Studio editorial image generator")
    p.add_argument("--spec", required=True, help="JSON dict {name: prompt} or list [{name, prompt}]")
    p.add_argument("-o", "--output", required=True, help="Output directory for raw PNGs")
    p.add_argument("--model", default=DEFAULT_MODEL)
    p.add_argument("--task-id", default="motion-assets")
    p.add_argument("--pilot", action="store_true", help="Generate only the first pending image and report usage")
    args = p.parse_args()

    spec_raw = json.loads(Path(args.spec).read_text())
    items = list(spec_raw.items()) if isinstance(spec_raw, dict) else [(x["name"], x["prompt"]) for x in spec_raw]

    out_dir = Path(args.output)
    out_dir.mkdir(parents=True, exist_ok=True)
    usage_file = out_dir.parent / "usage_log.json"
    existing_records = []
    if usage_file.exists():
        existing_records = json.loads(usage_file.read_text()).get("records", [])
    recorded_names = {r["name"] for r in existing_records}

    key = load_api_key()
    generated_now = 0
    for name, prompt in items:
        dest = out_dir / f"{name}.png"
        if dest.exists():
            print(f"SKIP existing: {dest.name}")
            continue
        raw, usage = generate_one(key, args.model, prompt)
        dest.write_bytes(raw)
        rec = {"name": name, **usage}
        if name not in recorded_names:
            existing_records.append(rec)
            recorded_names.add(name)
        print(f"OK {name}: {len(raw)//1024} KB | tokens={usage}")
        generated_now += 1
        if args.pilot:
            print("PILOT MODE COMPLETE: inspect image visually before running full batch.")
            break
        time.sleep(0.8)

    usage_file.write_text(json.dumps({"model": args.model, "records": existing_records}, indent=2))
    if existing_records:
        log_path, est_usd = write_consumo_log(args.task_id, args.model, existing_records)
        print(f"Logged usage -> {log_path} (est. ~US$ {est_usd:.3f}, {len(existing_records)} image(s) total)")


if __name__ == "__main__":
    main()

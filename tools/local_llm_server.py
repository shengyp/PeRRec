"""Lightweight local GPU LLM inference server (Ollama /api/chat & OpenAI /v1/chat/completions compatible).

Serves locally cached Hugging Face nutrition & general LLMs on RTX 5070 Ti directly from D:\\第三个工作\\hf_cache
so NutriGraph (http://127.0.0.1:8765) can invoke them live via http://127.0.0.1:11434/api/chat.
"""
from __future__ import annotations

import gc
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import threading
import time

# Keep all Hugging Face caches strictly on D drive
os.environ["HF_HOME"] = r"D:\第三个工作\hf_cache"
os.environ["HUGGINGFACE_HUB_CACHE"] = r"D:\第三个工作\hf_cache\hub"
os.environ["HF_DEACTIVATE_ASYNC_LOAD"] = "1"
os.environ["TOKENIZERS_PARALLELISM"] = "false"

from huggingface_hub import snapshot_download
from peft import PeftModel
from safetensors.torch import load_file
import torch
from transformers import (
    AutoConfig,
    AutoProcessor,
    AutoTokenizer,
    LlamaForCausalLM,
    Qwen2ForCausalLM,
    Qwen2VLForConditionalGeneration,
)

HOST = os.environ.get("LOCAL_LLM_HOST", "127.0.0.1")
PORT = int(os.environ.get("LOCAL_LLM_PORT", "11434"))
MAX_NEW_TOKENS = int(os.environ.get("LOCAL_LLM_MAX_TOKENS", "512"))

SUPPORTED_MODELS = {
    "FoodyLLM-8B": {"family": "llama", "adapter": "FoodyLLM-8B", "repo": "Matej/FoodyLLM"},
    "FoodSEM-LLM": {"family": "llama", "adapter": "FoodSEM-LLM", "repo": "Matej/FoodSEM-LLM"},
    "Llama-3-8B-Instruct": {"family": "llama", "adapter": None, "repo": "unsloth/llama-3-8b-Instruct-bnb-4bit"},
    "Qwen2.5-7B-Instruct": {"family": "qwen25", "adapter": None, "repo": "unsloth/Qwen2.5-7B-Instruct-bnb-4bit"},
    "food-Qwen2-VL-2B": {"family": "food_vl", "adapter": None, "repo": "AdaptLLM/food-Qwen2-VL-2B-Instruct"},
}


def _load_via_state_dict(repo: str, model_cls, dtype=torch.float16):
    snap_dir = Path(snapshot_download(repo, local_files_only=True))
    shards = sorted(snap_dir.glob("*.safetensors"))
    if not shards:
        raise FileNotFoundError(f"No .safetensors files in {snap_dir}")
    sd = {}
    for s in shards:
        sd.update(load_file(str(s), device="cpu"))
    cfg = AutoConfig.from_pretrained(str(snap_dir))
    model = model_cls.from_pretrained(
        None,
        config=cfg,
        state_dict=sd,
        device_map={"": 0},
        dtype=dtype,
    )
    del sd
    gc.collect()
    model.eval()
    return model, str(snap_dir)


class ModelManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.active_family: str | None = None
        self.model = None
        self.tokenizer = None
        self.processor = None

    def _unload(self) -> None:
        if self.model is not None:
            del self.model
            self.model = None
        if self.tokenizer is not None:
            del self.tokenizer
            self.tokenizer = None
        if self.processor is not None:
            del self.processor
            self.processor = None
        self.active_family = None
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()

    def ensure_family(self, family: str) -> None:
        if self.active_family == family and self.model is not None:
            return
        self._unload()
        t0 = time.perf_counter()
        if family == "llama":
            base_repo = "unsloth/llama-3-8b-Instruct-bnb-4bit"
            print(f"[LLM] Loading {base_repo} + FoodyLLM & FoodSEM LoRA adapters...", flush=True)
            base_model, snap_dir = _load_via_state_dict(base_repo, LlamaForCausalLM, dtype=torch.float16)
            tok = AutoTokenizer.from_pretrained(snap_dir)
            if tok.pad_token is None:
                tok.pad_token = tok.eos_token
            foody_dir = snapshot_download("Matej/FoodyLLM", local_files_only=True)
            sem_dir = snapshot_download("Matej/FoodSEM-LLM", local_files_only=True)
            peft_model = PeftModel.from_pretrained(base_model, foody_dir, adapter_name="FoodyLLM-8B")
            peft_model.load_adapter(sem_dir, adapter_name="FoodSEM-LLM")
            peft_model.set_adapter("FoodyLLM-8B")
            peft_model.eval()
            self.model = peft_model
            self.tokenizer = tok
        elif family == "qwen25":
            repo = "unsloth/Qwen2.5-7B-Instruct-bnb-4bit"
            print(f"[LLM] Loading {repo}...", flush=True)
            model, snap_dir = _load_via_state_dict(repo, Qwen2ForCausalLM, dtype=torch.float16)
            tok = AutoTokenizer.from_pretrained(snap_dir)
            if tok.pad_token is None:
                tok.pad_token = tok.eos_token
            self.model = model
            self.tokenizer = tok
        elif family == "food_vl":
            repo = "AdaptLLM/food-Qwen2-VL-2B-Instruct"
            print(f"[LLM] Loading {repo}...", flush=True)
            model, snap_dir = _load_via_state_dict(repo, Qwen2VLForConditionalGeneration, dtype=torch.bfloat16)
            proc = AutoProcessor.from_pretrained(snap_dir)
            self.model = model
            self.processor = proc
        else:
            raise ValueError(f"Unsupported model family: {family}")
        self.active_family = family
        vram = torch.cuda.memory_allocated() / (1024**3) if torch.cuda.is_available() else 0.0
        print(f"[LLM] Family '{family}' ready in {time.perf_counter() - t0:.2f}s (VRAM {vram:.2f} GB)", flush=True)

    def generate(self, model_name: str, messages: list[dict], max_new_tokens: int = MAX_NEW_TOKENS) -> dict:
        spec = SUPPORTED_MODELS.get(model_name)
        if spec is None:
            raise KeyError(f"Model '{model_name}' is not loaded in local HF cache")

        clean_msgs = []
        for m in messages:
            if not isinstance(m, dict):
                continue
            role = str(m.get("role") or "user")
            content = str(m.get("content") or "").strip()
            if content:
                clean_msgs.append({"role": role, "content": content})
        if not clean_msgs:
            clean_msgs = [{"role": "user", "content": "你好"}]

        with self._lock:
            self.ensure_family(spec["family"])
            t0 = time.perf_counter()
            if spec["family"] == "food_vl":
                vl_msgs = [
                    {"role": m["role"], "content": [{"type": "text", "text": m["content"]}]}
                    for m in clean_msgs
                ]
                prompt_text = self.processor.apply_chat_template(vl_msgs, tokenize=False, add_generation_prompt=True)
                inputs = self.processor(text=[prompt_text], return_tensors="pt").to("cuda")
                in_len = inputs["input_ids"].shape[1]
                with torch.no_grad():
                    gen = self.model.generate(
                        **inputs,
                        max_new_tokens=max_new_tokens,
                        do_sample=False,
                        repetition_penalty=1.12,
                    )
                out_ids = gen[0][in_len:]
                reply = self.processor.tokenizer.decode(out_ids, skip_special_tokens=True).strip()
            else:
                try:
                    prompt_text = self.tokenizer.apply_chat_template(
                        clean_msgs, tokenize=False, add_generation_prompt=True
                    )
                except Exception:
                    prompt_text = "\n".join(f"{m['role']}: {m['content']}" for m in clean_msgs) + "\nassistant:"
                inputs = self.tokenizer(prompt_text, return_tensors="pt").to("cuda")
                in_len = inputs["input_ids"].shape[1]

                if spec["family"] == "llama":
                    if spec["adapter"] is None:
                        ctx = self.model.disable_adapter()
                    else:
                        self.model.set_adapter(spec["adapter"])
                        ctx = None
                else:
                    ctx = None

                with torch.no_grad():
                    if ctx is not None:
                        with ctx:
                            gen = self.model.generate(
                                **inputs,
                                max_new_tokens=max_new_tokens,
                                do_sample=False,
                                repetition_penalty=1.10,
                                pad_token_id=self.tokenizer.pad_token_id or self.tokenizer.eos_token_id,
                            )
                    else:
                        gen = self.model.generate(
                            **inputs,
                            max_new_tokens=max_new_tokens,
                            do_sample=False,
                            repetition_penalty=1.10,
                            pad_token_id=self.tokenizer.pad_token_id or self.tokenizer.eos_token_id,
                        )
                out_ids = gen[0][in_len:]
                reply = self.tokenizer.decode(
                    out_ids, skip_special_tokens=True, clean_up_tokenization_spaces=False
                ).strip()

            dt = time.perf_counter() - t0
            n_tok = int(len(out_ids))
            tps = round(n_tok / max(dt, 1e-3), 1)
            vram = round(torch.cuda.memory_allocated() / (1024**3), 2) if torch.cuda.is_available() else 0.0
            print(f"[CHAT] {model_name} | {dt:.2f}s | {n_tok} tok ({tps} tok/s) | VRAM {vram} GB", flush=True)
            return {
                "reply": reply,
                "latency_s": round(dt, 2),
                "tokens": n_tok,
                "tokens_per_sec": tps,
                "vram_gb": vram,
            }


MANAGER = ModelManager()


class LocalLLMHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        return

    def _send_json(self, code: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path.startswith("/api/tags"):
            self._send_json(
                200,
                {
                    "models": [
                        {"name": name, "model": name, "details": {"repo": spec["repo"]}}
                        for name, spec in SUPPORTED_MODELS.items()
                    ]
                },
            )
            return
        if self.path.startswith("/health") or self.path == "/":
            self._send_json(
                200,
                {
                    "status": "ok",
                    "active_family": MANAGER.active_family,
                    "models": list(SUPPORTED_MODELS.keys()),
                },
            )
            return
        self._send_json(404, {"error": "not found"})

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            body = json.loads(raw.decode("utf-8"))
        except Exception:
            self._send_json(400, {"error": "invalid json"})
            return

        model_name = str(body.get("model") or "").strip()
        messages = body.get("messages") or []
        max_tokens = int(body.get("max_tokens") or MAX_NEW_TOKENS)
        max_tokens = max(32, min(max_tokens, 1024))

        if model_name not in SUPPORTED_MODELS:
            self._send_json(
                404,
                {
                    "error": f"Model '{model_name}' not available locally. Installed: {list(SUPPORTED_MODELS.keys())}"
                },
            )
            return

        try:
            res = MANAGER.generate(model_name, messages, max_new_tokens=max_tokens)
        except Exception as exc:
            print(f"[ERR] {model_name}: {exc}", flush=True)
            self._send_json(500, {"error": str(exc)})
            return

        if self.path.startswith("/v1/chat/completions"):
            self._send_json(
                200,
                {
                    "id": f"chatcmpl-{int(time.time())}",
                    "object": "chat.completion",
                    "model": model_name,
                    "choices": [
                        {
                            "index": 0,
                            "message": {"role": "assistant", "content": res["reply"]},
                            "finish_reason": "stop",
                        }
                    ],
                    "meta": res,
                },
            )
            return

        # Default Ollama /api/chat schema
        self._send_json(
            200,
            {
                "model": model_name,
                "message": {"role": "assistant", "content": res["reply"]},
                "done": True,
                "meta": res,
            },
        )


def main() -> None:
    print(f"[LLM] Starting local RTX 5070 Ti inference server on http://{HOST}:{PORT}", flush=True)
    # Preload Llama-3-8B 4-bit + FoodyLLM-8B + FoodSEM-LLM so first UI call is instant
    MANAGER.ensure_family("llama")
    server = ThreadingHTTPServer((HOST, PORT), LocalLLMHandler)
    print(f"[LLM] Ready! Serving models: {', '.join(SUPPORTED_MODELS.keys())}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()

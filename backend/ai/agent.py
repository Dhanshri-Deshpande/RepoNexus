import os
import re
import shutil
import subprocess
import sys
import threading
import time
from typing import Any, Dict, List
from urllib.parse import urlparse

import requests

def _is_repetitive(text: str) -> bool:
    """Detect infinite repetition loops from small local LLMs."""
    if not text:
        return False
    sentences = [s.strip() for s in re.split(r"[.\n]+", text) if len(s.strip()) >= 20]
    if len(sentences) >= 4 and len(set(sentences)) <= max(1, len(sentences) // 2):
        return True
    if len(text) > 250:
        sample = text[80:130]
        if sample and text.count(sample) >= 3:
            return True
    return False


def _is_ungrounded(answer: str, grounding_meta: Dict[str, Any] | None) -> bool:
    """Detect textbook hallucinations or wrong-stack claims that contradict repository metadata."""
    if not answer or len(answer.strip()) < 25 or _is_repetitive(answer):
        return True

    lower = answer.lower()

    # Generic textbook SQL/API placeholders that indicate hallucination
    hallucination_markers = (
        "table_name",
        "column_name1",
        "column_name2",
        "value1, value2",
        "your_table",
        "example.com",
        "congratulations! you have won",
    )
    if any(m in lower for m in hallucination_markers):
        return True

    if not grounding_meta:
        return False

    repo_langs = set(grounding_meta.get("languages") or [])
    repo_fws = set(grounding_meta.get("frameworks") or [])
    repo_deps = set(grounding_meta.get("dependencies") or [])

    # Catch false Node.js claims when the repo has no Node backend framework (or uses Python instead)
    if "node.js" in lower or "nodejs" in lower:
        has_node_backend = any(
            k in (repo_fws | repo_deps)
            for k in ("express", "fastify", "koa", "@nestjs/core", "socket.io")
        )
        has_package_json = any(f.endswith("package.json") for f in grounding_meta.get("files") or [])
        if not has_node_backend and ("python" in repo_langs or not has_package_json):
            return True

    # Ensure answer references at least one real artifact (repo name, file, function, class, or tech)
    known_tokens: List[str] = []
    if grounding_meta.get("repo_name"):
        raw_name = grounding_meta["repo_name"].lower()
        known_tokens.append(raw_name)
        known_tokens.append(re.sub(r"[-_]+", " ", raw_name))
    for fp in (grounding_meta.get("files") or [])[:40]:
        known_tokens.append(os.path.basename(fp).lower())
    for sym in (grounding_meta.get("functions") or [])[:50]:
        if len(sym) >= 3:
            known_tokens.append(sym.lower())
    for cls in (grounding_meta.get("classes") or [])[:25]:
        if len(cls) >= 3:
            known_tokens.append(cls.lower())
    for tech in repo_langs | repo_fws:
        known_tokens.append(tech.lower())

    if known_tokens and not any(tok in lower for tok in known_tokens if tok):
        return True

    return False


def _find_ollama_executable() -> str | None:
    """Locate the Ollama CLI binary on PATH or standard Windows install paths."""
    found = shutil.which("ollama")
    if found:
        return found
    if os.name == "nt":
        candidates = [
            os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama", "ollama.exe"),
            os.path.join(os.environ.get("ProgramFiles", ""), "Ollama", "ollama.exe"),
        ]
        for candidate in candidates:
            if candidate and os.path.exists(candidate):
                return candidate
    return None


def _is_local_ollama_url(base_url: str) -> bool:
    host = (urlparse(base_url).hostname or "").lower()
    return host in ("127.0.0.1", "localhost", "0.0.0.0", "::1")


class RepoRiskAgent:
    def __init__(self):
        # Fallback to 127.0.0.1 Ollama for local development (avoids Windows localhost IPv6 lookup delay)
        self.ollama_base_url = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
        self.model = os.getenv("AI_MODEL", "qwen2.5-coder:7b")
        self._warmup_lock = threading.Lock()
        self._warmup_started = False

    def _is_server_reachable(self, timeout: float = 2.0) -> bool:
        try:
            res = requests.get(f"{self.ollama_base_url}/api/tags", timeout=timeout)
            return res.status_code == 200
        except requests.RequestException:
            return False

    def ensure_ollama_server(self, wait_seconds: int = 15) -> bool:
        """Start `ollama serve` in the background if local Ollama is not already running."""
        if self._is_server_reachable():
            return True

        if not _is_local_ollama_url(self.ollama_base_url):
            return False

        ollama_exe = _find_ollama_executable()
        if not ollama_exe:
            print("[Ollama] Executable not found on PATH. Install Ollama to enable local AI inference.")
            return False

        print(f"[Ollama] Starting local server via {ollama_exe}...")
        popen_kwargs: Dict[str, Any] = {
            "stdout": subprocess.DEVNULL,
            "stderr": subprocess.DEVNULL,
        }
        if os.name == "nt":
            popen_kwargs["creationflags"] = (
                getattr(subprocess, "DETACHED_PROCESS", 0)
                | getattr(subprocess, "CREATE_NO_WINDOW", 0)
            )
        else:
            popen_kwargs["start_new_session"] = True

        try:
            subprocess.Popen([ollama_exe, "serve"], **popen_kwargs)
        except Exception as e:
            print(f"[Ollama] Failed to launch server: {e}")
            return False

        deadline = time.time() + wait_seconds
        while time.time() < deadline:
            if self._is_server_reachable(timeout=1.5):
                print("[Ollama] Server is online.")
                return True
            time.sleep(0.5)

        print("[Ollama] Timed out waiting for server to respond.")
        return False

    def _model_matches(self, installed_name: str) -> bool:
        target = self.model.lower()
        installed = installed_name.lower()
        return installed == target or (":" not in target and installed == f"{target}:latest")

    def ensure_model_available(self, pull_if_missing: bool = True) -> bool:
        """Ensure the configured Ollama model is downloaded locally."""
        if not self.ensure_ollama_server():
            return False

        try:
            res = requests.get(f"{self.ollama_base_url}/api/tags", timeout=5)
            res.raise_for_status()
            models = [m.get("name", "") for m in (res.json().get("models") or [])]
            if any(self._model_matches(m) for m in models):
                return True
        except requests.RequestException as e:
            print(f"[Ollama] Could not query installed models: {e}")
            return False

        if not pull_if_missing:
            return False

        ollama_exe = _find_ollama_executable()
        if not ollama_exe:
            return False

        print(f"[Ollama] Pulling model '{self.model}' (first-time setup)...")
        try:
            subprocess.run([ollama_exe, "pull", self.model], check=True)
            return True
        except Exception as e:
            print(f"[Ollama] Failed to pull model '{self.model}': {e}")
            return False

    def _is_model_loaded(self) -> bool:
        try:
            res = requests.get(f"{self.ollama_base_url}/api/ps", timeout=2)
            if res.status_code != 200:
                return False
            running = res.json().get("models") or []
            return any(
                self._model_matches(m.get("name", ""))
                and int(m.get("context_length") or 0) >= 8192
                for m in running
            )
        except requests.RequestException:
            return False

    def warm_model(self, async_load: bool = True) -> None:
        """Preload the configured model into Ollama memory so first Q&A/Doc request is fast."""
        def _load():
            if self._is_model_loaded():
                return
            try:
                print(f"[Ollama] Preloading '{self.model}' into memory...")
                requests.post(
                    f"{self.ollama_base_url}/api/generate",
                    json={
                        "model": self.model,
                        "keep_alive": "30m",
                        "options": {"num_ctx": 8192},
                    },
                    timeout=180,
                )
                print(f"[Ollama] Model '{self.model}' is warm and ready.")
            except Exception as e:
                print(f"[Ollama] Warmup skipped: {e}")

        if not async_load:
            _load()
            return

        with self._warmup_lock:
            if self._warmup_started:
                return
            self._warmup_started = True
        threading.Thread(target=_load, daemon=True).start()

    def _generate(self, prompt: str, system: str = "", num_predict: int = 4096, timeout: int = 120) -> str:
        """Helper to send request to self-hosted LLM (Ollama)."""
        if not self._is_server_reachable(timeout=1.5):
            self.ensure_ollama_server()

        url = f"{self.ollama_base_url}/api/chat"
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "keep_alive": "30m",
            "options": {
                "num_ctx": 8192,
                "num_predict": num_predict,
                "temperature": 0.2,
                "repeat_penalty": 1.15,
                "repeat_last_n": 128,
            }
        }
        
        try:
            response = requests.post(url, json=payload, timeout=timeout)
            response.raise_for_status()
            data = response.json()
            msg = data.get("message", {}) or {}
            raw_content = (msg.get("content") or "").strip()
            # Strip <think>...</think> blocks if emitted inline by Qwen3
            content = re.sub(r"<think>.*?</think>", "", raw_content, flags=re.DOTALL).strip()
            content = re.sub(r"</?think>", "", content).strip()
            if not content and msg.get("thinking"):
                content = str(msg["thinking"]).strip()
            print(f"[Ollama] prompt_len={len(prompt)} model={self.model} content_len={len(content)} preview={repr(content[:100])}")
            return content
        except requests.exceptions.RequestException as e:
            raise Exception(f"AI Service Error: Failed to connect to {url}. Is Ollama running? Details: {str(e)}")
            
    def answer_question(
        self,
        question: str,
        retrieved_chunks: List[Dict[str, Any]],
        repo_overview: str = "",
        grounding_meta: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        """
        Task 1: Codebase Q&A
        Answers natural-language questions using repository overview and retrieved code chunks.
        """
        context_text = ""
        sources = set()

        for chunk in retrieved_chunks:
            source = chunk.get("source", "Unknown")
            content = chunk.get("text", "")
            context_text += f"\n--- File: {source} ---\n{content}\n"
            if not source.startswith("__"):
                sources.add(source)

        overview_block = f"Repository Facts:\n{repo_overview}\n\n" if repo_overview else ""

        prompt = (
            f"You are a senior software engineer explaining this exact repository.\n"
            f"Answer the question specifically using ONLY the real files, functions, commands, and logic found in the Repository Facts and Code Excerpts below.\n"
            f"Cite exact file and function names from the code (never write generic textbook examples like 'table_name' or 'column_name1').\n\n"
            f"{overview_block}"
            f"Relevant Code Excerpts:\n{context_text[:4800]}\n\n"
            f"User Question: {question}\n\n"
            f"Clear, code-grounded answer:"
        )

        answer = ""
        try:
            answer = self._generate(prompt, num_predict=750, timeout=90)
            if _is_ungrounded(answer, grounding_meta):
                # Retry once using the actual retrieved code/README excerpts (not just metadata!)
                excerpt_retry = context_text[:2800] if context_text.strip() else repo_overview[:2200]
                simple_prompt = (
                    f"Read these excerpts from {grounding_meta.get('repo_name', 'the repository') if grounding_meta else 'the repository'} "
                    f"and answer the question directly using only the exact commands, functions, and details written below.\n\n"
                    f"{excerpt_retry}\n\n"
                    f"Question: {question}\n\nAnswer:"
                )
                answer = self._generate(simple_prompt, num_predict=600, timeout=75)
        except Exception as e:
            print(f"[QA Ollama Error]: {e}")
            answer = ""

        if _is_ungrounded(answer, grounding_meta):
            fallback_parts = []
            repo_label = grounding_meta.get("repo_name", "This repository") if grounding_meta else "This repository"
            fallback_parts.append(f"### Answer from `{repo_label}` Code & Documentation")
            if retrieved_chunks:
                for chunk in retrieved_chunks[:3]:
                    src = chunk.get("source", "Unknown")
                    snippet = (chunk.get("text") or "").strip()[:750]
                    if snippet and not src.startswith("__"):
                        fallback_parts.append(f"**From `{src}`:**\n```text\n{snippet}\n```")
            if repo_overview and len(fallback_parts) == 1:
                fallback_parts.append(repo_overview[:1600])
            if sources:
                fallback_parts.append("**Relevant Source Files:** " + ", ".join(f"`{s}`" for s in sorted(sources)))
            answer = "\n\n".join(fallback_parts) or "Unable to generate a grounded response for this question."

        return {
            "question": question,
            "answer": answer,
            "context_used": f"{overview_block}{context_text}",
            "files_referenced": list(sources)
        }


# Singleton instance
agent = RepoRiskAgent()


def ensure_llm_ready(warm_async: bool = True, pull_if_missing: bool = True) -> bool:
    """Ensure local Ollama server and model are available and warmed up."""
    def _setup() -> bool:
        ready = agent.ensure_model_available(pull_if_missing=pull_if_missing)
        if ready:
            agent.warm_model(async_load=warm_async)
        return ready

    if warm_async:
        threading.Thread(target=_setup, daemon=True).start()
        return True
    return _setup()


if __name__ == "__main__":
    if "--ensure" in sys.argv:
        ok = agent.ensure_model_available(pull_if_missing=True)
        if ok:
            print(f"[Ollama] Ready with model '{agent.model}'.")
        else:
            print(f"[Ollama] Warning: '{agent.model}' is not available; deterministic fallbacks will be used.")

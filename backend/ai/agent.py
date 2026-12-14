import os
import re
import requests
from typing import List, Dict, Any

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


class RepoRiskAgent:
    def __init__(self):
        # Fallback to localhost ollama for local development
        self.ollama_base_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
        self.model = os.getenv("AI_MODEL", "qwen2.5-coder:7b")
    
    def _generate(self, prompt: str, system: str = "", num_predict: int = 4096, timeout: int = 120) -> str:
        """Helper to send request to self-hosted LLM (Ollama)."""
        url = f"{self.ollama_base_url}/api/chat"
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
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

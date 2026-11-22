import json
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError


class OllamaClient:
    def __init__(self, base_url="http://localhost:11434", model="qwen3.5:4b", timeout=300):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout

    def _post(self, endpoint, payload):
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = Request(
            self.base_url + endpoint,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(req, timeout=self.timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Ollama HTTP {exc.code}: {detail}") from exc
        except URLError as exc:
            raise RuntimeError(
                f"Ollama inaccessible ({self.base_url}) : {exc.reason}"
            ) from exc

    def check(self):
        req = Request(self.base_url + "/api/tags", method="GET")
        try:
            with urlopen(req, timeout=10) as response:
                data = json.loads(response.read().decode("utf-8"))
        except Exception as exc:
            raise RuntimeError(
                f"Impossible de joindre Ollama à {self.base_url}: {exc}"
            ) from exc

        models = [m.get("name", "") for m in data.get("models", [])]
        if not any(
            name == self.model or name.startswith(self.model + ":")
            for name in models
        ):
            raise RuntimeError(
                f"Modèle '{self.model}' absent. Modèles présents : {models}"
            )
        return True

    def generate(self, prompt):
        result = self._post(
            "/api/generate",
            {
                "model": self.model,
                "prompt": prompt,
                "stream": False,
                "format": "json",
                "options": {"temperature": 0.1, "num_predict": 1200},
            },
        )
        text = result.get("response")
        if not isinstance(text, str) or not text.strip():
            raise RuntimeError("Ollama a renvoyé une réponse vide.")
        return text

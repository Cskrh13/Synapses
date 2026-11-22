from __future__ import annotations

import argparse
import hashlib
import json
import signal
import time
from datetime import datetime, timezone
from pathlib import Path
import sys

# Garantit que les modules voisins sont trouvés, même avec Python embarqué.
DOSSIER_AGENT = Path(__file__).resolve().parent
if str(DOSSIER_AGENT) not in sys.path:
    sys.path.insert(0, str(DOSSIER_AGENT))

from ollama_client import OllamaClient
from agent4_1_core import (
    atomic_json_write,
    append_jsonl,
    load_json,
    extract_text,
    split_text,
    validate_competence_proposal,
    make_prompt,
    SCHEMA_VERSION,
)

BASE = Path(__file__).resolve().parent
STOP = False


def now():
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def request_stop(*_):
    global STOP
    STOP = True
    print("\nArrêt demandé : sauvegarde de l'état en cours…")


def process_file(path: Path, client: OllamaClient, state: dict, out: Path):
    raw = extract_text(path)
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()

    if digest in state.setdefault("processed_sources", {}):
        print(f"[IGNORÉ] Déjà traité : {path.name}")
        return

    chunks = split_text(raw)
    if not chunks:
        raise RuntimeError("Aucun texte exploitable n'a été extrait du document.")

    source_base = {
        "file_name": path.name,
        "sha256": digest,
        "processed_at": now(),
        "extractor": "agent4.1",
        "chunk_count": len(chunks),
    }

    print(f"[ANALYSE] {path.name} : {len(chunks)} segment(s)")
    collected_proposals = []
    collected_schema_changes = []

    # On attend la réussite de tous les segments avant d'écrire les propositions,
    # afin qu'une reprise après erreur ne crée pas de doublons partiels.
    for index, chunk in enumerate(chunks, start=1):
        if STOP:
            raise RuntimeError("Arrêt demandé avant la fin de l'analyse.")

        source = {
            **source_base,
            "chunk_index": index,
        }
        prompt = make_prompt(chunk, source)
        response = client.generate(prompt)

        try:
            parsed = json.loads(response)
        except json.JSONDecodeError as exc:
            append_jsonl(out / "rejets.jsonl", {
                "date": now(),
                "source": source,
                "motif": "Réponse Ollama non JSON",
                "reponse_brute": response,
            })
            raise RuntimeError(
                f"Réponse Ollama non JSON pour le segment {index}/{len(chunks)}."
            ) from exc

        candidates = parsed.get("propositions", [])
        if not isinstance(candidates, list):
            candidates = []

        for item in candidates:
            if not isinstance(item, dict):
                continue
            item.setdefault("provenance", source)
            item.setdefault("statut", "proposition_non_validee")
            errors = validate_competence_proposal(item)
            record = {
                "proposal_id": hashlib.sha256(
                    (
                        digest
                        + str(index)
                        + json.dumps(item, ensure_ascii=False, sort_keys=True)
                    ).encode("utf-8")
                ).hexdigest()[:16],
                "date": now(),
                "source": source,
                "proposition": item,
                "validation": {
                    "format_valide": not errors,
                    "erreurs": errors,
                },
                "schema_version": SCHEMA_VERSION,
                "decision_humaine": None,
            }
            collected_proposals.append(record)

        changes = parsed.get("propositions_schema", [])
        if isinstance(changes, list):
            for change in changes:
                collected_schema_changes.append({
                    "date": now(),
                    "source": source,
                    "proposition": change,
                    "statut": "a_etudier",
                    "application_automatique": False,
                })

        print(
            f"  Segment {index}/{len(chunks)} : "
            f"{len(candidates)} proposition(s) reçue(s)"
        )

    for record in collected_proposals:
        append_jsonl(out / "propositions.jsonl", record)

    for change in collected_schema_changes:
        append_jsonl(out / "evolutions_schema_a_etudier.jsonl", change)

    valid_count = sum(
        1 for record in collected_proposals
        if record["validation"]["format_valide"]
    )

    state["processed_sources"][digest] = {
        "source": source_base,
        "status": "traite",
        "segments": len(chunks),
        "propositions": len(collected_proposals),
        "formats_valides": valid_count,
    }

    print(
        f"[OK] {path.name} : {len(chunks)} segment(s), "
        f"{len(collected_proposals)} proposition(s), "
        f"{valid_count} au format valide"
    )


def main():
    parser = argparse.ArgumentParser(description="Grand Planificateur — Agent 4.1")
    parser.add_argument(
        "--input", type=Path,
        help="Document PDF, TXT ou DOCX à traiter",
    )
    parser.add_argument(
        "--documents", type=Path, default=BASE / "documents",
        help="Dossier de documents",
    )
    parser.add_argument(
        "--output", type=Path, default=BASE / "etat_agent4_1",
        help="Dossier de sortie",
    )
    parser.add_argument("--model", default="qwen3.5:4b")
    parser.add_argument("--ollama-url", default="http://localhost:11434")
    parser.add_argument(
        "--continuous", action="store_true",
        help="Surveille périodiquement le dossier",
    )
    parser.add_argument(
        "--interval", type=int, default=30,
        help="Intervalle de surveillance en secondes",
    )
    args = parser.parse_args()

    args.output.mkdir(parents=True, exist_ok=True)
    state_path = args.output / "etat.json"
    state = load_json(
        state_path,
        {"version": 1, "processed_sources": {}, "started_at": now()},
    )
    client = OllamaClient(args.ollama_url, args.model)

    signal.signal(signal.SIGINT, request_stop)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, request_stop)

    try:
        client.check()
        print(f"Ollama connecté — modèle {args.model}")

        while not STOP:
            paths = [args.input] if args.input else sorted(
                p for p in args.documents.iterdir()
                if p.is_file() and p.suffix.lower() in {".pdf", ".txt", ".docx"}
            ) if args.documents.exists() else []

            for path in paths:
                if STOP:
                    break
                try:
                    process_file(path, client, state, args.output)
                except Exception as exc:
                    append_jsonl(args.output / "erreurs.jsonl", {
                        "date": now(),
                        "fichier": str(path),
                        "erreur": repr(exc),
                    })
                    print(f"[ERREUR] {path.name}: {exc}")
                finally:
                    atomic_json_write(state_path, state)

            if not args.continuous or args.input:
                break

            atomic_json_write(state_path, state)
            for _ in range(max(1, args.interval)):
                if STOP:
                    break
                time.sleep(1)
    finally:
        state["last_stopped_at"] = now()
        atomic_json_write(state_path, state)
        print("État sauvegardé.")


if __name__ == "__main__":
    main()

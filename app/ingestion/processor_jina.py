# import os
# import sys
# import uuid
# import json
# import logfire

# from qdrant_client import QdrantClient
# from qdrant_client.http import models

# from app.config import settings
# from app.services.retrieval.embeddings_jina import embed_texts, get_embedding_dim
# from app.ingestion.loaders.pdf import parse_pdf
# from app.ingestion.loaders.html import parse_html
# from app.ingestion.loaders.text import parse_text
# from app.ingestion.chunking.splitter import chunk_text

# logfire.configure(service_name="enterprise-ingestion-service")

# # Local folder where parsed + chunked JSON metadata is saved (replaces GCS processed bucket)
# PROCESSED_DATA_DIR = "processed_data"

# # Initialize Qdrant Client
# qdrant_client = QdrantClient(
#     url=settings.QDRANT_URL,
#     api_key=settings.QDRANT_API_KEY,
# )


# def save_processed_locally(data: dict, source_type: str, filename: str) -> str:
#     """Save parsed chunk metadata as JSON in processed_data/<source_type>/."""
#     folder = os.path.join(PROCESSED_DATA_DIR, source_type)
#     os.makedirs(folder, exist_ok=True)
#     dest = os.path.join(folder, f"{filename}.json")
#     with open(dest, "w", encoding="utf-8") as f:
#         json.dump(data, f, ensure_ascii=False, indent=2)
#     return dest


# def process_file(file_path: str, filename: str, source_type: str):
#     """Parse → chunk → save locally → embed → index in Qdrant."""
#     logfire.info(f"[{filename}] starting, size={os.path.getsize(file_path)/1e6:.1f} MB")
#     with logfire.span("Processing File", file=filename, source=source_type):
#         try:
#             # 1. Extract text based on file extension
#             ext = filename.lower().rsplit(".", 1)[-1]
#             if ext == "pdf":
#                 full_text = parse_pdf(file_path)
#             elif ext in ("html", "htm"):
#                 full_text = parse_html(file_path)
#             elif ext == "txt":
#                 full_text = parse_text(file_path)
#             elif ext in ("docx", "pptx"):
#                 from app.ingestion.loaders.office import parse_office
#                 full_text = parse_office(file_path)
#             else:
#                 logfire.warning(f"Skipping unsupported file type: {filename}")
#                 return

#             if not full_text or not full_text.strip():
#                 logfire.warning(f"No text extracted from {filename} — skipping.")
#                 return

#             # 2. Chunk text
#             #chunks = chunk_text(full_text)
#             chunks = [c.strip() for c in chunk_text(full_text) if c and c.strip()]
#             if not chunks:
#                    return
            

#             # 3. Save processed metadata locally
#             processed_data = {
#                 "filename": filename,
#                 "source_type": source_type,
#                 "chunks": chunks,
#             }
#             local_path = save_processed_locally(processed_data, source_type, filename)
#             logfire.info(f"Saved processed data → {local_path}")

#             # 4. Embed and index in Qdrant
#             with logfire.span("Vectorizing & Indexing"):
#                 embeddings = embed_texts(chunks)
#                 points = [
#                     models.PointStruct(
#                         id=str(uuid.uuid4()),
#                         vector=vector,
#                         payload={
#                             "text": chunk,
#                             "source": filename,
#                             "source_type": source_type,
#                         },
#                     )
#                     for chunk, vector in zip(chunks, embeddings)
#                 ]

#                 qdrant_client.upsert(
#                     collection_name=settings.QDRANT_COLLECTION,
#                     points=points,
#                 )
#                 logfire.info(f"Indexed {len(points)} points to Qdrant from {filename}.")

#         except Exception as e:
#             logfire.error(f"Failed to process {filename}: {e}")


# def process_directory(dir_path: str, source_type: str):
#     """Process every file in a directory."""
#     with logfire.span("Scanning Directory", path=dir_path, source=source_type):
#         files = [f for f in os.listdir(dir_path) if os.path.isfile(os.path.join(dir_path, f))]
#         logfire.info(f"Found {len(files)} files in {dir_path}.")
#         for filename in files:
#             process_file(os.path.join(dir_path, filename), filename, source_type)


# def run_universal_ingestion(base_dir: str, explicit_source_type: str = None, wipe: bool = False):
#     """
#     Scan base_dir, map sub-folders to source types, and ingest all documents.
#     Pass --wipe to drop and recreate the Qdrant collection before ingestion.
#     """
#     with logfire.span("Universal Ingestion Started", base_directory=base_dir):

#         # Wipe collection if requested
#         if wipe:
#             with logfire.span("Wiping Collection"):
#                 if qdrant_client.collection_exists(settings.QDRANT_COLLECTION):
#                     qdrant_client.delete_collection(settings.QDRANT_COLLECTION)
#                     logfire.info(f"Collection '{settings.QDRANT_COLLECTION}' deleted.")

#         # Recreate collection — dimension resolved at runtime after embedding model probe
#         if not qdrant_client.collection_exists(settings.QDRANT_COLLECTION):
#             dim = get_embedding_dim()
#             qdrant_client.create_collection(
#                 collection_name=settings.QDRANT_COLLECTION,
#                 vectors_config=models.VectorParams(
#                     size=dim,
#                     distance=models.Distance.COSINE,
#                 ),
#             )
#             logfire.info(
#                 f"Created collection '{settings.QDRANT_COLLECTION}' "
#                 f"({dim}-dim, Cosine)."
#             )

#         # Route to sub-folders or treat the whole dir as one source
#         subdirs = [
#             d for d in os.listdir(base_dir)
#             if os.path.isdir(os.path.join(base_dir, d))
#         ]

#         if not subdirs:
#             if explicit_source_type:
#                 source_type = explicit_source_type
#             else:
#                 base_name = os.path.basename(os.path.normpath(base_dir)).lower()
#                 source_type = (
#                     "true" if "true" in base_name
#                     else "noisy" if "noisy" in base_name
#                     else "general"
#                 )
#             logfire.info(f"No sub-folders found — processing '{base_dir}' as '{source_type}'.")
#             process_directory(base_dir, source_type)
#         else:
#             for subdir in subdirs:
#                 source_type = (
#                     "true" if "true" in subdir.lower()
#                     else "noisy" if "noisy" in subdir.lower()
#                     else subdir
#                 )
#                 process_directory(os.path.join(base_dir, subdir), source_type)


# if __name__ == "__main__":
#     # Usage:
#     #   python -m app.ingestion.processor DATA --wipe
#     #   python -m app.ingestion.processor DATA/true_data true
#     wipe_requested = "--wipe" in sys.argv
#     clean_args = [a for a in sys.argv if a != "--wipe"]

#     target_dir = clean_args[1] if len(clean_args) > 1 else "DATA"
#     explicit_type = clean_args[2] if len(clean_args) > 2 else None

#     if not os.path.exists(target_dir):
#         print(f"Error: path '{target_dir}' does not exist.")
#         sys.exit(1)

#     run_universal_ingestion(target_dir, explicit_source_type=explicit_type, wipe=wipe_requested)
#     logfire.info("Ingestion job completed.")


"""
Ingestion pipeline: parse → chunk → save JSON → embed (Jina) → index (Qdrant).

Key hardening
- Every file is PARSED IN A SEPARATE PROCESS with a timeout. A parser that hangs,
  runs out of memory, or dies with a native/Cygwin "fatal error" can no longer
  freeze or kill the whole run — that one file is logged as failed and skipped.
- The child process gets a PATH with Cygwin/MSYS entries removed.
- Deterministic point IDs: re-running overwrites instead of duplicating.
- Upserts go in small batches; progress and a final summary are logged.
- Optional --resume skips files that are already indexed.

Usage (run from the project root, using this file's module name):
    python -m app.ingestion.processor DATA --wipe
    python -m app.ingestion.processor DATA --resume
    python -m app.ingestion.processor DATA/true_data true
"""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import uuid

import logfire
from qdrant_client import QdrantClient
from qdrant_client.http import models
from tenacity import retry, stop_after_attempt, wait_exponential

from app.config import settings
from app.ingestion.chunking.splitter import chunk_text
from app.services.retrieval.embeddings_jina import (
    embed_texts,
    get_active_model_name,
    get_embedding_dim,
)

logfire.configure(service_name="enterprise-ingestion-service")

# ── Configuration ──────────────────────────────────────────────────────────────

PROCESSED_DATA_DIR = "processed_data"
SUPPORTED_EXTENSIONS = {"pdf", "html", "htm", "txt", "docx", "pptx"}

PARSE_TIMEOUT_SECONDS = 300     # kill a parser that runs longer than this
MAX_FILE_MB = 100               # skip files bigger than this
UPSERT_BATCH_SIZE = 128

qdrant_client = QdrantClient(
    url=settings.QDRANT_URL,
    api_key=settings.QDRANT_API_KEY,
    timeout=60,
)

# ── Isolated parsing ───────────────────────────────────────────────────────────

# Runs in a child interpreter. Only the loaders are imported there, so the parent
# never loads heavy/native parsing libraries.
_WORKER_CODE = r"""
import sys
ext, src, dst = sys.argv[1], sys.argv[2], sys.argv[3]
if ext == "pdf":
    from app.ingestion.loaders.pdf import parse_pdf as fn
elif ext in ("html", "htm"):
    from app.ingestion.loaders.html import parse_html as fn
elif ext == "txt":
    from app.ingestion.loaders.text import parse_text as fn
elif ext in ("docx", "pptx"):
    from app.ingestion.loaders.office import parse_office as fn
else:
    sys.exit(3)
text = fn(src) or ""
with open(dst, "w", encoding="utf-8", errors="ignore") as f:
    f.write(text)
"""

_CYGWIN_PATH = re.compile(r"cygwin|msys|git[\\/]+usr", re.IGNORECASE)


def _child_env() -> dict:
    """Environment for the parser process: no Cygwin/MSYS on PATH, quiet logfire."""
    env = os.environ.copy()
    parts = env.get("PATH", "").split(os.pathsep)
    env["PATH"] = os.pathsep.join(p for p in parts if p and not _CYGWIN_PATH.search(p))
    env["LOGFIRE_SEND_TO_LOGFIRE"] = "false"
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def parse_isolated(file_path: str, ext: str) -> str:
    """Parse a file in a child process. Raises RuntimeError on crash/timeout."""
    with tempfile.TemporaryDirectory() as tmp:
        out_path = os.path.join(tmp, "out.txt")
        try:
            proc = subprocess.run(
                [sys.executable, "-c", _WORKER_CODE, ext, file_path, out_path],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                stdin=subprocess.DEVNULL,
                timeout=PARSE_TIMEOUT_SECONDS,
                env=_child_env(),
            )
        except subprocess.TimeoutExpired:
            raise RuntimeError(f"parser timed out after {PARSE_TIMEOUT_SECONDS}s")

        if proc.returncode != 0:
            tail = (proc.stderr or proc.stdout or "").strip()[-500:]
            raise RuntimeError(f"parser exited with code {proc.returncode}: {tail}")

        if not os.path.exists(out_path):
            raise RuntimeError("parser produced no output")
        with open(out_path, "r", encoding="utf-8", errors="ignore") as f:
            return f.read()


# ── Helpers ────────────────────────────────────────────────────────────────────


def save_processed_locally(data: dict, source_type: str, filename: str) -> str:
    """Save chunk metadata as JSON in processed_data/<source_type>/."""
    folder = os.path.join(PROCESSED_DATA_DIR, source_type)
    os.makedirs(folder, exist_ok=True)
    dest = os.path.join(folder, f"{filename}.json")
    with open(dest, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return dest


def _point_id(source_type: str, filename: str, index: int) -> str:
    """Deterministic ID so re-ingesting a file overwrites its points."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{source_type}/{filename}/{index}"))


def _source_filter(filename: str, source_type: str) -> models.Filter:
    return models.Filter(
        must=[
            models.FieldCondition(key="source", match=models.MatchValue(value=filename)),
            models.FieldCondition(key="source_type", match=models.MatchValue(value=source_type)),
        ]
    )


def _already_indexed(filename: str, source_type: str) -> bool:
    try:
        res = qdrant_client.count(
            collection_name=settings.QDRANT_COLLECTION,
            count_filter=_source_filter(filename, source_type),
            exact=False,
        )
        return res.count > 0
    except Exception as e:
        logfire.warning(f"Resume check failed for {filename}: {e}")
        return False


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=8), reraise=True)
def _upsert(points: list[models.PointStruct]):
    qdrant_client.upsert(collection_name=settings.QDRANT_COLLECTION, points=points)


# ── Per-file pipeline ──────────────────────────────────────────────────────────


def process_file(file_path: str, filename: str, source_type: str, resume: bool = False) -> str:
    """
    Run the full pipeline for one file.
    Returns one of: "indexed", "skipped", "failed".
    """
    with logfire.span("Processing File", file=filename, source=source_type):
        try:
            ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
            if ext not in SUPPORTED_EXTENSIONS:
                logfire.warning(f"Skipping unsupported file type: {filename}")
                return "skipped"

            size_mb = os.path.getsize(file_path) / 1e6
            logfire.info(f"[{filename}] starting ({size_mb:.1f} MB)")
            if size_mb > MAX_FILE_MB:
                logfire.warning(f"[{filename}] larger than {MAX_FILE_MB} MB — skipping.")
                return "skipped"

            if resume and _already_indexed(filename, source_type):
                logfire.info(f"[{filename}] already indexed — skipping (resume).")
                return "skipped"

            # 1. Parse (isolated)
            full_text = parse_isolated(file_path, ext)
            if not full_text.strip():
                logfire.warning(f"[{filename}] no text extracted — skipping.")
                return "skipped"
            logfire.info(f"[{filename}] parsed: {len(full_text)} chars")

            # 2. Chunk
            chunks = [c.strip() for c in chunk_text(full_text) if c and c.strip()]
            if not chunks:
                logfire.warning(f"[{filename}] produced no chunks — skipping.")
                return "skipped"
            logfire.info(f"[{filename}] chunked: {len(chunks)} chunks")

            # 3. Save processed chunks locally
            local_path = save_processed_locally(
                {"filename": filename, "source_type": source_type, "chunks": chunks},
                source_type,
                filename,
            )
            logfire.info(f"[{filename}] saved chunks → {local_path}")

            # 4. Embed (all chunks first, so a failure never leaves a half-indexed file)
            embeddings = embed_texts(chunks)
            if len(embeddings) != len(chunks):
                raise RuntimeError(
                    f"embedding count mismatch: {len(embeddings)} vs {len(chunks)} chunks"
                )
            logfire.info(f"[{filename}] embedded")

            # 5. Index in Qdrant, in batches
            model_name = get_active_model_name()
            points = [
                models.PointStruct(
                    id=_point_id(source_type, filename, i),
                    vector=vector,
                    payload={
                        "text": chunk,
                        "source": filename,
                        "source_type": source_type,
                        "chunk_index": i,
                        "embedding_model": model_name,
                    },
                )
                for i, (chunk, vector) in enumerate(zip(chunks, embeddings))
            ]
            for i in range(0, len(points), UPSERT_BATCH_SIZE):
                _upsert(points[i : i + UPSERT_BATCH_SIZE])
            logfire.info(f"[{filename}] indexed {len(points)} points")
            return "indexed"

        except Exception as e:
            logfire.error(f"[{filename}] FAILED: {e}")
            return "failed"


def process_directory(dir_path: str, source_type: str, resume: bool = False) -> dict:
    """Process every file in a directory (non-recursive). Returns per-status counts."""
    stats = {"indexed": 0, "skipped": 0, "failed": 0}
    failed_files: list[str] = []

    with logfire.span("Scanning Directory", path=dir_path, source=source_type):
        files = sorted(
            f
            for f in os.listdir(dir_path)
            if os.path.isfile(os.path.join(dir_path, f))
            and not f.startswith((".", "~$"))  # hidden files and Office lock files
        )
        logfire.info(f"Found {len(files)} files in {dir_path}.")

        for n, filename in enumerate(files, 1):
            logfire.info(f"({n}/{len(files)}) {filename}")
            status = process_file(
                os.path.join(dir_path, filename), filename, source_type, resume=resume
            )
            stats[status] += 1
            if status == "failed":
                failed_files.append(filename)

    logfire.info(f"Directory '{dir_path}' done: {stats}")
    if failed_files:
        logfire.warning(f"Failed files in '{dir_path}': {failed_files}")
    return stats


# ── Collection setup + orchestration ───────────────────────────────────────────


def _ensure_collection(wipe: bool):
    if wipe:
        with logfire.span("Wiping Collection"):
            if qdrant_client.collection_exists(settings.QDRANT_COLLECTION):
                qdrant_client.delete_collection(settings.QDRANT_COLLECTION)
                logfire.info(f"Collection '{settings.QDRANT_COLLECTION}' deleted.")

    if not qdrant_client.collection_exists(settings.QDRANT_COLLECTION):
        dim = get_embedding_dim()
        qdrant_client.create_collection(
            collection_name=settings.QDRANT_COLLECTION,
            vectors_config=models.VectorParams(size=dim, distance=models.Distance.COSINE),
        )
        logfire.info(f"Created collection '{settings.QDRANT_COLLECTION}' ({dim}-dim, Cosine).")

    # Keyword indexes make source/source_type filters (resume checks, per-type search) fast.
    for field in ("source", "source_type"):
        try:
            qdrant_client.create_payload_index(
                collection_name=settings.QDRANT_COLLECTION,
                field_name=field,
                field_schema=models.PayloadSchemaType.KEYWORD,
            )
        except Exception as e:
            logfire.info(f"Payload index '{field}' not created (may already exist): {e}")


def _infer_source_type(name: str, default: str) -> str:
    name = name.lower()
    if "true" in name:
        return "true"
    if "noisy" in name:
        return "noisy"
    return default


def run_universal_ingestion(
    base_dir: str,
    explicit_source_type: str | None = None,
    wipe: bool = False,
    resume: bool = False,
):
    """
    Scan base_dir. Sub-folders map to source types ("true", "noisy", or the folder name);
    with no sub-folders the whole directory is one source.
    """
    totals = {"indexed": 0, "skipped": 0, "failed": 0}

    def _add(stats: dict):
        for k in totals:
            totals[k] += stats[k]

    with logfire.span("Universal Ingestion Started", base_directory=base_dir):
        _ensure_collection(wipe)

        subdirs = sorted(
            d for d in os.listdir(base_dir) if os.path.isdir(os.path.join(base_dir, d))
        )

        if not subdirs:
            source_type = explicit_source_type or _infer_source_type(
                os.path.basename(os.path.normpath(base_dir)), "general"
            )
            logfire.info(f"No sub-folders — processing '{base_dir}' as '{source_type}'.")
            _add(process_directory(base_dir, source_type, resume=resume))
        else:
            for subdir in subdirs:
                source_type = _infer_source_type(subdir, subdir)
                _add(process_directory(os.path.join(base_dir, subdir), source_type, resume=resume))

    logfire.info(f"INGESTION SUMMARY: {totals}")
    return totals


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Ingest documents into Qdrant.")
    parser.add_argument("target_dir", nargs="?", default="DATA")
    parser.add_argument("source_type", nargs="?", default=None)
    parser.add_argument("--wipe", action="store_true", help="Drop and recreate the collection first.")
    parser.add_argument("--resume", action="store_true", help="Skip files already indexed.")
    args = parser.parse_args()

    if not os.path.exists(args.target_dir):
        print(f"Error: path '{args.target_dir}' does not exist.")
        sys.exit(1)

    run_universal_ingestion(
        args.target_dir,
        explicit_source_type=args.source_type,
        wipe=args.wipe,
        resume=args.resume,
    )
    logfire.info("Ingestion job completed.")

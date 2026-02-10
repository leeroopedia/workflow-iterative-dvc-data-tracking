# DVC Data Tracking Workflow

> Track data files and directories with content-addressed caching, producing lightweight Git-friendly pointer files.

## Overview

### What is this?

This project implements the data tracking workflow behind DVC's `dvc add` command. It takes data files or directories in your workspace, computes their content hashes, stores the data in a local cache using content-addressed storage, and creates small `.dvc` pointer files that can be committed to Git. This lets you version-control arbitrarily large datasets without storing them directly in Git.

### Why use this?

Git was not designed to handle large binary files — datasets, model weights, images, and other ML artifacts quickly bloat repository size and degrade performance. This workflow solves that by separating data storage from version control: the actual data goes into an efficient hash-based cache, while Git tracks only the tiny pointer files. The result is fast Git operations, deduplicated storage, and full version history for your data.

### When to use this?

Use this workflow when you have data files that need version control but should not live inside Git:

- Adding a new dataset to a project for the first time
- Updating a tracked dataset after reprocessing or augmentation
- Tracking model artifacts produced outside an automated pipeline
- Versioning large binary files (images, audio, video, archives)

**Example use cases:**
- A data scientist adds `train.csv` and `test.csv` to DVC tracking before starting experiments
- A team updates a shared image dataset and needs to version the change
- A model checkpoint is produced manually and needs to be tracked for reproducibility

---

## Quick Start

### Prerequisites

- Python 3.10+
- Git (for the git staging step)

### Installation

```bash
git clone https://github.com/leeroopedia/workflow-iterative-dvc-data-tracking.git
cd workflow-iterative-dvc-data-tracking
pip install -r requirements.txt
```

### Basic Usage

```bash
# Track a single file
python scripts/track_data.py examples/sample_data.csv

# Track a directory
python scripts/track_data.py examples/

# Track with glob patterns
python scripts/track_data.py "examples/*.csv" --glob

# See all options
python scripts/track_data.py --help
```

---

## Project Structure

```
workflow-iterative-dvc-data-tracking/
├── README.md
├── requirements.txt
├── .gitignore
├── config/
│   └── default.yaml              # Default configuration
├── src/
│   ├── __init__.py
│   ├── pipeline.py                # Orchestrates the full 6-step workflow
│   ├── targets/                   # Step 1: Resolve Targets
│   │   ├── __init__.py
│   │   ├── resolver.py            # Path resolution and target discovery
│   │   └── glob_expander.py       # Shell-style glob pattern expansion
│   ├── graph/                     # Step 2: Validate Dependency Graph
│   │   ├── __init__.py
│   │   └── validator.py           # DAG conflict detection
│   ├── hashing/                   # Step 3: Compute Content Hash
│   │   ├── __init__.py
│   │   └── hasher.py              # MD5 hashing for files and directories
│   ├── cache/                     # Step 4: Transfer to Cache
│   │   ├── __init__.py
│   │   └── manager.py             # Content-addressed cache storage
│   ├── metafile/                  # Step 5: Create/Update .dvc Metafile
│   │   ├── __init__.py
│   │   └── writer.py              # .dvc pointer file generation
│   └── scm/                       # Step 6: Stage Git Changes
│       ├── __init__.py
│       └── git_staging.py         # Git add automation
├── scripts/
│   ├── track_data.py              # Main CLI entry point
│   └── inspect_cache.py           # Cache inspection utility
├── tests/
│   ├── __init__.py
│   ├── test_targets.py
│   ├── test_graph.py
│   └── test_hashing.py
└── examples/
    └── sample_data.csv            # Sample data file for testing
```

**Why this structure?** Each of DVC's 6 data tracking steps is isolated into its own module under `src/`. This mirrors how the actual DVC codebase separates concerns (target resolution, graph validation, hashing, caching, file I/O, and SCM integration). The `pipeline.py` orchestrator ties them together, while `scripts/` provides user-facing entry points.

---

## Configuration

Configuration lives in `config/default.yaml` and can be overridden via CLI flags.

### Key Parameters

| Parameter | CLI Flag | Description | Default |
|-----------|----------|-------------|---------|
| `cache.dir` | `--cache-dir` | Path to the cache directory | `.dvc/cache` |
| `cache.type` | `--link-type` | Workspace link type after caching | `copy` |
| `core.autostage` | `--autostage` | Auto-stage .dvc files via git add | `false` |
| `hashing.algorithm` | — | Hash algorithm for content addressing | `md5` |

---

## Detailed Usage

### Step-by-Step Guide

The workflow executes 6 steps in sequence:

**Step 1 — Resolve Targets:** Identifies the files or directories to track. Expands glob patterns if `--glob` is set and resolves each path to an absolute location. Checks if a `.dvc` file already exists (update vs. create).

**Step 2 — Validate Dependency Graph:** Ensures the new targets don't conflict with existing tracked outputs. Checks for overlapping paths (e.g., tracking both a directory and a file inside it) and duplicate outputs.

**Step 3 — Compute Content Hash:** Hashes each target using MD5. Single files are hashed directly. Directories are hashed by computing a manifest of all contained files and their individual hashes, then hashing the manifest.

**Step 4 — Transfer to Cache:** Copies file content into `.dvc/cache/files/md5/<hash[:2]>/<hash[2:]>`. The cache uses content-addressed storage for automatic deduplication. After caching, the workspace file is replaced with a link (copy, symlink, hardlink, or reflink).

**Step 5 — Create/Update .dvc Metafile:** Writes a `.dvc` YAML file recording the hash, size, and path. Also adds the tracked file to `.gitignore` so Git ignores the raw data.

**Step 6 — Stage Git Changes:** If `--autostage` is set, runs `git add` on the `.dvc` and `.gitignore` files. Otherwise, prints the command for the user to run manually.

### Advanced Options

```bash
# Skip cache transfer (hash only, useful for staging large batches)
python scripts/track_data.py data.bin --no-commit

# Use symlinks instead of copies for workspace files
python scripts/track_data.py data/ --link-type symlink

# Exclude files from directory hashing
python scripts/track_data.py data/ --ignore "*.tmp" "*.log"

# Verbose output for debugging
python scripts/track_data.py data.csv --verbose

# Inspect what's in the cache
python scripts/inspect_cache.py --verify
```

---

## Development

### Running Tests

```bash
pytest tests/ -v
```

### Code Style

The project uses standard Python conventions:
- Type hints on all function signatures
- Docstrings with Args/Returns/Raises sections
- Logging via the `logging` module at appropriate levels

---

## References

- [DVC Documentation — `dvc add`](https://dvc.org/doc/command-reference/add)
- [DVC Source Repository](https://github.com/iterative/dvc)
- [DVC Internals: Content-Addressable Storage](https://dvc.org/doc/user-guide/project-structure/internal-files)
- Key source files in the DVC codebase:
  - `dvc/repo/add.py` — Main add operation and pipeline orchestration
  - `dvc/output.py` — Output hashing, cache sync, and checkout
  - `dvc/cachemgr.py` — Cache directory management and link types
  - `dvc/dvcfile.py` — `.dvc` file parsing and writing
  - `dvc/repo/scm_context.py` — Git staging automation
  - `dvc/repo/graph.py` — Dependency graph construction and validation

---

## License

MIT

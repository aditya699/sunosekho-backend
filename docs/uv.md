# uv - Python Package Manager

## What is uv?

uv is a fast Python package manager written in Rust. Think of it as a faster replacement for pip + venv + pip-tools combined.

## Key Files

### `pyproject.toml`
- Project configuration file
- Lists direct dependencies (what YOU asked for)
- Example: `fastapi>=0.128.0` means "fastapi version 0.128.0 or higher"

### `uv.lock`
- Auto-generated lock file
- Contains EXACT versions of ALL dependencies (including sub-dependencies)
- Ensures everyone gets identical packages
- Never edit manually, always commit to git

## Common Commands

```bash
# Create virtual environment
uv venv

# Activate venv (run this every time you open terminal)
source .venv/bin/activate  # Linux/Mac
.venv\Scripts\activate     # Windows

# Install all dependencies from lock file
uv sync

# Add a new package
uv add <package-name>
# Example: uv add requests

# Add dev dependency (testing, linting tools)
uv add --dev pytest

# Remove a package
uv remove <package-name>

# Update a specific package
uv lock --upgrade-package <package-name>

# Update all packages
uv lock --upgrade

# Run a command with the venv
uv run <command>
# Example: uv run uvicorn app.main:app --reload
```

## Why uv over pip?

1. **Speed** - 10-100x faster than pip
2. **Lock file** - Reproducible builds (pip doesn't have this built-in)
3. **Single tool** - Replaces pip, venv, pip-tools, virtualenv
4. **Reliable** - Better dependency resolution

## Workflow

### First time setup (new developer)
```bash
git clone <repo>
cd sunosekho-backend
uv venv
source .venv/bin/activate
uv sync
```

### Adding new dependency
```bash
uv add <package>
git add pyproject.toml uv.lock
git commit -m "Add <package>"
```

### After pulling changes
```bash
git pull
uv sync  # Installs any new dependencies
```

## Project Structure

```
sunosekho-backend/
├── pyproject.toml    # Your dependencies
├── uv.lock           # Locked versions (auto-generated)
├── .venv/            # Virtual environment (don't commit)
└── app/              # Your code
```

## Tips

- Always activate venv before working: `source .venv/bin/activate`
- Always run `uv sync` after pulling changes
- Commit both `pyproject.toml` and `uv.lock`
- Never commit `.venv/` folder
"""Backend-only provider configuration. Never expose the raw file through the API."""
import csv
import hashlib
import json
import os
from pathlib import Path
import subprocess
from tempfile import NamedTemporaryFile
from threading import Lock
from typing import Annotated, Literal, get_args
from secrets import compare_digest

from pydantic import StringConstraints, TypeAdapter

from backend.config import Settings

Hosted = Literal[
    "groq", "gemini", "openrouter", "openai", "cloudflare", "mistral", "huggingface",
    "anthropic", "deepseek", "xai", "cerebras", "nvidia", "sambanova", "together",
    "fireworks", "cohere", "zai", "custom",
]
Provider = Hosted | Literal["ollama","magnitude"]
ModelName = Annotated[str, StringConstraints(strip_whitespace=True, max_length=180, pattern=r"^[\w.:/@-]+$")]
_model = TypeAdapter(ModelName)
CONFIG_JSON = Path(__file__).resolve().parents[2] / ".wood" / "api-models.json"
_lock = Lock()

try:
    import win32cred
    import pywintypes
except ImportError:
    win32cred = None
    pywintypes = None


class ConfigError(Exception):
    def __init__(self, code: str):
        self.code = code


def valid_key(value: str) -> bool:
    return 0 < len(value) <= 1200 and value.isascii() and value.isprintable() and " " not in value


def read_config() -> dict:
    try:
        data = json.loads(CONFIG_JSON.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict) or not isinstance(data.get("providers"), dict):
            raise ValueError
        for provider, entry in data["providers"].items():
            if provider not in (*get_args(Hosted), "ollama","magnitude") or not isinstance(entry, dict):
                raise ValueError
            key = entry.get("api_key", "")
            if not isinstance(key, str) or (key and not valid_key(key)):
                raise ValueError
            if entry.get("model", "") != "":
                entry["model"] = _model.validate_python(entry["model"])
        return data
    except FileNotFoundError:
        return {"providers": {"ollama": {"model": ""}, **{
            p: {"api_key": "", "model": "openrouter/free" if p == "openrouter" else ""}
            for p in get_args(Hosted)
        }}}
    except (ValueError, RecursionError):
        raise ConfigError("invalid_provider_config") from None
    except OSError:
        raise ConfigError("provider_storage_unavailable") from None


def _restrict_windows(path: Path):
    # Restrict the empty file before writing secrets, even without pywin32.
    system = Path(os.environ["SystemRoot"]) / "System32"
    identity = subprocess.check_output([system/"whoami.exe", "/user", "/fo", "csv", "/nh"])
    sid = next(csv.reader(identity.decode("ascii", errors="replace").splitlines()))[-1]
    subprocess.run([system/"icacls.exe", path, "/inheritance:r", "/grant:r", f"*{sid}:F"],
                   check=True, capture_output=True)


def _write(data: dict):
    temp = None
    try:
        CONFIG_JSON.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with NamedTemporaryFile(dir=CONFIG_JSON.parent, mode="w", encoding="utf-8", delete=False) as f:
            temp = Path(f.name)
            if os.name == "nt":
                _restrict_windows(temp)
            json.dump(data, f, indent=2)
            f.write("\n")
        temp.replace(CONFIG_JSON)
    except (OSError, subprocess.SubprocessError, IndexError, KeyError, StopIteration):
        raise ConfigError("provider_storage_unavailable") from None
    finally:
        if temp:
            temp.unlink(missing_ok=True)


def _credential_not_found(exc: Exception) -> bool:
    # pywintypes.error exposes winerror; args also covers small test doubles.
    return getattr(exc, "winerror", None) == 1168 or bool(getattr(exc, "args", ())) and exc.args[0] == 1168


def _read_windows(provider: Hosted) -> tuple[bool, str | None, bool]:
    """Return (found, value, error), keeping credential material out of errors."""
    if not win32cred:
        return False, None, True
    try:
        entry = win32cred.CredRead(f"WOOD/{provider}", win32cred.CRED_TYPE_GENERIC)
        value = entry["CredentialBlob"].decode("utf-16-le")
        return True, value, False
    except Exception as exc:
        if _credential_not_found(exc):
            return False, None, False
        return False, None, True


def saved(provider: Hosted) -> str | None:
    if not win32cred:
        return None
    _, value, error = _read_windows(provider)
    return value if not error else None


def _write_windows(provider: Hosted, key: str) -> bool:
    if not win32cred:
        return False
    try:
        win32cred.CredWrite(f"WOOD/{provider}", key.encode("utf-16-le"), win32cred.CRED_TYPE_GENERIC)
    except Exception:
        return False
    found, value, error = _read_windows(provider)
    return not error and found and value is not None and compare_digest(value, key)


def _delete_windows(provider: Hosted) -> bool:
    if not win32cred:
        return False
    found, _, error = _read_windows(provider)
    if error:
        return False
    if not found:
        return True
    try:
        win32cred.CredDelete(f"WOOD/{provider}", win32cred.CRED_TYPE_GENERIC)
    except Exception:
        return False
    found, _, error = _read_windows(provider)
    return not error and not found


def migrate() -> dict[str, str]:
    """Move JSON keys to Windows only after a verified read-back."""
    if not win32cred:
        return {}
    with _lock:
        data = read_config()
        changed = []
        errors: dict[str, str] = {}
        for provider, entry in data["providers"].items():
            if not entry.get("api_key"):
                continue
            if _write_windows(provider, entry["api_key"]):
                entry["api_key"] = ""
                changed.append(provider)
            else:
                errors[provider] = "windows_verification_failed"
        if changed:
            try:
                _write(data)
            except ConfigError:
                # The atomic JSON write failed, so the original file and its
                # fallback keys remain intact. Report the incomplete migration.
                errors.update({provider: "provider_storage_unavailable" for provider in changed})
        return errors


def _resolve(provider: Hosted, settings: Settings, entries: dict) -> tuple[str, str | None]:
    value = entries.get(provider, {}).get("api_key")
    if value:
        return "json", value
    value = saved(provider)
    # Keep the established JSON -> Windows -> .env precedence.
    if value:
        return "windows", value
    fallback = getattr(settings, f"{provider}_api_key")
    return ("env", fallback.get_secret_value()) if fallback else ("missing", None)


def _status(settings: Settings) -> dict:
    migration_errors = migrate()
    entries = read_config()["providers"]
    sources = {p: _resolve(p, settings, entries)[0] for p in get_args(Hosted)}
    models = {p: entry["model"] for p, entry in entries.items() if entry.get("model")}
    if settings.groq_model:
        models.setdefault("groq", settings.groq_model)
    warnings: dict[str, str] = {}
    for provider, entry in entries.items():
        if entry.get("api_key"):
            warnings[provider] = ("windows_unavailable" if not win32cred else
                                  migration_errors.get(provider, "windows_verification_failed"))
    warnings.update({p: code for p, code in migration_errors.items()
                     if code == "provider_storage_unavailable" and p not in warnings})
    return {"sources": sources, "models": models, "warnings": warnings}


def metadata(settings: Settings):
    # Retain the original internal return shape for callers outside the API.
    result = _status(settings)
    return result["sources"], result["models"]


def status(settings: Settings) -> dict:
    return _status(settings)


def get(provider: Hosted, settings: Settings) -> str | None:
    return _resolve(provider, settings, read_config()["providers"])[1]


def _fingerprint(key: str, endpoint: str) -> str:
    return hashlib.sha256(f"{endpoint}\0{key}".encode()).hexdigest()


def free_catalog(provider: Hosted, settings: Settings, endpoint: str) -> list[str]:
    entries = read_config()["providers"]
    entry = entries.get(provider, {})
    catalog = entry.get("free_chat_models")
    if not isinstance(catalog, list) or not all(isinstance(m, str) for m in catalog):
        return []
    source, key = _resolve(provider, settings, entries)
    if source not in ("windows", "json") or not key or entry.get("free_key") != _fingerprint(key, endpoint):
        return []
    return catalog


def set_free_catalog(provider: Hosted, settings: Settings, key: str, endpoint: str, models: list[str]):
    """Attach discovery to an existing credential without rewriting it or the vault."""
    with _lock:
        data = read_config()
        source, current = _resolve(provider, settings, data["providers"])
        if source not in ("json", "windows") or not current or not compare_digest(key, current):
            raise ConfigError("missing_key")
        entry = data["providers"].setdefault(provider, {})
        if models:
            entry["free_key"] = _fingerprint(key, endpoint)
            entry["free_chat_models"] = models
        else:
            entry.pop("free_key", None)
            entry.pop("free_chat_models", None)
        _write(data)


def update(provider: Hosted, key: str | None, *, remove_windows: bool = False,
           free_chat_models: list[str] | None = None, endpoint: str = ""):
    with _lock:
        data = read_config()
        entry = data["providers"].setdefault(provider, {"model": ""})
        entry.pop("free_key", None)
        entry.pop("free_chat_models", None)
        if key and free_chat_models:
            entry["free_key"] = _fingerprint(key, endpoint)
            entry["free_chat_models"] = free_chat_models
        if key is None:
            if not win32cred:
                if remove_windows:
                    raise ConfigError("vault_unavailable")
                entry["api_key"] = ""
                _write(data)
                return
            # If the vault cannot be read, retain JSON as a recovery path.
            _found, _value, error = _read_windows(provider)
            if error:
                raise ConfigError("vault_unavailable")
            if not _delete_windows(provider):
                raise ConfigError("vault_unavailable")
            entry["api_key"] = ""
            _write(data)
            return

        if win32cred and _write_windows(provider, key):
            entry["api_key"] = ""
            try:
                _write(data)
            except ConfigError:
                # Keep the new key as a JSON fallback if the cleanup write can
                # be retried; never discard the only verified copy.
                entry["api_key"] = key
                _write(data)
            return

        # Windows storage is unavailable or rejected the key. Preserve it in
        # JSON and let capabilities() expose a visible fallback warning.
        entry["api_key"] = key
        _write(data)


def update_models(models: dict[Provider, str | None]):
    with _lock:
        data = read_config()
        for provider, model in models.items():
            data["providers"].setdefault(provider, {})["model"] = model or ""
        _write(data)

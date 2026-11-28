from pathlib import Path
from typing import Optional
import httpx

from app.core.config import get_settings


class StorageBackend:
    """Unified object storage supporting local disk (dev/test) and Supabase Storage (prod)."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.root = self.settings.storage_root_path

    @property
    def use_supabase(self) -> bool:
        return (
            self.settings.STORAGE_MODE.lower() == "supabase"
            and bool(self.settings.SUPABASE_URL)
            and bool(self.settings.SUPABASE_SERVICE_ROLE_KEY)
        )

    def _bucket_and_key(self, rel_path: str) -> tuple[str, str]:
        clean = rel_path.lstrip("/").replace("\\", "/")
        if clean.startswith(("artifacts/", "models/", "reports/")):
            return self.settings.SUPABASE_ARTIFACT_BUCKET, clean
        return self.settings.SUPABASE_DATASET_BUCKET, clean

    def save_bytes(self, rel_path: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        clean = rel_path.lstrip("/").replace("\\", "/")
        if self.use_supabase:
            bucket, key = self._bucket_and_key(clean)
            url = f"{self.settings.SUPABASE_URL.rstrip('/')}/storage/v1/object/{bucket}/{key}"
            headers = {
                "Authorization": f"Bearer {self.settings.SUPABASE_SERVICE_ROLE_KEY}",
                "apikey": self.settings.SUPABASE_SERVICE_ROLE_KEY,
                "Content-Type": content_type,
                "x-upsert": "true",
            }
            resp = httpx.post(url, content=data, headers=headers, timeout=60.0)
            resp.raise_for_status()
            return clean

        target = (self.root / clean).resolve()
        if not str(target).startswith(str(self.root)):
            raise ValueError("Invalid storage path traversal detected")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return clean

    def read_bytes(self, rel_path: str) -> bytes:
        clean = rel_path.lstrip("/").replace("\\", "/")
        if self.use_supabase:
            bucket, key = self._bucket_and_key(clean)
            url = f"{self.settings.SUPABASE_URL.rstrip('/')}/storage/v1/object/authenticated/{bucket}/{key}"
            headers = {
                "Authorization": f"Bearer {self.settings.SUPABASE_SERVICE_ROLE_KEY}",
                "apikey": self.settings.SUPABASE_SERVICE_ROLE_KEY,
            }
            resp = httpx.get(url, headers=headers, timeout=60.0)
            resp.raise_for_status()
            return resp.content

        target = (self.root / clean).resolve()
        if not str(target).startswith(str(self.root)) or not target.exists():
            raise FileNotFoundError(f"Storage artifact not found: {clean}")
        return target.read_bytes()

    def exists(self, rel_path: str) -> bool:
        clean = rel_path.lstrip("/").replace("\\", "/")
        if self.use_supabase:
            try:
                self.read_bytes(clean)
                return True
            except Exception:
                return False
        target = (self.root / clean).resolve()
        return str(target).startswith(str(self.root)) and target.exists()

    def local_path(self, rel_path: str) -> Optional[Path]:
        if self.use_supabase:
            return None
        clean = rel_path.lstrip("/").replace("\\", "/")
        target = (self.root / clean).resolve()
        if str(target).startswith(str(self.root)):
            return target
        return None

    def delete(self, rel_path: str) -> None:
        clean = rel_path.lstrip("/").replace("\\", "/")
        if self.use_supabase:
            bucket, key = self._bucket_and_key(clean)
            url = f"{self.settings.SUPABASE_URL.rstrip('/')}/storage/v1/object/{bucket}/{key}"
            headers = {
                "Authorization": f"Bearer {self.settings.SUPABASE_SERVICE_ROLE_KEY}",
                "apikey": self.settings.SUPABASE_SERVICE_ROLE_KEY,
            }
            httpx.delete(url, headers=headers, timeout=30.0)
            return
        target = (self.root / clean).resolve()
        if str(target).startswith(str(self.root)) and target.exists():
            target.unlink()


storage_backend = StorageBackend()


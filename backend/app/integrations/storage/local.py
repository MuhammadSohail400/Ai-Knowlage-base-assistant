from pathlib import Path
from uuid import UUID


class LocalFileStorage:
    def __init__(self, root: str) -> None:
        self.root = Path(root)

    def save(self, company_id: UUID, storage_key: str, data: bytes) -> str:
        target = self.root / str(company_id) / storage_key
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return str(target)

    def read(self, company_id: UUID, storage_key: str) -> bytes:
        target = self.root / str(company_id) / storage_key
        return target.read_bytes()

    def delete(self, company_id: UUID, storage_key: str) -> None:
        target = self.root / str(company_id) / storage_key
        target.unlink(missing_ok=True)

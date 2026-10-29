from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.core.files.storage import FileSystemStorage


class PrivateUploadStorage(FileSystemStorage):
    """Arquivos fora de static, sem URL pública, inclusive no desenvolvimento."""

    @property
    def base_location(self):
        return settings.PRIVATE_UPLOAD_ROOT

    @property
    def location(self):
        return str(Path(settings.PRIVATE_UPLOAD_ROOT).resolve())

    def url(self, name):
        raise ValueError("Uploads privados não possuem URL pública.")


private_storage = PrivateUploadStorage(
    file_permissions_mode=0o600, directory_permissions_mode=0o700
)


def private_upload_path(instance, filename):
    extension = Path(filename).suffix.lower()
    return f"originais/{uuid4().hex}{extension}"

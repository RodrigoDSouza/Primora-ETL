from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError

from apps.core.login_security import PRUNE_BATCH_SIZE, prune_expired


class Command(BaseCommand):
    help = "Remove contadores de login expirados em lotes, pulando registros em uso."

    def add_arguments(self, parser):
        parser.add_argument("--max-batches", type=int, default=20)

    def handle(self, *args, **options):
        max_batches = options["max_batches"]
        if not 1 <= max_batches <= 100:
            raise CommandError("--max-batches deve estar entre 1 e 100.")
        deleted = 0
        for _ in range(max_batches):
            try:
                count = prune_expired()
            except DatabaseError:
                raise CommandError(
                    f"Limpeza interrompida. Registros removidos: {deleted}."
                ) from None
            deleted += count
            if count < PRUNE_BATCH_SIZE:
                break
        self.stdout.write(f"Registros removidos: {deleted}.")

from django.core.management.base import BaseCommand, CommandError

from catalog.buyer_auth import set_buyer_password
from catalog.services import find_client_by_login


class Command(BaseCommand):
    help = "Задаёт пароль для входа покупателя по электронной почте или телефону"

    def add_arguments(self, parser):
        parser.add_argument("login", help="Электронная почта или телефон покупателя")
        parser.add_argument("password", help="Новый пароль")

    def handle(self, *args, **options):
        client = find_client_by_login(options["login"])
        if not client:
            raise CommandError("Покупатель с такими данными не найден.")
        set_buyer_password(client["client_id"], options["password"])
        self.stdout.write(
            self.style.SUCCESS(
                f"Пароль задан для покупателя «{client['full_name']}» (код {client['client_id']})."
            )
        )

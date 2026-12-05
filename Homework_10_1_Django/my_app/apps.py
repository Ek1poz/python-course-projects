from django.apps import AppConfig


class MyAppConfig(AppConfig):
    name = 'my_app'

    def ready(self) -> None:
        """
        Register application signal handlers.
        """
        import my_app.signals  # noqa: F401

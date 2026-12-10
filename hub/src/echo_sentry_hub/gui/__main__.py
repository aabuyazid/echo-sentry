from __future__ import annotations

from echo_sentry_hub.__main__ import configure_logging
from echo_sentry_hub.config import Settings
from echo_sentry_hub.gui.app import EchoSentryApp
from echo_sentry_hub.store import Store


def main() -> None:
    settings = Settings()
    configure_logging(settings.log_level)
    store = Store(settings.db_path)
    store.connect()
    try:
        EchoSentryApp(settings, store).run()
    finally:
        store.close()


if __name__ == "__main__":
    main()

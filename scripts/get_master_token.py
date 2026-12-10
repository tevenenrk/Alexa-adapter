#!/usr/bin/env python3
"""Jednorazowe wygenerowanie "master tokena" Google dla gkeepapi.

Krok po kroku (na komputerze, w przeglądarce):
  1. Otwórz https://accounts.google.com/EmbeddedSetup i zaloguj się na konto,
     na którym masz Google Keep. Na końcu kliknij "I agree" / "Zgadzam się"
     (strona może potem wisieć na ładowaniu – to normalne).
  2. Narzędzia deweloperskie (F12) -> Application / Aplikacja -> Cookies ->
     accounts.google.com -> skopiuj wartość ciasteczka ``oauth_token``
     (zaczyna się od ``oauth2_4/``). Token jest jednorazowy i ważny kilka minut.
  3. Uruchom:  pip install gpsoauth && python scripts/get_master_token.py

Wynik (``aas_et/...``) wpisz jako ``google_master_token`` w lambda/config.json.
UWAGA: master token daje pełny dostęp do konta Google – trzymaj go w tajemnicy.
Unieważnisz go, usuwając urządzenie / zmieniając hasło w ustawieniach konta Google.
"""

from __future__ import annotations

import getpass
import sys

try:
    import gpsoauth
except ImportError:
    sys.exit("Brak biblioteki: pip install gpsoauth")

DEVICE_ID = "3c9a6b2f1d4e5a70"  # to samo co keep_device_id w konfiguracji


def main() -> None:
    email = input("Adres Gmail: ").strip()
    oauth_token = getpass.getpass("Wartość ciasteczka oauth_token (nie będzie widoczna): ").strip()
    device_id = input(f"Device ID [{DEVICE_ID}]: ").strip() or DEVICE_ID

    result = gpsoauth.exchange_token(email, oauth_token, device_id)
    token = result.get("Token")
    if not token:
        sys.exit(f"Nie udało się: {result}\nWygeneruj nowe ciasteczko oauth_token i spróbuj od razu.")
    print("\nTwój master token (wklej do google_master_token):\n")
    print(token)


if __name__ == "__main__":
    main()

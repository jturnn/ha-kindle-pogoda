# Kindle Pogoda

Integracja Home Assistant, która rysuje ekran pogody (PNG, 16 odcieni szarości) dla czytnika e-ink, np. Kindle Paperwhite 4 (1072×1448).

- dane z dowolnej encji `weather` (np. met.no),
- temperatura teraz, zakres dnia, opady, odczuwalna, wiatr, UV,
- wykres 24 h: temperatura, odczuwalna, opady, noc/dzień (wschód i zachód słońca),
- prognoza na 5 dni.

Obrazek: `http://<ha>/api/kindle_pogoda/image.png` (bez logowania, zawiera tylko pogodę). Parametr `?fresh` wymusza ponowne rysowanie.

## Instalacja

HACS → Custom repositories → `https://github.com/jturnn/ha-kindle-pogoda` (Integration) → Download → restart HA → Ustawienia → Urządzenia i usługi → Dodaj integrację → Kindle Pogoda.

## Czcionki

Source Serif 4 (Adobe) i Lato (Łukasz Dziedzic), obie na licencji SIL Open Font License 1.1 — pliki licencji w `custom_components/kindle_pogoda/fonts/`. Pliki czcionek dołączone bez zmian.

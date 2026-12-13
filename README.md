# Luma Studio

**Luma's Notes Studio**: app studio Instagram untuk @lumasnotes (jam Bali, checklist harian, ide konten, kalender posting, goals).

Alamat app: https://andreyacorry-cmyk.github.io/luma-studio/

## Catatan

- Centang, catatan, dan pengaturan disimpan di browser perangkat yang dipakai, tidak tersinkron antar perangkat.
- Data Instagram dibaca dari `live.json`. File ini diperbarui tiap jam oleh GitHub Actions (`.github/workflows/instagram.yml`, gratis untuk repo publik) lewat Composio.
  Perlu secret `COMPOSIO_API_KEY` di Settings > Secrets and variables > Actions.
- Tombol "Ask Claude to update" hanya jalan di dalam Claude.

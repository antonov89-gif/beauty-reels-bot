# Ограничения среды Arena (честно)

## Что НЕ работает / НЕ проверено здесь
- ffmpeg/ffprobe отсутствуют → монтаж, loudness, full AV-sync, scopes: NOT VERIFIED.
- pytest/Pillow/cv2 отсутствуют → тесты на unittest; JPEG-цвет: только PPM-статистика.
- GPU отсутствует → 3D/видео-рендер, ComfyUI, Tripo: только документация.
- Сеть Arena: только github/npm/pypi → YouTube/Instagram/Firecrawl хосты недоступны.
- MCP (playwright/context7/firecrawl): сконфигурированы, но НЕ протестированы в Arena.
- Платные сервисы (Seedance/Kling/ElevenLabs/Lumean/APIPod и др.): gated, 0 трат, нужен yes владельца.
- Публикация (Zernio/Metricool/YouTube API): gated, без разрешения не публикуем.

## Что реально протестировано (2026-11-30)
- 17 unittest-тестов: реестры, роутер, граф, пайплайн, SRT-липсинк, PPM-цвет, память, секреты — PASS.
- Реальный EP1_ru.srt с ветки короля: 42 реплики, 127.42 с, 0 проблем — PASS (SRT-уровень).
- bootstrap/discover/graph/router/pipeline/self_improve/color — все запускаются.

## Что требует авторизации / оплаты
- Firecrawl: FIRECRAWL_API_KEY. ElevenLabs/Lumean: ключи + оплата TTS.
- Seedance/Kling/Nano Banana/FLUX/APIPod: ключи + оплата генерации (спросить владельца).
- vidIQ/NexLev/Zernio/Metricool/YouTube API: аккаунты/ключи.
- GPU-хост для ffmpeg/pytest/Pillow/Whisper/Three.js/Blender/HyperFrames/Remotion.

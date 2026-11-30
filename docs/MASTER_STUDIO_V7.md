# MASTER STUDIO V7.0 — реальная реализация (исправление замечаний GPT)

## Что было не так в V6 и как исправлено
1. **Примитивные аналоги вместо оригиналов** → Graphify CLI 0.9.112 и context-mode 2.2.4
   реально установлены и протестированы; RTK честно BLOCKED (редирект релизов + нет cargo),
   с воспроизводимым `install_tools.sh` для Codex/Kimi. Studio graph.py — адаптер, не замена.
2. **self_improve только проверял JSON** → настоящий движок: probe → кадры → аудио →
   дефекты → FFmpeg-исправления (loudnorm/eq/colorbalance) → перерендер → перепроверка →
   сравнение → откат. Критический дефект блокирует PASS; непроверяемо → NOT VERIFIED.
3. **SRT ≠ липсинк** → разделены `subtitle_check.py` и `lipsync_check.py` (Whisper word
   timestamps + offset в секундах). SyncNet — BLOCKED (torch+модель), не подделан.
4. **Средний RGB** → `color_check.py`: waveform, RGB parade, vectorscope, экспозиция,
   баланс белого, пересветы/тени, насыщенность, тон кожи, дрейф соседних кадров (Pillow+numpy).
5. **Скиллы только Markdown** → каждый из 16 скиллов дополнен блоком V7.0: реализация,
   запуск, практический тест, статус, автоактивация. 33 скилла и 6 агентов короля сохранены
   (референсированы, не скопированы).
6. **Bootstrap** → идемпотентная проверка зависимостей по платформам, честные MISSING.
7. **Тесты** → 26 тестов, включая 12 негативных (рассинхрон, критический дефект, пустой SRT,
   за пределами длительности, пересвет, отсутствующие зависимости/граф/MCP, лимит циклов).
8. **Слияние** → `docs/MERGE_PLAN.md` + `docs/studio-v7.patch`; слепой merge запрещён.
9. **Приёмка** → `TOOL_STATUS.json`: INSTALLED AND TESTED / BLOCKED / CONFIGURED ONLY / NOT INSTALLED.

## Доказательства (Arena, 2026-11-30)
- ffmpeg 7.0.2: probe 4.0s video+audio; кадры извлечены.
- color: gray PASS, white FAIL (100% highlights), testsrc FAIL (11%).
- self_improve: gray PASS; overexposed FAIL «critical blocks PASS».
- lipsync: NOT VERIFIED (HF blocked) + subtitle PASS отдельно.
- graphify --help exit 0; context-mode --version 2.2.4; 26/26 тестов PASS.

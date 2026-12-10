# Demo Agent — Team 2

Xây source demo mới hoàn toàn tại đây: nâng cấp agent của Team 1 thành production agent. Không bắt buộc theo khuôn cấu trúc team1; cấu trúc phải rõ ràng, đơn giản.

Thư mục này là git worktree của repo `team1/demo-agent`, branch `team2`; source demo đã hoàn thiện. `team1/` chỉ đọc để tham khảo — không edit bất kỳ file nào.

## Năng lực phải thể hiện (gắn với topic Team 2)

context compaction · prompt caching · security hooks · model routing · token/cost monitoring · trace analysis · regression evals.

Topic chi tiết: `../.claude/rules/topics/CLAUDE.md` và `../topics/`.

## Ràng buộc

- Mọi output (response, token usage, cost, trace, eval score) phải từ lần chạy thật với Claude API. Không hardcode, không mock số liệu.
- Code và output tiếng Anh.
- Ghi stack + lệnh build/run/test vào file này ngay khi scaffold xong.

## Stack và lệnh (Task 1)

- Backend: Python 3.14.3 qua uv, FastAPI 0.166.0, anthropic 2.18.0. Port 8002.
- Frontend: Next.js 16.5.1, React 19, TypeScript, Ant Design 6. Port 3002.
- Backend run: `cd backend && uv run uvicorn main:app --reload --port 8002`
- Backend test: `cd backend && uv run pytest -v`
- Frontend run: `cd frontend && npm run dev`
- Frontend check: `cd frontend && npm run typecheck && npm run build`

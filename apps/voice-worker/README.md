# voice-worker（第二階段預留）

預留給 LiveKit 即時雙向語音服務，目前沒有程式碼，也不在 `docker-compose.yml` 內啟動。

- 45 秒語音錦囊已由 `apps/api` 提供，與此服務無關。
- 啟動第二階段時，可使用既有的 `seven_day_passes`（驗證資格）與 `companion_memories`（長期記憶）資料表。
- 身分驗證沿用鐵律：由後端核發短效 LiveKit Token，不信任前端傳入的使用者或付費狀態。

# Geospatial ML checkpoints
1. Base 8d56da4. Downloaded 40 pairs from Sen1Floods11 v1.1 flood_train_data.csv, first four sorted IDs per region. Six regions train, two validation, two locked test. This is an independent regional split of the upstream training pool. Original regression suite started.
2. Trained trees on fixed samples. Validation selected LightGBM over RF and threshold. Test F1 0.7604 vs 0.7211 threshold. Native TreeSHAP and spatial shift recorded.
3. 117 real RTC readings. Ridge had the lowest observed MAE on the two reserved longitudes. U-Net predicted all water on the held-out pixels and is excluded from deployment. Added notebook entry points and MLflow replay.
4. Reports tab includes regional metrics, maps, TreeSHAP, feature shift and Niigata series. Seven MLflow runs finished. Verified model checksum inference on Mekong_1248200. Baseline 101 passed, 27 skips without PostgreSQL and original methodology source.
5. Added LangGraph evidence collection, guarded planner, local citations and auditable approvals. New API and benchmark tests pass on SQLite. Frontend build, lint and 17 unit tests passed. CI checks Compose, PostgreSQL, SQLite and Playwright.
5b. Fixed missing libexpat1 discovered by Compose CI. Added seven allowlisted JA/EN demo prompts, tested numeric tool answers and replayed five synthetic prompts locally. Both Playwright scenarios passed before this routing change. Rerun CI on the current head.

6. Docker Compose startup and cited report API passed GitHub Actions with libexpat1 installed. Added a measured README, Japanese summary, demo, interview answers and resume bullets. Remaining scientific limits include no Japanese drainage labels and large transfer differences. Hosted inference and hosted notebook sessions were not used.
6b. Preserve the chat tools array for tool names only. Model routing metadata now has a separate source field.

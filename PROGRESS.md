# Geospatial ML checkpoints
1. Base 8d56da4. Downloaded 40 pairs from Sen1Floods11 v1.1 flood_train_data.csv, first four sorted IDs per region. Six regions train, two validation, two locked test. This is an independent regional split of the upstream training pool. Original regression suite started.
2. Trained trees on fixed samples. Validation selected LightGBM over RF and threshold. Test F1 0.7604 vs 0.7211 threshold. Native TreeSHAP and spatial shift recorded.
3. 117 real RTC readings. Ridge had the lowest observed MAE on the two reserved longitudes. U-Net predicted all water on the held-out pixels and is excluded from deployment. Added notebook entry points and MLflow replay.
4. Reports tab includes regional metrics, maps, TreeSHAP, feature shift and Niigata series. Seven MLflow runs finished. Verified model checksum inference on Mekong_1248200. Baseline 101 passed, 27 skips without PostgreSQL and original methodology source.
5. Added LangGraph evidence collection, guarded planner, local citations and auditable approvals. New API and benchmark tests pass on SQLite. Frontend build, lint and 17 unit tests passed. CI checks Compose, PostgreSQL, SQLite and Playwright.

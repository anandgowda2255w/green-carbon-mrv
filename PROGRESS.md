# Geospatial ML checkpoints
1. Base 8d56da4. Downloaded 40 pairs from Sen1Floods11 v1.1 flood_train_data.csv, first four sorted IDs per region. Six regions train, two validation, two locked test. This is an independent regional split of the upstream training pool. Original regression suite started.
2. Trained trees on fixed samples. Validation selected LightGBM over RF and threshold. Test F1 0.7604 vs 0.7211 threshold. Native TreeSHAP and spatial shift recorded.

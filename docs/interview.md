# Green Carbon interview guide

## Two-minute demo

**0:00–0:20** Start on the Japanese Overview. “This fictional Niigata project covers twenty plots. My goal is to help a reviewer decide which declarations need follow-up. The methane estimate is educational.”

**0:20–0:45** Open Field detail and choose N-02 in 2026. “The declared drainage period includes wet radar observations. We compare observations from the same orbit, keep the dates and inspect the photo evidence. Sparse coverage can leave the dates uncertain.”

**0:45–1:15** Open Reports. “These maps come from a separate, real water-detection experiment. The first panel is radar, the second is a hand label and the third is LightGBM. We held out whole regions. F1 rose from 0.721 to 0.760.” Select Sri-Lanka. “Here F1 drops to 0.126. That is why I kept the classifier out of operational decisions.”

**1:15–1:35** Expand TreeSHAP and point to mean VH. “This feature affected model scores most on average. The Niigata chart below uses 13 real acquisitions at one public point. Lagged ridge regression beat the CNN on the reserved locations.”

**1:35–2:00** Select Prepare cited draft. “LangGraph collects the sources and checks the report. Missing methodology evidence is visible. Reject this draft if evidence needs work. Only an aggregator can approve a revision. Every decision is logged.” Show the text download on a separate approved synthetic draft.

## Ten questions and answers

1. **Why radar?** Sentinel-1 can observe through cloud cover. Smooth open water often produces a weak return. Wind, vegetation and viewing angle complicate interpretation.
2. **Why group by orbit?** Different viewing geometry can change backscatter. Comparing the same orbit limits one source of apparent change.
3. **Why split by location?** Adjacent pixels share land cover and acquisition conditions. Random pixel splits can overstate performance on unseen landscapes.
4. **Why LightGBM?** It narrowly led validation F1, handled nonlinear feature interactions and produced native TreeSHAP explanations. Random Forest was close enough to merit further replication.
5. **What failed?** The small U-Net predicted all water. With recall 1 and precision 0.157 it fails as a useful detector. I would investigate class balance and training region diversity using development data.
6. **What does a SHAP value mean?** It allocates a prediction’s difference from a reference output among input features. The units here are log odds. It cannot prove what caused drainage.
7. **How did the time-series model perform?** At two held-out points ridge achieved 1.84 dB MAE, persistence 2.07 and a temporal CNN 2.24. Eighteen overlapping windows provide limited evidence.
8. **How do you handle model drift?** The research CLI compares feature means to training statistics and reports ambiguous scores. I would collect fresh labelled examples and check regional recall before promoting a replacement.
9. **How do you prevent invented numbers?** Code computes estimates. The optional model sees fixed demo prompts and selects an allowed action. The report is rebuilt from recorded facts and checked before human review.
10. **What would justify deployment in Japan?** Local field polygons, dated water-level measurements, crop-stage records, independent farms and seasons, calibration and scientific review. Official credit assessment also needs an approved methodology and independent verification.

## Resume examples

**English** — Built a bilingual Sentinel-1 evidence review platform with FastAPI, React, PostgreSQL and LangGraph. Evaluated four water detectors on geographically held-out data, improving pooled F1 from 0.721 to 0.760 with LightGBM and documenting regional failure cases using TreeSHAP and MLflow.

**日本語** — Sentinel-1の観測データを活用し、日英対応の農業モニタリングシステムを構築。地域単位で分割した公開洪水データで4手法を比較し、LightGBMにより水域判定のF1を0.721から0.760に改善。TreeSHAPとMLflowで地域差とモデルの限界を可視化。

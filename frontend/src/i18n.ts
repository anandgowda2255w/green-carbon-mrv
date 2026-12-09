import i18n from "i18next";
import { initReactI18next, useTranslation } from "react-i18next";
const en = {
  overview: "Overview",
  map: "Field map",
  detail: "Field detail",
  advisor: "Advisor",
  board: "Review board",
  reports: "Reports",
  assistant: "Assistant",
  farmer: "Farmer app",
  verified: "Verified",
  suspicious: "Needs review",
  unconfirmed: "Dates unconfirmed",
  insufficient: "Insufficient evidence",
  ineligible: "Ineligible",
  declared: "Declared",
  collected: "Evidence collected",
  included: "Included in draft",
  loading: "Loading…",
  empty: "No records for this selection.",
  error: "The service could not complete this request.",
  retry: "Retry",
  all: "All statuses",
  audit: "Audit history",
  legend: "Legend",
  orbit: "Orbit used",
  jcreditPending: "J-Credit methodology: pending source PDF",
};
const ja = {
  overview: "概要",
  map: "圃場マップ",
  detail: "圃場詳細",
  advisor: "アドバイザー",
  board: "審査ボード",
  reports: "レポート",
  assistant: "AIアシスタント",
  farmer: "農家アプリ",
  verified: "整合",
  suspicious: "要確認",
  unconfirmed: "日付未確認",
  insufficient: "資料不足",
  ineligible: "対象外",
  declared: "申告済み",
  collected: "証拠収集済み",
  included: "草案に掲載",
  loading: "読み込み中…",
  empty: "該当する記録はありません。",
  error: "処理できませんでした。接続や入力内容を確認してください。",
  retry: "再試行",
  all: "すべての状態",
  audit: "変更履歴",
  legend: "凡例",
  orbit: "使用した軌道",
  jcreditPending: "J-クレジット方法論：原典PDF待ち",
};
void i18n
  .use(initReactI18next)
  .init({
    lng: localStorage.getItem("language") || "ja",
    fallbackLng: "ja",
    resources: { en: { translation: en }, ja: { translation: ja } },
    interpolation: { escapeValue: false },
  });
export default i18n;
export function useLang() {
  const { t, i18n } = useTranslation();
  return {
    t,
    i18n,
    L: (ja: string, en: string) => (i18n.language === "ja" ? ja : en),
  };
}

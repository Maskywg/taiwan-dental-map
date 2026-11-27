# 台澎金馬牙醫地圖

台澎金馬健保特約牙醫診所與登記牙科的醫院，分北部、中部、南部、東部、離島查詢。
個人製作，非政府或健保署官方網站。各診所以相同方式呈現，排列順序不代表評比。

## 資料範圍
- 診所：以健保特約牙醫診所為主，不含衛生所牙科。
- 自費牙醫診所僅依提供資料收錄（`build/supplement.json`，只含名稱、地址、電話），不計入健保診所數，並非完整的自費診所名冊。
- 馬祖（連江縣）沒有健保特約牙醫診所，另列連江縣立醫院與健保登錄診療科別含牙科的衛生所（位置取自開放街圖），不計入診所數。
- 醫院：健保登錄診療科別含牙科者。有登錄不代表目前固定開診。花蓮縣另併入先前整理的分院與巡迴照護資訊。
- 整理日期 2026-11-27，不會自動更新。看診時段為健保登錄資料，就診前請電話確認。
- 位置精度標示在每筆資料上；部分資料尚未定位，仍列在清單中。

## 資料與圖資來源
- 衛生福利部中央健康保險署「健保特約醫事機構」：
  [診所](https://data.gov.tw/dataset/39283)、[醫學中心](https://data.gov.tw/dataset/39280)、
  [區域醫院](https://data.gov.tw/dataset/39281)、[地區醫院](https://data.gov.tw/dataset/39282)
- 各縣市政府門牌座標開放資料（授權條款依各資料集頁面）：
  基隆市（[市政府民政處門牌資料](https://www.klcg.gov.tw/tw/civil/2209-292163.html)）、臺北市 155472、新北市 168887、桃園市 157689、新竹市 157547、新竹縣 172380、苗栗縣 178083、
  臺中市 177460、彰化縣 170727、雲林縣 166201、嘉義縣 172873、臺南市 120044、高雄市 177859、
  花蓮縣 175221、臺東縣 165619、澎湖縣 170852、金門縣 171571
  （網址為 `https://data.gov.tw/dataset/編號`）
- 南投縣、宜蘭縣、嘉義市、屏東縣：以開放街圖道路位置與內政部國土測繪中心
  「查詢工商設施」（[139249](https://data.gov.tw/dataset/139249)）門牌點位推估。
- 部分醫院位置、道路位置：© OpenStreetMap contributors（ODbL）
- 底圖：OpenFreeMap © OpenMapTiles，資料 © OpenStreetMap contributors
- 地圖引擎：MapLibre GL JS

## 更新資料
程式在 `build/`。先把健保署 CSV 與各縣市門牌檔放到工作資料夾（`dp/<縣市代號>/`、`dp/hosp_*/`），
修改 `build.py` 的 `TODAY`、`UPDATED` 後依序執行：

    python3 build/build.py dp nhi_clinic.csv out
    python3 build/fallback.py out cache chiayi_city yilan nantou pingtung
    python3 build/osm_hosp.py osm_hospitals.json
    python3 build/package.py out hualien_extra.json osm_hospitals.json .

`hualien_extra.json` 是[花蓮版](https://github.com/Maskywg/hualien-dental-map)的 `extra.json`。
網頁上的日期寫在 `index.html`，更新時請一併修改。

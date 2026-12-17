/** Static text shared by the landing and About pages (from PROMPT.md §1 and §13). */

export const DISCLAIMER =
  "FoodGuard AI is a research prototype. It complements FAO and WFP market monitoring (such as GIEWS FPMA and WFP ALPS) and does not replace it.";

export const SDGS: { n: number; title: string; color: string; ink?: string; text: string }[] = [
  {
    n: 1,
    title: "No Poverty",
    color: "#E5243B",
    text: "Price spikes push vulnerable households below the poverty line; early warning protects their budgets.",
  },
  {
    n: 2,
    title: "Zero Hunger",
    color: "#DDA63A",
    ink: "#1A2433",
    text: "Target 2.c: limit extreme food price volatility with timely market information.",
  },
  {
    n: 12,
    title: "Responsible Consumption & Production",
    color: "#BF8B2E",
    ink: "#1A2433",
    text: "Better foresight supports planned stock releases and less waste in supply chains.",
  },
  {
    n: 13,
    title: "Climate Action",
    color: "#3F7E44",
    text: "Rainfall and temperature anomalies are model inputs, linking climate shocks to food prices.",
  },
];

export const TEAM = [
  {
    name: "Eahiya A",
    reg: "727824TUAM013",
    role: "Data ingestion, preprocessing, dashboard design",
  },
  {
    name: "Dharanish K",
    reg: "727824TUAM059",
    role: "Feature engineering, model development, integration",
  },
  {
    name: "Shriram S",
    reg: "727824TUAM045",
    role: "Evaluation, SHAP explainability, performance analysis, testing",
  },
];

export const CONTRIBUTIONS = [
  "A systematic multi-source feature set for staple-price forecasting across countries.",
  "One framework combining regression, classification and anomaly detection, with SHAP.",
  "A reproducible, leakage-safe chronological evaluation protocol.",
];

/** Same wording as the PDF brief (backend/app/services/reports.py). */
export const ATTRIBUTIONS: { source: string; text: string; licence: string; url: string }[] = [
  {
    source: "WFP via HDX",
    text: "Prices: World Food Programme (WFP), Global Food Prices, via the Humanitarian Data Exchange.",
    licence: "CC BY-IGO 3.0",
    url: "https://data.humdata.org/dataset/wfp-food-prices",
  },
  {
    source: "World Bank",
    text: "World commodity prices: World Bank Commodity Price Data (Pink Sheet); exchange rates from World Development Indicators.",
    licence: "CC BY 4.0",
    url: "https://www.worldbank.org/en/research/commodity-markets",
  },
  {
    source: "FAO",
    text: "Production, trade and Food Price Index: FAOSTAT and FAO; FAO GIEWS FPMA where exported.",
    licence: "CC BY 4.0",
    url: "https://www.fao.org/faostat/",
  },
  {
    source: "Copernicus / Open-Meteo",
    text: "Weather: Copernicus ERA5 (contains modified Copernicus Climate Change Service information) or Open-Meteo.",
    licence: "CC BY 4.0",
    url: "https://cds.climate.copernicus.eu/",
  },
  {
    source: "World Bank WDI",
    text: "Population (SP.POP.TOTL) and poverty headcount at the international poverty line (SI.POV.DDAY), for the People exposed figures: World Bank, World Development Indicators.",
    licence: "CC BY 4.0",
    url: "https://data.worldbank.org/",
  },
  {
    source: "ACLED",
    text: "Conflict: Armed Conflict Location & Event Data (ACLED), acleddata.com.",
    licence: "ACLED terms of use",
    url: "https://acleddata.com/",
  },
  {
    source: "Natural Earth",
    text: "Country boundaries for the map: Natural Earth via world-atlas.",
    licence: "Public domain",
    url: "https://www.naturalearthdata.com/",
  },
];

export const REFERENCES = [
  "D. Headey and S. Fan, “Anatomy of a crisis: The causes and consequences of surging food prices,” Agricultural Economics, vol. 39, no. s1, pp. 375–391, 2008.",
  "M. F. Bellemare, “Rising food prices, food price volatility, and social unrest,” American Journal of Agricultural Economics, vol. 97, no. 1, pp. 1–21, 2015.",
  "B. O. Ogol et al., “Predicting food prices in Kenya using machine learning: A hybrid model approach with XGBoost and gradient boosting,” Frontiers in Artificial Intelligence, 2025.",
  "World Food Programme, “Calculation and use of the Alert for Price Spikes (ALPS) indicator,” WFP VAM Technical Guidance Note, Rome, 2014.",
  "L. Breiman, “Random forests,” Machine Learning, vol. 45, no. 1, pp. 5–32, 2001.",
  "H. Zou and T. Hastie, “Regularization and variable selection via the elastic net,” J. Royal Statistical Society: Series B, vol. 67, no. 2, pp. 301–320, 2005.",
  "T. Chen and C. Guestrin, “XGBoost: A scalable tree boosting system,” Proc. 22nd ACM SIGKDD, 2016, pp. 785–794.",
  "G. Ke et al., “LightGBM: A highly efficient gradient boosting decision tree,” NeurIPS 30, 2017, pp. 3146–3154.",
  "S. M. Lundberg and S.-I. Lee, “A unified approach to interpreting model predictions,” NeurIPS 30, 2017, pp. 4765–4774.",
  "H. Hersbach et al., “The ERA5 global reanalysis,” Q. J. Royal Meteorological Society, vol. 146, no. 730, pp. 1999–2049, 2020.",
  "C. Raleigh, A. Linke, H. Hegre, and J. Karlsen, “Introducing ACLED: An armed conflict location and event dataset,” Journal of Peace Research, vol. 47, no. 5, pp. 651–660, 2010.",
  "FAO GIEWS, “Food Price Monitoring and Analysis (FPMA) Tool.”",
  "FAO, “FAOSTAT.”",
  "WFP, “Global Food Prices Database,” Humanitarian Data Exchange.",
  "World Bank, “Commodity Markets (Pink Sheet).”",
];

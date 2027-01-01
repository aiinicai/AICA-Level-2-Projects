"""NSE index groups, and where each index's company list is published."""
import re

BROAD = {"nifty 50", "nifty next 50", "nifty 100", "nifty next 100", "nifty 200", "nifty 500", "nifty 1000",
         "nifty midcap 50", "nifty midcap 100", "nifty midcap 150", "nifty midcap select",
         "nifty smallcap 50", "nifty smallcap 100", "nifty smallcap 250", "nifty smallcap 500",
         "nifty microcap 250", "nifty largemidcap 250", "nifty midsmallcap 400", "nifty midsmallcap400 50:50",
         "nifty total market", "nifty500 multicap 50:25:25", "nifty500 largemidsmall equal-cap weighted",
         "nifty india fpi 150", "india vix", "nifty sme emerge"}
SECTOR = {"nifty auto", "nifty bank", "nifty capital goods", "nifty cement", "nifty chemicals",
          "nifty commercial & transport services", "nifty construction", "nifty consumer durables",
          "nifty consumer services", "nifty financial services", "nifty financial services 25/50",
          "nifty financial services ex-bank", "nifty fmcg", "nifty healthcare index", "nifty hospitals",
          "nifty housing finance", "nifty insurance", "nifty it", "nifty media", "nifty metal", "nifty nbfc",
          "nifty oil & gas", "nifty pharma", "nifty power", "nifty private bank", "nifty psu bank",
          "nifty realty", "nifty retail", "nifty telecommunications", "nifty500 healthcare",
          "nifty midsmall financial services", "nifty midsmall healthcare", "nifty midsmall it & telecom"}
BOND = re.compile(r"g-?sec|bharat bond|1d rate", re.I)
STRATEGY = re.compile(r"alpha|beta|volatility|quality|momentum|value|growth|equal weight|dividend|liquid|"
                      r"inverse|leverage|futures|arbitrage|multifactor|usd|enhanced", re.I)
GROUPS = ["Broad market", "Sector", "Theme", "Strategy", "Bonds and rates"]


def group_of(name: str) -> str:
    low = name.lower()
    if low in BROAD:
        return GROUPS[0]
    if low in SECTOR:
        return GROUPS[1]
    if BOND.search(name):
        return GROUPS[4]
    return GROUPS[3] if STRATEGY.search(name) else GROUPS[2]


# Same companies, different weights.
ALIASES = {
    "NIFTY50 Equal Weight": "Nifty 50", "Nifty50 USD": "Nifty 50",
    "Nifty100 Equal Weight": "Nifty 100", "Nifty500 Equal Weight": "Nifty 500",
    "Nifty1000 Equal Weight": "Nifty 1000", "Nifty500 LargeMidSmall Equal-Cap Weighted": "Nifty 500",
    "Nifty500 Multicap 50:25:25": "Nifty 500", "Nifty MidSmallcap400 50:50": "Nifty MidSmallcap 400",
    "Nifty India Defence Equal Weight": "Nifty India Defence",
}

# File names confirmed on NSE's server.
CONFIRMED = {
    "Nifty 50": "ind_nifty50list", "Nifty Next 50": "ind_niftynext50list", "Nifty 100": "ind_nifty100list",
    "Nifty 200": "ind_nifty200list", "Nifty 500": "ind_nifty500list",
    "Nifty Midcap 50": "ind_niftymidcap50list", "NIFTY Midcap 100": "ind_niftymidcap100list",
    "Nifty Midcap 150": "ind_niftymidcap150list", "NIFTY Smallcap 100": "ind_niftysmallcap100list",
    "Nifty Total Market": "ind_niftytotalmarket_list", "Nifty MidSmallcap 400": "ind_niftyMidSmallcap4005050_list",
    "Nifty Auto": "ind_niftyautolist", "Nifty Bank": "ind_niftybanklist", "Nifty Energy": "ind_niftyenergylist",
    "Nifty Financial Services": "ind_niftyfinancelist", "Nifty FMCG": "ind_niftyfmcglist",
    "Nifty Healthcare Index": "ind_niftyhealthcarelist", "Nifty IT": "ind_niftyitlist",
    "Nifty Media": "ind_niftymedialist", "Nifty Metal": "ind_niftymetallist", "Nifty MNC": "ind_niftymnclist",
    "Nifty Pharma": "ind_niftypharmalist", "Nifty PSU Bank": "ind_niftypsubanklist",
    "Nifty Realty": "ind_niftyrealtylist", "Nifty India Consumption": "ind_niftyconsumptionlist",
    "Nifty Commodities": "ind_niftycommoditieslist", "Nifty Dividend Opportunities 50": "ind_niftydivopp50list",
    "Nifty Infrastructure": "ind_niftyinfralist", "Nifty PSE": "ind_niftypselist",
    "Nifty Services Sector": "ind_niftyservicelist", "Nifty CPSE": "ind_niftycpselist",
    "Nifty India Defence": "ind_niftyindiadefence_list", "Nifty100 Liquid 15": "ind_Nifty100_Liquid15",
    "Nifty50 Value 20": "ind_Nifty50_Value20", "Nifty Midcap Liquid 15": "ind_Nifty_Midcap_Liquid15",
    "NIFTY100 Quality 30": "ind_nifty100Quality30list",
}
# Likely names, following NSE's pattern. The updater tries them once, slowly.
_LIKELY = {
    "Nifty Smallcap 50": ["ind_niftysmallcap50list"], "Nifty Smallcap 250": ["ind_niftysmallcap250list"],
    "Nifty Midcap Select": ["ind_niftymidcapselect_list"],
    "NIFTY LargeMidcap 250": ["ind_niftylargemidcap250list"],
    "Nifty Microcap 250": ["ind_niftymicrocap250_list"],
    "Nifty 1000": ["ind_nifty1000_list", "ind_nifty1000list"],
    "Nifty Next 100": ["ind_niftynext100_list", "ind_niftynext100list"],
    "Nifty Smallcap 500": ["ind_niftysmallcap500_list", "ind_niftysmallcap500list"],
    "Nifty Private Bank": ["ind_nifty_privatebanklist"], "Nifty Oil & Gas": ["ind_niftyoilgaslist"],
    "Nifty Consumer Durables": ["ind_niftyconsumerdurableslist"],
    "Nifty Financial Services 25/50": ["ind_niftyfinancialservices25-50list"],
    "Nifty Financial Services Ex-Bank": ["ind_niftyfinancialservicesexbank_list"],
    "Nifty MidSmall Financial Services": ["ind_niftymidsmallfinancailservice_list",
                                          "ind_niftymidsmallfinancialservices_list"],
    "Nifty MidSmall Healthcare": ["ind_niftymidsmallhealthcare_list"],
    "Nifty MidSmall IT & Telecom": ["ind_niftymidsmallitAndtelecom_list"],
    "Nifty MidSmall India Consumption": ["ind_niftymidsmallindiaconsumption_list"],
    "Nifty India Digital": ["ind_niftyindiadigital_list"],
    "Nifty India Manufacturing": ["ind_niftyindiamanufacturing_list"],
    "Nifty India Tourism": ["ind_niftyindiatourism_list"], "Nifty Mobility": ["ind_niftymobility_list"],
    "Nifty Housing": ["ind_niftyhousing_list"], "Nifty Core Housing": ["ind_niftyCoreHousing_list"],
    "Nifty Transportation & Logistics": ["ind_niftytransportationandlogistics_list"],
    "Nifty Capital Markets": ["ind_niftyCapitalMarkets_list"], "Nifty Rural": ["ind_niftyrural_list"],
    "Nifty Non-Cyclical Consumer": ["ind_niftynon-cyclicalconsumer_list"],
    "Nifty EV & New Age Automotive": ["ind_niftyEv_NewAgeAutomotive_list"],
    "Nifty India New Age Consumption": ["ind_niftyindianewageconsumption_list"],
    "Nifty India Railways PSU": ["ind_niftyindiarailwayspsu_list"], "Nifty IPO": ["ind_niftyIPO_list"],
    "Nifty India Internet": ["ind_niftyindiainternet_list"],
    "Nifty Alpha 50": ["ind_nifty_Alpha_Index"], "Nifty High Beta 50": ["nifty_High_Beta50_Index"],
    "Nifty Low Volatility 50": ["nifty_Low_Volatility50_Index"],
    "Nifty100 Low Volatility 30": ["ind_Nifty100LowVolatility30list"],
    "NIFTY200 Quality 30": ["ind_nifty200Quality30_list"],
    "Nifty200 Momentum 30": ["ind_nifty200Momentum30_list"],
    "Nifty200 Alpha 30": ["ind_nifty200alpha30_list"], "NIFTY100 Alpha 30": ["ind_nifty100Alpha30list"],
    "Nifty Midcap150 Momentum 50": ["ind_niftymidcap150momentum50_list"],
    "NIFTY Midcap150 Quality 50": ["ind_niftymidcap150quality50list"],
    "Nifty500 Momentum 50": ["ind_nifty500Momentum50_list"],
    "NIFTY500 Value 50": ["ind_nifty500Value50_list"], "NIFTY100 ESG": ["ind_nifty100esglist"],
    "Nifty Capital Goods": ["ind_niftycapitalgoods_list"], "Nifty Cement": ["ind_niftycement_list"],
    "Nifty Chemicals": ["ind_niftychemicals_list"], "Nifty Construction": ["ind_niftyconstruction_list"],
    "Nifty Consumer Services": ["ind_niftyconsumerservices_list"],
    "Nifty Hospitals": ["ind_niftyhospitals_list"], "Nifty Housing Finance": ["ind_niftyhousingfinance_list"],
    "Nifty Insurance": ["ind_niftyinsurance_list"], "Nifty NBFC": ["ind_niftynbfc_list"],
    "Nifty Power": ["ind_niftypower_list"], "Nifty Retail": ["ind_niftyretail_list"],
    "Nifty Telecommunications": ["ind_niftytelecommunications_list"],
}
MEMBER_FILES = {**{k: [v + ".csv"] for k, v in CONFIRMED.items()},
                **{k: [f + ".csv" for f in v] for k, v in _LIKELY.items()}}

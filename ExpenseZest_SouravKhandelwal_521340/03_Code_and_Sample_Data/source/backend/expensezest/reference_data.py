"""Starter reference data for a new ExpenseZest installation.

- Expense types (generic, with receipt keywords that seed the AI before it has learned) are always loaded.
- The sample policy (limits, frequency and class-of-travel rules, written in the base currency) is optional
  and can be loaded in first-run setup. Admin can edit or retire everything afterwards.
"""
from __future__ import annotations

import json
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import ExpenseType, PolicyRule

RULES_EFFECTIVE_FROM = date(2025, 4, 1)

YES_NO_OWN_NAME = {"key": "invoice_in_own_name", "label": "Invoice is in my name", "type": "yesno",
                   "required": True, "options": ["Yes", "No"]}

# name, fields, keywords
EXPENSE_TYPES = [
    ("Meals", [], "restaurant,cafe,food,meal,dining,lunch,dinner,breakfast,swiggy,zomato,kitchen,bistro,"
                  "biryani,pizza,coffee,starbucks,mcdonald,domino,canteen,bar,grill,beverage,eatery"),
    ("Mobile data plan", [], "prepaid,postpaid,data pack,mobile plan,airtel,jio,vodafone,vi,recharge,"
                             "unlimited data,4g,5g,sim"),
    ("Telecom calls", [], "call charges,voice,isd,roaming,telecom,conference call,calling"),
    ("Broadband (Internet)",
     [{"key": "bandwidth_mbps", "label": "Bandwidth (Mbps)", "type": "number", "required": True}],
     "broadband,internet,fiber,fibre,mbps,wifi,act fibernet,hathway,excitel,airtel xstream,isp,bandwidth"),
    ("Broadband installation", [], "installation,router,modem,setup charges,connection charges,ont"),
    ("Airfare",
     [{"key": "flight_scope", "label": "Domestic or international", "type": "select", "required": True,
       "options": ["Domestic", "International"]},
      {"key": "flight_duration", "label": "Flight duration", "type": "select", "required": True,
       "options": ["Under 6 hours", "6 hours or more"]},
      {"key": "travel_class", "label": "Class of travel", "type": "select", "required": True,
       "options": ["Economy", "Premium Economy", "Business"]}],
     "flight,airline,airways,boarding,pnr,e-ticket,indigo,vistara,air india,akasa,spicejet,emirates,"
     "lufthansa,departure,arrival,baggage,economy,fare,itinerary,airport"),
    ("Lodging", [], "hotel,room,stay,check-in,check out,checkout,night,accommodation,resort,inn,suite,"
                    "folio,guest,marriott,taj,hyatt,hilton,oyo,airbnb,lodge"),
    ("Team dinner", [], "team dinner,team lunch,party,celebration,banquet,group booking,covers"),
    ("Stationery", [], "stationery,pen,notebook,paper,printer,ink,cartridge,stapler,office supplies,a4,"
                       "file folder,marker"),
    ("Cab/Taxi", [], "uber,ola,cab,taxi,ride,trip,driver,pickup,drop,rapido,lyft,meru,fare,km,kms,"
                     "trip id"),
    ("Tolls", [], "toll,fastag,plaza,expressway,highway"),
    ("Parking",
     [{"key": "vehicle_type", "label": "Vehicle type", "type": "select", "required": True,
       "options": ["2-wheeler", "4-wheeler"]}],
     "parking,park,valet,parking fee,slot,vehicle no,entry time,exit time"),
    ("Headset", [YES_NO_OWN_NAME], "headset,headphone,earphone,earbuds,jabra,logitech,poly,plantronics,"
                                    "sony wh,bose,mic"),
    ("Mobile handset", [YES_NO_OWN_NAME], "iphone,smartphone,handset,samsung galaxy,pixel,oneplus,imei,"
                                           "mobile phone"),
    ("Other", [], ""),
]

# Sample policy (amounts in the organization's base currency)
SAMPLE_DESCRIPTIONS = {
    "Meals": "Late meals are allowed. State the business purpose.",
    "Mobile data plan": "Limit 250 per month.",
    "Broadband (Internet)": "1,500 per month; 1,000 per month if bandwidth is below 300 Mbps.",
    "Broadband installation": "500, one time.",
    "Airfare": "Economy for domestic flights and flights under 6 hours. Business only for international "
               "flights of 6 hours or more.",
    "Parking": "4-wheeler 9,000 per month; 2-wheeler 3,000 per month.",
    "Headset": "2,500, once every 24 months.",
    "Mobile handset": "Lower of actual cost or 45,000, once every 24 months.",
}

RULES = [
    # expense type, rule type, params, description
    ("Mobile data plan", "monthly_cap", {"limit": "250"}, "Mobile data plan: 250 per month"),
    ("Headset", "per_claim_cap", {"limit": "2500"}, "Headset: up to 2,500"),
    ("Headset", "frequency", {"months": 24}, "Headset: once every 24 months"),
    ("Headset", "required_field", {"field": "invoice_in_own_name", "value": "Yes"},
     "The headset invoice must be in the employee's name."),
    ("Broadband (Internet)", "monthly_cap", {"limit": "1500"}, "Broadband: 1,500 per month"),
    ("Broadband (Internet)", "conditional_cap",
     {"limit": "1000", "period": "month",
      "conditions": [{"field": "bandwidth_mbps", "op": "<", "value": "300"}]},
     "Broadband below 300 Mbps: 1,000 per month"),
    ("Broadband installation", "per_claim_cap", {"limit": "500"}, "Broadband installation: up to 500"),
    ("Broadband installation", "frequency", {"months": 0}, "Broadband installation: one time"),
    ("Mobile handset", "per_claim_cap", {"limit": "45000"}, "Mobile handset: up to 45,000"),
    ("Mobile handset", "frequency", {"months": 24}, "Mobile handset: once every 24 months"),
    ("Mobile handset", "required_field", {"field": "invoice_in_own_name", "value": "Yes"},
     "The handset invoice must be in the employee's name."),
    ("Parking", "conditional_cap",
     {"limit": "9000", "period": "month", "conditions": [{"field": "vehicle_type", "op": "==", "value": "4-wheeler"}]},
     "Parking, 4-wheeler: 9,000 per month"),
    ("Parking", "conditional_cap",
     {"limit": "3000", "period": "month", "conditions": [{"field": "vehicle_type", "op": "==", "value": "2-wheeler"}]},
     "Parking, 2-wheeler: 3,000 per month"),
    ("Airfare", "allowed_value",
     {"field": "travel_class", "allowed": ["Economy"],
      "conditions": [{"field": "flight_scope", "op": "==", "value": "Domestic"}]},
     "Domestic flights: Economy"),
    ("Airfare", "allowed_value",
     {"field": "travel_class", "allowed": ["Economy"],
      "conditions": [{"field": "flight_duration", "op": "==", "value": "Under 6 hours"}]},
     "Flights under 6 hours: Economy"),
    ("Airfare", "allowed_value",
     {"field": "travel_class", "allowed": ["Economy"],
      "conditions": [{"field": "employee.is_short_term", "op": "==", "value": "Yes"}]},
     "Short-term hires: Economy only"),
]


def seed_reference(db: Session, types_only: bool = False) -> list[str]:
    done = []
    if db.scalar(select(ExpenseType.id).limit(1)) is None:
        for i, (name, fields, keywords) in enumerate(EXPENSE_TYPES, start=1):
            db.add(ExpenseType(name=name, fields_json=json.dumps(fields), keywords=keywords,
                               description="" if types_only else SAMPLE_DESCRIPTIONS.get(name, ""),
                               sort_order=i * 10))
        db.flush()
        done.append("expense types")
    if not types_only and db.scalar(select(PolicyRule.id).limit(1)) is None:
        types = {t.name: t.id for t in db.scalars(select(ExpenseType))}
        for tname, rtype, params, desc in RULES:
            if tname in types:
                db.add(PolicyRule(expense_type_id=types[tname], rule_type=rtype, params_json=json.dumps(params),
                                  description=desc, effective_from=RULES_EFFECTIVE_FROM))
        done.append("policy rules")
    db.flush()
    return done

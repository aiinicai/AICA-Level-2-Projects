"""One projection basis for review, actions and exports."""
from dataclasses import dataclass
from typing import Literal

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field

from .ai import recommendations
from .formatting import indian
from .model import Assumptions, Opening, forecast, summary

BASE_CASE = "Base case"
RECOVERY_CASE = "Collections recovery"


class AnalysisRun(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    business: str
    as_of: str
    source: str
    months: Literal[12, 24, 36]
    opening: Opening
    base: Assumptions
    scenario: Assumptions
    question: str = Field(default="", max_length=180)
    recovery: Assumptions | None = None

    def review(self):
        cases = {BASE_CASE: self.base, self.name: self.scenario}
        if self.recovery is not None:
            cases[RECOVERY_CASE] = self.recovery
        frames = {name: forecast(self.opening, assumptions, self.months)
                  for name, assumptions in cases.items()}
        totals = {name: summary(frames[name], assumptions.reserve)
                  for name, assumptions in cases.items()}
        return DecisionReview(self, frames, totals)


@dataclass
class DecisionReview:
    run: AnalysisRun
    frames: dict
    totals: dict
    action_plan: list[dict] | None = None

    @property
    def outcome(self):
        return self.totals[self.run.name]

    @property
    def periods(self):
        start = pd.Period(self.run.as_of, freq="M") + 1
        return pd.period_range(start, periods=self.run.months, freq="M")

    @property
    def basis(self):
        return f"{self.periods[0]:%b %Y} to {self.periods[-1]:%b %Y} · {self.run.months} months"

    def comparison(self):
        return pd.DataFrame(self.totals).T

    def decision(self):
        if self.run.question:
            return self.run.question
        if self.run.recovery is not None:
            if self.totals[RECOVERY_CASE]["funding_shortfall"]:
                return "Review the collections plan and agree how to cover the remaining cash gap."
            return "Approve a collections recovery plan and a weekly cash review."
        if self.outcome["funding_shortfall"]:
            return "Agree how to address the projected cash gap before approving the scenario."
        return "Review the scenario for approval and confirm the assumptions behind it."

    def interpretation(self, unit):
        outcome = self.outcome
        base = self.totals[BASE_CASE]
        stress = self.run.scenario
        days = stress.debtor_days - self.run.base.debtor_days
        profit = outcome["profit"] - base["profit"]
        if abs(profit) < .01:
            earnings = f"Projected net profit stays at {indian(outcome['profit'], unit)}."
        else:
            direction = "rises" if profit > 0 else "falls"
            earnings = (f"Projected net profit {direction} by {indian(abs(profit), unit)} "
                        f"to {indian(outcome['profit'], unit)} versus base.")
        if days > 0:
            earnings = f"Collections take {days:g} additional days. " + earnings
        if outcome["first_breach"]:
            month = outcome["first_breach"]
            cash = (f"Cash first falls below the {indian(stress.reserve, unit)} reserve in "
                    f"{self.periods[month - 1]:%b %Y} (month {month}). The largest reserve gap is "
                    f"{indian(outcome['funding_shortfall'], unit)}.")
        else:
            cash = (f"Projected cash stays at or above the {indian(stress.reserve, unit)} reserve. "
                    f"It reaches a low of {indian(outcome['minimum_cash'], unit)}.")
        clauses = [earnings, cash]
        if self.run.recovery is not None:
            recovery = self.totals[RECOVERY_CASE]
            gain = stress.debtor_days - self.run.recovery.debtor_days
            response = (f"Collecting {gain:g} days sooner lifts projected minimum cash to "
                        f"{indian(recovery['minimum_cash'], unit)}.")
            if recovery["funding_shortfall"]:
                response += f" A {indian(recovery['funding_shortfall'], unit)} reserve gap remains."
            else:
                response += " The reserve gap closes under those assumptions."
            clauses.append(response)
        return clauses

    def actions(self, unit):
        if self.action_plan is not None:
            return self.action_plan
        actions = []
        if self.run.recovery is not None and self.outcome["funding_shortfall"]:
            recovery = self.totals[RECOVERY_CASE]
            days = self.run.scenario.debtor_days - self.run.recovery.debtor_days
            actions.append({
                "Action": f"Review aged receivables and confirm a {days:g}-day improvement in collection timing.",
                "Suggested owner": "Finance / receivables",
                "Timing": "Before the first breach",
                "Evidence or trigger": f"Recovery minimum cash {indian(recovery['minimum_cash'], unit)}.",
            })
        owners = {"Collections": "Finance / receivables", "Cost control": "Operations",
                  "Capital spending": "Finance / operations", "Funding": "Finance / treasury"}
        for item in recommendations(self.run.opening, self.run.scenario, self.run.months):
            if item["impact"] <= 0 or (self.run.recovery is not None and actions and item["option"] == "Collections"):
                continue
            impact = indian(item["impact"], unit)
            gap = indian(item["remaining_shortfall"], unit)
            evidence = f"Minimum cash improves by {impact}. Reserve gap {gap}."
            if not item["debt_service_pass"]:
                evidence += " Debt service is below the review threshold."
            actions.append({
                "Action": ("If the collections plan slips, " + item["action"][0].lower() + item["action"][1:]
                           if self.run.recovery is not None and actions
                           and not self.totals[RECOVERY_CASE]["funding_shortfall"] else item["action"]),
                "Suggested owner": owners[item["option"]],
                "Timing": "Before the first breach" if self.outcome["first_breach"] else "Before approval",
                "Evidence or trigger": evidence,
            })
            if len(actions) == 2:
                break
        actions.append({
            "Action": "Review the cash forecast weekly and escalate any projected breach.",
            "Suggested owner": "Finance lead",
            "Timing": "Weekly",
            "Evidence or trigger": f"Projected cash below {indian(self.run.scenario.reserve, unit)}.",
        })
        return actions

    def matches(self, record):
        return (record and record.get("months") == self.run.months
                and record.get("assumptions") == self.run.scenario.model_dump()
                and record.get("opening") == self.run.opening.model_dump())

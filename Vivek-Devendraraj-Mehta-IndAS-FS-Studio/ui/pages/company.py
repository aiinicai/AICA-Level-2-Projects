"""Company & people: company master (grouped form), people who sign, signature preview, company master import / export."""
import pandas as pd
from nicegui import ui

from engine.forms import company_workbook, read_company_workbook
from engine.html_render import render_html
from engine.loader import normalise_sheet
from engine.report_model import signature

from ..components import save_file, card, upload
from ..editors import sheet_editor
from ..shell import frame, refresh, step_nav
from ..state import STATE

DATE_WORDS = ("Date", "Year End")


@ui.page("/company")
def company_page():
    page = frame("company", "Company & people", "Company master, reporting basis, auditor, and who signs the statements")
    if page is None:
        return
    schema = STATE.cfg["schema"]
    with page.actions:
        ui.button("Company master (Excel)", icon="download",
                  on_click=lambda: save_file(company_workbook(STATE.pack, STATE.cfg), "Company master.xlsx")).props("flat no-caps")
    with page:
        with ui.tabs().classes("w-full") as tabs:
            t1 = ui.tab("Company details", icon="apartment")
            t2 = ui.tab("People & signatories", icon="groups")
            t3 = ui.tab("Import from Excel", icon="upload_file")
        with ui.tab_panels(tabs, value=t1).classes("w-full bg-transparent"):
            with ui.tab_panel(t1).classes("p-0"):
                details(schema)
            with ui.tab_panel(t2).classes("p-0"):
                people(schema)
            with ui.tab_panel(t3).classes("p-0"):
                with card("Import the company master", "the workbook from 'Company master (Excel)' - company details and people"):
                    def got(name, data):
                        co, pe = read_company_workbook(data)
                        STATE.backup("Before company import", "Auto")
                        STATE.save("Company", normalise_sheet(co, "Company", STATE.cfg), "Import", name)
                        if len(pe):
                            STATE.save("People", normalise_sheet(pe, "People", STATE.cfg), "Import", name)
                        ui.notify("Company master imported", type="positive")
                        ui.navigate.reload()
                    upload("Company master (.xlsx)", got, ".xlsx")
        step_nav("company")


def details(schema):
    cur = STATE.company()

    def save(field, value):
        co = STATE.pack["Company"].copy()
        value = "" if value is None else str(value)
        if (co["Field"] == field).any():
            if str(co.loc[co["Field"] == field, "Value"].iloc[0]) == value:
                return
            co.loc[co["Field"] == field, "Value"] = value
        else:
            co = pd.concat([co, pd.DataFrame([{"Field": field, "Value": value}])], ignore_index=True)
        sit = next((x for x in STATE.cfg["situations"]["situations"] if x["label"] == value), None) if field == "Starting Situation" else None
        if sit is not None:  # the situation decides whether there are comparatives
            ffy = "Yes" if sit.get("first_year") else "No"
            if (co["Field"] == "First Financial Year").any():
                co.loc[co["Field"] == "First Financial Year", "Value"] = ffy
            else:
                co = pd.concat([co, pd.DataFrame([{"Field": "First Financial Year", "Value": ffy}])], ignore_index=True)
        old = cur.get(field, "")
        STATE.save("Company", co, "Edit", f"{field} = {value}")
        refresh()
        if field == "Reporting Unit" and old and old != value and len(STATE.pack["PY_Reported"]):
            unit_change(old, value)
    with ui.row().classes("w-full gap-4 items-start"):
        for grp, fields in schema["company_groups"].items():
            with card(grp, None, "flex-1 min-w-[420px]"):
                with ui.grid(columns=2).classes("w-full gap-x-3 gap-y-1"):
                    for f in fields:
                        v = cur.get(f, "")
                        if f in schema["company_options"]:
                            opts = schema["company_options"][f]
                            ui.select(opts, value=v if v in opts else None, label=f, on_change=lambda e, f=f: save(f, e.value)).props("outlined dense")
                        elif any(w in f for w in DATE_WORDS):
                            i = ui.input(f, value=str(v)[:10]).props("outlined dense type=date stack-label")
                            i.on("blur", lambda e, f=f, i=i: save(f, i.value))
                        else:
                            i = ui.input(f, value=str(v)).props("outlined dense")
                            i.on("blur", lambda e, f=f, i=i: save(f, i.value))
    ui.label("Each field saves when you leave it. Dates use the calendar picker.").classes("hint")


def people(schema):
    yes = ["Yes", "No"]
    with ui.row().classes("w-full gap-4 items-start no-wrap"):
        with card("People", "directors, CFO, CS · Signs FS / Signs Board Report = Yes prints a signature block", "flex-1 min-w-0"):
            sheet_editor("People", height=380, selects={"Role": schema["people_roles"], "ID Type": ["DIN", "PAN", "Membership No"],
                                                       "Signs FS": yes, "Signs Board Report": yes},
                         defaults={"Signs FS": "No", "Signs Board Report": "No", "ID Type": "DIN"}, after=lambda: preview.refresh())
        with card("Signature preview", "what prints under the statements", "w-[460px] flex-none"):
            preview()


@ui.refreshable
def preview():
    R = STATE.R
    if R:
        ui.html(render_html([signature(R)]), sanitize=False).classes("w-full")


def unit_change(old, new):
    """Last year's reported figures are typed in the reporting unit; offer to restate them (all other inputs are in rupees)."""
    units = STATE.settings["units"]
    if old not in units or new not in units:
        return
    f = units[old] / units[new]

    def go():
        df = STATE.pack["PY_Reported"].copy()
        df["Amount"] = (df["Amount"].astype(float) * f).round(6)
        STATE.save("PY_Reported", df, "Restate", f"Last year's reported figures: {old} → {new} (× {f:g})")
        ui.notify("Restated", type="positive")
    with ui.dialog() as d, ui.card().classes("w-[520px]"):
        ui.label(f"Reporting unit changed: {old} → {new}").classes("text-lg font-semibold")
        ui.label(f"Every amount is recalculated automatically. Only last year's reported figures (Previous-year check) were typed in {old.lower()}: "
                 f"convert them to {new.lower()} (× {f:g})?").classes("hint")
        with ui.row().classes("w-full justify-end gap-2"):
            ui.button("Keep the numbers as typed", on_click=d.close).props("flat no-caps")
            ui.button(f"Convert to {new.lower()}", on_click=lambda: (go(), d.close())).props("unelevated color=primary no-caps")
    d.open()

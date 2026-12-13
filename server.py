from __future__ import annotations

import csv
import json
import os
import re
import tempfile
import threading
import uuid
from copy import deepcopy
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse


ROOT = Path(__file__).resolve().parent
PUBLIC_DIR = ROOT / "public"
DATA_FILE = Path(
    os.environ.get(
        "MATERIALLOOP_DATA_FILE",
        os.environ.get("AFTERBUILD_DATA_FILE", ROOT / "data" / "materials_store.json"),
    )
)
MATERIALS_SEED_FILE = ROOT / "data" / "materials.json"
PROJECTS_FILE = ROOT / "data" / "projects.json"
RULES_FILE = ROOT / "data" / "waste_rules.json"
DEMO_SCHEDULE_FILE = ROOT / "data" / "demo_schedule.csv"
INDUSTRY_ROUTES_FILE = ROOT / "data" / "industry_routes.json"
B2B_PARTNERS_FILE = ROOT / "data" / "b2b_partners.json"
IMPACT_FACTORS_FILE = ROOT / "data" / "impact_factors.json"
PROJECT_OUTCOMES_FILE = ROOT / "data" / "project_outcomes_store.json"
PROJECT_OUTCOMES_SEED_FILE = ROOT / "data" / "project_outcomes.json"
OBSERVATIONS_FILE = ROOT / "data" / "material_observations.json"
PORT = int(os.environ.get("PORT", "8000"))

ALLOWED_CATEGORIES = {
    "Concrete", "Timber", "Brick & masonry", "Metals", "Soil & aggregate",
    "Glass", "Gypsum", "Asphalt", "Plastics", "Packaging", "Insulation",
}
ALLOWED_CONDITIONS = {"Excellent", "Good", "Fair", "Needs processing"}
ALLOWED_UNITS = {"tonnes", "m³", "pieces", "pallets", "kg"}
PROJECT_STORE_LOCK = threading.RLock()


def load_materials() -> list[dict]:
    source = DATA_FILE if DATA_FILE.exists() else MATERIALS_SEED_FILE
    with source.open("r", encoding="utf-8") as file:
        return json.load(file)


def save_materials(materials: list[dict]) -> None:
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=DATA_FILE.parent, delete=False
        ) as file:
            temporary_path = Path(file.name)
            json.dump(materials, file, ensure_ascii=False, indent=2)
            file.write("\n")
        temporary_path.replace(DATA_FILE)
    finally:
        if temporary_path and temporary_path.exists():
            temporary_path.unlink()


def load_waste_rules() -> dict:
    with RULES_FILE.open("r", encoding="utf-8") as file:
        return json.load(file)


def load_b2b_partners() -> dict:
    with B2B_PARTNERS_FILE.open("r", encoding="utf-8") as file:
        return json.load(file)


def load_impact_factors() -> dict:
    with IMPACT_FACTORS_FILE.open("r", encoding="utf-8") as file:
        return json.load(file)


def load_outcomes() -> list[dict]:
    source = PROJECT_OUTCOMES_FILE
    if not source.exists():
        source = PROJECT_OUTCOMES_SEED_FILE
    try:
        with source.open("r", encoding="utf-8") as file:
            return json.load(file)
    except FileNotFoundError:
        return []


def save_outcomes(outcomes: list[dict]) -> None:
    PROJECT_OUTCOMES_FILE.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=PROJECT_OUTCOMES_FILE.parent, delete=False
        ) as file:
            temporary_path = Path(file.name)
            json.dump(outcomes, file, ensure_ascii=False, indent=2)
            file.write("\n")
        temporary_path.replace(PROJECT_OUTCOMES_FILE)
    finally:
        if temporary_path and temporary_path.exists():
            temporary_path.unlink()


def load_observations() -> list[dict]:
    try:
        with OBSERVATIONS_FILE.open("r", encoding="utf-8") as file:
            return json.load(file)
    except FileNotFoundError:
        return []


def save_observations(observations: list[dict]) -> None:
    OBSERVATIONS_FILE.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=OBSERVATIONS_FILE.parent, delete=False
        ) as file:
            temporary_path = Path(file.name)
            json.dump(observations, file, ensure_ascii=False, indent=2)
            file.write("\n")
        temporary_path.replace(OBSERVATIONS_FILE)
    finally:
        if temporary_path and temporary_path.exists():
            temporary_path.unlink()


def fit_waste_model(
    rule_id: str,
    unit: str,
    observations: list[dict],
    exclude_project_id: str | None = None,
) -> dict | None:
    raw_samples = [
        item for item in observations
        if item.get("ruleId") == rule_id
        and item.get("unit") == unit
        and item.get("projectId") != exclude_project_id
        and not item.get("demoScenario")
    ]
    by_project: dict[str, dict] = {}
    source_types = set()
    for item in raw_samples:
        source_types.add(item["sourceType"])
        project_sample = by_project.setdefault(item["projectId"], {
            "projectId": item["projectId"],
            "homes": item["homes"],
            "scheduledQuantity": 0.0,
            "actualWasteQuantity": 0.0,
        })
        project_sample["scheduledQuantity"] += item["scheduledQuantity"]
        project_sample["actualWasteQuantity"] += item["actualWasteQuantity"]
    samples = list(by_project.values())
    project_ids = set(by_project)
    home_counts = {item["homes"] for item in samples}
    if len(samples) < 5 or len(project_ids) < 5 or len(home_counts) < 3:
        return None

    quantity_square_sum = sum(item["scheduledQuantity"] ** 2 for item in samples)
    homes_square_sum = sum(item["homes"] ** 2 for item in samples)
    quantity_home_sum = sum(item["scheduledQuantity"] * item["homes"] for item in samples)
    quantity_waste_sum = sum(item["scheduledQuantity"] * item["actualWasteQuantity"] for item in samples)
    homes_waste_sum = sum(item["homes"] * item["actualWasteQuantity"] for item in samples)
    determinant = quantity_square_sum * homes_square_sum - quantity_home_sum**2
    candidates = [(0.0, 0.0)]

    if quantity_square_sum > 0:
        candidates.append((max(0.0, quantity_waste_sum / quantity_square_sum), 0.0))
    if homes_square_sum > 0:
        candidates.append((0.0, max(0.0, homes_waste_sum / homes_square_sum)))
    if determinant > max(1e-8, quantity_square_sum * homes_square_sum * 1e-8):
        quantity_coefficient = (
            quantity_waste_sum * homes_square_sum - homes_waste_sum * quantity_home_sum
        ) / determinant
        homes_coefficient = (
            homes_waste_sum * quantity_square_sum - quantity_waste_sum * quantity_home_sum
        ) / determinant
        if quantity_coefficient >= 0 and homes_coefficient >= 0:
            candidates.append((quantity_coefficient, homes_coefficient))

    def squared_error(coefficients: tuple[float, float]) -> float:
        quantity_coefficient, homes_coefficient = coefficients
        return sum(
            (item["actualWasteQuantity"] - quantity_coefficient * item["scheduledQuantity"] - homes_coefficient * item["homes"]) ** 2
            for item in samples
        )

    quantity_coefficient, homes_coefficient = min(candidates, key=squared_error)
    residual_error = squared_error((quantity_coefficient, homes_coefficient))
    return {
        "quantityCoefficient": quantity_coefficient,
        "homesCoefficient": homes_coefficient,
        "rmse": (residual_error / len(samples)) ** 0.5,
        "sampleCount": len(samples),
        "projectCount": len(project_ids),
        "sources": sorted(source_types),
    }


def apply_waste_model(
    line: dict,
    homes: int,
    observations: list[dict],
    exclude_project_id: str | None = None,
) -> None:
    if not line.get("ruleId") or line.get("factorSource") == "Your override":
        return
    model = fit_waste_model(line["ruleId"], line["unit"], observations, exclude_project_id)
    line["modelEstimate"] = None
    if model is None:
        return
    predicted = model["quantityCoefficient"] * line["quantity"] + model["homesCoefficient"] * homes
    predicted = min(line["quantity"], max(0.0, predicted))
    low = min(line["quantity"], max(0.0, predicted - 1.96 * model["rmse"]))
    high = min(line["quantity"], max(predicted, predicted + 1.96 * model["rmse"]))
    line["modelEstimate"] = {
        "quantity": round(predicted, 3),
        "low": round(low, 3),
        "high": round(high, 3),
        "sampleCount": model["sampleCount"],
        "projectCount": model["projectCount"],
        "sources": model["sources"],
        "method": "Non-negative linear regression using scheduled quantity and home count",
    }
    line["wasteFactorPercent"] = round(predicted / line["quantity"] * 100, 2)
    line["factorSource"] = "Historical data model"
    line["byproductQuantity"] = round(predicted, 3)
    line["confidence"] = "Experimental model — review prediction range"


def normalize_material_name(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.casefold()).strip()


def match_waste_rule(material_name: str, rules: list[dict]) -> dict | None:
    normalized_name = f" {normalize_material_name(material_name)} "
    matches: dict[int, dict[str, dict]] = {}
    for rule in rules:
        for alias in rule["matches"]:
            normalized_alias = normalize_material_name(alias)
            if normalized_alias and f" {normalized_alias} " in normalized_name:
                matches.setdefault(len(normalized_alias), {})[rule["id"]] = rule
    if not matches:
        return None
    most_specific = matches[max(matches)]
    return next(iter(most_specific.values())) if len(most_specific) == 1 else None


def downstream_matches(
    processor: dict,
    output_tag: str,
    partners: list[dict],
) -> list[dict]:
    outputs = [offer for offer in processor.get("sells", []) if offer["tag"] == output_tag]
    matches = []
    seen = set()
    for output in outputs:
        for partner in partners:
            if partner["id"] == processor["id"]:
                continue
            for requirement in partner.get("buys", []):
                if requirement["tag"] == output_tag:
                    key = (partner["id"], output_tag)
                    if key in seen:
                        continue
                    seen.add(key)
                    matches.append({
                        "partnerId": partner["id"],
                        "partnerName": partner["name"],
                        "partnerSector": partner["sector"],
                        "partnerLocation": partner["location"],
                        "material": output["material"],
                        "purpose": requirement["purpose"],
                        "processorId": processor["id"],
                        "processorName": processor["name"],
                    })
    return matches


def analyze_schedule_row(
    row: dict,
    rules: list[dict],
    industry_routes: dict,
    partners: dict,
    index: int,
    homes: int,
    observations: list[dict],
    exclude_project_id: str | None = None,
) -> dict:
    rule = match_waste_rule(row["material"], rules)
    if rule is None:
        return {
            "id": f"line-{index}",
            **row,
            "ruleId": None,
            "category": None,
            "byproduct": None,
            "defaultWastePercent": None,
            "wasteFactorPercent": None,
            "factorSource": "Needs review",
            "byproductQuantity": None,
            "confidence": "Unmatched material",
            "pathways": [],
            "applications": [],
            "buyerMatches": [],
            "supplierMatches": [],
            "modelEstimate": None,
        }

    override = row.get("wasteFactorPercent")
    factor = override if override is not None else rule["defaultWastePercent"]
    quantity = round(row["quantity"] * factor / 100, 3)
    line = {
        "id": f"line-{index}",
        **row,
        "ruleId": rule["id"],
        "category": rule["category"],
        "byproduct": rule["byproduct"],
        "defaultWastePercent": rule["defaultWastePercent"],
        "projectWasteFactorPercent": override,
        "wasteFactorPercent": factor,
        "factorSource": "Your override" if override is not None else "Default planning factor",
        "byproductQuantity": quantity,
        "confidence": rule["confidence"],
        "pathways": deepcopy(rule["pathways"]),
        "applications": deepcopy(industry_routes.get("routesByRule", {}).get(rule["id"], [])),
        "buyerMatches": [],
        "supplierMatches": [],
        "modelEstimate": None,
    }
    apply_waste_model(line, homes, observations, exclude_project_id)
    factor = line["wasteFactorPercent"]
    quantity = line["byproductQuantity"]
    applications = line["applications"]
    buyer_matches = []
    buyer_match_keys = set()
    partner_by_id = {partner["id"]: partner for partner in partners.get("partners", [])}
    for application in applications:
        buyer_tag = application.get("buyerTag")
        if not buyer_tag:
            continue
        for partner in partners.get("partners", []):
            for requirement in partner.get("buys", []):
                if requirement["tag"] == buyer_tag:
                    match_key = (partner["id"], application["title"])
                    if match_key in buyer_match_keys:
                        continue
                    buyer_match_keys.add(match_key)
                    output_tag = application.get("outputTag")
                    processing_outputs = []
                    if output_tag:
                        for offer in partner.get("sells", []):
                            if offer["tag"] == output_tag:
                                processing_outputs.append({
                                    "material": offer["material"],
                                    "purpose": offer["purpose"],
                                    "downstreamMatches": downstream_matches(
                                        partner, output_tag, partners.get("partners", [])
                                    ),
                                })
                    buyer_matches.append({
                        "partnerId": partner["id"],
                        "partnerName": partner["name"],
                        "partnerSector": partner["sector"],
                        "partnerLocation": partner["location"],
                        "material": requirement["material"],
                        "applicationTitle": application["title"],
                        "byproduct": rule["byproduct"],
                        "quantity": quantity,
                        "unit": row["unit"],
                        "requirements": requirement["purpose"],
                        "processingOutputs": processing_outputs,
                        "status": "Potential fit — specifications need confirmation",
                    })
    for application in applications:
        output_tag = application.get("outputTag")
        if not output_tag:
            application["downstreamMatches"] = []
            continue
        processors = [
            partner_by_id[match["partnerId"]]
            for match in buyer_matches
            if any(
                offer["tag"] == output_tag
                for offer in partner_by_id[match["partnerId"]].get("sells", [])
            )
        ]
        unique_processors = {processor["id"]: processor for processor in processors}
        application["downstreamMatches"] = list({
            (match["processorId"], match["partnerId"]): match
            for processor in unique_processors.values()
            for match in downstream_matches(processor, output_tag, partners.get("partners", []))
        }.values())
    supplier_matches = []
    for demand_tag in rule.get("demandTags", []):
        for partner in partners.get("partners", []):
            for offer in partner.get("sells", []):
                if offer["tag"] == demand_tag:
                    supplier_matches.append({
                        "partnerId": partner["id"],
                        "partnerName": partner["name"],
                        "partnerSector": partner["sector"],
                        "partnerLocation": partner["location"],
                        "material": offer["material"],
                        "projectMaterial": row["material"],
                        "quantity": row["quantity"],
                        "unit": row["unit"],
                        "purpose": offer["purpose"],
                        "status": "Potential supplier — availability and specifications need confirmation",
                    })
    line["buyerMatches"] = buyer_matches
    line["supplierMatches"] = supplier_matches
    return line


def validate_project(
    payload: object,
    project_id: str | None = None,
) -> tuple[dict | None, str | None]:
    if not isinstance(payload, dict):
        return None, "Send project details and a material schedule."
    name = payload.get("name")
    location = payload.get("location")
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 100:
        return None, "Add a project name (up to 100 characters)."
    if not isinstance(location, str) or not location.strip() or len(location.strip()) > 100:
        return None, "Add a site location (up to 100 characters)."
    company_name = payload.get("companyName", "Willow Grove Developments Ltd")
    if not isinstance(company_name, str) or not company_name.strip() or len(company_name.strip()) > 120:
        return None, "Add a construction company name (up to 120 characters)."
    try:
        homes_value = float(payload.get("homes"))
    except (TypeError, ValueError):
        return None, "Enter a valid number of homes."
    if not 1 <= homes_value <= 100_000 or not homes_value.is_integer():
        return None, "Number of homes must be between 1 and 100,000."
    homes = int(homes_value)
    rows = payload.get("materials")
    if not isinstance(rows, list) or not rows or len(rows) > 2_000:
        return None, "Add between 1 and 2,000 material schedule rows."

    cleaned_rows = []
    for index, row in enumerate(rows, start=1):
        if not isinstance(row, dict):
            return None, f"Material row {index} is not valid."
        material = row.get("material")
        unit = row.get("unit")
        phase = row.get("phase", "")
        if not isinstance(material, str) or not material.strip() or len(material.strip()) > 120:
            return None, f"Material row {index}: add a material name (up to 120 characters)."
        if not isinstance(unit, str) or not unit.strip() or len(unit.strip()) > 30:
            return None, f"Material row {index}: add a unit, such as m2, tonnes, or pieces."
        if not isinstance(phase, str) or len(phase.strip()) > 100:
            return None, f"Material row {index}: phase must be 100 characters or fewer."
        try:
            quantity = float(row.get("quantity"))
        except (TypeError, ValueError):
            return None, f"Material row {index}: quantity must be a number greater than zero."
        if not 0 < quantity <= 1_000_000_000:
            return None, f"Material row {index}: quantity must be greater than zero and at most 1,000,000,000."
        override = row.get("wasteFactorPercent")
        if override is not None:
            try:
                override = float(override)
            except (TypeError, ValueError):
                return None, f"Material row {index}: waste factor must be a number from 0 to 100."
            if not 0 <= override <= 100:
                return None, f"Material row {index}: waste factor must be from 0 to 100."
        cleaned_rows.append({
            "material": material.strip(),
            "quantity": quantity,
            "unit": unit.strip(),
            "phase": phase.strip(),
            "wasteFactorPercent": override,
        })

    try:
        rule_data = load_waste_rules()
        industry_routes = json.loads(INDUSTRY_ROUTES_FILE.read_text(encoding="utf-8"))
        partners = load_b2b_partners()
        observations = load_observations()
    except (OSError, json.JSONDecodeError):
        return None, "The material rules, applications, business profiles, or historical observations could not be loaded."
    analyzed = [
        analyze_schedule_row(
            row, rule_data["rules"], industry_routes, partners, index,
            homes, observations, project_id,
        )
        for index, row in enumerate(cleaned_rows, start=1)
    ]
    impact_factors = load_impact_factors()
    for line in analyzed:
        line["impactBenchmarks"] = impact_factors.get("factorsByRule", {}).get(line["ruleId"])
    outbound_matches = [
        {"lineId": line["id"], "material": line["byproduct"], "quantity": line["byproductQuantity"], "unit": line["unit"], **match}
        for line in analyzed
        for match in line.get("buyerMatches", [])
    ]
    inbound_matches = [
        {"lineId": line["id"], "material": line["material"], "quantity": line["quantity"], "unit": line["unit"], **match}
        for line in analyzed
        for match in line.get("supplierMatches", [])
    ]
    project_company = partners["projectCompany"].copy()
    project_company["name"] = company_name.strip()
    project = {
        "id": project_id or uuid.uuid4().hex[:12],
        "name": name.strip(),
        "homes": homes,
        "location": location.strip(),
        "createdAt": datetime.now(timezone.utc).isoformat(),
        "rulesVersion": rule_data["version"],
        "disclaimer": rule_data["disclaimer"],
        "impactDisclaimer": impact_factors["disclaimer"],
        "marketDisclaimer": partners["disclaimer"],
        "projectCompany": project_company,
        "partners": partners.get("partners", []),
        "materials": analyzed,
        "businessMatches": {
            "potentialBuyers": outbound_matches,
            "potentialSuppliers": inbound_matches,
        },
        "summary": {
            "materialLines": len(analyzed),
            "mappedLines": sum(1 for line in analyzed if line["ruleId"]),
            "reviewLines": sum(1 for line in analyzed if not line["ruleId"]),
            "pathwayCount": sum(len(line["pathways"]) for line in analyzed),
            "applicationCount": sum(len(line["applications"]) for line in analyzed),
            "buyerMatchCount": len({
                (match["lineId"], match["partnerId"])
                for match in outbound_matches
            }),
            "supplierMatchCount": len(inbound_matches),
        },
    }
    return project, None


def refresh_project_estimates(project: dict) -> dict:
    payload = {
        "name": project["name"],
        "companyName": project["projectCompany"]["name"],
        "homes": project["homes"],
        "location": project["location"],
        "materials": [
            {
                "material": line["material"],
                "quantity": line["quantity"],
                "unit": line["unit"],
                "phase": line.get("phase", ""),
                "wasteFactorPercent": line.get(
                    "projectWasteFactorPercent",
                    line["wasteFactorPercent"] if line.get("factorSource") == "Your override" else None,
                ),
            }
            for line in project["materials"]
        ],
    }
    refreshed, error = validate_project(payload, project["id"])
    if error or refreshed is None:
        raise ValueError(error or "Saved project could not be refreshed.")
    refreshed["createdAt"] = project.get("createdAt")
    refreshed["isDemo"] = project.get("isDemo", False)
    return refreshed


def save_project(project: dict) -> None:
    with PROJECT_STORE_LOCK:
        try:
            with PROJECTS_FILE.open("r", encoding="utf-8") as file:
                projects = json.load(file)
        except FileNotFoundError:
            projects = []
        PROJECTS_FILE.parent.mkdir(parents=True, exist_ok=True)
        projects.insert(0, project)
        temporary_path = None
        try:
            with tempfile.NamedTemporaryFile(
                "w", encoding="utf-8", dir=PROJECTS_FILE.parent, delete=False
            ) as file:
                temporary_path = Path(file.name)
                json.dump(projects, file, ensure_ascii=False, indent=2)
                file.write("\n")
            temporary_path.replace(PROJECTS_FILE)
        finally:
            if temporary_path and temporary_path.exists():
                temporary_path.unlink()


def load_projects() -> list[dict]:
    try:
        with PROJECTS_FILE.open("r", encoding="utf-8") as file:
            return json.load(file)
    except FileNotFoundError:
        return []


def demo_project() -> dict:
    rows = []
    with DEMO_SCHEDULE_FILE.open("r", encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            rows.append({
                "material": row["material"],
                "quantity": row["quantity"],
                "unit": row["unit"],
                "phase": row.get("phase", ""),
            })
    project, error = validate_project({
        "name": "Willow Grove · 50-home estate",
        "homes": 50,
        "location": "Bristol, UK",
        "materials": rows,
    }, project_id="demo-willow-grove")
    if error or project is None:
        raise ValueError(error or "Demo project could not be analyzed.")
    project["projectCompany"]["name"] = "Willow Grove Developments Ltd"
    project["createdAt"] = None
    project["isDemo"] = True
    return project


def validate_outcome(payload: object, project: dict, existing: list[dict]) -> tuple[dict | None, str | None]:
    if not isinstance(payload, dict):
        return None, "Send a recovery outcome record."
    line_id = payload.get("lineId")
    line = next((item for item in project["materials"] if item["id"] == line_id and item.get("ruleId")), None)
    if line is None:
        return None, "Choose a mapped material line from this project."
    outcome_type = payload.get("outcomeType")
    if outcome_type not in {"on-site-reuse", "redistributed", "recycled"}:
        return None, "Choose on-site reuse, redistribution, or recycling."
    try:
        quantity = float(payload.get("quantity"))
    except (TypeError, ValueError):
        return None, "Enter a valid recovered quantity."
    if not 0 < quantity <= 1_000_000_000:
        return None, "Recovered quantity must be greater than zero and at most 1,000,000,000."
    already_reported = sum(
        item["quantity"] for item in existing
        if item.get("projectId") == project["id"] and item.get("lineId") == line_id and not item.get("demoScenario")
    )
    remaining = max(0, (line.get("byproductQuantity") or 0) - already_reported)
    if quantity > remaining + 0.000001:
        return None, f"Quantity exceeds the remaining estimated byproduct ({remaining:g} {line['unit']})."
    partner_id = payload.get("partnerId") or None
    if outcome_type == "on-site-reuse":
        if partner_id:
            return None, "On-site reuse does not use a business partner."
    else:
        if not isinstance(partner_id, str) or not any(
            match.get("partnerId") == partner_id for match in line.get("buyerMatches", [])
        ):
            return None, "Choose a potential buyer or processor matched to this material line."
    outcome_date = payload.get("date")
    if not isinstance(outcome_date, str):
        return None, "Enter the date the recovery happened."
    try:
        parsed_date = datetime.strptime(outcome_date, "%Y-%m-%d").date()
    except ValueError:
        return None, "Enter a valid recovery date."
    if parsed_date > datetime.now().date():
        return None, "Recovery date cannot be in the future."

    financial = {}
    for field in ("avoidedPurchaseGBP", "avoidedDisposalGBP"):
        value = payload.get(field, 0)
        try:
            value = float(value or 0)
        except (TypeError, ValueError):
            return None, "Enter valid pound amounts or leave them blank."
        if value < 0 or value > 100_000_000:
            return None, "Pound amounts must be between £0 and £100,000,000."
        financial[field] = round(value, 2)

    benchmark = line.get("impactBenchmarks") or {}
    carbon_kg = 0
    if outcome_type in {"on-site-reuse", "redistributed"}:
        carbon_kg = round(quantity * benchmark.get("virginCarbonKgPerUnit", 0), 2)
    return {
        "id": uuid.uuid4().hex[:12],
        "projectId": project["id"],
        "lineId": line_id,
        "material": line["material"],
        "quantity": round(quantity, 3),
        "unit": line["unit"],
        "outcomeType": outcome_type,
        "partnerId": partner_id,
        "partnerName": next(
            (match["partnerName"] for match in line.get("buyerMatches", []) if match.get("partnerId") == partner_id),
            None,
        ),
        **financial,
        "carbonKgCO2e": carbon_kg,
        "date": outcome_date,
        "demoScenario": False,
        "reportedAt": datetime.now(timezone.utc).isoformat(),
    }, None


def validate_observation(
    payload: object,
    project: dict,
    existing: list[dict],
) -> tuple[dict | None, str | None]:
    if not isinstance(payload, dict):
        return None, "Send an actual-waste observation record."
    if project.get("isDemo") or project["id"] == "demo-willow-grove":
        return None, "The sample project cannot be used as historical training data. Save a real project analysis first."
    line_id = payload.get("lineId")
    line = next(
        (item for item in project["materials"] if item.get("id") == line_id and item.get("ruleId")),
        None,
    )
    if line is None:
        return None, "Choose a mapped material line from this project."
    if any(item.get("projectId") == project["id"] and item.get("lineId") == line_id for item in existing):
        return None, "This project line already has an actual-waste record."
    try:
        actual_waste = float(payload.get("actualWasteQuantity"))
    except (TypeError, ValueError):
        return None, "Enter a valid measured waste quantity."
    if not 0 < actual_waste <= line["quantity"]:
        return None, f"Measured waste must be greater than zero and no more than the scheduled quantity ({line['quantity']:g} {line['unit']})."
    source_type = payload.get("sourceType")
    if source_type not in {"project-record", "external-report"}:
        return None, "Choose project records or an external report as the source."
    source_reference = payload.get("sourceReference")
    if not isinstance(source_reference, str) or not source_reference.strip() or len(source_reference.strip()) > 240:
        return None, "Name the source record or report (up to 240 characters)."
    source_url = payload.get("sourceUrl", "").strip() if isinstance(payload.get("sourceUrl", ""), str) else ""
    if source_type == "external-report":
        if not source_url or len(source_url) > 500 or not re.fullmatch(r"https?://\S+", source_url):
            return None, "Add a valid http or https URL for the external report."
    elif source_url and (len(source_url) > 500 or not re.fullmatch(r"https?://\S+", source_url)):
        return None, "Source URL must start with http:// or https://."
    observation_date = payload.get("observationDate")
    if not isinstance(observation_date, str):
        return None, "Enter when the project waste was measured."
    try:
        parsed_date = datetime.strptime(observation_date, "%Y-%m-%d").date()
    except ValueError:
        return None, "Enter a valid measurement date."
    if parsed_date > datetime.now().date():
        return None, "Measurement date cannot be in the future."
    return {
        "id": uuid.uuid4().hex[:12],
        "projectId": project["id"],
        "projectName": project["name"],
        "ruleId": line["ruleId"],
        "material": line["material"],
        "lineId": line_id,
        "scheduledQuantity": line["quantity"],
        "actualWasteQuantity": round(actual_waste, 3),
        "unit": line["unit"],
        "homes": project["homes"],
        "sourceType": source_type,
        "sourceReference": source_reference.strip(),
        "sourceUrl": source_url,
        "observationDate": observation_date,
        "recordedAt": datetime.now(timezone.utc).isoformat(),
    }, None


def validate_listing(payload: object) -> tuple[dict | None, str | None]:
    if not isinstance(payload, dict):
        return None, "Send a JSON object with the listing details."

    text_fields = {
        "company": 120,
        "name": 80,
        "category": 40,
        "location": 80,
        "condition": 30,
        "description": 500,
        "reuseIdea": 100,
    }
    clean = {}
    for field, max_length in text_fields.items():
        value = payload.get(field)
        if not isinstance(value, str) or not value.strip():
            return None, f"Please add {field.replace('reuseIdea', 'a reuse idea')}."
        value = value.strip()
        if len(value) > max_length:
            return None, f"{field.capitalize()} must be {max_length} characters or fewer."
        clean[field] = value

    if clean["category"] not in ALLOWED_CATEGORIES:
        return None, "Choose a category from the list."
    if clean["condition"] not in ALLOWED_CONDITIONS:
        return None, "Choose a condition from the list."

    unit = payload.get("unit")
    if unit not in ALLOWED_UNITS:
        return None, "Choose a valid quantity unit."
    try:
        quantity = float(payload.get("quantity"))
    except (TypeError, ValueError):
        return None, "Enter a valid quantity greater than zero."
    if not 0 < quantity <= 1_000_000:
        return None, "Quantity must be greater than zero and no more than 1,000,000."

    quantity = int(quantity) if quantity.is_integer() else quantity
    return {
        "id": uuid.uuid4().hex[:10],
        "company": clean["company"],
        **clean,
        "quantity": quantity,
        "unit": unit,
        "pathways": [
            {
                "title": clean["reuseIdea"],
                "sector": "Reuse opportunity",
                "description": "A starting point shared by the listing owner. Confirm specifications and suitability before use.",
                "type": "reuse",
            }
        ],
        "createdAt": datetime.now(timezone.utc).isoformat(),
        "isNew": True,
    }, None


class MaterialHandler(BaseHTTPRequestHandler):
    server_version = "MaterialLoop/1.0"

    def _send_json(self, status: int, payload: object) -> None:
        encoded = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(encoded)

    def _send_file(self, path: Path) -> None:
        try:
            content = path.read_bytes()
        except OSError:
            self.send_error(404, "File not found")
            return
        content_type = {
            ".html": "text/html; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".js": "text/javascript; charset=utf-8",
            ".svg": "image/svg+xml",
            ".csv": "text/csv; charset=utf-8",
        }.get(path.suffix, "application/octet-stream")
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/waste-rules":
            try:
                self._send_json(200, load_waste_rules())
            except (OSError, json.JSONDecodeError):
                self._send_json(500, {"error": "The byproduct rules could not be loaded."})
            return

        if parsed.path == "/api/demo-project":
            try:
                self._send_json(200, demo_project())
            except (OSError, json.JSONDecodeError, KeyError, ValueError):
                self._send_json(500, {"error": "The sample project could not be analyzed."})
            return

        if parsed.path == "/api/projects":
            try:
                with PROJECT_STORE_LOCK:
                    self._send_json(200, {"projects": load_projects()})
            except (OSError, json.JSONDecodeError):
                self._send_json(500, {"error": "Saved project analyses could not be loaded."})
            return

        if parsed.path == "/api/outcomes":
            project_id = parse_qs(parsed.query).get("projectId", [""])[0]
            try:
                with PROJECT_STORE_LOCK:
                    outcomes = load_outcomes()
                self._send_json(200, {
                    "outcomes": [item for item in outcomes if item.get("projectId") == project_id]
                })
            except (OSError, json.JSONDecodeError):
                self._send_json(500, {"error": "Recovery outcome records could not be loaded."})
            return

        if parsed.path.startswith("/api/projects/"):
            project_id = unquote(parsed.path.removeprefix("/api/projects/"))
            try:
                with PROJECT_STORE_LOCK:
                    project = next(
                        (item for item in load_projects() if item.get("id") == project_id),
                        None,
                    )
            except (OSError, json.JSONDecodeError):
                self._send_json(500, {"error": "Saved project analyses could not be loaded."})
                return
            if project is None:
                self._send_json(404, {"error": "That project analysis was not found."})
            else:
                try:
                    self._send_json(200, refresh_project_estimates(project))
                except (OSError, json.JSONDecodeError, KeyError, ValueError):
                    self._send_json(500, {"error": "The saved analysis could not be refreshed with current historical data."})
            return

        if parsed.path == "/api/observations":
            project_id = parse_qs(parsed.query).get("projectId", [""])[0]
            try:
                with PROJECT_STORE_LOCK:
                    observations = load_observations()
                    project = next(
                        (item for item in load_projects() if item.get("id") == project_id),
                        None,
                    )
                if project is None:
                    self._send_json(404, {"error": "That saved project analysis was not found."})
                    return
                training = {}
                for line in project.get("materials", []):
                    if not line.get("ruleId"):
                        continue
                    key = f"{line['ruleId']}|{line['unit']}"
                    if key not in training:
                        samples = [
                            item for item in observations
                            if item.get("ruleId") == line["ruleId"]
                            and item.get("unit") == line["unit"]
                            and not item.get("demoScenario")
                        ]
                        training[key] = {
                            "sampleCount": len({item["projectId"] for item in samples}),
                            "ready": fit_waste_model(line["ruleId"], line["unit"], observations) is not None,
                        }
                self._send_json(200, {
                    "observations": [item for item in observations if item.get("projectId") == project_id],
                    "training": training,
                })
            except (OSError, json.JSONDecodeError, KeyError):
                self._send_json(500, {"error": "Historical waste observations could not be loaded."})
            return

        if parsed.path == "/api/materials":
            try:
                materials = load_materials()
            except (OSError, json.JSONDecodeError):
                self._send_json(500, {"error": "The material catalogue could not be loaded."})
                return
            query = parse_qs(parsed.query)
            search = query.get("search", [""])[0].strip().casefold()
            category = query.get("category", [""])[0]
            condition = query.get("condition", [""])[0]
            if search:
                materials = [
                    item for item in materials
                    if search in " ".join(
                        str(item.get(key, ""))
                        for key in ("name", "company", "category", "location", "description", "reuseIdea")
                    ).casefold()
                ]
            if category:
                materials = [item for item in materials if item.get("category") == category]
            if condition:
                materials = [item for item in materials if item.get("condition") == condition]
            self._send_json(200, {"materials": materials, "count": len(materials)})
            return

        if parsed.path.startswith("/api/materials/"):
            material_id = unquote(parsed.path.removeprefix("/api/materials/"))
            try:
                material = next(
                    (item for item in load_materials() if item.get("id") == material_id),
                    None,
                )
            except (OSError, json.JSONDecodeError):
                self._send_json(500, {"error": "The material catalogue could not be loaded."})
                return
            if material is None:
                self._send_json(404, {"error": "That material listing was not found."})
            else:
                self._send_json(200, material)
            return

        if parsed.path == "/":
            self._send_file(PUBLIC_DIR / "index.html")
            return
        static_files = {
            "/styles.css": PUBLIC_DIR / "styles.css",
            "/app.js": PUBLIC_DIR / "app.js",
            "/material_schedule_template.csv": PUBLIC_DIR / "material_schedule_template.csv",
            "/demo_schedule.csv": DEMO_SCHEDULE_FILE,
        }
        if parsed.path in static_files:
            self._send_file(static_files[parsed.path])
            return
        self.send_error(404, "Not found")

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        if path not in {"/api/materials", "/api/projects", "/api/outcomes", "/api/observations"}:
            self._send_json(404, {"error": "Not found"})
            return
        try:
            content_length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send_json(400, {"error": "Invalid request length."})
            return
        max_content_length = 1_000_000 if path == "/api/projects" else 12_000
        if content_length <= 0 or content_length > max_content_length:
            self._send_json(413, {"error": "The listing is empty or too large."})
            return
        try:
            payload = json.loads(self.rfile.read(content_length))
        except (json.JSONDecodeError, UnicodeDecodeError):
            self._send_json(400, {"error": "Send valid JSON for the listing."})
            return
        if path == "/api/projects":
            project, error = validate_project(payload)
            if error:
                self._send_json(400, {"error": error})
                return
            try:
                save_project(project)
            except (OSError, json.JSONDecodeError):
                self._send_json(500, {"error": "The project could not be saved. Please try again."})
                return
            self._send_json(201, project)
            return

        if path == "/api/outcomes":
            project_id = payload.get("projectId") if isinstance(payload, dict) else None
            try:
                project = demo_project() if project_id == "demo-willow-grove" else next(
                    (item for item in load_projects() if item.get("id") == project_id),
                    None,
                )
                if project is None:
                    self._send_json(404, {"error": "Choose a saved project before logging an outcome."})
                    return
                with PROJECT_STORE_LOCK:
                    outcomes = load_outcomes()
                    outcome, error = validate_outcome(payload, project, outcomes)
                    if error:
                        self._send_json(400, {"error": error})
                        return
                    outcomes.insert(0, outcome)
                    save_outcomes(outcomes)
            except (OSError, json.JSONDecodeError, KeyError, ValueError):
                self._send_json(500, {"error": "The recovery outcome could not be saved."})
                return
            self._send_json(201, outcome)
            return

        if path == "/api/observations":
            project_id = payload.get("projectId") if isinstance(payload, dict) else None
            try:
                with PROJECT_STORE_LOCK:
                    project = next(
                        (item for item in load_projects() if item.get("id") == project_id),
                        None,
                    )
                    if project is None:
                        self._send_json(404, {"error": "Save a real project analysis before adding historical data."})
                        return
                    observations = load_observations()
                    observation, error = validate_observation(payload, project, observations)
                    if error:
                        self._send_json(400, {"error": error})
                        return
                    observations.insert(0, observation)
                    save_observations(observations)
            except (OSError, json.JSONDecodeError, KeyError, ValueError):
                self._send_json(500, {"error": "The historical waste observation could not be saved."})
                return
            model = fit_waste_model(observation["ruleId"], observation["unit"], observations)
            self._send_json(201, {
                "observation": observation,
                "sampleCount": model["sampleCount"] if model else len({
                    item["projectId"] for item in observations
                    if item.get("ruleId") == observation["ruleId"] and item.get("unit") == observation["unit"]
                }),
                "modelReady": model is not None,
            })
            return

        listing, error = validate_listing(payload)
        if error:
            self._send_json(400, {"error": error})
            return
        try:
            materials = load_materials()
            materials.insert(0, listing)
            save_materials(materials)
        except (OSError, json.JSONDecodeError):
            self._send_json(500, {"error": "The listing could not be saved. Please try again."})
            return
        self._send_json(201, listing)

    def log_message(self, format: str, *args: object) -> None:
        print(f"[MaterialLoop] {self.address_string()} - {format % args}")


def main() -> None:
    if not DATA_FILE.exists() and not MATERIALS_SEED_FILE.exists():
        raise FileNotFoundError(f"Seed data not found: {MATERIALS_SEED_FILE}")
    server = ThreadingHTTPServer(("127.0.0.1", PORT), MaterialHandler)
    print(f"MaterialLoop is ready at http://127.0.0.1:{PORT}")
    print("Press Ctrl+C to stop the server.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping MaterialLoop...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()

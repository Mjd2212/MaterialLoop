import json
import tempfile
import threading
import unittest
from datetime import date
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from unittest.mock import patch

import server


class MaterialApiTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.data_path = Path(self.temp_dir.name) / "materials.json"
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), server.MaterialHandler)
        self.server_thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.server_thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_port}"
        self.data_patch = patch.object(server, "DATA_FILE", self.data_path)
        self.data_patch.start()
        self.projects_patch = patch.object(server, "PROJECTS_FILE", Path(self.temp_dir.name) / "projects.json")
        self.projects_patch.start()
        self.outcomes_path = Path(self.temp_dir.name) / "outcomes.json"
        self.outcomes_patch = patch.object(server, "PROJECT_OUTCOMES_FILE", self.outcomes_path)
        self.outcomes_patch.start()
        self.outcomes_path.write_text(
            (Path(server.ROOT) / "data" / "project_outcomes.json").read_text(encoding="utf-8"),
            encoding="utf-8",
        )
        self.observations_path = Path(self.temp_dir.name) / "observations.json"
        self.observations_path.write_text("[]\n", encoding="utf-8")
        self.observations_patch = patch.object(server, "OBSERVATIONS_FILE", self.observations_path)
        self.observations_patch.start()
        source = json.loads((Path(server.ROOT) / "data" / "materials.json").read_text(encoding="utf-8"))
        server.save_materials(source)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.server_thread.join(timeout=2)
        self.data_patch.stop()
        self.projects_patch.stop()
        self.outcomes_patch.stop()
        self.observations_patch.stop()
        self.temp_dir.cleanup()

    def get_json(self, path):
        with urlopen(self.base_url + path) as response:
            return response.status, json.loads(response.read())

    def post_json(self, payload):
        return self.post_path("/api/materials", payload)

    def post_path(self, path, payload):
        request = Request(
            self.base_url + path,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request) as response:
                return response.status, json.loads(response.read())
        except HTTPError as error:
            status, body = error.code, json.loads(error.read())
            error.close()
            return status, body

    def test_static_app_is_served(self):
        with urlopen(self.base_url + "/") as response:
            self.assertEqual(response.status, 200)
            self.assertIn(b"Know what comes", response.read())
        with urlopen(self.base_url + "/app.js") as response:
            self.assertEqual(response.status, 200)
            self.assertIn(b"loadMaterials", response.read())
        with urlopen(self.base_url + "/material_schedule_template.csv") as response:
            self.assertEqual(response.status, 200)
            self.assertIn(b"material,quantity,unit", response.read())

    def test_server_starts_with_seed_when_private_store_is_absent(self):
        seed_path = Path(self.temp_dir.name) / "seed-materials.json"
        seed_path.write_text("[]\n", encoding="utf-8")
        with (
            patch.object(server, "DATA_FILE", Path(self.temp_dir.name) / "not-created-yet.json"),
            patch.object(server, "MATERIALS_SEED_FILE", seed_path),
            patch.object(server, "ThreadingHTTPServer") as http_server,
        ):
            server.main()
        http_server.assert_called_once_with(("127.0.0.1", server.PORT), server.MaterialHandler)

    def test_server_reports_missing_seed_when_both_stores_are_absent(self):
        with (
            patch.object(server, "DATA_FILE", Path(self.temp_dir.name) / "missing-store.json"),
            patch.object(server, "MATERIALS_SEED_FILE", Path(self.temp_dir.name) / "missing-seed.json"),
        ):
            with self.assertRaisesRegex(FileNotFoundError, "missing-seed.json"):
                server.main()

    def test_seed_catalogue_and_filtering(self):
        status, catalogue = self.get_json("/api/materials")
        self.assertEqual(status, 200)
        self.assertEqual(catalogue["count"], 8)
        status, results = self.get_json("/api/materials?search=garden&category=Soil+%26+aggregate")
        self.assertEqual(status, 200)
        self.assertEqual([item["id"] for item in results["materials"]], ["mat-soil-05"])

    def test_material_saves_do_not_modify_seed_catalogue(self):
        seed_path = Path(server.ROOT) / "data" / "materials.json"
        seed_contents = seed_path.read_bytes()
        runtime_path = Path(self.temp_dir.name) / "runtime-materials.json"

        with patch.object(server, "DATA_FILE", runtime_path):
            materials = server.load_materials()
            materials[0]["description"] = "Updated local listing"
            server.save_materials(materials)
            self.assertEqual(server.load_materials()[0]["description"], "Updated local listing")

        self.assertEqual(seed_path.read_bytes(), seed_contents)

    def test_outcome_saves_do_not_modify_demo_scenarios(self):
        seed_path = Path(server.ROOT) / "data" / "project_outcomes.json"
        seed_contents = seed_path.read_bytes()
        runtime_path = Path(self.temp_dir.name) / "runtime-outcomes.json"

        with patch.object(server, "PROJECT_OUTCOMES_FILE", runtime_path):
            self.assertEqual(len(server.load_outcomes()), 4)
            server.save_outcomes([])
            self.assertEqual(server.load_outcomes(), [])

        self.assertEqual(seed_path.read_bytes(), seed_contents)

    def test_material_detail_and_not_found(self):
        status, material = self.get_json("/api/materials/mat-timber-02")
        self.assertEqual(status, 200)
        self.assertEqual(material["pathways"][1]["sector"], "Furniture making")
        with self.assertRaises(HTTPError) as error:
            urlopen(self.base_url + "/api/materials/missing")
        self.assertEqual(error.exception.code, 404)
        error.exception.close()

    def test_create_listing_persists_and_is_searchable(self):
        listing = {
            "company": "York Circular Construction Ltd",
            "name": "Reusable timber beams",
            "category": "Timber",
            "quantity": 7.5,
            "unit": "tonnes",
            "location": "York, UK",
            "condition": "Excellent",
            "description": "Clean reclaimed beams stored indoors.",
            "reuseIdea": "Pergolas and garden structures",
        }
        status, created = self.post_json(listing)
        self.assertEqual(status, 201)
        self.assertEqual(created["quantity"], 7.5)
        self.assertTrue(created["isNew"])
        self.assertEqual(len(created["pathways"]), 1)
        status, results = self.get_json("/api/materials?search=pergolas")
        self.assertEqual(status, 200)
        self.assertEqual(results["materials"][0]["id"], created["id"])
        persisted = json.loads(self.data_path.read_text(encoding="utf-8"))
        self.assertEqual(persisted[0]["id"], created["id"])

    def test_invalid_listing_is_rejected_without_changing_catalogue(self):
        before = self.data_path.read_text(encoding="utf-8")
        status, response = self.post_json({"name": "Invalid", "quantity": -1})
        self.assertEqual(status, 400)
        self.assertIn("Please add", response["error"])
        self.assertEqual(self.data_path.read_text(encoding="utf-8"), before)

    def test_demo_project_estimates_material_byproducts(self):
        status, project = self.get_json("/api/demo-project")
        self.assertEqual(status, 200)
        self.assertEqual(project["homes"], 50)
        self.assertEqual(project["summary"]["materialLines"], 18)
        self.assertEqual(project["summary"]["mappedLines"], 18)
        concrete = project["materials"][0]
        self.assertEqual(concrete["ruleId"], "ready-mix-concrete")
        self.assertEqual(concrete["byproductQuantity"], 63)
        self.assertEqual(concrete["wasteFactorPercent"], 3)
        self.assertEqual(concrete["pathways"][0]["type"], "Reuse on this project")
        plasterboard = next(line for line in project["materials"] if line["ruleId"] == "plasterboard")
        self.assertTrue(any("soil conditioner" in application["title"].lower() for application in plasterboard["applications"]))
        self.assertEqual(plasterboard["buyerMatches"][0]["partnerId"], "gypsum-recovery-west")
        self.assertEqual(plasterboard["buyerMatches"][0]["byproduct"], plasterboard["byproduct"])
        self.assertGreater(plasterboard["buyerMatches"][0]["quantity"], 0)
        gypsum_output = plasterboard["buyerMatches"][0]["processingOutputs"][0]
        self.assertEqual(gypsum_output["material"], "Recovered gypsum")
        self.assertEqual(gypsum_output["downstreamMatches"][0]["partnerId"], "field-and-furrow")
        soil_route = next(application for application in plasterboard["applications"] if "soil conditioner" in application["title"].lower())
        self.assertEqual(soil_route["downstreamMatches"][0]["partnerId"], "field-and-furrow")
        topsoil = next(line for line in project["materials"] if line["ruleId"] == "screened-topsoil")
        self.assertEqual(topsoil["supplierMatches"][0]["partnerName"], "Field & Furrow Agricultural Cooperative")
        self.assertEqual(topsoil["supplierMatches"][0]["projectMaterial"], "Screened topsoil for landscaping")
        plastic = next(line for line in project["materials"] if line["ruleId"] == "plastic-packaging")
        self.assertTrue(any(application["industry"] == "Textiles" for application in plastic["applications"]))
        self.assertTrue(any(match["partnerId"] == "repoly-works" for match in plastic["buyerMatches"]))
        recycled_aggregate = next(line for line in project["materials"] if line["ruleId"] == "recycled-aggregate")
        self.assertEqual(recycled_aggregate["supplierMatches"][0]["partnerId"], "avon-aggregate")
        reclaimed_timber = next(line for line in project["materials"] if line["ruleId"] == "reclaimed-timber")
        self.assertEqual(reclaimed_timber["supplierMatches"][0]["partnerId"], "northbank-timber")
        recycled_pipe = next(line for line in project["materials"] if line["ruleId"] == "recycled-plastic-pipe")
        self.assertEqual(recycled_pipe["supplierMatches"][0]["partnerId"], "repoly-works")
        self.assertIsNotNone(recycled_pipe["impactBenchmarks"])

    def test_b2b_matches_show_processing_before_downstream_use(self):
        _, project = self.get_json("/api/demo-project")
        timber = next(line for line in project["materials"] if line["ruleId"] == "timber")
        direct_buyers = {match["partnerId"] for match in timber["buyerMatches"]}
        self.assertEqual(direct_buyers, {"northbank-timber"})
        bedding = next(application for application in timber["applications"] if application["industry"] == "Agriculture")
        self.assertEqual(bedding["downstreamMatches"][0]["partnerId"], "field-and-furrow")
        energy = next(application for application in timber["applications"] if application["industry"] == "Energy")
        self.assertEqual(energy["downstreamMatches"][0]["partnerId"], "mendip-bioenergy")
        plastic = next(line for line in project["materials"] if line["ruleId"] == "plastic-packaging")
        textile_route = next(application for application in plastic["applications"] if application["industry"] == "Textiles")
        self.assertEqual(textile_route["downstreamMatches"], [])

        metals = next(line for line in project["materials"] if line["ruleId"] == "reinforcing-steel")
        self.assertEqual(metals["buyerMatches"][0]["partnerId"], "west-country-metals")
        metal_route = metals["applications"][0]
        self.assertEqual(metal_route["downstreamMatches"][0]["partnerId"], "west-country-vehicle-components")
        self.assertEqual(project["summary"]["buyerMatchCount"], len({
            (line["id"], match["partnerId"])
            for line in project["materials"]
            for match in line["buyerMatches"]
        }))

    def test_specific_streams_get_specific_rules_and_routes(self):
        payload = {
            "name": "Material identity check",
            "companyName": "Willow Grove Developments Ltd",
            "homes": 50,
            "location": "Bristol",
            "materials": [
                {"material": "Clean flat-glass offcuts", "quantity": 120, "unit": "kg"},
                {"material": "Identified PET packaging film", "quantity": 80, "unit": "kg"},
                {"material": "Wood wool insulation", "quantity": 35, "unit": "m2"},
                {"material": "Clay floor tiles", "quantity": 50, "unit": "pieces"},
                {"material": "Concrete paving slabs", "quantity": 100, "unit": "pieces"},
            ],
        }
        status, project = self.post_path("/api/projects", payload)
        self.assertEqual(status, 201)
        flat_glass, pet_film, wood_fibre, floor_tiles, concrete_paving = project["materials"]
        self.assertEqual(flat_glass["ruleId"], "flat-glass-offcuts")
        self.assertEqual(flat_glass["buyerMatches"][0]["partnerId"], "westside-glazing-recovery")
        self.assertEqual(flat_glass["applications"][0]["downstreamMatches"][0]["partnerId"], "west-country-glass-products")
        self.assertEqual(pet_film["ruleId"], "pet-packaging-film")
        self.assertEqual(pet_film["buyerMatches"][0]["partnerId"], "clearpane-pet-recovery")
        self.assertEqual(pet_film["applications"][0]["downstreamMatches"][0]["partnerId"], "loopweave-fibres")
        self.assertEqual(wood_fibre["ruleId"], "wood-fibre-insulation")
        self.assertEqual(floor_tiles["ruleId"], None)
        self.assertEqual(floor_tiles["factorSource"], "Needs review")
        self.assertEqual(concrete_paving["ruleId"], "concrete-paving")

    def test_ambiguous_material_rule_is_left_for_review(self):
        rules = [
            {"id": "first", "matches": ["engineered panel"]},
            {"id": "second", "matches": ["engineered-panel"]},
        ]
        self.assertIsNone(server.match_waste_rule("engineered panel", rules))
        more_specific = [
            {"id": "concrete", "matches": ["concrete"]},
            {"id": "block", "matches": ["concrete block"]},
        ]
        self.assertEqual(server.match_waste_rule("Concrete block", more_specific)["id"], "block")

    def test_route_tags_are_backed_by_compatible_business_profiles(self):
        routes = json.loads(server.INDUSTRY_ROUTES_FILE.read_text(encoding="utf-8"))["routesByRule"]
        rules = server.load_waste_rules()["rules"]
        partners = server.load_b2b_partners()["partners"]
        rule_ids = {rule["id"] for rule in rules}
        self.assertEqual(len(rule_ids), len(rules))
        self.assertTrue(set(routes).issubset(rule_ids))
        for rule_id, applications in routes.items():
            input_tags = {
                application["buyerTag"]
                for application in applications
                if application.get("buyerTag")
            }
            rule_processors = [
                partner
                for partner in partners
                if any(
                    requirement["tag"] in input_tags
                    for requirement in partner.get("buys", [])
                )
            ]
            for application in applications:
                buyer_tag = application.get("buyerTag")
                matching_processors = []
                if buyer_tag:
                    matching_processors = [
                        partner
                        for partner in partners
                        if any(
                            requirement["tag"] == buyer_tag
                            for requirement in partner.get("buys", [])
                        )
                    ]
                    self.assertTrue(
                        matching_processors,
                        f"{rule_id}: {application['title']} has no compatible buyer",
                    )
                output_tag = application.get("outputTag")
                if output_tag:
                    output_processors = matching_processors if buyer_tag else rule_processors
                    self.assertTrue(
                        any(
                            offer["tag"] == output_tag
                            for partner in output_processors
                            for offer in partner.get("sells", [])
                        ),
                        f"{rule_id}: {application['title']} has no processor output",
                    )
                    self.assertTrue(
                        any(
                            partner["id"] != processor["id"]
                            and any(
                                requirement["tag"] == output_tag
                                for requirement in partner.get("buys", [])
                            )
                            for partner in partners
                            for processor in output_processors
                        ),
                        f"{rule_id}: {application['title']} has no downstream recipient",
                    )

    def test_project_upload_prefers_specific_rules_applies_override_and_persists(self):
        payload = {
            "name": "Sample Estate",
            "companyName": "Willow Grove Developments Ltd",
            "homes": 50,
            "location": "Bristol",
            "materials": [
                {"material": "Concrete blocks", "quantity": 1000, "unit": "pieces", "phase": "Walls"},
                {"material": "Concrete", "quantity": 100, "unit": "m3", "phase": "Foundations", "wasteFactorPercent": 4},
                {"material": "Plasterboard", "quantity": 200, "unit": "m2", "phase": "Interiors"},
                {"material": "Screened topsoil", "quantity": 50, "unit": "tonnes", "phase": "Landscaping"},
                {"material": "Mystery composite", "quantity": 10, "unit": "tonnes", "phase": "Fit out"},
            ],
        }
        status, project = self.post_path("/api/projects", payload)
        self.assertEqual(status, 201)
        self.assertEqual(project["materials"][0]["ruleId"], "concrete-blocks")
        self.assertEqual(project["materials"][0]["byproductQuantity"], 50)
        self.assertEqual(project["materials"][1]["byproductQuantity"], 4)
        self.assertEqual(project["materials"][1]["factorSource"], "Your override")
        self.assertEqual(project["materials"][2]["buyerMatches"][0]["partnerId"], "gypsum-recovery-west")
        self.assertEqual(project["materials"][3]["supplierMatches"][0]["partnerId"], "field-and-furrow")
        self.assertIsNone(project["materials"][4]["byproductQuantity"])
        self.assertEqual(project["summary"]["reviewLines"], 1)

        status, saved = self.get_json(f"/api/projects/{project['id']}")
        self.assertEqual(status, 200)
        self.assertEqual(saved["name"], "Sample Estate")
        status, projects = self.get_json("/api/projects")
        self.assertEqual(status, 200)
        self.assertEqual(projects["projects"][0]["id"], project["id"])

    def test_invalid_project_waste_factor_is_rejected(self):
        payload = {
            "name": "Invalid Project",
            "companyName": "Example Homes Ltd",
            "homes": 50,
            "location": "Bristol",
            "materials": [
                {"material": "Timber", "quantity": 3, "unit": "m3", "wasteFactorPercent": 101}
            ],
        }
        status, response = self.post_path("/api/projects", payload)
        self.assertEqual(status, 400)
        self.assertIn("from 0 to 100", response["error"])

    def test_outcome_tracker_separates_demo_from_company_reported_records(self):
        status, response = self.get_json("/api/outcomes?projectId=demo-willow-grove")
        self.assertEqual(status, 200)
        self.assertEqual(len(response["outcomes"]), 4)
        self.assertTrue(all(item["demoScenario"] for item in response["outcomes"]))

        payload = {
            "projectId": "demo-willow-grove",
            "lineId": "line-2",
            "outcomeType": "on-site-reuse",
            "quantity": 100,
            "avoidedPurchaseGBP": 110,
            "avoidedDisposalGBP": 12,
            "date": date.today().isoformat(),
        }
        status, outcome = self.post_path("/api/outcomes", payload)
        self.assertEqual(status, 201)
        self.assertFalse(outcome["demoScenario"])
        self.assertEqual(outcome["carbonKgCO2e"], 45)
        persisted = json.loads(self.outcomes_path.read_text(encoding="utf-8"))
        self.assertEqual(persisted[0]["id"], outcome["id"])
        self.assertEqual(persisted[0]["avoidedPurchaseGBP"], 110)

    def test_outcome_tracker_rejects_unmatched_partner_and_overestimated_quantity(self):
        invalid_partner = {
            "projectId": "demo-willow-grove",
            "lineId": "line-2",
            "outcomeType": "redistributed",
            "partnerId": "field-and-furrow",
            "quantity": 10,
            "date": date.today().isoformat(),
        }
        status, response = self.post_path("/api/outcomes", invalid_partner)
        self.assertEqual(status, 400)
        self.assertIn("potential buyer", response["error"])

        too_much = {
            "projectId": "demo-willow-grove",
            "lineId": "line-2",
            "outcomeType": "on-site-reuse",
            "quantity": 7000,
            "date": date.today().isoformat(),
        }
        status, response = self.post_path("/api/outcomes", too_much)
        self.assertEqual(status, 400)
        self.assertIn("remaining estimated byproduct", response["error"])

    def test_external_report_observation_requires_source_url(self):
        project_payload = {
            "name": "External Data Project",
            "companyName": "Example Homes",
            "homes": 20,
            "location": "Bristol",
            "materials": [{"material": "Reinforcing steel", "quantity": 100, "unit": "tonnes"}],
        }
        status, project = self.post_path("/api/projects", project_payload)
        self.assertEqual(status, 201)
        observation = {
            "projectId": project["id"],
            "lineId": "line-1",
            "actualWasteQuantity": 4,
            "sourceType": "external-report",
            "sourceReference": "Regional construction waste report, page 12",
            "observationDate": "2026-10-01",
        }
        status, response = self.post_path("/api/observations", observation)
        self.assertEqual(status, 400)
        self.assertIn("valid http or https URL", response["error"])
        self.assertEqual(json.loads(self.observations_path.read_text(encoding="utf-8")), [])

    def test_historical_model_uses_quantity_and_house_count_and_excludes_current_project(self):
        observations = []
        for index in range(5):
            quantity = 100 + index * 20
            homes = 10 + index * 10
            observations.append({
                "projectId": f"historic-{index}",
                "ruleId": "reinforcing-steel",
                "unit": "tonnes",
                "scheduledQuantity": quantity,
                "actualWasteQuantity": quantity * 0.02 + homes * 0.1,
                "homes": homes,
                "sourceType": "project-record",
            })
        model = server.fit_waste_model("reinforcing-steel", "tonnes", observations)
        self.assertIsNotNone(model)
        self.assertAlmostEqual(model["quantityCoefficient"], 0.02)
        self.assertAlmostEqual(model["homesCoefficient"], 0.1)

        line = {
            "ruleId": "reinforcing-steel",
            "unit": "tonnes",
            "quantity": 200,
            "factorSource": "Default planning factor",
            "byproductQuantity": 6,
        }
        server.apply_waste_model(line, 60, observations, "current-project")
        self.assertEqual(line["modelEstimate"]["quantity"], 10)
        self.assertEqual(line["modelEstimate"]["projectCount"], 5)
        self.assertEqual(line["factorSource"], "Historical data model")
        self.assertIsNone(server.fit_waste_model(
            "reinforcing-steel",
            "tonnes",
            observations,
            exclude_project_id="historic-4",
        ))

    def test_saved_project_observations_train_later_project_prediction(self):
        for index in range(5):
            scheduled = 100 + index * 20
            homes = 10 + index * 10
            status, project = self.post_path("/api/projects", {
                "name": f"Historic Estate {index}",
                "companyName": "Example Homes",
                "homes": homes,
                "location": "Bristol",
                "materials": [{"material": "Reinforcing steel", "quantity": scheduled, "unit": "tonnes"}],
            })
            self.assertEqual(status, 201)
            observation = {
                "projectId": project["id"],
                "lineId": "line-1",
                "actualWasteQuantity": scheduled * 0.02 + homes * 0.1,
                "sourceType": "project-record",
                "sourceReference": f"Site weighbridge records for estate {index}",
                "observationDate": "2026-10-01",
            }
            status, response = self.post_path("/api/observations", observation)
            self.assertEqual(status, 201)
            self.assertEqual(response["modelReady"], index == 4)

        future = {
            "name": "Future Estate",
            "companyName": "Example Homes",
            "homes": 60,
            "location": "Bristol",
            "materials": [{"material": "Reinforcing steel", "quantity": 200, "unit": "tonnes"}],
        }
        status, project = self.post_path("/api/projects", future)
        self.assertEqual(status, 201)
        line = project["materials"][0]
        self.assertEqual(line["modelEstimate"]["quantity"], 10)
        self.assertEqual(line["modelEstimate"]["sampleCount"], 5)
        self.assertEqual(line["factorSource"], "Historical data model")

        status, saved = self.get_json(f"/api/projects/{project['id']}")
        self.assertEqual(status, 200)
        self.assertEqual(saved["materials"][0]["modelEstimate"]["quantity"], 10)


if __name__ == "__main__":
    unittest.main()

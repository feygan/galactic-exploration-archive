"""Exercise event supplements against conflicting names, scopes and dates."""

import sqlite3
import unittest

from event_people import EventPeople


class EventPeopleTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE DIM_EventType (EventTypeID, Description);
            CREATE TABLE FCT_GameLog (GameID, RaceID, SystemID, SMOnly, EventType, Time, MessageText);
            INSERT INTO DIM_EventType VALUES (129, 'Command Assignment');
            INSERT INTO FCT_GameLog VALUES
                (42, 8, 0, 0, 129, 5, 'Lieutenant Example Person assigned as Commanding Officer of Precinct A'),
                (42, 9, 0, 0, 129, 6, 'Lieutenant Example Person assigned as Commanding Officer of Precinct A'),
                (42, 8, 0, 1, 129, 7, 'Lieutenant Example Person assigned as Commanding Officer of Precinct A'),
                (42, 8, 99, 0, 129, 8, 'Lieutenant Example Person assigned as Commanding Officer of Precinct A'),
                (42, 8, 0, 0, 129, 11, 'Lieutenant Example Person assigned as Commanding Officer of Precinct A');

            CREATE TABLE FCT_TechSystem (TechSystemID, GameID, RaceID, Name, TechDescription, TechTypeID, DevelopCost);
            CREATE TABLE FCT_RaceTech (GameID, RaceID, TechID);
            CREATE TABLE DIM_TechType (TechTypeID, FieldID);
            CREATE TABLE DIM_ResearchField (ResearchFieldID, FieldName);
            INSERT INTO FCT_TechSystem VALUES
                (3, 0, 0, 'Example Study', 'Catalogue description.', 5, 1000),
                (4, 42, 9, 'Example Study', 'Foreign record.', 5, 4000),
                (5, 42, 8, 'New Project', 'Current player research.', 5, 6000);
            INSERT INTO FCT_RaceTech VALUES (42, 8, 3), (42, 9, 4);
            INSERT INTO DIM_TechType VALUES (5, 2);
            INSERT INTO DIM_ResearchField VALUES (2, 'Biology / Genetics');
            CREATE TABLE FCT_Commander (GameID, RaceID, Name, CommanderType, CommandType, CommandID, PopLocationID, ResSpecID, CareerStart);
            CREATE TABLE FCT_ResearchProject (GameID, RaceID, ProjectID, PopulationID, TechID, ResSpecID);
            INSERT INTO FCT_Commander VALUES (42, 8, 'Example Scientist', 3, 7, 13, 21, 2, 1), (42, 9, 'Example Scientist', 3, 7, 13, 21, 2, 1);
            INSERT INTO FCT_ResearchProject VALUES (42, 8, 13, 21, 5, 2), (42, 9, 13, 21, 4, 2);

            CREATE TABLE FCT_Ship (GameID, RaceID, ShipName, ShipClassID, Constructed, HullNumber, FleetID);
            CREATE TABLE FCT_ShipClass (GameID, RaceID, ShipClassID, ClassName);
            CREATE TABLE FCT_Fleet (GameID, RaceID, FleetID, FleetName);
            INSERT INTO FCT_ShipClass VALUES (42, 8, 17, 'Example Class'), (42, 9, 17, 'Example Class');
            INSERT INTO FCT_Ship VALUES (42, 8, 'Example Vessel', 17, 10, 55, 2), (42, 9, 'Example Vessel', 17, 10, 99, 2);
            INSERT INTO FCT_Fleet VALUES (42, 8, 2, 'Supply Fleet'), (42, 9, 2, 'Foreign Fleet');

            CREATE TABLE FCT_Population (GameID, RaceID, PopulationID);
            CREATE TABLE FCT_PopulationInstallations (GameID, PopID, PlanetaryInstallationID, Amount);
            CREATE TABLE DIM_PlanetaryInstallation (PlanetaryInstallationID, Name);
            INSERT INTO FCT_Population VALUES (42, 8, 21), (42, 9, 91);
            INSERT INTO FCT_PopulationInstallations VALUES (42, 21, 1, 4), (42, 91, 1, 400);
            INSERT INTO DIM_PlanetaryInstallation VALUES (1, 'Mass Driver');
        """)
        self.colony = {"colonyId": 21, "systemId": 6, "name": "Home Colony", "bodyName": "Homeworld"}
        self.system = {"systemId": 6, "name": "Home System"}

    def supports(self, table, fields):
        columns = {row["name"].casefold() for row in self.db.execute("SELECT name FROM pragma_table_info(?)", (table,))}
        return set(fields.casefold().split()) <= columns

    def enrich(self, kind, message, details, *, moment=10, colony=None):
        source = {"MessageText": message, "Time": moment, "SystemID": 6, "PopulationID": 21}
        lookup = EventPeople(self.db, self.supports, 42, 8, lambda value: f"2254-01-{value:02}", "2254-01-20")
        return lookup.enrich(kind, source, details, self.colony if colony is None else colony, self.system)

    def test_retirement_uses_recorded_assignment_and_only_earlier_visible_corroboration(self):
        item = self.enrich("retirement", "Lieutenant Example Person has retired from the service at the age of 44. Current Assignment: C.O. Precinct A", {})
        self.assertEqual(item["relatedRecords"][0]["gameDate"], "2254-01-05")
        self.assertEqual(item["recordDetails"][0]["value"], "Commanding officer of Precinct A")
        self.assertEqual(item["assignmentAtEvent"], "Commanding officer of Precinct A")
        self.assertEqual(item["personnelAssignmentStatus"], "assigned")
        self.assertEqual(item["ageYears"], 44)
        self.assertNotIn("currentContext", item)

    def test_health_assignment_is_copied_from_the_event(self):
        item = self.enrich("commander-health", "Scientist Example Person has died of natural causes. Assignment prior to death: Research Project:  Example Study",
                           {"commanderName": "Scientist Example Person", "healthObservation": "died of natural causes"})
        self.assertEqual(item["recordDetails"], [{"label": "Assignment prior to death", "value": "Research Project: Example Study"}])

    def test_assignment_status_distinguishes_unassigned_from_missing_or_named_postings(self):
        base = "Lieutenant Example Person has retired at the age of 44"
        for suffix, status in ((". Current Assignment: Unassigned", "unassigned"),
                               (". Current Assignment: Planetary Governor: Homeworld", "assigned"),
                               (". Current Assignment: Unassigned Logistics Division", "assigned"),
                               (". Current Assignment: Unknown", None), ("", None)):
            with self.subTest(suffix=suffix):
                item = self.enrich("retirement", base + suffix, {})
                self.assertEqual(item.get("personnelAssignmentStatus"), status)

        health = self.enrich("commander-health", "Scientist Example Person has died of natural causes. Assignment prior to death: Unassigned",
                             {"commanderName": "Scientist Example Person", "healthObservation": "died of natural causes"})
        self.assertEqual(health["personnelAssignmentStatus"], "unassigned")

    def test_research_definition_and_current_assignment_have_separate_dated_context(self):
        evidence = {"researchProject": "Example Study", "reportedLocation": "Homeworld",
                    "participants": [{"role": "Science team lead", "name": "Example Scientist"}],
                    "currentContext": {"gameDate": "2254-01-20", "facts": [{"label": "Existing installation", "value": "Laboratory"}]}}
        result = self.enrich("research", "Example research event", evidence)
        self.assertEqual(result["researchLead"], "Example Scientist")
        self.assertEqual(result["researchField"], "Biology / Genetics")
        self.assertEqual(result["researchPurpose"], "Catalogue description.")
        context = result["currentContext"]
        self.assertEqual(context["gameDate"], "2254-01-20")
        values = {row["value"] for row in context["facts"]}
        self.assertEqual(values, {"Biology / Genetics", "Catalogue description.", "1,000", "New Project", "Laboratory"})
        self.db.execute("INSERT INTO FCT_Commander VALUES (42, 8, 'Example Scientist', 3, 7, 13, 21, 2, 1)")
        ambiguous = self.enrich("research", "Example research event", evidence)["currentContext"]["facts"]
        self.assertNotIn("New Project", {row["value"] for row in ambiguous})

    def test_ship_uses_exact_player_vessel_class_and_construction_time(self):
        message = "Example Vessel (Example Class) built at Homeworld and assigned to Outfitting Yard"
        fields = {"shipName": "Example Vessel", "shipClass": "Example Class"}
        result = self.enrich("ship-construction", message, fields)
        self.assertEqual(result["locationLabel"], "Homeworld, Home System")
        self.assertIn({"label": "Assignment recorded at construction", "value": "Outfitting Yard"}, result["recordDetails"])
        self.assertEqual(result["currentContext"]["gameDate"], "2254-01-20")
        self.assertEqual({row["value"] for row in result["currentContext"]["facts"]}, {"55", "Supply Fleet"})
        self.assertNotIn("currentContext", self.enrich("ship-construction", message, fields, moment=9))

    def test_production_inventory_requires_exact_player_colony_and_is_dated(self):
        message = "Production of Mass Driver completed at Homeworld"
        fields = {"productionItem": "Mass Driver"}
        result = self.enrich("production", message, fields)
        self.assertEqual(result["recordDetails"], [{"label": "Production completed", "value": "Mass Driver"}])
        self.assertEqual(result["currentContext"]["facts"], [{"label": "Installed at the recorded colony", "value": "4 Mass Driver"}])
        self.assertNotIn("currentContext", self.enrich("production", message, fields, colony=self.colony | {"colonyId": 91}))

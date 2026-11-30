"""Regression coverage for scoped and time-labelled discovery corroboration."""

import json
import sqlite3
import unittest

from discovery_evidence import build_discovery_evidence
from source import AuroraSnapshot


class DiscoveryEvidenceTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE FCT_Game (GameID, GameName, StartYear, GameTime);
            CREATE TABLE FCT_Race (GameID, RaceID, RaceName, NPR);
            CREATE TABLE FCT_System (GameID, SystemID);
            CREATE TABLE FCT_SystemBody (GameID, SystemID, SystemBodyID, BodyClass);
            CREATE TABLE FCT_RaceSysSurvey (GameID, RaceID, SystemID, DiscoveredTime, Name, Discovered);
            CREATE TABLE FCT_Fleet (GameID, RaceID, FleetID, FleetName, SystemID);
            CREATE TABLE FCT_Ship (GameID, RaceID, ShipID, ShipName, FleetID, Destroyed);
            CREATE TABLE FCT_FleetHistory (GameID, FleetID, GameTime, Description);
            CREATE TABLE FCT_ShipHistory (GameID, ShipID, GameTime, Description);
            CREATE TABLE FCT_Commander (GameID, RaceID, CommanderID, Name, CommandType, CommandID,
                                        GameTimeAssigned, Deceased, RetireStatus, Prisoner);
            INSERT INTO FCT_RaceSysSurvey (GameID,RaceID,SystemID,DiscoveredTime) VALUES
                (1,3,10,0), (1,3,20,172800), (1,3,21,172920), (1,77,30,172800);
            INSERT INTO FCT_Fleet VALUES (1,3,40,'Survey Delta',10), (1,3,41,'Courier',20),
                (1,77,42,'Foreign fleet',20), (2,3,43,'Other game fleet',20), (1,3,44,'Hidden fleet',30);
            INSERT INTO FCT_Ship VALUES (1,3,50,'Warrior',40,0), (1,3,51,'Current courier',41,0),
                (1,77,52,'Foreign ship',42,0), (2,3,53,'Other game ship',43,0), (1,3,54,'Hidden ship',44,0),
                (1,3,55,'Destroyed ship',41,1), (1,3,56,'Ownership mismatch',42,0);
            INSERT INTO FCT_FleetHistory VALUES (1,40,172800,'JP3: Unex: Standard Transit'),
                (1,40,86400,'JP3: Unex: Move to Location'), (1,40,259200,'Frontier I: Geological Survey'),
                (1,40,259201,'Hidden I: Geological Survey'), (1,42,172800,'JP7: Unex: Standard Transit');
            INSERT INTO FCT_ShipHistory VALUES (1,50,172800,'Discovered new system: Home'),
                (1,50,86400,'Commander Collins assigned as Commanding Officer'),
                (1,52,172800,'Discovered new system: Frontier'), (2,53,172800,'Discovered new system: Frontier'),
                (1,51,172920,'Discovered new system: Other chart');
            INSERT INTO FCT_Commander VALUES (1,3,60,'Current CO',1,51,302400,0,0,0),
                (1,3,61,'Passed CO',1,51,290000,1,0,0), (1,3,62,'Retired CO',1,51,290000,0,1,0),
                (1,3,63,'Prisoner CO',1,51,290000,0,0,1), (1,77,64,'Foreign CO',1,51,290000,0,0,0),
                (1,3,65,'Current scientist',10,51,290000,0,0,0);
        """)
        self.campaign = {
            "gameId": 1, "startYear": 2155, "gameDate": "2155-01-06", "gameTime": 432000,
            "systems": {
                "10": {"systemId": 10, "name": "Home", "discoveredTime": 0},
                "20": {"systemId": 20, "name": "Frontier", "discoveredTime": 172800},
                "21": {"systemId": 21, "name": "Other chart", "discoveredTime": 172920},
            },
            "bodies": {"100": {"bodyId": 100, "systemId": 20, "name": "Frontier I"}},
        }

    def evidence(self):
        return build_discovery_evidence(AuroraSnapshot(None, self.db), self.campaign, 3)

    def test_literal_exact_tick_and_later_dated_context(self):
        result = self.evidence()
        hit = result["20"]
        activity = hit["discoveryActivity"]
        self.assertEqual(activity["eventTime"], "2155-01-03T00:00:00")
        self.assertEqual(activity["attributionStatus"], "correlated")
        self.assertNotIn("participants", hit)
        ship, fleet = activity["contemporaneous"]
        self.assertEqual((ship["rosterId"], fleet["rosterId"]), (50, 40))
        self.assertEqual(ship["record"], "Discovered new system: Home")
        self.assertFalse(ship["namesDiscoveredSystem"])
        self.assertEqual(ship["lastRecordedAppointment"]["name"], "Commander Collins")
        self.assertEqual(ship["lastRecordedAppointment"]["gameDate"], "2155-01-02")
        self.assertEqual(activity["priorMovement"]["gameDate"], "2155-01-02")
        self.assertEqual([survey["bodyId"] for survey in activity["laterSurvey"]], [100])
        self.assertEqual(hit["currentPresence"]["gameDate"], "2155-01-06")
        self.assertEqual(hit["currentPresence"]["shipCount"], 1)
        [courier] = hit["currentPresence"]["fleets"][0]["ships"]
        self.assertEqual(courier["shipId"], 51)
        self.assertEqual([commander["name"] for commander in courier["commanders"]], ["Current CO"])
        self.assertNotIn("Current CO", json.dumps(hit["relatedRecords"]))
        for foreign in ("Foreign", "Hidden", "Other game", "Ownership mismatch", "Destroyed ship", "Retired CO"):
            self.assertNotIn(foreign, json.dumps(result))
        self.assertEqual(result["21"]["discoveryActivity"]["attributionStatus"], "ship-confirmed")
        self.assertEqual(result["21"]["participants"], [{"role": "Ship named in discovery history", "name": "Current courier"}])
        self.assertEqual(result["21"]["currentPresence"]["shipCount"], 0)

    def test_unavailable_roster_and_ambiguous_event_or_appointment(self):
        self.db.execute("INSERT INTO FCT_ShipHistory VALUES (1,50,86400,'Other officer assigned as Commanding Officer')")
        activity = self.evidence()["20"]["discoveryActivity"]
        self.assertNotIn("lastRecordedAppointment", activity["contemporaneous"][0])
        self.campaign["systems"]["21"]["discoveredTime"] = 172800
        evidence = self.evidence()["20"]
        self.assertEqual(evidence["discoveryActivity"]["attributionStatus"], "unverified")
        self.assertNotIn("relatedRecords", evidence)
        self.db.execute("DROP TABLE FCT_Ship")
        self.assertNotIn("currentPresence", self.evidence()["20"])

    def test_bounded_roster_represents_multiple_fleets(self):
        self.db.execute("INSERT INTO FCT_Fleet VALUES (1,3,45,'Auxiliary',20)")
        rows = [(1, 3, 1000 + i, f"Auxiliary {i:02d}", 45, 0) for i in range(30)]
        self.db.executemany("INSERT INTO FCT_Ship VALUES (?,?,?,?,?,?)", rows)
        roster = self.evidence()["20"]["currentPresence"]
        self.assertEqual((roster["shipCount"], roster["fleetCount"], roster["omittedShips"]), (31, 2, 15))
        self.assertEqual([(fleet["shipCount"], len(fleet["ships"])) for fleet in roster["fleets"]], [(30, 15), (1, 1)])


if __name__ == "__main__":
    unittest.main()

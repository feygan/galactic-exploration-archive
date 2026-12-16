"""JSON stdin/stdout entry point for the bundled desktop backend."""

import argparse
import json
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import sqlite3
import sys

vendor = Path(__file__).resolve().parent / "vendor"
if vendor.is_dir():
    sys.path.insert(0, str(vendor))

from api_credits import CreditLedger, observe
from api_models import ModelChecks
from archive import Archive, encode
from source import ArchiveError


OPERATIONS = (
    "probe", "setup", "state", "sync", "settings", "galaxy", "system", "naval", "shipDetail", "route", "mapSettings",
    "colonies", "colony", "setColonyType", "suggestColonyType", "setColonyRemoved",
    "groupOverview", "science", "historicalArchive", "historicalArchiveFile", "keepHistoricalRecord", "removeHistoricalRecord",
    "updateScience", "deleteSurveyOutcome", "deleteMilestone", "updateCommanderOrigin",
    "xenology", "updateXenology", "generateXenoLore", "xenoReports", "saveXenoReport", "saveXenoArtwork",
    "importXenoReport", "importXenoArtwork", "deleteXenoReport", "deleteXenoArtwork", "xenoFile",
    "terraforming", "calculateTerraforming", "createTerraformingReport",
    "academyProfiles", "updateAcademy",
    "governorSelection", "appointGovernor",
    "sectors", "sector", "sectorGovernorSelection", "appointSectorGovernor",
    "commanders", "commander", "shipClasses", "shipClass", "setShipClassStandard", "setShipClassRemoved",
    "dossier", "dossierPrompt", "dossierFile", "generateDossier", "importDossier", "importArtwork", "generateArtwork",
    "reportEditor", "saveManualReport", "importManualReport",
    "renameDossier", "renameArtwork", "deleteArtwork",
    "events", "eventAction", "dismissEvents", "eventPreferences", "history", "historyMap", "createMilestone",
    "eventReport", "generateEventReport", "eventReportFile", "deleteEventReport", "deleteDossier", "renameEventReport",
    "stellarReport", "generateStellarReport", "stellarReportFile", "deleteStellarReport", "renameStellarReport",
    "fleetReport", "generateFleetReport", "fleetReportFile", "deleteFleetReport", "renameFleetReport",
    "shipReport", "generateShipReport", "shipReportFile", "deleteShipReport", "renameShipReport",
    "colonyReport", "generateColonyReport", "colonyReportFile", "deleteColonyReport", "renameColonyReport",
    "shipClassReport", "generateShipClassReport", "shipClassReportFile", "deleteShipClassReport", "renameShipClassReport",
    "commanderReport", "generateCommanderReport", "commanderReportFile", "deleteCommanderReport", "renameCommanderReport",
    "academyReport", "generateAcademyReport", "academyReportFile", "deleteAcademyReport", "renameAcademyReport",
    "sectorReport", "generateSectorReport", "sectorReportFile", "deleteSectorReport", "renameSectorReport",
    "search", "eventNote", "notifications", "notificationAction",
    "recordArtwork", "recordArtworkPrompt", "importRecordArtwork", "generateRecordArtwork", "recordArtworkFile",
    "renameRecordArtwork", "deleteRecordArtwork",
    "backupList", "backupCreate", "backupInspect", "backupRestore", "backupExport",
    "apiCreditBalance", "saveApiCreditBalance", "refreshModels",
)

ALERT_OPERATIONS = {"sync", "settings", "generateDossier", "generateEventReport", "generateStellarReport",
                    "generateXenoLore", "saveXenoReport", "saveXenoArtwork",
                    "generateFleetReport", "generateShipReport", "generateColonyReport", "suggestColonyType",
                    "generateShipClassReport", "generateCommanderReport", "generateArtwork", "generateRecordArtwork",
                    "createTerraformingReport", "generateAcademyReport", "generateSectorReport"}


def log_error(data_dir, operation, error):
    try:
        directory = Path(data_dir).resolve()
        directory.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(directory / "diagnostics.log", maxBytes=512000, backupCount=2, encoding="utf-8")
    except (OSError, RuntimeError):
        return
    logger = logging.getLogger("galactic_exploration_archive")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)
    try:
        if isinstance(error, ArchiveError):
            logger.error("%s %s: %s", operation, error.code, error)
        else:
            logger.error("%s: %s", operation, type(error).__name__, exc_info=error)
    finally:
        logger.removeHandler(handler)
        handler.close()


def read_request():
    payload = sys.stdin.buffer.read()
    if not payload.strip():
        return {}
    try:
        request = json.loads(payload.decode("utf-8-sig"))
    except (UnicodeError, ValueError) as exc:
        raise ArchiveError("input_invalid", "The archive received an invalid request.") from exc
    if not isinstance(request, dict):
        raise ArchiveError("input_invalid", "The archive request must be an object.")
    return request


def record_failure(archive, operation, error):
    if archive is None or operation not in ALERT_OPERATIONS:
        return
    code = error["code"]
    if code.startswith(("ai_", "database_", "archive_")) or code == "operation_failed" or operation == "sync":
        try:
            archive.record_failure(operation, error["message"])
        except (ArchiveError, OSError, sqlite3.Error, ValueError):
            pass


def run():
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=OPERATIONS)
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--check-model", action="append", choices=("text", "image"), default=[])
    args = parser.parse_args()
    checks = ModelChecks(args.check_model)
    archive = None
    try:
        request = read_request()
        ledger = CreditLedger(args.data_dir)
        if args.operation == "apiCreditBalance":
            result = ledger.summary()
        elif args.operation == "saveApiCreditBalance":
            result = ledger.save(request)
        else:
            archive = Archive(args.data_dir)
            with observe(ledger), checks.active():
                result = getattr(archive, args.operation)(request)
        response = {"ok": True, "result": result}
    except ArchiveError as exc:
        log_error(args.data_dir, args.operation, exc)
        response = {"ok": False, "error": {"code": exc.code, "message": str(exc)}}
    except (OSError, sqlite3.Error, KeyError, TypeError, ValueError, RuntimeError) as exc:
        log_error(args.data_dir, args.operation, exc)
        response = {
            "ok": False,
            "error": {"code": "operation_failed", "message": "The archive operation could not complete. See the application diagnostics for details."},
        }
    if not response["ok"]:
        record_failure(archive, args.operation, response["error"])
    if checks.checked:
        response["modelChecks"] = {"checked": checks.checked, "menu": checks.menu}
        # Also return the flags after a failed generation. Alert storage is
        # independent of the generation transaction and cannot undo its result.
        try:
            archive.record_model_notices(checks.notices)
        except (ArchiveError, OSError, sqlite3.Error, ValueError):
            pass
    sys.stdout.buffer.write((encode(response) + "\n").encode("utf-8"))


if __name__ == "__main__":
    run()

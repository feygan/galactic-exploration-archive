"""Workforce in millions for a colony's synced ground installations."""

from decimal import Decimal
from math import ceil, sqrt


PEOPLE_PER_MILLION = 1_000_000
SERVICE_CAP = Decimal("0.70")


def service_workers(total, agriculture):
    # Aurora calculates the square roots in floating point, then applies
    # the fraction and the cap to decimal population figures.
    share = min(SERVICE_CAP, Decimal(str(sqrt(sqrt(total * 100_000)) / 100)))
    return min(total - agriculture, total * share)


def labour_balance(available, demand):
    # Summed installation and yard totals can carry sub-person float noise.
    balance = available - demand
    return 0 if abs(balance) < Decimal("0.000000000001") else balance


def additional_residents(total, agriculture, demand):
    """Find the first whole additional orbital resident who closes the shared labour deficit."""
    # At most 70% of all residents work in services. Agriculture stays fixed
    # when the surface population and its environment do not change.
    upper_total = (demand + agriculture) / (1 - SERVICE_CAP)
    low, high = 0, max(1, ceil((upper_total - total) * PEOPLE_PER_MILLION) + 1)
    while high - low > 1:
        middle = (low + high) // 2
        trial = total + Decimal(middle) / PEOPLE_PER_MILLION
        if labour_balance(trial - agriculture - service_workers(trial, agriculture), demand) >= 0:
            high = middle
        else:
            low = middle
    return high / PEOPLE_PER_MILLION


def orbital_staffing(surface, orbital, colony_cost, workforce, ground_count):
    demand = workforce["demandMillions"]
    terraform_demand = workforce["terraformingDemandMillions"]
    result = {
        "surfacePopulationMillions": surface, "orbitalPopulationMillions": orbital,
        "agricultureMillions": None, "servicesMillions": None, "industryAvailableMillions": None,
        "industryDemandMillions": demand, "industryShortfallMillions": None, "industrySpareMillions": None,
        "additionalOrbitalPopulationMillions": None, "status": "unknown", "reason": None,
    }
    agriculture = None
    if surface == 0:
        agriculture = Decimal(0)
    elif surface is not None and colony_cost is not None:
        agriculture = min(1, Decimal("0.05") * (Decimal(str(colony_cost)) + 1)) * Decimal(str(surface))
    if agriculture is not None:
        result["agricultureMillions"] = float(agriculture)
    if None not in (surface, orbital, agriculture):
        total = Decimal(str(surface)) + Decimal(str(orbital))
        services = service_workers(total, agriculture)
        available = total - agriculture - services
        result.update(servicesMillions=float(services), industryAvailableMillions=float(available))
        if demand is not None:
            demand = Decimal(str(demand))
            balance = labour_balance(available, demand)
            result.update(industryShortfallMillions=float(max(0, -balance)), industrySpareMillions=float(max(0, balance)))

    if ground_count == 0:
        result.update(status="no-terraformers", additionalOrbitalPopulationMillions=0,
                      reason="This colony has no installed ground terraforming facilities to staff.")
    elif ground_count is not None and terraform_demand == 0:
        result.update(status="full", additionalOrbitalPopulationMillions=0,
                      reason="The synced ground terraforming facilities require no workers.")
    elif surface is None:
        result["reason"] = "The save does not give this colony's surface population."
    elif orbital is None:
        result["reason"] = "The save does not establish how many ark residents count towards this colony."
    elif agriculture is None:
        result["reason"] = "A usable colony cost is needed to estimate agricultural and environmental jobs."
    elif ground_count is None or terraform_demand is None or demand is None:
        result["reason"] = "Installation or local shipyard records are incomplete, so the full staffing target is unknown."
    elif result["industryShortfallMillions"] == 0:
        result.update(status="full", additionalOrbitalPopulationMillions=0,
                      reason="Available manufacturing workers cover the colony's installations and shipyards.")
    else:
        result.update(status="ready", additionalOrbitalPopulationMillions=additional_residents(total, agriculture, demand),
                      reason="The estimate allows for new service jobs as orbital residents arrive. It holds surface "
                             "population, colony cost, installations and shipyards at their synced values.")
    return result

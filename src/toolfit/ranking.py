import math
from dataclasses import dataclass

from .models import Catalog, Server


@dataclass(frozen=True)
class Match:
    server: Server
    gain: float


def multiplier(server: Server, *, login_ok: bool = False) -> float:
    activity = math.log10(1 + server.monthly)
    quality = (1 + server.fit) * (1 + 0.3 * activity)
    auth = 1.0 if server.auth == "NONE" or login_ok else 0.7
    dormancy = 0.5 if server.monthly == 0 and server.total < 10 else 1.0
    return quality * auth * dormancy


def top_needed_tags(need: dict[str, int], limit: int) -> list[str]:
    positive_tags = (tag for tag, weight in need.items() if weight > 0)
    return sorted(positive_tags, key=lambda tag: (-need[tag], tag))[:limit]


def _tie_breaker(server: Server) -> tuple[int, int, str]:
    return -server.monthly, int(server.id), server.id


def rank_servers(
    catalog: Catalog, need: dict[str, int], limit: int, *, allow_login: bool = True, login_ok: bool = False
) -> list[Match]:
    candidates = {
        server.id: (server, multiplier(server, login_ok=login_ok))
        for server in catalog.servers.values()
        if server.fit >= 1 and server.excluded_reason is None and (allow_login or server.auth == "NONE")
    }
    remaining = {tag: float(weight) for tag, weight in need.items()}
    results: list[Match] = []

    def gain(server: Server, coefficient: float) -> float:
        return round(sum(remaining.get(tag, 0) for tag in server.tags) * coefficient, 4)

    def select(match: Match) -> None:
        results.append(match)
        candidates.pop(match.server.id)
        for tag in match.server.tags:
            if tag in remaining:
                remaining[tag] /= 2

    for tag in top_needed_tags(need, min(3, limit)):
        primary_candidates = (candidate for candidate in candidates.values() if candidate[0].tags[0] == tag)
        best = min(primary_candidates, key=lambda candidate: (-candidate[1], *_tie_breaker(candidate[0])), default=None)
        if best is not None:
            server, coefficient = best
            select(Match(server, gain(server, coefficient)))

    while candidates and len(results) < limit:
        matches = (Match(server, gain(server, coefficient)) for server, coefficient in candidates.values())
        match = min(matches, key=lambda item: (-item.gain, *_tie_breaker(item.server)))
        if match.gain == 0:
            break
        select(match)
    return results

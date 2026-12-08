import asyncio
import time

from opgg.opgg import OPGG
from opgg.params import Region


class DataManager:
    """Fetch summoner data from OP.GG.

    opgg.py 3.x keeps one aiohttp session per OPGG instance, but its sync
    methods each run in a fresh event loop (asyncio.run). Reusing an instance
    therefore fails from the 2nd call on with "Event loop is closed", so we
    open (and close) a dedicated client for every request.
    """

    async def _search(self, riot_id):
        async with OPGG() as opgg:
            return await opgg.search_async(riot_id, Region.EUW)

    def fetch_data(self, riot_id):
        try:
            results = asyncio.run(self._search(riot_id))
            summoner_data = results[0].summoner
            solo_rank = next(
                (l for l in summoner_data.league_stats if l.game_type == "SOLORANKED"),
                None,
            )
            tier_info = solo_rank.tier_info if solo_rank else None

            return {
                "image_url": str(summoner_data.profile_image_url),
                "last_request_time": time.time(),
                "opgg_data": {
                    "tier": tier_info.tier if tier_info else None,
                    "division": tier_info.division if tier_info else None,
                    "lp": tier_info.lp if tier_info else None,
                },
            }
        except Exception as e:
            print(f"Data not found on OPGG for {riot_id}: {e!r}")
            return None

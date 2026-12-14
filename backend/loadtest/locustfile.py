"""A rush on newly opened games.

Every simulated player applies for each game in the plan, in the same order, so the
whole crowd lands on one 22-seat game at a time. Run through `loadtest/run.sh`, which
prepares the plan, starts the API with the strategy under test and checks the result.

`LOADTEST_SCENARIO`:

- `rush` (default): apply once for every game.
- `churn`: after applying, players who got a seat give it up and apply again, so
  cancellations and waitlist hand-overs run while others are still applying.
"""

import json
import os
from pathlib import Path
from queue import Empty, Queue

from locust import FastHttpUser, task
from locust.exception import StopUser

PLAN = json.loads(
    Path(
        os.environ.get("LOADTEST_PLAN", Path(__file__).resolve().parent / "results" / "plan.json")
    ).read_text()
)
SCENARIO = os.environ.get("LOADTEST_SCENARIO", "rush")

_tokens: Queue = Queue()
for _token in PLAN["tokens"]:
    _tokens.put(_token)
_finished = 0


class Player(FastHttpUser):
    def on_start(self) -> None:
        try:
            token = _tokens.get_nowait()
        except Empty:
            raise StopUser() from None
        self.headers = {"Authorization": f"Bearer {token}"}

    def _apply(self, game_id: int) -> str | None:
        with self.client.post(
            f"/api/v1/games/{game_id}/participations",
            json={"companion_ids": []},
            headers=self.headers,
            name="POST /games/{id}/participations",
            catch_response=True,
        ) as response:
            if response.status_code != 201:
                response.failure(f"{response.status_code}: {response.text[:120]}")
                return None
            return response.json()[0]["status"]

    def _leave(self, game_id: int) -> None:
        with self.client.delete(
            f"/api/v1/games/{game_id}/participations/me",
            headers=self.headers,
            name="DELETE /games/{id}/participations/me",
            catch_response=True,
        ) as response:
            if response.status_code != 204:
                response.failure(f"{response.status_code}: {response.text[:120]}")

    @task
    def apply_for_every_game(self) -> None:
        global _finished
        seated = [game_id for game_id in PLAN["game_ids"] if self._apply(game_id) == "JOINED"]
        if SCENARIO == "churn":
            for game_id in seated:
                self._leave(game_id)
                self._apply(game_id)
        _finished += 1
        if _finished == len(PLAN["tokens"]):
            self.environment.runner.quit()
        raise StopUser()

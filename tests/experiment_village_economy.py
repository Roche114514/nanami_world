"""Autonomous production and visitors via the actual registered actions in isolated saves.

Run without arguments for three independent first weeks. --year follows a mixed
village through all four seasons too. No forced stock, income, clock or job edits.
"""
from collections import Counter
import sys
from types import SimpleNamespace
from unittest.mock import patch

from experiment_tycoon_characters import directory, fixture, runtime, sample, validate


def run(route, plan, days=7, seed=42, chat=False):
    with directory() as data, patch("plugins.nanami_world.text_compiler._ask_llm_json",
                                    side_effect=AssertionError("a schedule requested a model")) as model:
        fixture(data, sample(False), False)
        with runtime(data) as (plugin, call):
            if chat:
                plugin._on_init_chat(SimpleNamespace(character_names=["晨星"]))
            info = call("tycoon_create", mode="town", start="settlement", living=True, seed=seed)["tycoon"]
            rid = info["realm_id"]
            residents = set(info["residents"])
            total = sum(info["accounts"].values())
            seasons, sales, shipped, shopping = set(), Counter(), Counter(), Counter()
            built = []
            guests = tickets = royalties = 0

            def command(op, key="", **values):
                nonlocal info
                rev = info["revision"]
                info = call("tycoon_town", realm_id=rid, command_id="week-"+str(rev), expected_revision=rev,
                            operation=op, facility=key, **values)["tycoon"]
                validate(plugin._engine._world)
                assert set(info["residents"]) == residents
                assert all(not f.get("level") for f in info["plans"].values())
                assert all(a >= 0 for a in info["accounts"].values())

            command("policy", focus=route)
            for day in range(1, days+1):
                assert info["today"]["day"] == day
                seasons.add(info["outings"]["season"])
                dev = info["development"]
                if len(built) < len(plan) and not dev["project"]:
                    key = plan[len(built)]
                    offer = info["village"]["offers"].get(key)
                    cost = offer["grant"] if offer else dev["plans"][key]["build"]
                    if cost + 60 <= info["accounts"]["treasury"]:
                        command("construct", key, **({"owner":offer["owner"], "grant":cost} if offer else {}))
                        built.append(key)
                if days >= 28 and day > 7 and not info["village"].get("park") and dev["stock"]["chair"]>=2:
                    before = dev["stock"]["chair"]
                    command("park", side="south", local=True)
                    assert info["development"]["stock"]["chair"] == before - 2
                command("next_day")
                report = info["last"]
                total += report["flow"]["inflow"] - report["flow"]["outflow"]
                assert total == report["total_cash"] == sum(info["accounts"].values())
                state = plugin._engine._world["tycoon_by_realm"][rid]
                assert not state["visitors"]
                assert not report["debt"], (day, report["debt"])
                for row in state["ledger"]:
                    if row["day"] != day:
                        continue
                    if row["kind"] == "export":
                        shipped[row["source"]] += row["amount"]
                    if row["kind"] == "retail":
                        sales[row["business_id"]] += row["amount"]
                    if row["kind"] == "souvenir":
                        shopping[row["business_id"]] += row["amount"]
                    if row["kind"] == "ticket":
                        tickets += 1
                guests += report["tourism"]["served"]
                royalties = info["arts"]["earnings"]
                if day == 1 or day % 7 == 0:
                    print(route, day, built, "cash", info["accounts"]["treasury"], "exports", dict(shipped),
                          "local sales", dict(sales), "guests", dict(shopping),
                          "tickets", tickets, "arts", royalties, flush=True)
            assert set(plan) <= set(info["development"]["built"]), (plan, built, info["development"]["project"])
            if "bakery" in plan:
                assert shipped["bread"] and sales["bakery"] and shopping["bakery"], (shipped, sales, shopping)
            if "furniture" in plan:
                assert shipped["chair"] and sales["furniture"] and shopping["furniture"] and info["village"]["homes"]
            if "hall" in plan:
                assert info["arts"]["shows"] and royalties and guests and tickets
            for firm in info["village"]["firms"].values():
                assert 0 < firm["tax"] < firm["sales"] and firm["owner_income"] > 0
            if days >= 28:
                assert len(seasons)==4
                garden = info["village"]["park"]
                print("Public garden", garden["opened"], "local seats", garden["local"], "rests", garden["rests"])
                assert garden["local"] and 0 < garden["rests"] <= days*len(residents)
        with runtime(data) as (plugin, call):
            refreshed = call("tycoon_status", realm_id=rid)["tycoon"]
            assert refreshed == info
            validate(plugin._engine._world)
            model.assert_not_called()


if __name__ == "__main__":
    if "--mixed-only" not in sys.argv:
        run("food", ("farm","mill","bakery","market"), seed=42)
        run("home", ("sawmill","furniture","market"), seed=43, chat=True)
        run("arts", ("studio","hall","farm","kitchen"), seed=612)
    if "--year" in sys.argv:
        run("food", ("farm","mill","bakery","market","sawmill","furniture","studio","hall","kitchen"),
            days=28, seed=681, chat=True)
    print("All supply chains balanced and reloaded.")

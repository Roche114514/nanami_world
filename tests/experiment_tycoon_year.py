"""Run a full 28-day year and pass ledger rollover in an isolated, initialized plugin."""
from unittest.mock import patch

from experiment_tycoon_characters import directory, fixture, runtime, sample, validate


def run():
    with directory() as data, patch("plugins.nanami_world.text_compiler._ask_llm_json",
                                    side_effect=AssertionError("unexpected model request")) as model:
        fixture(data, sample(False), False)
        with runtime(data) as (plugin, call):
            info = call("tycoon_create", mode="town", start="grown", seed=42)["tycoon"]
            rid = info["realm_id"]
            start = sum(info["accounts"].values())
            net = visitors = guests_paid = external = sold = 0
            people = list(info["residents"])
            team = [people[0], people[2]]
            seasons = set()

            def command(op, key="", **kwargs):
                nonlocal info
                rev = info["revision"]
                info = call("tycoon_town", operation=op, facility=key, command_id="test-"+str(rev),
                            realm_id=rid, expected_revision=rev, **kwargs)["tycoon"]
                validate(plugin._engine._world)
                assert sum(info["accounts"].values()) == plugin._engine._world["tycoon_by_realm"][rid]["town_opening"]

            for day in range(1, 32):
                assert info["today"]["day"] == day
                seasons.add(info["outings"]["season"])
                if day == 1:
                    for key in ("studio", "hall"):
                        command("construct", key)
                        command("mayor", "build")
                        for _ in range(25):
                            if key in info["development"]["built"]:
                                break
                            command("advance")
                        assert key in info["development"]["built"]
                    command("expand", "arcade")
                    command("expand", "cafe")
                if day in (1, 8, 15, 22, 29):
                    event = {1:"fair", 8:"games", 15:"supper", 22:"fair", 29:"games"}[day]
                    command("outing", event=event, day=day+1)
                if day % 4 == 2:
                    command("programme", event="practice", members=team)
                elif day % 4 == 3:
                    command("programme", event="concert")
                elif day % 4 == 0 and info["arts"]["demand"]:
                    if info["development"]["stock"]["wood"] < 4 and not info["arts"]["cargo"]:
                        command("mayor", "wood")
                        for _ in range(10):
                            command("advance")
                            if not info["development"]["mayor"]:
                                break
                        assert info["development"]["stock"]["wood"] >= 4
                    command("programme", event="merch", members=team[:1])
                else:
                    command("programme", event="stream", members=team)
                command("next_day")
                r = info["last"]
                assert r["day"] == day
                assert not info["outings"]["visitors"]
                assert not any(a.startswith(rid+"_guest_") for a in plugin._engine._world["actors"])
                assert not info["arts"]["programme"]
                assert r["cash"] == r["opening"]+r["flow"]["received"]-r["flow"]["spent"], r["flow"]
                net += r["flow"]["inflow"] - r["flow"]["outflow"]
                assert r["total_cash"] == start + net == sum(info["accounts"].values())
                visitors += r["tourism"]["arrived"]
                guests_paid += r["tourism"]["served"]
                assert r["tourism"]["served"] <= r["tourism"]["arrived"]
                external += r["tourism"]["income"]
                sold += sum(b["served"] for b in r["facilities"].values())
                if day % 7 == 0 or day == 31:
                    print(f"Day {day}  guests {guests_paid}/{visitors}  tourist income {external}  "
                          f"arts {info['arts']['earnings']}  shops {sold}  total cash {r['total_cash']}  "
                          f"debt {r['debt']}  treasury {r['cash']}", flush=True)
            assert len(seasons) == 4 and info["outings"]["year"] == 2
            assert guests_paid > 0 and sold and info["arts"]["sold"] > 0 and info["arts"]["shows"]
            assert len(info["arts"]["history"]) == 16
            assert not any(o["day"] == 1 for o in plugin._engine._world["tycoon_by_realm"][rid]["orders"].values())
            assert len(info["development"]["council"]["stories"]) <= 12
            assert len(info["development"]["council"]["milestones"]) <= 32
        with runtime(data) as (plugin, call):
            restored = call("tycoon_status", realm_id=rid)["tycoon"]
            validate(plugin._engine._world)
            assert restored == info
            model.assert_not_called()
        print("31-day accounts, calendar, guest cleanup, ledger rollover and restart passed")


if __name__ == "__main__":
    run()

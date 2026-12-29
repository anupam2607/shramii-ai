from app.core.config import SLOTS
from scripts.run_test_cases import run_cases, simulate


def demo():
    cases = run_cases()
    confirmation = simulate(
        9,
        ["1", f"Mera fridge cooling nahi kar raha hai, ghar SBI bank ke paas hai, {SLOTS[3]}"],
        "demo",
    )[-1]
    cancellation = simulate(10, ["2"], "demo")[-1]
    return {"results": cases, "confirmation": confirmation, "cancellation": cancellation}


if __name__ == "__main__":
    d = demo()
    print(d["confirmation"]["decision_reason"])
    print(d["cancellation"]["replacement"])
